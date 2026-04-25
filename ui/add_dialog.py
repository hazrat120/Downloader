"""Dialog for collecting new download details from the user."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from ui.styles import MAIN_STYLESHEET
from utils.constants import DEFAULT_SAVE_PATH
from utils.helpers import get_filename_from_url


class AddDownloadDialog(QDialog):
    """Modal dialog used to add a new download entry."""

    def __init__(self, parent: QDialog | None = None) -> None:
        """Initialize the add download dialog and UI controls."""
        super().__init__(parent)
        self._result: dict[str, str] | None = None
        self._filename_manually_edited = False
        self._build_ui()
        self._connect_signals()

    def _build_ui(self) -> None:
        """Build and arrange all dialog widgets."""
        self.setWindowTitle("Add Download")
        self.setModal(True)
        self.setMinimumWidth(640)
        self.setStyleSheet(MAIN_STYLESHEET)

        main_layout = QVBoxLayout()
        main_layout.setContentsMargins(20, 20, 20, 20)
        main_layout.setSpacing(12)
        self.setLayout(main_layout)

        url_label = QLabel("URL")
        self.url_input = QLineEdit()
        self.url_input.setPlaceholderText("https://example.com/file.zip")
        self.url_input.setClearButtonEnabled(True)
        main_layout.addWidget(url_label)
        main_layout.addWidget(self.url_input)

        save_path_label = QLabel("Save Path")
        self.save_path_input = QLineEdit(str(DEFAULT_SAVE_PATH))
        self.save_path_input.setClearButtonEnabled(True)
        self.browse_button = QPushButton("Browse")
        self.browse_button.setToolTip("Choose folder to save download")

        save_path_row = QHBoxLayout()
        save_path_row.setSpacing(8)
        save_path_row.addWidget(self.save_path_input, 1)
        save_path_row.addWidget(self.browse_button, 0, Qt.AlignmentFlag.AlignRight)
        main_layout.addWidget(save_path_label)
        main_layout.addLayout(save_path_row)

        filename_label = QLabel("Filename")
        self.filename_input = QLineEdit()
        self.filename_input.setPlaceholderText("Auto-filled from URL")
        self.filename_input.setClearButtonEnabled(True)
        main_layout.addWidget(filename_label)
        main_layout.addWidget(self.filename_input)

        category_label = QLabel("Category")
        self.category_combo = QComboBox()
        self.category_combo.addItems(
            ["General", "Video", "Audio", "Documents", "Software"]
        )
        main_layout.addWidget(category_label)
        main_layout.addWidget(self.category_combo)

        button_row = QHBoxLayout()
        button_row.setSpacing(8)
        button_row.addStretch(1)
        self.ok_button = QPushButton("OK")
        self.ok_button.setObjectName("primaryBtn")
        self.ok_button.setToolTip("Validate and add download")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setToolTip("Close dialog without saving")
        button_row.addWidget(self.ok_button)
        button_row.addWidget(self.cancel_button)
        main_layout.addSpacing(8)
        main_layout.addLayout(button_row)

    def _connect_signals(self) -> None:
        """Connect widget signals to dialog handlers."""
        self.url_input.editingFinished.connect(self._auto_fill_filename_from_url)
        self.filename_input.textEdited.connect(self._on_filename_edited)
        self.browse_button.clicked.connect(self._browse_for_save_path)
        self.ok_button.clicked.connect(self._on_accept_clicked)
        self.cancel_button.clicked.connect(self.reject)

    def _on_filename_edited(self, _text: str) -> None:
        """Track when filename is manually changed by the user."""
        self._filename_manually_edited = True

    def _auto_fill_filename_from_url(self) -> None:
        """Auto-fill filename from URL when URL editing is finished."""
        url_text = self.url_input.text().strip()
        if not url_text:
            return

        if not self._filename_manually_edited or not self.filename_input.text().strip():
            extracted_name = get_filename_from_url(url_text)
            self.filename_input.setText(extracted_name)
            self._filename_manually_edited = False

    def _browse_for_save_path(self) -> None:
        """Open a folder picker and apply the chosen save directory."""
        selected_dir = QFileDialog.getExistingDirectory(
            self,
            "Select Save Folder",
            self.save_path_input.text().strip() or str(DEFAULT_SAVE_PATH),
        )
        if selected_dir:
            self.save_path_input.setText(selected_dir)

    def _on_accept_clicked(self) -> None:
        """Validate user input and accept dialog when all fields are valid."""
        url_value = self.url_input.text().strip()
        save_path_value = self.save_path_input.text().strip()
        filename_value = self.filename_input.text().strip()
        category_value = self.category_combo.currentText().strip()

        if not url_value:
            QMessageBox.warning(self, "Validation Error", "URL cannot be empty.")
            return

        if not save_path_value or not Path(save_path_value).exists():
            QMessageBox.warning(self, "Validation Error", "Save path does not exist.")
            return

        if not Path(save_path_value).is_dir():
            QMessageBox.warning(self, "Validation Error", "Save path must be a directory.")
            return

        if not filename_value:
            filename_value = get_filename_from_url(url_value)
            self.filename_input.setText(filename_value)

        self._result = {
            "url": url_value,
            "save_path": save_path_value,
            "filename": filename_value,
            "category": category_value or "General",
        }
        self.accept()

    def get_result(self) -> dict[str, str] | None:
        """Return dialog result dictionary or None when cancelled."""
        return self._result


# END OF FILE
