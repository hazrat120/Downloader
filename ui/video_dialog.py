"""Video URL dialog with metadata fetch and format selection UI."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import requests
from PyQt6.QtCore import QSize, Qt, QThread, pyqtSignal
from PyQt6.QtGui import QFont, QMovie, QPixmap
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from core.video_downloader import VideoDownloadManager
from ui.styles import MAIN_STYLESHEET
from utils.constants import DEFAULT_SAVE_PATH
from utils.helpers import format_eta


class _ThumbnailWorker(QThread):
    """Background thumbnail downloader to keep UI responsive."""

    loaded = pyqtSignal(str, QPixmap)
    failed = pyqtSignal(str)

    def __init__(self, target_id: str, image_url: str) -> None:
        """Initialize worker with target identifier and image URL."""
        super().__init__()
        self.target_id = target_id
        self.image_url = image_url

    def run(self) -> None:
        """Download thumbnail image bytes and emit as pixmap."""
        if not self.image_url:
            self.failed.emit(self.target_id)
            return
        try:
            response = requests.get(self.image_url, timeout=15)
            response.raise_for_status()
            pixmap = QPixmap()
            if pixmap.loadFromData(response.content):
                self.loaded.emit(self.target_id, pixmap)
            else:
                self.failed.emit(self.target_id)
        except requests.RequestException:
            self.failed.emit(self.target_id)


class VideoDialog(QDialog):
    """Dialog to fetch and choose videos from many platforms."""

    def __init__(
        self,
        video_manager: VideoDownloadManager | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize dialog widgets and signal bindings."""
        super().__init__(parent)
        self._video_manager = video_manager or VideoDownloadManager()
        self._result: dict[str, Any] | None = None
        self._fetched_info: dict[str, Any] | None = None
        self._playlist_widgets: dict[str, dict[str, Any]] = {}
        self._thumbnail_workers: list[_ThumbnailWorker] = []
        self._accepted = False
        self._selected_videos: list[dict[str, str]] = []
        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        """Build all dialog widgets and layout sections."""
        self.setWindowTitle("Add Video Download")
        self.setModal(True)
        self.setMinimumSize(900, 620)
        self.setStyleSheet(MAIN_STYLESHEET)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(12)

        url_label = QLabel("Video URL")
        url_label.setObjectName("secondaryLabel")
        main_layout.addWidget(url_label)

        url_row = QHBoxLayout()
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText(
            "Paste URL from YouTube, Facebook, TikTok, Instagram, Twitter/X, Vimeo, Reddit..."
        )
        self.fetch_button = QPushButton("Fetch")
        self.fetch_button.setObjectName("primaryBtn")
        self.fetch_button.setToolTip("Fetch video metadata")
        url_row.addWidget(self.url_input, 1)
        url_row.addWidget(self.fetch_button)
        main_layout.addLayout(url_row)

        platforms_label = QLabel(
            "Supports: YouTube · Facebook · TikTok · Instagram · Twitter/X · "
            "Vimeo · Reddit · Twitch · Dailymotion · SoundCloud · 1000+ more"
        )
        platforms_label.setObjectName("secondaryLabel")
        platforms_label.setWordWrap(True)
        main_layout.addWidget(platforms_label)

        self.spinner_label = QLabel("Loading...")
        self.spinner_label.setObjectName("secondaryLabel")
        self.spinner_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spinner_movie = self._build_spinner_movie()
        if self.spinner_movie is not None:
            self.spinner_label.setMovie(self.spinner_movie)
        self.spinner_label.hide()
        main_layout.addWidget(self.spinner_label)

        self.info_panel = QWidget()
        info_layout = QVBoxLayout(self.info_panel)
        info_layout.setContentsMargins(0, 0, 0, 0)
        info_layout.setSpacing(10)

        self.title_label = QLabel("")
        self.title_label.setFont(QFont("Segoe UI", 12, QFont.Weight.Bold))
        info_layout.addWidget(self.title_label)

        self.single_info_container = QWidget()
        single_layout = QHBoxLayout(self.single_info_container)
        single_layout.setContentsMargins(0, 0, 0, 0)
        single_layout.setSpacing(12)
        single_text_layout = QVBoxLayout()
        self.single_duration_label = QLabel("Duration: --")
        self.single_format_label = QLabel("Available Formats")
        self.single_format_combo = QComboBox()
        single_text_layout.addWidget(self.single_duration_label)
        single_text_layout.addWidget(self.single_format_label)
        single_text_layout.addWidget(self.single_format_combo)
        single_text_layout.addStretch(1)
        self.single_thumbnail_label = QLabel("No Thumbnail")
        self.single_thumbnail_label.setFixedSize(220, 124)
        self.single_thumbnail_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        single_layout.addLayout(single_text_layout, 1)
        single_layout.addWidget(self.single_thumbnail_label)
        info_layout.addWidget(self.single_info_container)

        self.playlist_container = QWidget()
        playlist_layout = QVBoxLayout(self.playlist_container)
        playlist_layout.setContentsMargins(0, 0, 0, 0)
        playlist_layout.setSpacing(8)
        playlist_buttons = QHBoxLayout()
        self.select_all_button = QPushButton("Select All")
        self.deselect_all_button = QPushButton("Deselect All")
        playlist_buttons.addWidget(self.select_all_button)
        playlist_buttons.addWidget(self.deselect_all_button)
        playlist_buttons.addStretch(1)
        playlist_layout.addLayout(playlist_buttons)

        self.selection_count_label = QLabel("0 of 0 selected")
        self.selection_count_label.setObjectName("secondaryLabel")
        playlist_layout.addWidget(self.selection_count_label)

        self.playlist_list = QListWidget()
        self.playlist_list.setMinimumHeight(220)
        playlist_layout.addWidget(self.playlist_list)
        info_layout.addWidget(self.playlist_container)
        main_layout.addWidget(self.info_panel)
        self.info_panel.hide()

        self.path_input = QLineEdit(str(DEFAULT_SAVE_PATH))
        self.path_input.setClearButtonEnabled(True)
        self.path_browse = QPushButton("Browse")
        path_row = QHBoxLayout()
        path_row.addWidget(self.path_input, 1)
        path_row.addWidget(self.path_browse)
        main_layout.addWidget(QLabel("Save Path"))
        main_layout.addLayout(path_row)

        self.format_combo = QComboBox()
        self.format_combo.setObjectName("formatCombo")
        formats = [
            ("Best Quality (MP4)", "best_mp4"),
            ("1080p HD (MP4)", "1080p"),
            ("720p (MP4)", "720p"),
            ("480p (MP4)", "480p"),
            ("360p (MP4)", "360p"),
            ("Audio Only — MP3 320k", "mp3"),
            ("Audio Only — M4A", "m4a"),
            ("Audio Only — WAV", "wav"),
            ("WebM (VP9)", "webm"),
        ]
        for label, value in formats:
            self.format_combo.addItem(label, userData=value)
        main_layout.addWidget(QLabel("Format / Quality"))
        main_layout.addWidget(self.format_combo)

        action_row = QHBoxLayout()
        action_row.addStretch(1)
        self.download_button = QPushButton("Download")
        self.download_button.setObjectName("primaryBtn")
        self.download_button.setEnabled(False)
        self.cancel_button = QPushButton("Cancel")
        action_row.addWidget(self.download_button)
        action_row.addWidget(self.cancel_button)
        main_layout.addLayout(action_row)

    def _connect_signals(self) -> None:
        """Connect dialog actions and manager signals."""
        self.fetch_button.clicked.connect(self._on_fetch_clicked)
        self.path_browse.clicked.connect(self._browse_for_save_path)
        self.select_all_button.clicked.connect(self._select_all_playlist_items)
        self.deselect_all_button.clicked.connect(self._deselect_all_playlist_items)
        self.playlist_list.itemChanged.connect(self._update_selection_count)
        self.download_button.clicked.connect(self._on_download_clicked)
        self.cancel_button.clicked.connect(self.reject)
        self._video_manager.info_fetched.connect(self._on_info_fetched)
        self._video_manager.fetch_failed.connect(self._on_fetch_failed)

    def _build_spinner_movie(self) -> QMovie | None:
        """Create QMovie spinner instance if loading gif exists."""
        spinner_path = Path(__file__).resolve().parent.parent / "assets" / "icons" / "loading.gif"
        if not spinner_path.exists():
            return None
        movie = QMovie(str(spinner_path))
        return movie if movie.isValid() else None

    def _on_fetch_clicked(self) -> None:
        """Validate URL input and start asynchronous metadata fetch."""
        url_text = self.url_input.text().strip()
        if not url_text:
            QMessageBox.warning(self, "Validation Error", "Video URL cannot be empty.")
            return
        self._set_loading(True)
        self.info_panel.hide()
        self.download_button.setEnabled(False)
        self._video_manager.fetch_info(url_text)

    def _on_info_fetched(self, payload: dict) -> None:
        """Render fetched metadata."""
        self._set_loading(False)
        self._fetched_info = payload
        self.info_panel.show()
        self.title_label.setText(str(payload.get("title", "Unknown Title")))
        if payload.get("type") == "playlist":
            self._show_playlist_info(payload)
        else:
            self._show_single_video_info(payload)
        self.download_button.setEnabled(True)

    def _on_fetch_failed(self, message: str) -> None:
        """Display metadata fetch error."""
        self._set_loading(False)
        QMessageBox.warning(self, "Fetch Failed", message)

    def _set_loading(self, is_loading: bool) -> None:
        """Toggle loading state UI."""
        self.fetch_button.setEnabled(not is_loading)
        self.spinner_label.setVisible(is_loading)
        if self.spinner_movie is not None:
            if is_loading:
                self.spinner_movie.start()
            else:
                self.spinner_movie.stop()

    def _show_single_video_info(self, payload: dict) -> None:
        """Populate single video panel."""
        self.playlist_container.hide()
        self.single_info_container.show()
        self.single_duration_label.setText(f"Duration: {format_eta(int(payload.get('duration') or 0))}")
        self.single_format_combo.clear()
        for item in payload.get("formats", []) or []:
            label = f"{item.get('quality', '')} {item.get('ext', '').upper()}".strip()
            self.single_format_combo.addItem(label, item.get("format_id", "best"))
        self.single_thumbnail_label.setText("Loading Thumbnail...")
        self.single_thumbnail_label.setPixmap(QPixmap())
        self._start_thumbnail_load("single", payload.get("thumbnail", ""))

    def _show_playlist_info(self, payload: dict) -> None:
        """Populate playlist list with selectable videos."""
        self.single_info_container.hide()
        self.playlist_container.show()
        self.playlist_list.blockSignals(True)
        self.playlist_list.clear()
        self._playlist_widgets.clear()
        for entry in payload.get("entries", []) or []:
            video_id = str(entry.get("id", ""))
            item = QListWidgetItem(self.playlist_list)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked)
            item.setData(Qt.ItemDataRole.UserRole, entry)
            item.setSizeHint(QSize(160, 84))
            widget = self._build_playlist_item_widget(
                video_id,
                str(entry.get("title", "Untitled")),
                format_eta(int(entry.get("duration") or 0)),
            )
            self.playlist_list.setItemWidget(item, widget)
            self._start_thumbnail_load(video_id, str(entry.get("thumbnail", "")))
        self.playlist_list.blockSignals(False)
        self._update_selection_count()

    def _build_playlist_item_widget(self, video_id: str, title: str, duration_text: str) -> QWidget:
        """Create row widget for playlist entries."""
        row_widget = QWidget()
        row_layout = QHBoxLayout(row_widget)
        row_layout.setContentsMargins(6, 6, 6, 6)
        row_layout.setSpacing(8)
        thumb_label = QLabel("...")
        thumb_label.setFixedSize(120, 68)
        thumb_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        text_layout = QVBoxLayout()
        title_label = QLabel(title)
        title_label.setWordWrap(True)
        duration_label = QLabel(f"Duration: {duration_text}")
        duration_label.setObjectName("secondaryLabel")
        text_layout.addWidget(title_label)
        text_layout.addWidget(duration_label)
        text_layout.addStretch(1)
        row_layout.addWidget(thumb_label)
        row_layout.addLayout(text_layout, 1)
        self._playlist_widgets[video_id] = {"thumbnail": thumb_label}
        return row_widget

    def _start_thumbnail_load(self, target_id: str, image_url: str) -> None:
        """Download thumbnail in worker thread."""
        worker = _ThumbnailWorker(target_id, image_url)
        worker.loaded.connect(self._on_thumbnail_loaded)
        worker.failed.connect(self._on_thumbnail_failed)
        worker.finished.connect(worker.deleteLater)
        self._thumbnail_workers.append(worker)
        worker.start()

    def _on_thumbnail_loaded(self, target_id: str, pixmap: QPixmap) -> None:
        """Render thumbnail into corresponding target widget."""
        scaled = pixmap.scaled(
            220 if target_id == "single" else 120,
            124 if target_id == "single" else 68,
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        if target_id == "single":
            self.single_thumbnail_label.setPixmap(scaled)
            self.single_thumbnail_label.setText("")
            return
        label = self._playlist_widgets.get(target_id, {}).get("thumbnail")
        if isinstance(label, QLabel):
            label.setPixmap(scaled)
            label.setText("")

    def _on_thumbnail_failed(self, target_id: str) -> None:
        """Show fallback text when thumbnail download fails."""
        if target_id == "single":
            self.single_thumbnail_label.setText("No Thumbnail")
            return
        label = self._playlist_widgets.get(target_id, {}).get("thumbnail")
        if isinstance(label, QLabel):
            label.setText("No Thumbnail")

    def _select_all_playlist_items(self) -> None:
        """Select all playlist entries."""
        self.playlist_list.blockSignals(True)
        for index in range(self.playlist_list.count()):
            self.playlist_list.item(index).setCheckState(Qt.CheckState.Checked)
        self.playlist_list.blockSignals(False)
        self._update_selection_count()

    def _deselect_all_playlist_items(self) -> None:
        """Deselect all playlist entries."""
        self.playlist_list.blockSignals(True)
        for index in range(self.playlist_list.count()):
            self.playlist_list.item(index).setCheckState(Qt.CheckState.Unchecked)
        self.playlist_list.blockSignals(False)
        self._update_selection_count()

    def _update_selection_count(self) -> None:
        """Refresh selected counter text."""
        total_count = self.playlist_list.count()
        selected_count = sum(
            1 for index in range(total_count) if self.playlist_list.item(index).checkState()
            == Qt.CheckState.Checked
        )
        self.selection_count_label.setText(f"{selected_count} of {total_count} selected")

    def _browse_for_save_path(self) -> None:
        """Open folder picker and update save path text."""
        selected_dir = QFileDialog.getExistingDirectory(
            self,
            "Select Save Folder",
            self.path_input.text().strip() or str(DEFAULT_SAVE_PATH),
        )
        if selected_dir:
            self.path_input.setText(selected_dir)

    def _on_download_clicked(self) -> None:
        """Validate selection and prepare accepted payload."""
        if self._fetched_info is None:
            return
        save_path_text = self.path_input.text().strip()
        if not save_path_text or not Path(save_path_text).exists():
            QMessageBox.warning(self, "Validation Error", "Save path does not exist.")
            return
        videos: list[dict[str, str]] = []
        if self._fetched_info.get("type") == "playlist":
            for index in range(self.playlist_list.count()):
                item = self.playlist_list.item(index)
                if item.checkState() != Qt.CheckState.Checked:
                    continue
                entry = item.data(Qt.ItemDataRole.UserRole) or {}
                videos.append(
                    {"url": self._normalize_video_url(str(entry.get("url", ""))),
                     "title": str(entry.get("title", "Untitled"))}
                )
            if not videos:
                QMessageBox.warning(self, "Validation Error", "Select at least one video.")
                return
        else:
            videos.append(
                {
                    "url": str(self._fetched_info.get("url", "")),
                    "title": str(self._fetched_info.get("title", "Untitled")),
                }
            )
        self._selected_videos = videos
        self._result = {
            "videos": videos,
            "save_path": Path(save_path_text),
            "format": self.format_combo.currentData(),
        }
        self._accepted = True
        self.accept()

    def _normalize_video_url(self, url: str) -> str:
        """Normalize playlist entries to direct URLs when possible."""
        cleaned = url.strip()
        if cleaned.startswith("http://") or cleaned.startswith("https://"):
            return cleaned
        if cleaned:
            return f"https://www.youtube.com/watch?v={cleaned}"
        return cleaned

    def get_result(self) -> dict[str, Any] | None:
        """Return accepted payload or None when canceled."""
        if self._accepted:
            return {
                "videos": self._selected_videos,
                "save_path": Path(self.path_input.text()),
                "format": self.format_combo.currentData(),
            }
        return None


# END OF FILE
