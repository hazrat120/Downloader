"""Queue widget displaying all downloads in a table view."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import (
    QApplication,
    QHBoxLayout,
    QMenu,
    QProgressBar,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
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
    remove_requested = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        """Initialize queue table and internal row mappings."""
        super().__init__(parent)
        self._row_map: dict[str, int] = {}
        self._url_map: dict[str, str] = {}
        self._status_map: dict[str, str] = {}
        self._setup_ui()

    def _setup_ui(self) -> None:
        """Create table widget and apply display configuration."""
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self.table = QTableWidget(0, 7, self)
        self.table.setHorizontalHeaderLabels(
            ["Filename", "Size", "Progress", "Speed", "ETA", "Status", "Actions"]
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

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, header.ResizeMode.Stretch)
        header.setSectionResizeMode(1, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, header.ResizeMode.Stretch)
        header.setSectionResizeMode(3, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(4, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(5, header.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(6, header.ResizeMode.ResizeToContents)

        layout.addWidget(self.table)

    def add_download(self, download_id: str, filename: str, url: str) -> None:
        """Add a new download row to the queue table."""
        if download_id in self._row_map:
            return

        row_index = self.table.rowCount()
        self.table.insertRow(row_index)
        self.table.setRowHeight(row_index, 72)
        self._row_map[download_id] = row_index
        self._url_map[download_id] = url
        self._status_map[download_id] = STATUS_QUEUED

        filename_item = QTableWidgetItem(filename)
        filename_item.setData(Qt.ItemDataRole.UserRole, download_id)
        filename_item.setToolTip(url)
        self.table.setItem(row_index, 0, filename_item)

        size_item = QTableWidgetItem(format_bytes(0))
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
        self.set_status(download_id, STATUS_QUEUED)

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
        self.table.setCellWidget(row_index, 6, actions_widget)

    def update_progress(self, download_id: str, percent: int, speed: float, eta: str) -> None:
        """Update progress bar, speed text, and ETA for one download row."""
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
            STATUS_COMPLETED: ("#4CAF50", "#FFFFFF"),
            STATUS_FAILED: ("#EF5350", "#FFFFFF"),
        }
        background_color, text_color = colors.get(status, ("#404055", "#FFFFFF"))
        status_item.setText(status.capitalize())
        status_item.setBackground(QColor(background_color))
        status_item.setForeground(QColor(text_color))

        action_widget = self.table.cellWidget(row_index, 6)
        if action_widget is not None:
            buttons = action_widget.findChildren(QPushButton)
            if buttons:
                pause_button = buttons[0]
                if status == STATUS_DOWNLOADING:
                    pause_button.setText("Pause")
                elif status == STATUS_PAUSED:
                    pause_button.setText("Resume")

    def remove_download(self, download_id: str) -> None:
        """Remove one download row from the table and internal mappings."""
        row_index = self._row_map.get(download_id)
        if row_index is None:
            return

        self.table.removeRow(row_index)
        self._row_map.pop(download_id, None)
        self._url_map.pop(download_id, None)
        self._status_map.pop(download_id, None)
        self._rebuild_row_map()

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
        else:
            self.pause_requested.emit(download_id)
            self.set_status(download_id, STATUS_PAUSED)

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
        remove_action = menu.addAction("Remove")

        chosen_action = menu.exec(self.table.viewport().mapToGlobal(position))
        if chosen_action == open_file_action:
            self.open_file_requested.emit(download_id)
        elif chosen_action == open_folder_action:
            self.open_folder_requested.emit(download_id)
        elif chosen_action == copy_url_action:
            url = self._url_map.get(download_id, "")
            if url:
                QApplication.clipboard().setText(url)
        elif chosen_action == remove_action:
            self.remove_requested.emit(download_id)

    def _rebuild_row_map(self) -> None:
        """Rebuild internal row index map after table row removals."""
        self._row_map.clear()
        for row_index in range(self.table.rowCount()):
            item = self.table.item(row_index, 0)
            if item is None:
                continue
            download_id = item.data(Qt.ItemDataRole.UserRole)
            if isinstance(download_id, str):
                self._row_map[download_id] = row_index


# END OF FILE
