"""Queue widget displaying all downloads in a table view."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMessageBox,
    QMenu,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from utils.constants import (
    STATUS_COMPLETED,
    STATUS_DOWNLOADING,
    STATUS_FAILED,
    STATUS_PAUSED,
    STATUS_QUEUED,
)
from utils.helpers import format_bytes, format_speed


class QueueWidget(QWidget):
    """Render and manage the main download queue table."""

    pause_requested = pyqtSignal(str)
    resume_requested = pyqtSignal(str)
    cancel_requested = pyqtSignal(str)
    open_file_requested = pyqtSignal(str)
    open_folder_requested = pyqtSignal(str)
    retry_requested = pyqtSignal(str)
    remove_requested = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize queue table and internal row mappings."""
        super().__init__(parent)
        self._row_map: dict[str, int] = {}
        self._url_map: dict[str, str] = {}
        self._status_map: dict[str, str] = {}
        self._save_path_map: dict[str, str] = {}
        self._filename_map: dict[str, str] = {}
        self._category_map: dict[str, str] = {}
        self._search_filter = ""
        self._category_filter = "All"
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Create table widget and apply display configuration."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        filter_layout = QHBoxLayout()
        filter_layout.setSpacing(8)
        self._category_buttons: dict[str, QPushButton] = {}
        for category in ["All", "Video", "Audio", "Documents", "General"]:
            button = QPushButton(category)
            button.setToolTip(f"Show {category} downloads")
            if category == "All":
                button.setObjectName("primaryBtn")
            button.clicked.connect(
                lambda _checked=False, selected=category: self.set_category_filter(selected)
            )
            self._category_buttons[category] = button
            filter_layout.addWidget(button)
        filter_layout.addStretch(1)
        layout.addLayout(filter_layout)

        self.table = QTableWidget(0, 8, self)
        self.table.setHorizontalHeaderLabels(
            ["Filename", "Size", "Progress", "Speed", "ETA", "Status", "Date", "Actions"]
        )
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self._show_context_menu)
        self.table.itemDoubleClicked.connect(self._on_item_double_clicked)
        self.table.setSortingEnabled(True)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, header.ResizeMode.Stretch)
        header.setSectionResizeMode(1, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, header.ResizeMode.Stretch)
        header.setSectionResizeMode(3, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(7, header.ResizeMode.ResizeToContents)

        layout.addWidget(self.table)

    def add_download(
        self,
        download_id: str,
        filename: str,
        url: str,
        category: str = "General",
        created_at: str = "",
    ) -> None:
        """Add a new download row to the queue table."""
        if download_id in self._row_map:
            return

        self.table.setSortingEnabled(False)
        row_index = self.table.rowCount()
        self.table.insertRow(row_index)
        self.table.setRowHeight(row_index, 72)
        self._row_map[download_id] = row_index
        self._url_map[download_id] = url
        self._status_map[download_id] = STATUS_QUEUED
        self._filename_map[download_id] = filename
        self._category_map[download_id] = category or "General"

        filename_item = QTableWidgetItem(filename)
        filename_item.setData(Qt.ItemDataRole.UserRole, download_id)
        filename_item.setData(Qt.ItemDataRole.UserRole + 1, self._category_map[download_id])
        filename_item.setToolTip(url)
        self.table.setItem(row_index, 0, filename_item)

        size_item = QTableWidgetItem(format_bytes(0))
        size_item.setData(Qt.ItemDataRole.UserRole, 0)
        size_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row_index, 1, size_item)

        progress_bar = QProgressBar()
        progress_bar.setValue(0)
        progress_bar.setTextVisible(False)
        self.table.setCellWidget(row_index, 2, progress_bar)

        speed_item = QTableWidgetItem("0 B/s")
        speed_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        speed_item.setFont(QFont("Consolas", 10))
        self.table.setItem(row_index, 3, speed_item)

        eta_item = QTableWidgetItem("--")
        eta_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row_index, 4, eta_item)

        status_item = QTableWidgetItem()
        status_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row_index, 5, status_item)

        date_text = created_at.split("T")[0] if "T" in created_at else created_at or "--"
        date_item = QTableWidgetItem(date_text)
        date_item.setData(Qt.ItemDataRole.UserRole, created_at or "")
        date_item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
        self.table.setItem(row_index, 6, date_item)

        actions_widget = QWidget()
        actions_layout = QHBoxLayout(actions_widget)
        actions_layout.setContentsMargins(6, 0, 6, 0)
        actions_layout.setSpacing(6)

        pause_button = QPushButton("Pause")
        pause_button.setToolTip("Pause or resume this download")
        pause_button.clicked.connect(
            lambda _checked=False, did=download_id: self._toggle_pause_resume(did)
        )

        cancel_button = QPushButton("Cancel")
        cancel_button.setObjectName("dangerBtn")
        cancel_button.setToolTip("Cancel and remove partial file")
        cancel_button.clicked.connect(
            lambda _checked=False, did=download_id: self.cancel_requested.emit(did)
        )

        actions_layout.addWidget(pause_button)
        actions_layout.addWidget(cancel_button)
        self.table.setCellWidget(row_index, 7, actions_widget)
        self.set_status(download_id, STATUS_QUEUED)
        self.table.setSortingEnabled(True)
        self._apply_filters()

    def update_progress(self, download_id: str, percent: int, speed: float, eta: str) -> None:
        """Update progress bar, speed text, and ETA for one download row."""
        self._rebuild_row_map()
        row_index = self._row_map.get(download_id)
        if row_index is None:
            return

        progress_widget = self.table.cellWidget(row_index, 2)
        if isinstance(progress_widget, QProgressBar):
            progress_widget.setValue(max(0, min(100, percent)))

        speed_item = self.table.item(row_index, 3)
        if speed_item is not None:
            speed_item.setText(format_speed(speed))

        eta_item = self.table.item(row_index, 4)
        if eta_item is not None:
            eta_item.setText(eta or "--")

        if percent >= 100:
            self.set_status(download_id, STATUS_COMPLETED)

    def set_status(self, download_id: str, status: str) -> None:
        """Set status text and badge colors for one download row."""
        self._rebuild_row_map()
        row_index = self._row_map.get(download_id)
        if row_index is None:
            return

        self._status_map[download_id] = status
        status_item = self.table.item(row_index, 5)
        if status_item is None:
            return

        colors = {
            STATUS_QUEUED: ("#A0A0B0", "#1E1E2E"),
            STATUS_DOWNLOADING: ("#6C63FF", "#FFFFFF"),
            STATUS_PAUSED: ("#FFA726", "#1E1E2E"),
            STATUS_COMPLETED: ("#404055", "#A0A0B0"),
            STATUS_FAILED: ("#EF5350", "#FFFFFF"),
        }
        background_color, text_color = colors.get(status, ("#404055", "#FFFFFF"))
        status_item.setText(status.capitalize())
        status_item.setBackground(QColor(background_color))
        status_item.setForeground(QColor(text_color))

        for column in [0, 1, 3, 4, 6]:
            row_item = self.table.item(row_index, column)
            if row_item is None:
                continue
            if status == STATUS_COMPLETED:
                row_item.setForeground(QColor("#A0A0B0"))
            else:
                row_item.setForeground(QColor("#FFFFFF"))

        action_widget = self.table.cellWidget(row_index, 7)
        if action_widget is not None:
            buttons = action_widget.findChildren(QPushButton)
            if buttons:
                pause_button = buttons[0]
                if status == STATUS_DOWNLOADING:
                    pause_button.setText("Pause")
                elif status == STATUS_PAUSED:
                    pause_button.setText("Resume")
                elif status in {STATUS_COMPLETED, STATUS_FAILED}:
                    pause_button.setEnabled(False)

        self._apply_filters()

    def remove_download(self, download_id: str) -> None:
        """Remove one download row from the table and internal mappings."""
        self._rebuild_row_map()
        row_index = self._row_map.get(download_id)
        if row_index is None:
            return

        self.table.removeRow(row_index)
        self._row_map.pop(download_id, None)
        self._url_map.pop(download_id, None)
        self._status_map.pop(download_id, None)
        self._save_path_map.pop(download_id, None)
        self._filename_map.pop(download_id, None)
        self._category_map.pop(download_id, None)
        self._rebuild_row_map()

    def clear_completed(self) -> int:
        """Remove completed rows from table only and return count."""
        completed_ids = [
            download_id
            for download_id, status in self._status_map.items()
            if status == STATUS_COMPLETED
        ]
        for download_id in completed_ids:
            self.remove_download(download_id)
        return len(completed_ids)

    def set_search_filter(self, text: str) -> None:
        """Set case-insensitive filename search filter."""
        self._search_filter = text.strip().lower()
        self._apply_filters()

    def set_category_filter(self, category: str) -> None:
        """Set active category filter and update button styles."""
        self._category_filter = category
        for button_category, button in self._category_buttons.items():
            button.setObjectName("primaryBtn" if button_category == category else "")
            button.style().unpolish(button)
            button.style().polish(button)
        self._apply_filters()

    def get_selected_id(self) -> str | None:
        """Return selected row download identifier if available."""
        selected_row = self.table.currentRow()
        if selected_row < 0:
            return None
        item = self.table.item(selected_row, 0)
        if item is None:
            return None
        return item.data(Qt.ItemDataRole.UserRole)

    def _toggle_pause_resume(self, download_id: str) -> None:
        """Toggle between pause and resume actions based on current status."""
        status = self._status_map.get(download_id, STATUS_QUEUED)
        if status == STATUS_PAUSED:
            self.resume_requested.emit(download_id)
            self.set_status(download_id, STATUS_DOWNLOADING)
        elif status == STATUS_DOWNLOADING:
            self.pause_requested.emit(download_id)
            self.set_status(download_id, STATUS_PAUSED)

    def set_file_location(self, download_id: str, save_path: str, filename: str) -> None:
        """Store file location data for context menu open actions."""
        self._save_path_map[download_id] = save_path
        self._filename_map[download_id] = filename

    def _show_context_menu(self, position: QPoint) -> None:
        """Show row context menu with file and download actions."""
        row_index = self.table.rowAt(position.y())
        if row_index < 0:
            return

        item = self.table.item(row_index, 0)
        if item is None:
            return
        download_id = item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(download_id, str):
            return

        menu = QMenu(self)
        open_file_action = menu.addAction("Open File")
        open_folder_action = menu.addAction("Open Folder")
        copy_url_action = menu.addAction("Copy URL")
        retry_action = None
        if self._status_map.get(download_id) == STATUS_FAILED:
            retry_action = menu.addAction("Retry")
        remove_action = menu.addAction("Remove")

        chosen_action = menu.exec(self.table.viewport().mapToGlobal(position))
        if chosen_action == open_file_action:
            if not self._open_file(download_id):
                self.open_file_requested.emit(download_id)
        elif chosen_action == open_folder_action:
            if not self._open_folder(download_id):
                self.open_folder_requested.emit(download_id)
        elif chosen_action == copy_url_action:
            url = self._url_map.get(download_id, "")
            if url:
                QApplication.clipboard().setText(url)
        elif retry_action is not None and chosen_action == retry_action:
            self.retry_requested.emit(download_id)
        elif chosen_action == remove_action:
            self._confirm_and_remove(download_id)

    def _rebuild_row_map(self) -> None:
        """Rebuild internal row index map after table row removals or sorting."""
        self._row_map.clear()
        for row_index in range(self.table.rowCount()):
            item = self.table.item(row_index, 0)
            if item is None:
                continue
            download_id = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(download_id, str):
                self._row_map[download_id] = row_index

    def _apply_filters(self) -> None:
        """Apply filename and category filters together."""
        self._rebuild_row_map()
        for row_index in range(self.table.rowCount()):
            row_item = self.table.item(row_index, 0)
            if row_item is None:
                continue
            download_id = row_item.data(Qt.ItemDataRole.UserRole)
            if not isinstance(download_id, str):
                continue
            filename = row_item.text().lower()
            category = self._category_map.get(download_id, "General")
            matches_search = self._search_filter in filename
            matches_category = self._category_filter == "All" or category == self._category_filter
            self.table.setRowHidden(row_index, not (matches_search and matches_category))

    def _confirm_and_remove(self, download_id: str) -> None:
        """Show confirmation dialog before emitting remove request."""
        answer = QMessageBox.question(
            self,
            "Remove Download",
            "Are you sure you want to remove this download?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No,
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.remove_requested.emit(download_id)

    def _on_item_double_clicked(self, item: QTableWidgetItem) -> None:
        """Open completed file on row double-click."""
        if item.column() < 0:
            return
        row_item = self.table.item(item.row(), 0)
        if row_item is None:
            return
        download_id = row_item.data(Qt.ItemDataRole.UserRole)
        if not isinstance(download_id, str):
            return
        if self._status_map.get(download_id) != STATUS_COMPLETED:
            return
        if not self._open_file(download_id):
            self.open_file_requested.emit(download_id)

    def _open_file(self, download_id: str) -> bool:
        """Open file directly when local path metadata is available."""
        file_path = self._get_file_path(download_id)
        if file_path is None or not file_path.exists():
            return False
        return self._open_path(file_path)

    def _open_folder(self, download_id: str) -> bool:
        """Open containing folder directly when local path metadata is available."""
        file_path = self._get_file_path(download_id)
        folder_path = file_path.parent if file_path is not None else None
        if folder_path is None or not folder_path.exists():
            return False
        return self._open_path(folder_path)

    def _get_file_path(self, download_id: str) -> Path | None:
        """Resolve full file path from stored save path and filename."""
        save_path = self._save_path_map.get(download_id)
        filename = self._filename_map.get(download_id)
        if not save_path or not filename:
            return None
        return Path(save_path) / filename

    def _open_path(self, path: Path) -> bool:
        """Open file or folder using platform-specific launcher."""
        try:
            if sys.platform.startswith("win"):
                os.startfile(str(path))  # type: ignore[attr-defined]
            else:
                subprocess.run(["xdg-open", str(path)], check=False)
            return True
        except OSError:
            return False


# END OF FILE
