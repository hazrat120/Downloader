"""Queue manager for download lifecycle and concurrency control."""

from __future__ import annotations

import logging
from datetime import datetime
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from core.engine import DownloadWorker
from db.database import DatabaseManager
from utils.constants import (
    DB_PATH,
    STATUS_COMPLETED,
    STATUS_DOWNLOADING,
    STATUS_FAILED,
    STATUS_PAUSED,
    STATUS_QUEUED,
)
from utils.helpers import generate_id

logger = logging.getLogger(__name__)


class QueueManager(QObject):
    """Manage download queue state, workers, and queue-level signals."""

    download_added = pyqtSignal(str, dict)
    download_removed = pyqtSignal(str)
    download_status_changed = pyqtSignal(str, str)
    queue_stats_updated = pyqtSignal(int, float)

    def __init__(self, db_path: str = DB_PATH) -> None:
        """Initialize queue manager with persistence and periodic stats timer."""
        super().__init__()
        self._db_manager = DatabaseManager(db_path)
        self._workers: dict[str, DownloadWorker] = {}
        self._downloads: dict[str, dict[str, Any]] = {}
        self._queue_order: list[str] = []
        self._speeds: dict[str, float] = {}
        self._max_concurrent = self._read_max_concurrent_downloads()
        self._auto_start_queued = self._read_auto_start_queued()

        self._stats_timer = QTimer(self)
        self._stats_timer.setInterval(1000)
        self._stats_timer.timeout.connect(self._emit_queue_stats)
        self._stats_timer.start()

    def add(
        self,
        url: str,
        save_path: str,
        filename: str,
        category: str,
        is_youtube: bool = False,
        youtube_title: str = "",
    ) -> str:
        """Add a new download entry and return its generated identifier."""
        download_id = generate_id()
        created_at = datetime.now().isoformat()
        save_dir = Path(save_path)
        full_file_path = save_dir / filename

        worker = DownloadWorker(
            download_id=download_id,
            url=url,
            save_path=str(full_file_path),
            resume=True,
        )
        worker.progress_updated.connect(self._on_worker_progress)
        worker.status_changed.connect(self._on_worker_status_changed)
        worker.download_finished.connect(self._on_worker_finished)

        download_data = {
            "id": download_id,
            "url": url,
            "filename": filename,
            "save_path": str(save_dir),
            "status": STATUS_QUEUED,
            "speed": 0.0,
            "total_size": 0,
            "downloaded": 0,
            "category": category or "General",
            "is_youtube": 1 if is_youtube else 0,
            "youtube_title": youtube_title or "",
            "created_at": created_at,
            "updated_at": created_at,
            "error_msg": "",
        }
        if self._auto_start_queued and self._can_start_download(download_data):
            download_data["status"] = STATUS_DOWNLOADING

        self._workers[download_id] = worker
        self._downloads[download_id] = download_data
        self._queue_order.append(download_id)
        self._speeds[download_id] = 0.0

        self._db_manager.add_download(download_data)
        self.download_added.emit(download_id, dict(download_data))

        if download_data["status"] == STATUS_DOWNLOADING:
            worker.start()

        self._emit_queue_stats()
        return download_id

    def pause(self, download_id: str) -> bool:
        """Pause a running download worker by identifier."""
        worker = self._workers.get(download_id)
        if worker is None:
            return False
        if not worker.isRunning():
            return False
        worker.pause()
        self._set_status(download_id, STATUS_PAUSED)
        self._emit_queue_stats()
        return True

    def resume(self, download_id: str) -> bool:
        """Resume a paused worker or start a queued worker when slot is available."""
        worker = self._workers.get(download_id)
        download = self._downloads.get(download_id)
        if worker is None or download is None:
            return False

        if download["status"] == STATUS_PAUSED and worker.isRunning():
            worker.resume_download()
            self._set_status(download_id, STATUS_DOWNLOADING)
            self._emit_queue_stats()
            return True

        if download["status"] == STATUS_QUEUED:
            if not self._can_start_download(download):
                return False
            if worker.isRunning():
                worker.resume_download()
            else:
                worker.start()
            self._set_status(download_id, STATUS_DOWNLOADING)
            self._emit_queue_stats()
            return True

        return False

    def cancel(self, download_id: str) -> bool:
        """Cancel a download and mark it as failed."""
        worker = self._workers.get(download_id)
        if worker is None:
            return False
        worker.cancel()
        self._speeds[download_id] = 0.0
        self._set_status(download_id, STATUS_FAILED, error_msg="Download cancelled")
        self._start_next_if_possible()
        self._emit_queue_stats()
        return True

    def pause_all(self) -> None:
        """Pause all currently active running downloads."""
        for download_id in list(self._workers.keys()):
            self.pause(download_id)

    def resume_all(self) -> None:
        """Resume paused downloads and start queued downloads up to concurrency limit."""
        for download_id in self._queue_order:
            if self.get_active_count() >= self._max_concurrent:
                break
            self.resume(download_id)
        self._emit_queue_stats()

    def apply_settings(self, settings: dict[str, Any]) -> None:
        """Apply runtime queue settings immediately and start queued items when needed."""
        if "max_concurrent_downloads" in settings:
            try:
                value = int(settings["max_concurrent_downloads"])
                self._max_concurrent = max(1, value)
            except (TypeError, ValueError):
                logger.warning("Invalid max_concurrent_downloads setting: %s", settings)

        if "auto_start_queued_downloads" in settings:
            raw_value = str(settings["auto_start_queued_downloads"]).strip().lower()
            self._auto_start_queued = raw_value in {"1", "true", "yes", "on"}

        if self._auto_start_queued:
            self._start_next_if_possible()
        self._emit_queue_stats()

    def remove(self, download_id: str) -> bool:
        """Remove a download from queue, worker registry, and persistence."""
        if download_id not in self._downloads:
            return False

        worker = self._workers.get(download_id)
        if worker is not None and worker.isRunning():
            worker.cancel()

        self._workers.pop(download_id, None)
        self._downloads.pop(download_id, None)
        self._speeds.pop(download_id, None)
        if download_id in self._queue_order:
            self._queue_order.remove(download_id)

        self._db_manager.delete_download(download_id)
        self.download_removed.emit(download_id)
        self._start_next_if_possible()
        self._emit_queue_stats()
        return True

    def get_active_count(self) -> int:
        """Return number of workers currently downloading and not paused."""
        active_count = 0
        for download_id, worker in self._workers.items():
            status = self._downloads.get(download_id, {}).get("status")
            if worker.isRunning() and status == STATUS_DOWNLOADING:
                active_count += 1
        return active_count

    def get_total_speed(self) -> float:
        """Return total aggregated speed across currently downloading workers."""
        total_speed = 0.0
        for download_id, speed in self._speeds.items():
            if self._downloads.get(download_id, {}).get("status") == STATUS_DOWNLOADING:
                total_speed += max(0.0, speed)
        return total_speed

    def get_all(self) -> list[dict]:
        """Return all downloads in queue order as plain dictionaries."""
        all_items: list[dict[str, Any]] = []
        for download_id in self._queue_order:
            if download_id in self._downloads:
                all_items.append(dict(self._downloads[download_id]))
        return all_items

    def _read_max_concurrent_downloads(self) -> int:
        """Read and validate maximum concurrent download setting from DB."""
        raw_value = self._db_manager.get_setting("max_concurrent_downloads", "3")
        try:
            parsed_value = int(raw_value)
        except ValueError:
            parsed_value = 3
        return max(1, parsed_value)

    def _read_auto_start_queued(self) -> bool:
        """Read auto-start queued downloads flag from persisted settings."""
        raw_value = self._db_manager.get_setting("auto_start_queued_downloads", "1")
        return str(raw_value).strip().lower() in {"1", "true", "yes", "on"}

    def _set_status(self, download_id: str, status: str, error_msg: str = "") -> None:
        """Set internal status, persist DB state, and emit status change signal."""
        download = self._downloads.get(download_id)
        if download is None:
            return

        download["status"] = status
        download["updated_at"] = datetime.now().isoformat()
        if error_msg:
            download["error_msg"] = error_msg
        elif status != STATUS_FAILED:
            download["error_msg"] = ""

        updates = {
            "status": download["status"],
            "updated_at": download["updated_at"],
            "error_msg": download.get("error_msg", ""),
            "speed": float(download.get("speed", 0.0)),
            "downloaded": int(download.get("downloaded", 0)),
            "total_size": int(download.get("total_size", 0)),
        }
        self._db_manager.update_download(download_id, updates)
        self.download_status_changed.emit(download_id, status)

    def _on_worker_progress(self, download_id: str, percent: int, speed: float, _eta: str) -> None:
        """Update in-memory speed and downloaded bytes from worker progress updates."""
        download = self._downloads.get(download_id)
        if download is None:
            return
        self._speeds[download_id] = max(0.0, speed)
        download["speed"] = self._speeds[download_id]
        total_size = int(download.get("total_size", 0))
        if total_size > 0:
            download["downloaded"] = int((percent / 100.0) * total_size)
        self._emit_queue_stats()

    def _on_worker_status_changed(self, download_id: str, status: str) -> None:
        """Handle status transition emitted by worker and persist it."""
        self._set_status(download_id, status)
        if status != STATUS_DOWNLOADING:
            self._speeds[download_id] = 0.0
            download = self._downloads.get(download_id)
            if download is not None:
                download["speed"] = 0.0
        self._emit_queue_stats()

    def _on_worker_finished(self, download_id: str, success: bool, message: str) -> None:
        """Persist completion details and auto-start next queued item."""
        worker = self._workers.get(download_id)
        download = self._downloads.get(download_id)
        if worker is None or download is None:
            return

        file_size = worker.save_path.stat().st_size if worker.save_path.exists() else 0
        download["downloaded"] = file_size
        download["total_size"] = max(int(download.get("total_size", 0)), file_size)
        download["speed"] = 0.0
        self._speeds[download_id] = 0.0

        if success:
            self._set_status(download_id, STATUS_COMPLETED)
        else:
            self._set_status(download_id, STATUS_FAILED, error_msg=message)

        self._start_next_if_possible()
        self._emit_queue_stats()

    def _start_next_if_possible(self) -> None:
        """Start queued downloads while there are available concurrency slots."""
        if not self._auto_start_queued:
            return
        while self.get_active_count() < self._max_concurrent:
            next_id = self._get_next_startable_queued_id()
            if next_id is None:
                break

            worker = self._workers.get(next_id)
            if worker is None:
                break
            if worker.isRunning():
                worker.resume_download()
            else:
                worker.start()
            self._set_status(next_id, STATUS_DOWNLOADING)

    def _get_next_startable_queued_id(self) -> str | None:
        """Return next queued identifier that satisfies start constraints."""
        for download_id in self._queue_order:
            download = self._downloads.get(download_id, {})
            if download.get("status") == STATUS_QUEUED and self._can_start_download(download):
                return download_id
        return None

    def _can_start_download(self, download: dict[str, Any]) -> bool:
        """Check whether download can start under global and YouTube constraints."""
        if self.get_active_count() >= self._max_concurrent:
            return False
        if int(download.get("is_youtube", 0)) == 1 and self._get_active_youtube_count() >= 1:
            return False
        return True

    def _get_active_youtube_count(self) -> int:
        """Return count of currently downloading YouTube entries."""
        active_count = 0
        for download_id, worker in self._workers.items():
            download = self._downloads.get(download_id, {})
            if (
                worker.isRunning()
                and download.get("status") == STATUS_DOWNLOADING
                and int(download.get("is_youtube", 0)) == 1
            ):
                active_count += 1
        return active_count

    def _emit_queue_stats(self) -> None:
        """Emit aggregate queue stats signal for active count and total speed."""
        self.queue_stats_updated.emit(self.get_active_count(), self.get_total_speed())


# END OF FILE
