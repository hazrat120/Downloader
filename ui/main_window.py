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
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QSizePolicy,
    QSystemTrayIcon,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from core.queue_manager import QueueManager
from core.video_downloader import detect_platform, get_ffmpeg_executable
from db.database import DatabaseManager
from ui.add_dialog import AddDownloadDialog
from ui.settings_dialog import SettingsDialog
from ui.queue_widget import QueueWidget
from ui.video_dialog import VideoDialog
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
        self._check_dependencies()

    def _setup_window(self) -> None:
        """Configure base window properties."""
        self.setWindowTitle("SwiftGet — Download Manager")
        self.setMinimumSize(900, 600)
        self._window_icon = self._build_app_icon(active=False)
        self._window_icon_active = self._build_app_icon(active=True)
        self.setWindowIcon(self._window_icon)

    def _setup_toolbar(self) -> None:
        """Create toolbar layout with quick actions and search."""
        toolbar = QToolBar("Main", self)
        toolbar.setMovable(False)
        self.addToolBar(toolbar)

        title_label = QLabel("  SWIFTGET")
        title_label.setObjectName("secondaryLabel")
        toolbar.addWidget(title_label)
        toolbar.addSeparator()

        self.btn_add = QPushButton("ADD URL")
        self.btn_add.setObjectName("primaryBtn")
        self.btn_add.setShortcut("Ctrl+N")
        self.btn_add.setToolTip("Add a new download (Ctrl+N)")
        self.btn_add.clicked.connect(self._on_add_url)
        toolbar.addWidget(self.btn_add)

        self.btn_video = QPushButton("ADD VIDEO")
        self.btn_video.setToolTip(
            "Download from YouTube, Facebook, TikTok, Instagram and more"
        )
        self.btn_video.clicked.connect(self._on_add_video)
        toolbar.addWidget(self.btn_video)

        toolbar.addSeparator()

        self.btn_pause_all = QPushButton("PAUSE")
        self.btn_pause_all.setToolTip("Pause all active downloads")
        self.btn_pause_all.clicked.connect(self._on_pause_all_clicked)
        toolbar.addWidget(self.btn_pause_all)

        self.btn_resume_all = QPushButton("RESUME")
        self.btn_resume_all.setToolTip("Resume all paused downloads")
        self.btn_resume_all.clicked.connect(self._on_start_all_clicked)
        toolbar.addWidget(self.btn_resume_all)

        spacer = QWidget(self)
        spacer.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        toolbar.addWidget(spacer)

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search downloads...")
        self.search_input.setFixedWidth(200)
        self.search_input.textChanged.connect(self._filter_queue)
        toolbar.addWidget(self.search_input)

        toolbar.addSeparator()

        self.btn_settings = QPushButton("OPTIONS")
        self.btn_settings.setToolTip("Open application settings")
        self.btn_settings.clicked.connect(self._open_settings)
        toolbar.addWidget(self.btn_settings)

        self.btn_clear_completed = QPushButton("CLEAR DONE")
        self.btn_clear_completed.setToolTip("Remove completed items from queue view")
        self.btn_clear_completed.clicked.connect(self._on_clear_completed_clicked)
        toolbar.addWidget(self.btn_clear_completed)

        menu_bar = self.menuBar()
        menu_bar.clear()
        menu_bar.addMenu("File")
        menu_bar.addMenu("Downloads")
        menu_bar.addMenu("View")
        menu_bar.addMenu("Options")
        menu_bar.addMenu("Help")

    def _setup_central_widget(self) -> None:
        """Create professional layout with sidebar, filter bar, and queue table."""
        root_widget = QWidget(self)
        root_layout = QHBoxLayout(root_widget)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        left_panel = QWidget(root_widget)
        left_layout = QVBoxLayout(left_panel)
        left_layout.setContentsMargins(0, 0, 0, 0)
        left_layout.setSpacing(0)
        left_panel.setFixedWidth(200)

        library_header = QLabel("LIBRARY")
        library_header.setObjectName("secondaryLabel")
        library_header.setContentsMargins(10, 8, 10, 2)
        left_layout.addWidget(library_header)

        management_header = QLabel("MANAGEMENT")
        management_header.setContentsMargins(10, 0, 10, 8)
        left_layout.addWidget(management_header)

        self.sidebar_list = QListWidget(left_panel)
        sidebar_entries = [
            ("[ALL]  All Downloads", "all"),
            ("[ACT]  Downloading", "downloading"),
            ("[OK ]  Finished", "completed"),
            ("[PAU]  Paused", "paused"),
            ("[ERR]  Failed", "failed"),
        ]
        for label, key in sidebar_entries:
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, key)
            self.sidebar_list.addItem(item)
        self.sidebar_list.setCurrentRow(0)
        self.sidebar_list.itemSelectionChanged.connect(self._on_sidebar_filter_changed)
        left_layout.addWidget(self.sidebar_list, 1)

        categories_header = QLabel("CATEGORIES")
        categories_header.setObjectName("secondaryLabel")
        categories_header.setContentsMargins(10, 8, 10, 4)
        left_layout.addWidget(categories_header)

        self.sidebar_category_list = QListWidget(left_panel)
        for label in ["[TYP]  File Types", "[SIT]  Sites"]:
            self.sidebar_category_list.addItem(QListWidgetItem(label))
        self.sidebar_category_list.setFixedHeight(72)
        left_layout.addWidget(self.sidebar_category_list)

        root_layout.addWidget(left_panel)

        right_panel = QWidget(root_widget)
        right_layout = QVBoxLayout(right_panel)
        right_layout.setContentsMargins(0, 0, 0, 0)
        right_layout.setSpacing(0)

        self.view_bar = QFrame(right_panel)
        view_layout = QHBoxLayout(self.view_bar)
        view_layout.setContentsMargins(8, 2, 8, 2)
        view_layout.setSpacing(4)
        for title in ["GENERAL", "SPEED GRAPH", "CONNECTIONS", "LOG"]:
            button = QPushButton(title)
            button.setToolTip(f"View: {title}")
            view_layout.addWidget(button)
        view_layout.addStretch(1)
        right_layout.addWidget(self.view_bar)

        self.queue_widget = QueueWidget(right_panel)
        right_layout.addWidget(self.queue_widget, 1)

        root_layout.addWidget(right_panel, 1)
        self.setCentralWidget(root_widget)

        self.queue_widget.pause_requested.connect(self._pause_download)
        self.queue_widget.resume_requested.connect(self._resume_download)
        self.queue_widget.cancel_requested.connect(self._cancel_download)
        self.queue_widget.retry_requested.connect(self._retry_download)
        self.queue_widget.open_file_requested.connect(self._open_download_file)
        self.queue_widget.open_folder_requested.connect(self._open_download_folder)
        self.queue_widget.remove_requested.connect(self._remove_download)

    def _on_sidebar_filter_changed(self) -> None:
        """Apply sidebar status filter to queue rows."""
        current_item = self.sidebar_list.currentItem()
        if current_item is None:
            self.queue_widget.set_status_filter("all")
            return
        status_key = str(current_item.data(Qt.ItemDataRole.UserRole) or "all")
        self.queue_widget.set_status_filter(status_key)

    def _setup_status_bar(self) -> None:
        """Build status bar labels for active count, speed, and free disk."""
        self.status_left_label = QLabel("SYSTEM READY")
        self.status_active_label = QLabel("ACTIVE: 0")
        self.status_queued_label = QLabel("QUEUED: 0")
        self.status_speed_label = QLabel("TOTAL SPEED: 0 B/S")
        self.status_free_label = QLabel("FREE SPACE: --")
        self.statusBar().addWidget(self.status_left_label)
        self.statusBar().addWidget(self.status_active_label)
        self.statusBar().addWidget(self.status_queued_label)
        self.statusBar().addPermanentWidget(self.status_speed_label)
        self.statusBar().addPermanentWidget(self.status_free_label)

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
        self._add_shortcut.activated.connect(self._on_add_url)

        self._remove_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Delete), self)
        self._remove_shortcut.activated.connect(self._remove_selected_download)

        self._pause_resume_shortcut = QShortcut(QKeySequence(Qt.Key.Key_Space), self)
        self._pause_resume_shortcut.activated.connect(self._toggle_selected_pause_resume)

    def _on_add_url(self) -> None:
        """Open add dialog, create worker, and start the new download."""
        dialog = AddDownloadDialog(self)
        if dialog.exec() != AddDownloadDialog.DialogCode.Accepted:
            return

        result = dialog.get_result()
        if not result:
            return

        url_text = str(result.get("url", "")).strip()
        platform = detect_platform(url_text)
        if platform != "generic":
            QMessageBox.warning(
                self,
                "Use Add Video",
                "This URL is from a video platform and cannot be downloaded with Add URL.\n\n"
                "Please use 'Add Video' for YouTube, Facebook, TikTok, Instagram, Twitter/X, "
                "Vimeo, and similar sites.",
            )
            return

        download_id = self._queue_manager.add(
            url=result["url"],
            save_path=result["save_path"],
            filename=result["filename"],
            category=result["category"],
        )
        logger.info("Added new download: %s", download_id)

    def _on_add_video(self) -> None:
        """Open video dialog and enqueue selected entries."""
        dialog = VideoDialog(parent=self)
        if dialog.exec() != VideoDialog.DialogCode.Accepted:
            return

        result = dialog.get_result()
        if not result:
            return

        videos = result.get("videos", [])
        format_choice = str(result.get("format", "best_mp4"))
        save_path = str(result.get("save_path", ""))
        if not videos or not save_path:
            return

        batch_ids: list[str] = []
        for video in videos:
            title = str(video.get("title", "youtube_video")).strip() or "youtube_video"
            extension = "mp4"
            if format_choice == "mp3":
                extension = "mp3"
            elif format_choice == "m4a":
                extension = "m4a"
            elif format_choice == "wav":
                extension = "wav"
            elif format_choice == "webm":
                extension = "webm"
            filename = f"{sanitize_filename(title)}.{extension}"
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

    def _open_settings(self) -> None:
        """Open settings dialog and apply values when saved."""
        dialog = SettingsDialog(self._db_manager, self._queue_manager, self)
        dialog.exec()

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
        queued_count = sum(
            1
            for item in self._queue_manager.get_all()
            if str(item.get("status", "")).strip().lower() == "queued"
        )
        self.status_active_label.setText(f"ACTIVE: {active_count}")
        self.status_queued_label.setText(f"QUEUED: {queued_count}")
        self.status_speed_label.setText(f"TOTAL SPEED: {format_speed(total_speed)}")
        self.status_free_label.setText(f"FREE SPACE: {self._disk_free_text}")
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

    def _filter_queue(self, text: str) -> None:
        """Filter queue rows via toolbar search box."""
        self._on_search_text_changed(text)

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
        value = self._db_manager.get_setting("minimize_to_tray", "0")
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

    def _check_dependencies(self) -> None:
        """Check for optional but important dependencies on startup."""
        if get_ffmpeg_executable():
            return
        msg = QMessageBox(self)
        msg.setWindowTitle("Optional Dependency Missing")
        msg.setIcon(QMessageBox.Icon.Warning)
        msg.setText(
            "<b>ffmpeg is not installed.</b><br><br>"
            "Without ffmpeg, video quality will be limited and some formats (MP3, M4A) will "
            "not work.<br><br>"
            "<b>Windows:</b> Download from <a href='https://ffmpeg.org/download.html'>"
            "ffmpeg.org</a> and add to system PATH.<br>"
            "<b>Or easier:</b> Run in terminal: <code>winget install ffmpeg</code>"
        )
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        msg.exec()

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
