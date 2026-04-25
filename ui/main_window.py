"""Main application window for SwiftGet download manager."""

from __future__ import annotations

import logging
import shutil
from datetime import datetime
from pathlib import Path

from PyQt6.QtCore import QTimer, Qt, QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QKeySequence
from PyQt6.QtWidgets import (
    QLabel,
    QMainWindow,
    QMessageBox,
    QSizePolicy,
    QToolBar,
    QWidget,
)

from core.engine import DownloadWorker
from db.database import DatabaseManager
from ui.add_dialog import AddDownloadDialog
from ui.queue_widget import QueueWidget
from utils.constants import DB_PATH, DEFAULT_SAVE_PATH, STATUS_COMPLETED, STATUS_FAILED
from utils.helpers import format_bytes, format_speed, generate_id

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """Main SwiftGet window with toolbar, queue, and status bar."""

    def __init__(self) -> None:
        """Initialize main window widgets, actions, and worker wiring."""
        super().__init__()
        self._workers: dict[str, DownloadWorker] = {}
        self._current_speeds: dict[str, float] = {}
        self._setup_window()
        self._setup_toolbar()
        self._setup_central_widget()
        self._setup_status_bar()
        self._setup_database()
        self._setup_timers()

    def _setup_window(self) -> None:
        """Configure base window properties."""
        self.setWindowTitle("SwiftGet — Download Manager")
        self.setMinimumSize(900, 600)

    def _setup_toolbar(self) -> None:
        """Create toolbar and actions on left/right sections."""
        toolbar = QToolBar("Main Toolbar", self)
        toolbar.setMovable(False)
        toolbar.setFloatable(False)
        toolbar.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self.addToolBar(toolbar)

        add_url_action = QAction("Add URL", self)
        add_url_action.setShortcut(QKeySequence("Ctrl+N"))
        add_url_action.setToolTip("Add a new HTTP/HTTPS download")
        add_url_action.triggered.connect(self._on_add_url_clicked)
        toolbar.addAction(add_url_action)

        add_youtube_action = QAction("Add YouTube", self)
        add_youtube_action.setToolTip("Add a YouTube video or playlist")
        add_youtube_action.triggered.connect(self._on_add_youtube_clicked)
        toolbar.addAction(add_youtube_action)

        start_all_action = QAction("Start All", self)
        start_all_action.setToolTip("Resume all paused downloads")
        start_all_action.triggered.connect(self._on_start_all_clicked)
        toolbar.addAction(start_all_action)

        pause_all_action = QAction("Pause All", self)
        pause_all_action.setToolTip("Pause all active downloads")
        pause_all_action.triggered.connect(self._on_pause_all_clicked)
        toolbar.addAction(pause_all_action)

        spacer = QWidget(self)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        settings_action = QAction("Settings", self)
        settings_action.setToolTip("Open application settings")
        settings_action.triggered.connect(self._on_settings_clicked)
        toolbar.addAction(settings_action)

    def _setup_central_widget(self) -> None:
        """Create queue widget and connect row-level action signals."""
        self.queue_widget = QueueWidget(self)
        self.setCentralWidget(self.queue_widget)

        self.queue_widget.pause_requested.connect(self._pause_download)
        self.queue_widget.resume_requested.connect(self._resume_download)
        self.queue_widget.cancel_requested.connect(self._cancel_download)
        self.queue_widget.open_file_requested.connect(self._open_download_file)
        self.queue_widget.open_folder_requested.connect(self._open_download_folder)
        self.queue_widget.remove_requested.connect(self._remove_download)

    def _setup_status_bar(self) -> None:
        """Build status bar labels for active count, speed, and free disk."""
        self.active_label = QLabel("Active: 0")
        self.speed_label = QLabel("Speed: 0 B/s")
        self.free_label = QLabel("Free: --")

        self.statusBar().addPermanentWidget(self.active_label)
        self.statusBar().addPermanentWidget(self.speed_label)
        self.statusBar().addPermanentWidget(self.free_label)
        self._update_status_bar()

    def _setup_database(self) -> None:
        """Initialize SQLite manager for download metadata persistence."""
        self._db_manager = DatabaseManager(DB_PATH)

    def _setup_timers(self) -> None:
        """Start periodic timer for disk usage and active speed refresh."""
        self._status_timer = QTimer(self)
        self._status_timer.setInterval(1000)
        self._status_timer.timeout.connect(self._update_status_bar)
        self._status_timer.start()

    def _on_add_url_clicked(self) -> None:
        """Open add dialog, create worker, and start the new download."""
        dialog = AddDownloadDialog(self)
        if dialog.exec() != AddDownloadDialog.DialogCode.Accepted:
            return

        result = dialog.get_result()
        if not result:
            return

        download_id = generate_id()
        url = result["url"]
        filename = result["filename"]
        save_dir = Path(result["save_path"])
        file_path = save_dir / filename
        category = result["category"]
        created_at = datetime.now().isoformat()

        self.queue_widget.add_download(download_id, filename, url)
        self.queue_widget.set_status(download_id, "downloading")
        self._db_manager.add_download(
            {
                "id": download_id,
                "url": url,
                "filename": filename,
                "save_path": str(save_dir),
                "status": "downloading",
                "created_at": created_at,
                "updated_at": created_at,
                "category": category,
            }
        )

        worker = DownloadWorker(
            download_id=download_id,
            url=url,
            save_path=str(file_path),
            resume=True,
        )
        worker.progress_updated.connect(self.queue_widget.update_progress)
        worker.progress_updated.connect(self._on_worker_progress)
        worker.status_changed.connect(self.queue_widget.set_status)
        worker.status_changed.connect(self._on_worker_status_changed)
        worker.download_finished.connect(self._on_worker_finished)

        self._workers[download_id] = worker
        worker.start()
        self._update_status_bar()
        logger.info("Started new download: %s", download_id)

    def _on_add_youtube_clicked(self) -> None:
        """Show placeholder message until YouTube dialog is implemented."""
        QMessageBox.information(
            self,
            "Add YouTube",
            "YouTube download dialog will be added in Phase 3.",
        )

    def _on_start_all_clicked(self) -> None:
        """Resume all paused workers."""
        for worker in self._workers.values():
            if worker.isRunning():
                worker.resume_download()
        self._update_status_bar()

    def _on_pause_all_clicked(self) -> None:
        """Pause all currently running workers."""
        for worker in self._workers.values():
            if worker.isRunning():
                worker.pause()
        self._update_status_bar()

    def _on_settings_clicked(self) -> None:
        """Show placeholder message until settings dialog is implemented."""
        QMessageBox.information(
            self,
            "Settings",
            "Settings dialog will be added in Phase 4.",
        )

    def _pause_download(self, download_id: str) -> None:
        """Pause one worker by its download identifier."""
        worker = self._workers.get(download_id)
        if worker and worker.isRunning():
            worker.pause()

    def _resume_download(self, download_id: str) -> None:
        """Resume one paused worker by its download identifier."""
        worker = self._workers.get(download_id)
        if worker and worker.isRunning():
            worker.resume_download()

    def _cancel_download(self, download_id: str) -> None:
        """Cancel one download worker and update local speed tracking."""
        worker = self._workers.get(download_id)
        if worker:
            worker.cancel()
        self._current_speeds[download_id] = 0.0
        self._update_status_bar()

    def _open_download_file(self, download_id: str) -> None:
        """Open downloaded file path from database if it exists."""
        record = self._db_manager.get_download(download_id)
        if not record:
            return
        file_path = Path(record["save_path"]) / record["filename"]
        if file_path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(file_path.resolve())))

    def _open_download_folder(self, download_id: str) -> None:
        """Open download folder path from database if it exists."""
        record = self._db_manager.get_download(download_id)
        if not record:
            return
        folder_path = Path(record["save_path"])
        if folder_path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder_path.resolve())))

    def _remove_download(self, download_id: str) -> None:
        """Remove one download row and corresponding database entry."""
        worker = self._workers.get(download_id)
        if worker and worker.isRunning():
            worker.cancel()
        self.queue_widget.remove_download(download_id)
        self._db_manager.delete_download(download_id)
        self._current_speeds.pop(download_id, None)
        self._workers.pop(download_id, None)
        self._update_status_bar()

    def _on_worker_progress(self, download_id: str, _percent: int, speed: float, _eta: str) -> None:
        """Track latest worker speed to compute combined throughput."""
        self._current_speeds[download_id] = max(0.0, speed)
        self._update_status_bar()

    def _on_worker_status_changed(self, download_id: str, status: str) -> None:
        """Persist status changes and refresh status bar metrics."""
        self._db_manager.update_download(
            download_id,
            {"status": status, "updated_at": datetime.now().isoformat()},
        )
        if status != "downloading":
            self._current_speeds[download_id] = 0.0
        self._update_status_bar()

    def _on_worker_finished(self, download_id: str, success: bool, message: str) -> None:
        """Handle worker completion, update status, and persist result."""
        worker = self._workers.get(download_id)
        if worker:
            file_path = worker.save_path
            file_size = file_path.stat().st_size if file_path.exists() else 0
            status = STATUS_COMPLETED if success else STATUS_FAILED
            updates = {
                "status": status,
                "downloaded": file_size,
                "total_size": file_size if success else 0,
                "speed": 0.0,
                "error_msg": "" if success else message,
                "updated_at": datetime.now().isoformat(),
            }
            self._db_manager.update_download(download_id, updates)
            self.queue_widget.set_status(download_id, status)

        self._current_speeds[download_id] = 0.0
        self._update_status_bar()

    def _update_status_bar(self) -> None:
        """Update active count, aggregate speed, and free disk labels."""
        active_count = 0
        for worker in self._workers.values():
            if worker.isRunning() and not worker.is_paused():
                active_count += 1

        total_speed = sum(self._current_speeds.values())
        free_text = "--"
        try:
            usage = shutil.disk_usage(DEFAULT_SAVE_PATH)
            free_text = format_bytes(usage.free)
        except OSError:
            logger.warning("Unable to read free disk space for %s", DEFAULT_SAVE_PATH)

        self.active_label.setText(f"Active: {active_count}")
        self.speed_label.setText(f"Speed: {format_speed(total_speed)}")
        self.free_label.setText(f"Free: {free_text}")


# END OF FILE
