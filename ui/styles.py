"""Global application stylesheet definitions."""

MAIN_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #13121b;
    color: #e4e1ee;
    font-family: "Segoe UI";
    font-size: 12px;
}

QMenuBar {
    background-color: #141420;
    color: #c7c4d8;
    border-bottom: 1px solid #2A2A3E;
    min-height: 28px;
    font-size: 11px;
    text-transform: uppercase;
}
QMenuBar::item {
    padding: 4px 10px;
    background: transparent;
}
QMenuBar::item:selected {
    color: #ffffff;
    border-bottom: 2px solid #6C63FF;
}

QToolBar {
    background-color: #141420;
    border-bottom: 1px solid #2A2A3E;
    padding: 4px 8px;
    spacing: 6px;
    min-height: 48px;
}
QToolBar::separator {
    background: #2A2A3E;
    width: 1px;
    margin: 6px 4px;
}

QPushButton {
    background-color: transparent;
    color: #c7c4d8;
    border: 1px solid #2A2A3E;
    border-radius: 0px;
    padding: 6px 10px;
    font-size: 11px;
    font-weight: 600;
    min-height: 28px;
    min-width: 72px;
    text-transform: uppercase;
}
QPushButton:hover {
    background-color: #1A1A2E;
    color: #ffffff;
}
QPushButton:pressed {
    background-color: #6C63FF;
    border-color: #6C63FF;
    color: #2000a4;
}
QPushButton:disabled {
    background-color: #0e0d16;
    color: #404055;
    border-color: #1E1E2E;
}

QPushButton#primaryBtn {
    background-color: #6C63FF;
    color: #ffffff;
    border-color: #6C63FF;
}
QPushButton#primaryBtn:hover {
    background-color: #7B72FF;
    border-color: #7B72FF;
}

QPushButton#dangerBtn {
    background-color: #2A0F0F;
    border: 1px solid #EF5350;
    color: #EF5350;
}
QPushButton#dangerBtn:hover {
    background-color: #EF5350;
    color: #FFFFFF;
}

QTableWidget {
    background-color: #13121b;
    border: none;
    gridline-color: transparent;
    selection-background-color: transparent;
    outline: none;
}
QTableWidget::item {
    background-color: #13121b;
    border-bottom: 1px solid #2A2A3E;
    padding: 4px 8px;
    color: #e4e1ee;
}
QTableWidget::item:alternate {
    background-color: #161521;
}
QTableWidget::item:selected {
    background-color: #1A1A2E;
    border-left: 2px solid #6C63FF;
}
QTableWidget::item:hover {
    background-color: #171726;
}
QHeaderView::section {
    background-color: #1A1A2E;
    color: #918fa1;
    border: none;
    border-bottom: 1px solid #2A2A3E;
    border-right: 1px solid #2A2A3E;
    padding: 6px 8px;
    font-size: 11px;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.02em;
}

QProgressBar {
    background-color: #1A1A2E;
    border: none;
    border-radius: 0px;
    min-height: 4px;
    max-height: 4px;
    text-align: center;
    color: transparent;
}
QProgressBar::chunk {
    background-color: #6C63FF;
    border-radius: 0px;
}
QProgressBar[value="100"]::chunk {
    background-color: #4CAF50;
}

QLineEdit, QTextEdit {
    background-color: #1A1A28;
    border: 1px solid #2A2A3E;
    border-radius: 0px;
    padding: 6px 8px;
    color: #e4e1ee;
    selection-background-color: #6C63FF;
    font-size: 11px;
}
QLineEdit:focus, QTextEdit:focus {
    border-color: #6C63FF;
    background-color: #1E1E2E;
}
QLineEdit:hover {
    border-color: #3A3A55;
}
QLineEdit::placeholder {
    color: #404055;
}

