"""Settings dialog for download, speed, and interface preferences."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from PyQt6.QtCore import Qt, QTime, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTabWidget,
    QTimeEdit,
    QVBoxLayout,
    QWidget,
)

from db.database import DatabaseManager
from ui.styles import MAIN_STYLESHEET
from utils.constants import APP_NAME, APP_VERSION, DB_PATH, DEFAULT_SAVE_PATH


class SettingsDialog(QDialog):
    """Modal settings dialog with tabbed application preferences."""

    def __init__(
        self,
        db_manager: DatabaseManager | None = None,
        queue_manager: Any | None = None,
        parent: QWidget | None = None,
    ) -> None:
        """Initialize settings dialog widgets, state, and persistence helpers."""
        super().__init__(parent)
        self._db_manager = db_manager or DatabaseManager(DB_PATH)
        self._queue_manager = queue_manager
        self.setWindowTitle("Settings")
        self.setModal(True)
        self.setMinimumSize(760, 560)
        self.setStyleSheet(MAIN_STYLESHEET)
        self._build_ui()
        self._load_settings()

    def _build_ui(self) -> None:
        """Create tab widgets and bottom action row."""
        root_layout = QVBoxLayout(self)
        root_layout.setContentsMargins(20, 20, 20, 20)
        root_layout.setSpacing(12)

        self.tabs = QTabWidget()
        self.tabs.addTab(self._build_downloads_tab(), "Downloads")
        self.tabs.addTab(self._build_speed_tab(), "Speed Limits")
        self.tabs.addTab(self._build_interface_tab(), "Interface")
        self.tabs.addTab(self._build_about_tab(), "About")
        root_layout.addWidget(self.tabs)

        button_row = QHBoxLayout()
        button_row.addStretch(1)
        self.save_button = QPushButton("Save")
        self.save_button.setObjectName("primaryBtn")
        self.save_button.setToolTip("Save settings and apply immediately")
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.setToolTip("Close settings without saving")
        self.save_button.clicked.connect(self._on_save)
        self.cancel_button.clicked.connect(self.reject)
        button_row.addWidget(self.save_button)
        button_row.addWidget(self.cancel_button)
        root_layout.addLayout(button_row)

    def _build_downloads_tab(self) -> QWidget:
        """Build Downloads tab controls."""
        tab = QWidget()
        layout = QFormLayout(tab)
        layout.setSpacing(12)

        self.default_save_path_input = QLineEdit(str(DEFAULT_SAVE_PATH))
        self.default_save_path_input.setClearButtonEnabled(True)
        browse_button = QPushButton("Browse")
        browse_button.setToolTip("Choose default folder for downloads")
        browse_button.clicked.connect(self._browse_default_path)
        path_row = QHBoxLayout()
        path_row.addWidget(self.default_save_path_input, 1)
        path_row.addWidget(browse_button)
        path_widget = QWidget()
        path_widget.setLayout(path_row)
        layout.addRow("Default Save Path", path_widget)

        self.max_concurrent_spin = QSpinBox()
        self.max_concurrent_spin.setRange(1, 10)
        self.max_concurrent_spin.setValue(3)
        layout.addRow("Max Concurrent Downloads", self.max_concurrent_spin)

        self.max_connections_spin = QSpinBox()
        self.max_connections_spin.setRange(1, 16)
        self.max_connections_spin.setValue(8)
        layout.addRow("Max Connections per File", self.max_connections_spin)

        self.chunk_size_combo = QComboBox()
        self.chunk_size_combo.addItems(["512KB", "1MB", "2MB", "4MB"])
        layout.addRow("Chunk Size", self.chunk_size_combo)

        self.auto_start_checkbox = QCheckBox("Auto-start queued downloads")
        self.auto_start_checkbox.setChecked(True)
        layout.addRow("", self.auto_start_checkbox)

        self.cookies_label = QLabel("Cookies file (for private videos):")
        self.cookies_input = QLineEdit()
        self.cookies_input.setPlaceholderText("Optional: path to cookies.txt from your browser")
        self.cookies_browse = QPushButton("Browse")
        self.cookies_browse.setToolTip("Select cookies.txt file")
        self.cookies_browse.clicked.connect(self._browse_cookies)
        cookies_row = QHBoxLayout()
        cookies_row.addWidget(self.cookies_input, 1)
        cookies_row.addWidget(self.cookies_browse)
        cookies_widget = QWidget()
        cookies_widget.setLayout(cookies_row)
        layout.addRow(self.cookies_label, cookies_widget)

        return tab

    def _build_speed_tab(self) -> QWidget:
        """Build Speed Limits tab controls."""
        tab = QWidget()
        layout = QFormLayout(tab)
        layout.setSpacing(12)

        self.global_speed_limit_checkbox = QCheckBox("Enable global speed limit")
        layout.addRow("", self.global_speed_limit_checkbox)

        self.global_speed_input = QLineEdit("0")
        self.global_speed_unit_combo = QComboBox()
        self.global_speed_unit_combo.addItems(["KB/s", "MB/s"])
        global_row = QHBoxLayout()
        global_row.addWidget(self.global_speed_input)
        global_row.addWidget(self.global_speed_unit_combo)
        global_widget = QWidget()
        global_widget.setLayout(global_row)
        layout.addRow("Max Download Speed", global_widget)

        self.scheduled_limit_checkbox = QCheckBox("Enable scheduled speed limit")
        layout.addRow("", self.scheduled_limit_checkbox)

        self.schedule_from_time = QTimeEdit(QTime(0, 0))
        self.schedule_from_time.setDisplayFormat("HH:mm")
        layout.addRow("From Time", self.schedule_from_time)

        self.schedule_to_time = QTimeEdit(QTime(23, 59))
        self.schedule_to_time.setDisplayFormat("HH:mm")
        layout.addRow("To Time", self.schedule_to_time)

        self.schedule_speed_input = QLineEdit("0")
        self.schedule_speed_unit_combo = QComboBox()
        self.schedule_speed_unit_combo.addItems(["KB/s", "MB/s"])
        schedule_row = QHBoxLayout()
        schedule_row.addWidget(self.schedule_speed_input)
        schedule_row.addWidget(self.schedule_speed_unit_combo)
        schedule_widget = QWidget()
        schedule_widget.setLayout(schedule_row)
        layout.addRow("Scheduled Speed", schedule_widget)

        return tab

    def _build_interface_tab(self) -> QWidget:
        """Build Interface tab controls."""
        tab = QWidget()
        layout = QFormLayout(tab)
        layout.setSpacing(12)

        self.minimize_to_tray_checkbox = QCheckBox("Minimize to system tray on close")
        self.notify_on_completion_checkbox = QCheckBox("Show notification on completion")
        self.show_speed_taskbar_checkbox = QCheckBox("Show speed in taskbar (Windows only)")
        if not sys.platform.startswith("win"):
            self.show_speed_taskbar_checkbox.setEnabled(False)

        layout.addRow("", self.minimize_to_tray_checkbox)
        layout.addRow("", self.notify_on_completion_checkbox)
        layout.addRow("", self.show_speed_taskbar_checkbox)
        return tab

    def _build_about_tab(self) -> QWidget:
        """Build About tab with app metadata and link."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(10)

        title = QLabel(f"{APP_NAME}")
        title.setAlignment(Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(title)

        version = QLabel(f"Version: {APP_VERSION}")
        version.setObjectName("secondaryLabel")
        layout.addWidget(version)

        github_label = QLabel(
            '<a href="https://github.com">GitHub Repository</a>'
        )
        github_label.setOpenExternalLinks(True)
        github_label.linkActivated.connect(lambda url: QDesktopServices.openUrl(QUrl(url)))
        layout.addWidget(github_label)
        layout.addStretch(1)
        return tab

    def _browse_default_path(self) -> None:
        """Open folder picker for default save path setting."""
        selected_dir = QFileDialog.getExistingDirectory(
            self,
            "Select Default Save Folder",
            self.default_save_path_input.text().strip() or str(DEFAULT_SAVE_PATH),
        )
        if selected_dir:
            self.default_save_path_input.setText(selected_dir)

    def _load_settings(self) -> None:
        """Load persisted settings values into tab controls."""
        self.default_save_path_input.setText(
            self._db_manager.get_setting("default_save_path", str(DEFAULT_SAVE_PATH))
        )
        self.max_concurrent_spin.setValue(
            self._to_int(self._db_manager.get_setting("max_concurrent_downloads", "3"), 3)
        )
        self.max_connections_spin.setValue(
            self._to_int(self._db_manager.get_setting("max_connections_per_file", "8"), 8)
        )
        self.chunk_size_combo.setCurrentText(
            self._db_manager.get_setting("chunk_size_label", "1MB")
        )
        self.auto_start_checkbox.setChecked(
            self._to_bool(self._db_manager.get_setting("auto_start_queued_downloads", "1"))
        )
        self.cookies_input.setText(self._db_manager.get_setting("cookies_path", ""))

        self.global_speed_limit_checkbox.setChecked(
            self._to_bool(self._db_manager.get_setting("speed_limit_enabled", "0"))
        )
        self.global_speed_input.setText(
            self._db_manager.get_setting("speed_limit_value", "0")
        )
        self.global_speed_unit_combo.setCurrentText(
            self._db_manager.get_setting("speed_limit_unit", "KB/s")
        )
        self.scheduled_limit_checkbox.setChecked(
            self._to_bool(self._db_manager.get_setting("scheduled_limit_enabled", "0"))
        )
        self.schedule_from_time.setTime(
            self._to_time(self._db_manager.get_setting("scheduled_from_time", "00:00"))
        )
        self.schedule_to_time.setTime(
            self._to_time(self._db_manager.get_setting("scheduled_to_time", "23:59"))
        )
        self.schedule_speed_input.setText(
            self._db_manager.get_setting("scheduled_speed_value", "0")
        )
        self.schedule_speed_unit_combo.setCurrentText(
            self._db_manager.get_setting("scheduled_speed_unit", "KB/s")
        )

        self.minimize_to_tray_checkbox.setChecked(
            self._to_bool(self._db_manager.get_setting("minimize_to_tray", "0"))
        )
        self.notify_on_completion_checkbox.setChecked(
            self._to_bool(self._db_manager.get_setting("notify_on_completion", "1"))
        )
        self.show_speed_taskbar_checkbox.setChecked(
            self._to_bool(self._db_manager.get_setting("show_speed_taskbar", "0"))
        )

    def _on_save(self) -> None:
        """Validate and persist settings, then apply runtime queue updates."""
        default_path = self.default_save_path_input.text().strip()
        if not default_path or not Path(default_path).exists():
            QMessageBox.warning(self, "Validation Error", "Default save path does not exist.")
            return

        setting_pairs = {
            "default_save_path": default_path,
            "max_concurrent_downloads": str(self.max_concurrent_spin.value()),
            "max_connections_per_file": str(self.max_connections_spin.value()),
            "chunk_size_label": self.chunk_size_combo.currentText(),
            "auto_start_queued_downloads": "1" if self.auto_start_checkbox.isChecked() else "0",
            "cookies_path": self.cookies_input.text().strip(),
            "speed_limit_enabled": "1" if self.global_speed_limit_checkbox.isChecked() else "0",
            "speed_limit_value": self.global_speed_input.text().strip() or "0",
            "speed_limit_unit": self.global_speed_unit_combo.currentText(),
            "scheduled_limit_enabled": "1" if self.scheduled_limit_checkbox.isChecked() else "0",
            "scheduled_from_time": self.schedule_from_time.time().toString("HH:mm"),
            "scheduled_to_time": self.schedule_to_time.time().toString("HH:mm"),
            "scheduled_speed_value": self.schedule_speed_input.text().strip() or "0",
            "scheduled_speed_unit": self.schedule_speed_unit_combo.currentText(),
            "minimize_to_tray": "1" if self.minimize_to_tray_checkbox.isChecked() else "0",
            "notify_on_completion": "1" if self.notify_on_completion_checkbox.isChecked() else "0",
            "show_speed_taskbar": "1" if self.show_speed_taskbar_checkbox.isChecked() else "0",
        }

        for key, value in setting_pairs.items():
            self._db_manager.set_setting(key, value)

        if self._queue_manager is not None and hasattr(self._queue_manager, "apply_settings"):
            self._queue_manager.apply_settings(
                {
                    "max_concurrent_downloads": setting_pairs["max_concurrent_downloads"],
                    "auto_start_queued_downloads": setting_pairs["auto_start_queued_downloads"],
                }
            )

        self.accept()

    def _to_bool(self, value: str) -> bool:
        """Convert persisted setting string into normalized boolean."""
        return str(value).strip().lower() in {"1", "true", "yes", "on"}

    def _to_int(self, value: str, fallback: int) -> int:
        """Convert setting string into int with safe fallback."""
        try:
            return int(value)
        except ValueError:
            return fallback

    def _to_time(self, value: str) -> QTime:
        """Convert HH:mm string into QTime with default fallback."""
        parsed = QTime.fromString(value, "HH:mm")
        return parsed if parsed.isValid() else QTime(0, 0)

    def _browse_cookies(self) -> None:
        """Select cookies.txt file for private site downloads."""
        selected_file, _ = QFileDialog.getOpenFileName(
            self,
            "Select cookies.txt",
            str(Path.home()),
            "Text Files (*.txt);;All Files (*)",
        )
        if selected_file:
            self.cookies_input.setText(selected_file)


# END OF FILE
