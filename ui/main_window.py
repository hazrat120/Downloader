"""Main application window for SwiftGet download manager."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import uuid
from pathlib import Path

from PyQt6.QtCore import QTimer, Qt
from PyQt6.QtGui import (
    QAction,
    QCloseEvent,
    QColor,
    QIcon,
    QKeySequence,
    QPainter,
    QPen,
    QPixmap,
    QShortcut,
)
from PyQt6.QtWidgets import (
    QLabel,
    QLineEdit,
    QMainWindow,
    QMenu,
    QMessageBox,
    QSizePolicy,
    QSystemTrayIcon,
    QToolBar,
    QWidget,
)

from core.queue_manager import QueueManager
from db.database import DatabaseManager
from ui.add_dialog import AddDownloadDialog
from ui.queue_widget import QueueWidget
from ui.youtube_dialog import YouTubeDialog
from utils.constants import DB_PATH, DEFAULT_SAVE_PATH, STATUS_DOWNLOADING
from utils.helpers import format_bytes, format_speed, sanitize_filename

logger = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """Main SwiftGet window with toolbar, queue, and status bar."""

    def __init__(self) -> None:
        """Initialize main window widgets, actions, and worker wiring."""
        super().__init__()
        self._disk_free_text = "--"
        self._download_titles: dict[str, str] = {}
        self._youtube_single_ids: set[str] = set()
        self._youtube_playlist_batches: dict[str, set[str]] = {}
        self._youtube_video_to_batch: dict[str, str] = {}
        self._finalized_ids: set[str] = set()
        self._tray_active = False
        self._tray_icon_state = False
        self._force_quit = False
        self._setup_window()
        self._setup_toolbar()
        self._setup_central_widget()
        self._setup_status_bar()
        self._setup_database()
        self._setup_queue_manager()
        self._setup_tray_icon()
        self._setup_shortcuts()
        self._setup_timers()

    def _setup_window(self) -> None:
        """Configure base window properties."""
        self.setWindowTitle("SwiftGet — Download Manager")
        self.setMinimumSize(900, 600)
        self._window_icon = self._build_app_icon(active=False)
        self._window_icon_active = self._build_app_icon(active=True)
        self.setWindowIcon(self._window_icon)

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

        clear_completed_action = QAction("Clear Completed", self)
        clear_completed_action.setToolTip("Remove completed items from the queue view")
        clear_completed_action.triggered.connect(self._on_clear_completed_clicked)
        toolbar.addAction(clear_completed_action)

        spacer = QWidget(self)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        self.search_input = QLineEdit(self)
        self.search_input.setPlaceholderText("Search filename...")
        self.search_input.setToolTip("Filter queue by filename")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._on_search_text_changed)
        self.search_input.setMinimumWidth(240)
        toolbar.addWidget(self.search_input)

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
        self.queue_widget.retry_requested.connect(self._retry_download)
        self.queue_widget.open_file_requested.connect(self._open_download_file)
        self.queue_widget.open_folder_requested.connect(self._open_download_folder)
        self.queue_widget.remove_requested.connect(self._remove_download)

    def _setup_status_bar(self) -> None:
        """Build status bar labels for active count, speed, and free disk."""
        self.status_label = QLabel("↓ Active: 0   Speed: 0 B/s   Free: --")
        self.statusBar().addPermanentWidget(self.status_label)

    def _setup_database(self) -> None:
        """Initialize SQLite manager for download metadata persistence."""
        self._db_manager = DatabaseManager(DB_PATH)

    def _setup_queue_manager(self) -> None:
        """Create queue manager and connect queue lifecycle signals."""
        self._queue_manager = QueueManager(DB_PATH)
        self._queue_manager.download_added.connect(self._on_download_added)
        self._queue_manager.download_removed.connect(self.queue_widget.remove_download)
        self._queue_manager.download_removed.connect(self._cleanup_youtube_tracking)
        self._queue_manager.download_status_changed.connect(self.queue_widget.set_status)
        self._queue_manager.download_status_changed.connect(self._on_download_status_changed)
        self._queue_manager.queue_stats_updated.connect(self._on_queue_stats_updated)

    def _setup_shortcuts(self) -> None:
        """Create keyboard shortcuts for add, remove, and pause/resume actions."""
        self._add_shortcut = QShortcut(QKeySequence("Ctrl+N"), self)
        self._add_shortcut.activated.connect(self._on_add_url_clicked)

        self._remove_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self)
        self._remove_shortcut.activated.connect(self._remove_selected_download)

        self._pause_resume_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self._pause_resume_shortcut.activated.connect(self._toggle_selected_pause_resume)

    def _on_add_url_clicked(self) -> None:
        """Open add dialog, create worker, and start the new download."""
        dialog = AddDownloadDialog(self)
        if dialog.exec() != AddDownloadDialog.DialogCode.Accepted:
            return

        result = dialog.get_result()
        if not result:
            return

        download_id = self._queue_manager.add(
            url=result["url"],
            save_path=result["save_path"],
            filename=result["filename"],
            category=result["category"],
        )
        logger.info("Added new download: %s", download_id)

    def _on_add_youtube_clicked(self) -> None:
        """Open YouTube dialog and enqueue selected videos as queue items."""
        dialog = YouTubeDialog(parent=self)
        if dialog.exec() != YouTubeDialog.DialogCode.Accepted:
            return

        result = dialog.get_result()
        if not result:
            return

        videos = result.get("videos", [])
        save_path = str(result.get("save_path", ""))
        if not videos or not save_path:
            return

        batch_ids: list[str] = []
        for video in videos:
            title = str(video.get("title", "youtube_video")).strip() or "youtube_video"
            filename = f"{sanitize_filename(title)}.mp4"
            download_id = self._queue_manager.add(
                url=str(video.get("url", "")),
                save_path=save_path,
                filename=filename,
                category="Video",
                is_youtube=True,
                youtube_title=title,
            )
            batch_ids.append(download_id)

        if len(batch_ids) == 1:
            self._youtube_single_ids.add(batch_ids[0])
        elif batch_ids:
            batch_id = str(uuid.uuid4())
            self._youtube_playlist_batches[batch_id] = set(batch_ids)
            for download_id in batch_ids:
                self._youtube_video_to_batch[download_id] = batch_id

    def _on_start_all_clicked(self) -> None:
        """Resume all paused workers."""
        self._queue_manager.resume_all()

    def _on_pause_all_clicked(self) -> None:
        """Pause all currently running workers."""
        self._queue_manager.pause_all()

    def _on_settings_clicked(self) -> None:
        """Show placeholder message until settings dialog is implemented."""
        QMessageBox.information(
            self,
            "Settings",
            "Settings dialog will be added in Phase 4.",
        )

    def _pause_download(self, download_id: str) -> None:
        """Pause one worker by its download identifier."""
        self._queue_manager.pause(download_id)

    def _resume_download(self, download_id: str) -> None:
        """Resume one paused worker by its download identifier."""
        self._queue_manager.resume(download_id)

    def _cancel_download(self, download_id: str) -> None:
        """Cancel one download worker and update local speed tracking."""
        self._queue_manager.cancel(download_id)

    def _retry_download(self, download_id: str) -> None:
        """Retry a failed download by requeueing metadata from persistence."""
        record = self._db_manager.get_download(download_id)
        if not record:
            return
        self._cleanup_youtube_tracking(download_id)
        self._queue_manager.remove(download_id)
        self._queue_manager.add(
            url=record["url"],
            save_path=record["save_path"],
            filename=record["filename"],
            category=record.get("category", "General"),
        )

    def _open_download_file(self, download_id: str) -> None:
        """Open downloaded file path using platform launcher."""
        record = self._db_manager.get_download(download_id)
        if not record:
            return
        file_path = Path(record["save_path"]) / record["filename"]
        if file_path.exists():
            self._open_path(file_path)

    def _open_download_folder(self, download_id: str) -> None:
        """Open download folder path using platform launcher."""
        record = self._db_manager.get_download(download_id)
        if not record:
            return
        folder_path = Path(record["save_path"])
        if folder_path.exists():
            self._open_path(folder_path)

    def _remove_download(self, download_id: str) -> None:
        """Remove one download row and corresponding database entry."""
        self._cleanup_youtube_tracking(download_id)
        self._queue_manager.remove(download_id)

    def _on_download_added(self, download_id: str, download_data: dict) -> None:
        """Render a newly added queue item and connect worker progress updates."""
        self.queue_widget.add_download(
            download_id,
            download_data["filename"],
            download_data["url"],
            str(download_data.get("category", "General")),
            str(download_data.get("created_at", "")),
        )
        self.queue_widget.set_file_location(
            download_id,
            download_data["save_path"],
            download_data["filename"],
        )
        self.queue_widget.set_status(download_id, download_data["status"])
        self._download_titles[download_id] = str(
            download_data.get("youtube_title") or download_data.get("filename") or "Video"
        )

        worker = self._queue_manager._workers.get(download_id)
        if worker is not None:
            worker.progress_updated.connect(self.queue_widget.update_progress)

    def _on_queue_stats_updated(self, active_count: int, total_speed: float) -> None:
        """Update unified status bar text from queue manager stats signal."""
        self.status_label.setText(
            f"↓ Active: {active_count}   Speed: {format_speed(total_speed)}   Free: {self._disk_free_text}"
        )
        self._tray_active = active_count > 0

    def _on_download_status_changed(self, download_id: str, status: str) -> None:
        """Handle terminal status transitions for YouTube completion toasts."""
        if status not in {"completed", "failed"}:
            return
        if download_id in self._finalized_ids:
            return
        self._finalized_ids.add(download_id)

        if download_id in self._youtube_single_ids and status == "completed":
            title = self._download_titles.get(download_id, "Video")
            self._show_toast("Download complete", f"{title} finished downloading.")
            self._youtube_single_ids.discard(download_id)

        batch_id = self._youtube_video_to_batch.get(download_id)
        if batch_id is not None:
            remaining = self._youtube_playlist_batches.get(batch_id)
            if remaining is not None:
                remaining.discard(download_id)
                if not remaining:
                    self._show_toast(
                        "Playlist complete",
                        "All playlist videos finished downloading.",
                    )
                    self._youtube_playlist_batches.pop(batch_id, None)
            self._youtube_video_to_batch.pop(download_id, None)

    def _update_disk_free_space(self) -> None:
        """Refresh disk free text from configured save path every 30 seconds."""
        save_path_value = self._db_manager.get_setting("default_save_path", str(DEFAULT_SAVE_PATH))
        target_path = Path(save_path_value)
        try:
            usage = shutil.disk_usage(target_path)
            self._disk_free_text = format_bytes(usage.free)
        except OSError:
            logger.warning("Unable to read free disk space for %s", target_path)
            self._disk_free_text = "--"
        self._on_queue_stats_updated(
            self._queue_manager.get_active_count(),
            self._queue_manager.get_total_speed(),
        )

    def _remove_selected_download(self) -> None:
        """Remove selected download after explicit user confirmation."""
        selected_id = self.queue_widget.get_selected_id()
        if not selected_id:
            return
        answer = QMessageBox.question(
            self,
            "Remove Download",
            "Are you sure you want to remove the selected download?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self._cleanup_youtube_tracking(selected_id)
            self._queue_manager.remove(selected_id)

    def _toggle_selected_pause_resume(self) -> None:
        """Pause or resume selected download depending on current status."""
        selected_id = self.queue_widget.get_selected_id()
        if not selected_id:
            return
        record = self._db_manager.get_download(selected_id)
        if not record:
            return
        if record.get("status") == STATUS_DOWNLOADING:
            self._queue_manager.pause(selected_id)
        else:
            self._queue_manager.resume(selected_id)

    def _open_path(self, path: Path) -> None:
        """Open a path with os.startfile on Windows or xdg-open on Linux."""
        try:
            if os.name == "nt":
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                subprocess.run(["xdg-open", str(path)], check=False)
        except OSError as error:
            logger.warning("Failed to open path %s: %s", path, error)

    def _cleanup_youtube_tracking(self, download_id: str) -> None:
        """Remove download id from YouTube batch/single tracking structures."""
        self._youtube_single_ids.discard(download_id)
        batch_id = self._youtube_video_to_batch.pop(download_id, None)
        if batch_id is not None and batch_id in self._youtube_playlist_batches:
            remaining = self._youtube_playlist_batches[batch_id]
            remaining.discard(download_id)
            if not remaining:
                self._youtube_playlist_batches.pop(batch_id, None)
        self._download_titles.pop(download_id, None)
        self._finalized_ids.discard(download_id)

    def _show_toast(self, title: str, message: str) -> None:
        """Display tray notification toast for completion events."""
        if self._tray_icon.isVisible():
            self._tray_icon.showMessage(
                title,
                message,
                QSystemTrayIcon.MessageIcon.Information,
                4000,
            )

    def _setup_tray_icon(self) -> None:
        """Create system tray icon, menu, and activation handling."""
        self._tray_icon = QSystemTrayIcon(self._window_icon, self)
        self._tray_menu = QMenu(self)

        self._tray_show_hide_action = QAction("Hide Window", self)
        self._tray_show_hide_action.triggered.connect(self._toggle_window_visibility)
        self._tray_menu.addAction(self._tray_show_hide_action)

        pause_all_action = QAction("Pause All", self)
        pause_all_action.triggered.connect(self._on_pause_all_clicked)
        self._tray_menu.addAction(pause_all_action)

        resume_all_action = QAction("Resume All", self)
        resume_all_action.triggered.connect(self._on_start_all_clicked)
        self._tray_menu.addAction(resume_all_action)

        self._tray_menu.addSeparator()

        quit_action = QAction("Quit", self)
        quit_action.triggered.connect(self._quit_from_tray)
        self._tray_menu.addAction(quit_action)

        self._tray_icon.setContextMenu(self._tray_menu)
        self._tray_icon.activated.connect(self._on_tray_activated)
        self._tray_icon.setToolTip("SwiftGet")
        self._tray_icon.setVisible(True)

    def _setup_timers(self) -> None:
        """Start periodic timers for disk usage and tray icon updates."""
        self._disk_timer = QTimer(self)
        self._disk_timer.setInterval(30000)
        self._disk_timer.timeout.connect(self._update_disk_free_space)
        self._disk_timer.start()

        self._tray_timer = QTimer(self)
        self._tray_timer.setInterval(1000)
        self._tray_timer.timeout.connect(self._update_tray_icon_state)
        self._tray_timer.start()

        self._update_disk_free_space()
        self._on_queue_stats_updated(0, 0.0)

    def _on_search_text_changed(self, text: str) -> None:
        """Filter queue rows by filename as the user types."""
        self.queue_widget.set_search_filter(text)

    def _on_clear_completed_clicked(self) -> None:
        """Remove completed rows from UI while preserving DB history."""
        cleared_count = self.queue_widget.clear_completed()
        if cleared_count > 0:
            logger.info("Cleared %d completed rows from queue view", cleared_count)

    def _update_tray_icon_state(self) -> None:
        """Animate tray icon when active downloads are running."""
        if self._tray_active:
            self._tray_icon_state = not self._tray_icon_state
            self._tray_icon.setIcon(
                self._window_icon_active if self._tray_icon_state else self._window_icon
            )
        else:
            self._tray_icon_state = False
            self._tray_icon.setIcon(self._window_icon)
        self._update_tray_show_hide_text()

    def _update_tray_show_hide_text(self) -> None:
        """Update tray menu label to match current window visibility."""
        self._tray_show_hide_action.setText("Hide Window" if self.isVisible() else "Show Window")

    def _toggle_window_visibility(self) -> None:
        """Toggle main window visibility from tray menu action."""
        if self.isVisible():
            self.hide()
        else:
            self.showNormal()
            self.activateWindow()
            self.raise_()
        self._update_tray_show_hide_text()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        """Toggle window on tray icon double/single click."""
        if reason in {
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        }:
            self._toggle_window_visibility()

    def _is_minimize_to_tray_enabled(self) -> bool:
        """Return whether close action should minimize to tray."""
        value = self._db_manager.get_setting("minimize_to_tray_on_close", "1")
        return str(value).strip().lower() in {"1", "true", "yes", "on"}

    def _quit_from_tray(self) -> None:
        """Quit app explicitly from tray menu."""
        self._force_quit = True
        self._tray_icon.hide()
        self.close()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Hide to tray on close when the related setting is enabled."""
        if self._force_quit:
            event.accept()
            return
        if self._is_minimize_to_tray_enabled():
            event.ignore()
            self.hide()
            self._show_toast("SwiftGet", "Running in tray. Use tray menu to restore.")
            self._update_tray_show_hide_text()
            return
        event.accept()

    def _build_app_icon(self, active: bool) -> QIcon:
        """Create app icon pixmap with accent square and download arrow."""
        pixmap = QPixmap(32, 32)
        pixmap.fill(Qt.GlobalColor.transparent)

        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        accent = QColor("#5A52E0" if active else "#6C63FF")
        painter.setBrush(accent)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(0, 0, 32, 32, 6, 6)

        pen = QPen(QColor("#FFFFFF"), 3, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        painter.drawLine(16, 7, 16, 20)
        painter.drawLine(10, 16, 16, 22)
        painter.drawLine(22, 16, 16, 22)
        painter.drawLine(9, 26, 23, 26)
        painter.end()
        return QIcon(pixmap)


# END OF FILE