/* ── ComboBox ── */
QComboBox {
    background-color: #1A1A28;
    border: 1px solid #2A2A3E;
    border-radius: 0px;
    padding: 4px 8px;
    color: #e4e1ee;
    min-height: 28px;
    min-width: 160px;
}
QComboBox:hover { border-color: #3A3A55; }
QComboBox:focus { border-color: #6C63FF; }
QComboBox::drop-down {
    border: none;
    width: 28px;
}
QComboBox::down-arrow {
    image: none;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid #6B6B8A;
    width: 0; height: 0;
    margin-right: 8px;
}
QComboBox QAbstractItemView {
    background-color: #1E1E2E;
    border: 1px solid #2A2A3E;
    border-radius: 0px;
    color: #e4e1ee;
    selection-background-color: #6C63FF;
    padding: 0px;
}

QDialog {
    background-color: #12121E;
    border-radius: 0px;
}
QLabel {
    color: #e4e1ee;
    background: transparent;
}
QLabel#secondaryLabel {
    color: #918fa1;
    font-size: 11px;
}

QTabWidget::pane {
    border: none;
    background: transparent;
}
QTabBar::tab {
    background: transparent;
    color: #918fa1;
    padding: 6px 10px;
    border-bottom: 2px solid transparent;
    font-size: 11px;
    margin-right: 4px;
}
QTabBar::tab:selected {
    color: #e4e1ee;
    border-bottom-color: #6C63FF;
    font-weight: 600;
}
QTabBar::tab:hover:!selected {
    color: #A0A0C0;
    border-bottom-color: #2A2A3E;
}

/* ── Scrollbar ── */
QScrollBar:vertical {
    background: transparent;
    width: 8px;
    margin: 0;
}
QScrollBar::handle:vertical {
    background: #2A2A3E;
    border-radius: 0px;
    min-height: 30px;
}
QScrollBar::handle:vertical:hover { background: #3A3A55; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar:horizontal { height: 8px; }
QScrollBar::handle:horizontal {
    background: #2A2A3E;
    border-radius: 0px;
}

QStatusBar {
    background-color: #08080F;
    color: #918fa1;
    border-top: 1px solid #2A2A3E;
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    padding: 0 8px;
    min-height: 28px;
}
QStatusBar::item { border: none; }

QSpinBox {
    background-color: #1A1A28;
    border: 1px solid #2A2A3E;
    border-radius: 0px;
    padding: 4px 6px;
    color: #e4e1ee;
    min-height: 28px;
}
QSpinBox:focus { border-color: #6C63FF; }

QCheckBox {
    color: #e4e1ee;
    spacing: 6px;
}
QCheckBox::indicator {
    width: 14px;
    height: 14px;
    border-radius: 0px;
    border: 1px solid #2A2A3E;
    background: #1A1A28;
}
QCheckBox::indicator:checked {
    background: #6C63FF;
    border-color: #6C63FF;
}

QListWidget {
    background-color: #0F0F1A;
    border: 1px solid #2A2A3E;
    border-radius: 0px;
    outline: none;
    padding: 0px;
}
QListWidget::item {
    border-radius: 0px;
    padding: 6px 8px;
    color: #918fa1;
    margin: 0px;
}
QListWidget::item:hover { background-color: #1A1A2E; color: #e4e1ee; }
QListWidget::item:selected {
    background-color: #1A1A2E;
    color: #e4e1ee;
    border-left: 3px solid #6C63FF;
}

QMenu {
    background-color: #1E1E2E;
    border: 1px solid #2A2A3E;
    border-radius: 0px;
    padding: 2px;
}
QMenu::item {
    padding: 6px 12px;
    border-radius: 0px;
    color: #e4e1ee;
}
QMenu::item:selected { background-color: #6C63FF; }
QMenu::separator {
    height: 1px;
    background: #2A2A3E;
    margin: 4px 8px;
}

QToolTip {
    background-color: #2A2A3E;
    color: #e4e1ee;
    border: 1px solid #404055;
    border-radius: 0px;
    padding: 4px 6px;
    font-size: 10px;
}
"""

# END OF FILE
