"""Download engine worker for HTTP file downloads."""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from pathlib import Path

import certifi
import requests
from PyQt6.QtCore import QThread, pyqtSignal

from utils.constants import (
    DEFAULT_CHUNK_SIZE,
    MAX_THREADS,
    PROGRESS_UPDATE_INTERVAL,
    STATUS_COMPLETED,
    STATUS_DOWNLOADING,
    STATUS_FAILED,
    STATUS_PAUSED,
)
from utils.helpers import format_eta

logger = logging.getLogger(__name__)

REQUEST_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
    "Accept": "*/*",
    "Accept-Encoding": "identity",
    "Connection": "keep-alive",
}


class DownloadWorker(QThread):
    """Run one HTTP download in a background Qt thread."""

    progress_updated = pyqtSignal(str, int, float, str)
    download_finished = pyqtSignal(str, bool, str)
    status_changed = pyqtSignal(str, str)

    def __init__(self, download_id: str, url: str, save_path: str, resume: bool = True) -> None:
        """Initialize worker with download metadata and runtime controls."""
        super().__init__()
        self.download_id = download_id
        self.url = url
        self.save_path = Path(save_path)
        self.resume = resume
        self._pause_event = threading.Event()
        self._pause_event.set()
        self._cancel_event = threading.Event()
        self._bytes_lock = threading.Lock()
        self._bytes_downloaded = 0
        self._progress_timer: threading.Timer | None = None
        self._stop_progress_event = threading.Event()
        self._progress_snapshots: deque[tuple[float, int]] = deque()
        self._total_size = 0

    def run(self) -> None:
        """Perform HEAD check, stream file download, and emit progress updates."""
        download_completed = False

        try:
            logger.info("Starting download %s from %s", self.download_id, self.url)
            self.status_changed.emit(self.download_id, STATUS_DOWNLOADING)
            self.save_path.parent.mkdir(parents=True, exist_ok=True)

            total_size, supports_resume = self._get_server_file_info()
            self._total_size = max(total_size, 0)
            self._bytes_downloaded = 0
            self._progress_snapshots.clear()
            self._stop_progress_event.clear()
            self._start_progress_timer()

            has_partials = any(self._get_part_path(index).exists() for index in range(8))
            has_partial_final = self.save_path.exists() and self.save_path.stat().st_size > 0
            can_use_multithread = self._total_size > 0 and supports_resume

            # If only a partial final file exists, keep single-thread range resume behavior.
            use_multithread = can_use_multithread and (has_partials or not has_partial_final)

            if use_multithread:
                self._download_multithread()
            else:
                self._download_single_thread(supports_resume=supports_resume)

            if self._cancel_event.is_set():
                self.status_changed.emit(self.download_id, STATUS_FAILED)
                self.download_finished.emit(self.download_id, False, "Download cancelled")
                return

            final_size = self.save_path.stat().st_size if self.save_path.exists() else 0
            if self._total_size > 0 and final_size != self._total_size:
                raise RuntimeError(
                    f"Incomplete download: expected {self._total_size} bytes, got {final_size} bytes"
                )

            self._emit_progress_snapshot()
            self.status_changed.emit(self.download_id, STATUS_COMPLETED)
            self.download_finished.emit(self.download_id, True, "Download completed")
            download_completed = True
            logger.info("Download completed: %s", self.download_id)

        except requests.exceptions.ConnectionError as error:
            message = f"Connection failed: {error}"
            logger.error("Download connection error %s: %s", self.download_id, error)
            self.status_changed.emit(self.download_id, STATUS_FAILED)
            self.download_finished.emit(self.download_id, False, message)
        except requests.exceptions.Timeout:
            message = "Connection timed out"
            logger.error("Download timeout: %s", self.download_id)
            self.status_changed.emit(self.download_id, STATUS_FAILED)
            self.download_finished.emit(self.download_id, False, message)
        except requests.exceptions.HTTPError as error:
            status_code = error.response.status_code if error.response is not None else "unknown"
            message = f"HTTP error {status_code}"
            logger.error("Download HTTP error %s: %s", self.download_id, message)
            self.status_changed.emit(self.download_id, STATUS_FAILED)
            self.download_finished.emit(self.download_id, False, message)
        except Exception as error:
            message = f"Download failed: {error}"
            logger.error("Unexpected download error %s: %s", self.download_id, error)
            self.status_changed.emit(self.download_id, STATUS_FAILED)
            self.download_finished.emit(self.download_id, False, message)
        finally:
            self._stop_progress_timer()
            if self._cancel_event.is_set() and not download_completed:
                self._cleanup_partial_files()
                self._remove_partial_file()
            logger.debug("Download worker cleanup complete: %s", self.download_id)

    def pause(self) -> None:
        """Pause the active download loop using a thread event."""
        self._pause_event.clear()
        self.status_changed.emit(self.download_id, STATUS_PAUSED)
        logger.debug("Download paused: %s", self.download_id)

    def resume_download(self) -> None:
        """Resume a paused download loop using a thread event."""
        self._pause_event.set()
        self.status_changed.emit(self.download_id, STATUS_DOWNLOADING)
        logger.debug("Download resumed: %s", self.download_id)

    def cancel(self) -> None:
        """Cancel download and remove any partial file."""
        self._cancel_event.set()
        self._pause_event.set()
        self._cleanup_partial_files()
        self._remove_partial_file()
        logger.debug("Download cancel requested: %s", self.download_id)

    def is_paused(self) -> bool:
        """Return True when the worker is currently paused."""
        return not self._pause_event.is_set()

    def _get_server_file_info(self) -> tuple[int, bool]:
        """Send HEAD request and return content length with resume support flag."""
        response = requests.head(
            self.url,
            headers=REQUEST_HEADERS,
            timeout=30,
            allow_redirects=True,
            verify=certifi.where(),
        )
        response.raise_for_status()

        content_length = response.headers.get("Content-Length", "0")
        total_size = int(content_length) if content_length.isdigit() else 0
        accept_ranges = response.headers.get("Accept-Ranges", "none")
        supports_resume = accept_ranges.lower() != "none"
        return total_size, supports_resume

    def _download_single_thread(self, supports_resume: bool) -> None:
        """Download file with single streaming request and optional range resume."""
        existing_size = self.save_path.stat().st_size if self.save_path.exists() else 0
        request_headers = dict(REQUEST_HEADERS)
        file_mode = "wb"

        if self.resume and existing_size > 0 and supports_resume:
            request_headers["Range"] = f"bytes={existing_size}-"
            file_mode = "ab"
            self._add_downloaded_bytes(existing_size)
            logger.info("Resuming single-thread download from byte %d", existing_size)
        elif existing_size > 0:
            logger.info("Restarting single-thread download from beginning")

        response = requests.get(
            self.url,
            headers=request_headers,
            stream=True,
            timeout=30,
            allow_redirects=True,
            verify=certifi.where(),
        )
        response.raise_for_status()

        if self._total_size <= 0:
            content_length_header = response.headers.get("Content-Length", "0")
            response_length = int(content_length_header) if content_length_header.isdigit() else 0
            if file_mode == "ab" and response_length > 0:
                self._total_size = existing_size + response_length
            else:
                self._total_size = response_length

        with self.save_path.open(file_mode) as output_file:
            for chunk in response.iter_content(chunk_size=DEFAULT_CHUNK_SIZE):
                if self._cancel_event.is_set():
                    break
                self._wait_if_paused_or_cancelled()
                if self._cancel_event.is_set():
                    break
                if not chunk:
                    continue
                output_file.write(chunk)
                self._add_downloaded_bytes(len(chunk))

    def _download_multithread(self) -> None:
        """Download file in parallel chunk threads and merge part files."""
        thread_count = min(MAX_THREADS, 8)
        chunk_size = self._total_size // thread_count
        remainder = self._total_size % thread_count
        error_messages: list[str] = []
        error_lock = threading.Lock()
        workers: list[threading.Thread] = []

        for index in range(thread_count):
            start = index * chunk_size
            end = start + chunk_size - 1
            if index == thread_count - 1:
                end += remainder

            part_path = self._get_part_path(index)
            existing_part_size = part_path.stat().st_size if part_path.exists() else 0
            expected_size = max(end - start + 1, 0)
            existing_part_size = min(existing_part_size, expected_size)
            if existing_part_size > 0:
                self._add_downloaded_bytes(existing_part_size)

            thread = threading.Thread(
                target=self._download_chunk_thread,
                args=(index, start, end, existing_part_size, error_messages, error_lock),
                daemon=True,
            )
            workers.append(thread)
            thread.start()

        for worker in workers:
            worker.join()

        if self._cancel_event.is_set():
            return
        if error_messages:
            raise RuntimeError(error_messages[0])

        self._merge_part_files(thread_count)

    def _download_chunk_thread(
        self,
        part_index: int,
        start: int,
        end: int,
        existing_size: int,
        error_messages: list[str],
        error_lock: threading.Lock,
    ) -> None:
        """Download one chunk range into a temporary part file."""
        try:
            part_path = self._get_part_path(part_index)
            expected_size = max(end - start + 1, 0)
            if expected_size <= 0:
                return
            if existing_size >= expected_size:
                return

            range_start = start + existing_size
            headers = dict(REQUEST_HEADERS)
            headers["Range"] = f"bytes={range_start}-{end}"

            response = requests.get(
                self.url,
                headers=headers,
                stream=True,
                timeout=30,
                allow_redirects=True,
                verify=certifi.where(),
            )
            response.raise_for_status()

            with part_path.open("ab") as part_file:
                for chunk in response.iter_content(chunk_size=DEFAULT_CHUNK_SIZE):
                    if self._cancel_event.is_set():
                        break
                    self._wait_if_paused_or_cancelled()
                    if self._cancel_event.is_set():
                        break
                    if not chunk:
                        continue
                    part_file.write(chunk)
                    self._add_downloaded_bytes(len(chunk))
        except Exception as error:  # noqa: BLE001
            with error_lock:
                error_messages.append(f"Chunk {part_index} failed: {error}")
            self._cancel_event.set()

    def _merge_part_files(self, part_count: int) -> None:
        """Merge all part files into final file and remove temp files."""
        with self.save_path.open("wb") as destination:
            for index in range(part_count):
                part_path = self._get_part_path(index)
                if not part_path.exists():
                    raise RuntimeError(f"Missing chunk file: {part_path.name}")
                with part_path.open("rb") as source:
                    while True:
                        chunk = source.read(DEFAULT_CHUNK_SIZE)
                        if not chunk:
                            break
                        destination.write(chunk)
                part_path.unlink(missing_ok=True)

    def _get_part_path(self, index: int) -> Path:
        """Return the filesystem path for a chunk temporary part file."""
        return self.save_path.with_name(f"{self.save_path.name}.part{index}")

    def _cleanup_partial_files(self) -> None:
        """Remove all temporary chunk files for this download."""
        for index in range(8):
            part_path = self._get_part_path(index)
            if part_path.exists():
                part_path.unlink(missing_ok=True)

    def _wait_if_paused_or_cancelled(self) -> None:
        """Block while paused and exit quickly if cancellation is requested."""
        while not self._pause_event.is_set() and not self._cancel_event.is_set():
            self._pause_event.wait(timeout=0.1)

    def _add_downloaded_bytes(self, value: int) -> None:
        """Safely add downloaded byte count from any worker thread."""
        with self._bytes_lock:
            self._bytes_downloaded += max(0, value)

    def _start_progress_timer(self) -> None:
        """Start recurring timer that emits progress updates every interval."""
        self._schedule_progress_timer()

    def _schedule_progress_timer(self) -> None:
        """Schedule next timer tick for progress emission."""
        if self._stop_progress_event.is_set():
            return
        timer = threading.Timer(PROGRESS_UPDATE_INTERVAL / 1000.0, self._progress_timer_tick)
        timer.daemon = True
        self._progress_timer = timer
        timer.start()

    def _progress_timer_tick(self) -> None:
        """Emit progress snapshot and reschedule timer while active."""
        if self._stop_progress_event.is_set():
            return
        self._emit_progress_snapshot()
        self._schedule_progress_timer()

    def _stop_progress_timer(self) -> None:
        """Stop recurring progress timer safely."""
        self._stop_progress_event.set()
        if self._progress_timer is not None:
            self._progress_timer.cancel()
            self._progress_timer = None

    def _emit_progress_snapshot(self) -> None:
        """Compute speed and ETA and emit one progress update signal."""
        with self._bytes_lock:
            downloaded_bytes = self._bytes_downloaded

        current_time = time.time()
        self._progress_snapshots.append((current_time, downloaded_bytes))
        while self._progress_snapshots and self._progress_snapshots[0][0] < current_time - 5.0:
            self._progress_snapshots.popleft()

        speed_bps = self._calculate_speed(self._progress_snapshots)
        percent = self._calculate_percent(downloaded_bytes, self._total_size)
        eta_text = self._calculate_eta(downloaded_bytes, self._total_size, speed_bps)
        self.progress_updated.emit(self.download_id, percent, speed_bps, eta_text)

    def _calculate_speed(self, snapshots: deque[tuple[float, int]]) -> float:
        """Calculate rolling average speed over the last five seconds."""
        if len(snapshots) < 2:
            return 0.0
        first_time, first_total = snapshots[0]
        last_time, last_total = snapshots[-1]
        elapsed_seconds = max(last_time - first_time, 0.001)
        return max(0.0, (last_total - first_total) / elapsed_seconds)

    def _calculate_percent(self, downloaded_bytes: int, total_size: int) -> int:
        """Calculate integer progress percentage from downloaded and total bytes."""
        if total_size <= 0:
            return 0
        return min(100, int((downloaded_bytes / total_size) * 100))

    def _calculate_eta(self, downloaded_bytes: int, total_size: int, speed_bps: float) -> str:
        """Calculate estimated remaining time using current rolling average speed."""
        if total_size <= 0 or speed_bps <= 0:
            return "Unknown"
        remaining = max(total_size - downloaded_bytes, 0)
        eta_seconds = int(remaining / speed_bps)
        return format_eta(eta_seconds)

    def _remove_partial_file(self) -> None:
        """Remove partially downloaded file if it exists on disk."""
        try:
            if self.save_path.exists():
                self.save_path.unlink()
                logger.debug("Removed partial file: %s", self.save_path)
        except OSError as error:
            logger.warning("Could not remove partial file %s: %s", self.save_path, error)


# END OF FILE
