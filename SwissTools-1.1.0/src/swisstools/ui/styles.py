"""Feuille de style QSS moderne harmonisée avec le logo SwissTools (ardoise profonde + rouge suisse + bleu tricolore)."""

from pathlib import Path


def build_dark_stylesheet(assets_dir: Path | None = None) -> str:
    """Construit la feuille de style QSS en injectant les chemins réels des flèches blanches PNG."""
    up_url = ""
    down_url = ""
    if assets_dir is not None:
        up_p = assets_dir / "arrow_up.png"
        down_p = assets_dir / "arrow_down.png"
        if up_p.exists():
            up_url = up_p.resolve().as_posix()
        if down_p.exists():
            down_url = down_p.resolve().as_posix()

    spin_arrow_rules = ""
    if up_url and down_url:
        spin_arrow_rules = f"""
QSpinBox::up-arrow {{
    image: url("{up_url}");
    width: 10px;
    height: 10px;
}}

QSpinBox::down-arrow {{
    image: url("{down_url}");
    width: 10px;
    height: 10px;
}}

QComboBox::down-arrow {{
    image: url("{down_url}");
    width: 10px;
    height: 10px;
}}
"""
    return DARK_STYLESHEET + spin_arrow_rules


DARK_STYLESHEET = """
QMainWindow, QWidget {
    background-color: #0f172a;
    color: #f8fafc;
    font-family: "Comfortaa", "Segoe UI", sans-serif;
    font-size: 12.5px;
}

QLabel#AppTitle {
    font-size: 23px;
    font-weight: 700;
    color: #f8fafc;
    letter-spacing: -0.3px;
}

QLabel#AppSubtitle {
    font-size: 12px;
    color: #94a3b8;
}

QLabel#BadgePortable {
    background-color: rgba(220, 38, 38, 0.18);
    color: #fca5a5;
    border: 1px solid rgba(220, 38, 38, 0.42);
    border-radius: 10px;
    padding: 3px 10px;
    font-size: 11px;
    font-weight: 600;
}

QFrame#Card {
    background-color: #1e293b;
    border: 1px solid #334155;
    border-radius: 12px;
}

QFrame#DropZone {
    background-color: #162033;
    border: 2px dashed #475569;
    border-radius: 14px;
}

QFrame#DropZone[dragging="true"] {
    background-color: rgba(220, 38, 38, 0.14);
    border: 2px dashed #ef4444;
}

QFrame#DropZone:hover {
    border: 2px dashed #dc2626;
    background-color: #1b2539;
}

QLabel#DropTitle {
    font-size: 15px;
    font-weight: 600;
    color: #e2e8f0;
    background: transparent;
}

QLabel#DropHint {
    font-size: 12px;
    color: #94a3b8;
    background: transparent;
}

QPushButton {
    background-color: #1e293b;
    color: #e2e8f0;
    border: 1px solid #334155;
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 500;
}

QPushButton:hover {
    background-color: #273549;
    border-color: #475569;
}

QPushButton:pressed {
    background-color: #1a2436;
}

QPushButton:disabled {
    background-color: #162033;
    color: #475569;
    border-color: #1e293b;
}

QPushButton#PrimaryButton {
    background-color: #dc2626;
    color: #ffffff;
    border: none;
    border-radius: 9px;
    padding: 10px 22px;
    font-size: 14px;
    font-weight: 600;
}

QPushButton#PrimaryButton:hover {
    background-color: #b91c1c;
}

QPushButton#PrimaryButton:pressed {
    background-color: #991b1b;
}

QPushButton#PrimaryButton:disabled {
    background-color: #451a1a;
    color: #fca5a5;
}

QPushButton#DangerButton {
    background-color: #d97706;
    color: #ffffff;
    border: none;
    border-radius: 9px;
    padding: 10px 22px;
    font-size: 14px;
    font-weight: 600;
}

QPushButton#DangerButton:hover {
    background-color: #b45309;
}

QPushButton#SuccessButton {
    background-color: rgba(16, 185, 129, 0.16);
    color: #34d399;
    border: 1px solid rgba(16, 185, 129, 0.35);
    border-radius: 8px;
    padding: 8px 14px;
    font-weight: 600;
}

QPushButton#SuccessButton:hover {
    background-color: rgba(16, 185, 129, 0.25);
}

QPushButton#IconButton {
    background-color: transparent;
    border: 1px solid transparent;
    border-radius: 6px;
    padding: 4px 8px;
    color: #94a3b8;
    font-weight: 600;
}

QPushButton#IconButton:hover {
    background-color: #334155;
    color: #f8fafc;
}

QMenu {
    background-color: #1e293b;
    color: #f8fafc;
    border: 1px solid #475569;
    border-radius: 8px;
    padding: 4px;
}

QMenu::item {
    padding: 7px 18px;
    border-radius: 5px;
}

QMenu::item:selected {
    background-color: #dc2626;
    color: #ffffff;
}

QMenu::separator {
    height: 1px;
    background-color: #334155;
    margin: 4px 8px;
}

QPushButton::menu-indicator {
    image: none;
    width: 0px;
}

QComboBox, QSpinBox, QLineEdit {
    background-color: #0f172a;
    color: #f8fafc;
    border: 1px solid #334155;
    border-radius: 7px;
    padding: 5px 10px;
    min-height: 22px;
}

QSpinBox {
    padding-right: 24px;
}

QSpinBox::up-button, QSpinBox::down-button {
    subcontrol-origin: border;
    width: 22px;
    background-color: #1e293b;
    border-left: 1px solid #334155;
}

QSpinBox::up-button {
    subcontrol-position: top right;
    border-top-right-radius: 6px;
    border-bottom: 1px solid #334155;
}

QSpinBox::down-button {
    subcontrol-position: bottom right;
    border-bottom-right-radius: 6px;
}

QSpinBox::up-button:hover, QSpinBox::down-button:hover {
    background-color: #dc2626;
}

QSpinBox::up-button:pressed, QSpinBox::down-button:pressed {
    background-color: #b91c1c;
}

QComboBox:hover, QSpinBox:hover, QLineEdit:hover {
    border-color: #3b82f6;
}

QComboBox::drop-down {
    border: none;
    width: 22px;
}

QComboBox QAbstractItemView {
    background-color: #1e293b;
    color: #f8fafc;
    border: 1px solid #475569;
    selection-background-color: #dc2626;
    selection-color: #ffffff;
    outline: 0;
}

QCheckBox {
    spacing: 7px;
    color: #cbd5e1;
    background: transparent;
}

QCheckBox::indicator {
    width: 16px;
    height: 16px;
    border-radius: 4px;
    border: 1px solid #475569;
    background-color: #0f172a;
}

QCheckBox::indicator:checked {
    background-color: #dc2626;
    border-color: #dc2626;
}

QTableWidget {
    background-color: #131d31;
    alternate-background-color: #17233a;
    border: 1px solid #334155;
    border-radius: 10px;
    gridline-color: #1e293b;
    selection-background-color: rgba(220, 38, 38, 0.20);
    outline: 0;
}

QTableWidget::item {
    padding: 6px 8px;
    border-bottom: 1px solid #1e293b;
}

QHeaderView::section {
    background-color: #1e293b;
    color: #94a3b8;
    font-weight: 600;
    font-size: 12px;
    padding: 8px 10px;
    border: none;
    border-bottom: 1px solid #334155;
}

QProgressBar {
    background-color: #0f172a;
    border: 1px solid #334155;
    border-radius: 6px;
    text-align: center;
    color: #e2e8f0;
    font-size: 11px;
    font-weight: 600;
    min-height: 18px;
}

QProgressBar::chunk {
    background-color: #dc2626;
    border-radius: 5px;
}

QScrollBar:vertical {
    background: #0f172a;
    width: 9px;
    border-radius: 4px;
}

QScrollBar::handle:vertical {
    background: #334155;
    min-height: 28px;
    border-radius: 4px;
}

QScrollBar::handle:vertical:hover {
    background: #475569;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0px;
}
"""
