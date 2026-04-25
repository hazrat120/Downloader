"""Global application stylesheet definitions."""

MAIN_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #1E1E2E;
    color: #FFFFFF;
    font-family: "Segoe UI";
    font-size: 10pt;
    font-weight: 400;
}

QToolBar {
    background-color: #2A2A3E;
    border: none;
    border-bottom: 1px solid #404055;
    spacing: 8px;
    min-height: 48px;
    padding: 6px;
}

QPushButton {
    background-color: #313147;
    color: #FFFFFF;
    border: 1px solid #404055;
    border-radius: 6px;
    min-height: 36px;
    min-width: 100px;
    padding: 8px 12px;
    font-family: "Segoe UI";
    font-size: 10pt;
    font-weight: 400;
}

QPushButton:hover {
    background-color: #5A52E0;
    border-color: #6C63FF;
}

QPushButton:pressed {
    background-color: #6C63FF;
    border-color: #6C63FF;
}

QPushButton:disabled {
    background-color: #2A2A3E;
    color: #A0A0B0;
    border-color: #404055;
}

QPushButton#primaryBtn {
    background-color: #6C63FF;
    color: #FFFFFF;
    border-color: #6C63FF;
}

QPushButton#primaryBtn:hover {
    background-color: #5A52E0;
    border-color: #5A52E0;
}

QPushButton#primaryBtn:pressed {
    background-color: #6C63FF;
}

QPushButton#dangerBtn {
    background-color: #EF5350;
    color: #FFFFFF;
    border-color: #EF5350;
}

QPushButton#dangerBtn:hover {
    background-color: #EF5350;
    border-color: #EF5350;
}

QPushButton#dangerBtn:pressed {
    background-color: #EF5350;
    border-color: #404055;
}

QTableWidget {
    background-color: #2A2A3E;
    alternate-background-color: #313147;
    color: #FFFFFF;
    border: 1px solid #404055;
    border-radius: 8px;
    gridline-color: transparent;
    selection-background-color: #6C63FF;
    selection-color: #FFFFFF;
    font-family: "Consolas";
    font-size: 10pt;
}

QTableWidget::item {
    color: #FFFFFF;
    padding: 8px;
    border: none;
}

QTableWidget::item:selected {
    background-color: #6C63FF;
    color: #FFFFFF;
}

QProgressBar {
    background-color: #404055;
    border: none;
    border-radius: 4px;
    min-height: 8px;
    max-height: 8px;
    text-visible: 0;
}

QProgressBar::chunk {
    background-color: #6C63FF;
    border-radius: 4px;
}

QDialog {
    background-color: #1E1E2E;
    color: #FFFFFF;
    font-family: "Segoe UI";
    font-size: 10pt;
    font-weight: 400;
}

QLineEdit {
    background-color: #2A2A3E;
    color: #FFFFFF;
    border: 1px solid #404055;
    border-radius: 6px;
    padding: 8px;
    font-family: "Segoe UI";
    font-size: 10pt;
    font-weight: 400;
}

QLabel {
    color: #FFFFFF;
    font-family: "Segoe UI";
    font-size: 10pt;
    font-weight: 400;
}

QLabel#secondaryLabel {
    color: #A0A0B0;
}

QStatusBar {
    background-color: #2A2A3E;
    color: #A0A0B0;
    border-top: 1px solid #404055;
    font-family: "Segoe UI";
    font-size: 10pt;
    font-weight: 400;
}

QScrollBar:vertical {
    background-color: #2A2A3E;
    width: 8px;
    margin: 0px;
    border: none;
}

QScrollBar::handle:vertical {
    background-color: #404055;
    min-height: 24px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background-color: #6C63FF;
}

QScrollBar::add-line:vertical,
QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical {
    background: none;
    border: none;
    height: 0px;
}

QHeaderView::section {
    background-color: #2A2A3E;
    color: #A0A0B0;
    border: none;
    padding: 8px;
    font-family: "Segoe UI";
    font-size: 10pt;
    font-weight: 400;
}
"""

# END OF FILE
