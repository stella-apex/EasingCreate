from __future__ import annotations

from typing import Dict

THEME_NAMES: Dict[str, str] = {
    "dark": "ダーク（標準）",
    "high_contrast": "ハイコントラスト",
    "light": "ライト",
}


def get_stylesheet(theme: str = "dark", font_size: int = 9) -> str:
    fs = max(8, min(14, int(font_size)))

    if theme == "light":
        return f"""
QMainWindow, QWidget {{
    background-color: #f0f2f5;
    color: #1c2026;
    font-family: "Yu Gothic UI", "Meiryo", "Segoe UI", sans-serif;
    font-size: {fs}pt;
}}
QMenuBar {{
    background-color: #e4e7ec;
    color: #1c2026;
    border-bottom: 1px solid #c9cfd8;
}}
QMenuBar::item:selected {{ background-color: #cfd6e0; }}
QMenu {{ background-color: #ffffff; border: 1px solid #c2c8d1; }}
QMenu::item:selected {{ background-color: #2f6ca8; color: #ffffff; }}
QToolBar {{
    background-color: #e8ebef;
    border-bottom: 1px solid #c9cfd8;
    spacing: 4px;
    padding: 3px 6px;
}}
QToolButton {{
    background-color: #ffffff;
    color: #1c2026;
    border: 1px solid #bcc4cf;
    border-radius: 3px;
    padding: 4px 8px;
}}
QToolButton:hover {{ background-color: #e9eff7; border-color: #6b9bd2; }}
QToolButton:checked {{ background-color: #2f6ca8; border-color: #225487; color: #ffffff; }}
QPushButton {{
    background-color: #ffffff;
    color: #1c2026;
    border: 1px solid #bcc4cf;
    border-radius: 3px;
    padding: 4px 10px;
}}
QPushButton:hover {{ background-color: #e9eff7; }}
QPushButton#primaryBtn {{
    background-color: #2f6ca8;
    border-color: #225487;
    color: #ffffff;
    font-weight: bold;
}}
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox, QListWidget, QPlainTextEdit {{
    background-color: #ffffff;
    color: #1c2026;
    border: 1px solid #bcc4cf;
    border-radius: 3px;
    padding: 2px 5px;
}}
QListWidget::item:selected {{ background-color: #2f6ca8; color: #ffffff; }}
QGroupBox {{
    border: 1px solid #c5ccd6;
    border-radius: 4px;
    margin-top: 8px;
    padding-top: 8px;
    font-weight: bold;
    color: #364152;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; }}
QTabWidget::pane {{ border: 1px solid #c5ccd6; background-color: #f0f2f5; }}
QTabBar::tab {{
    background-color: #e1e5eb;
    color: #4a5568;
    padding: 5px 10px;
    border: 1px solid #c5ccd6;
    border-bottom: none;
}}
QTabBar::tab:selected {{
    background-color: #ffffff;
    color: #111827;
    border-top: 2px solid #2f6ca8;
}}
QSplitter::handle {{ background-color: #d1d7e0; }}
QStatusBar {{ background-color: #e4e7ec; color: #364152; border-top: 1px solid #c9cfd8; }}
"""

    if theme == "high_contrast":
        return f"""
QMainWindow, QWidget {{
    background-color: #0b0d10;
    color: #ffffff;
    font-family: "Yu Gothic UI", "Meiryo", "Segoe UI", sans-serif;
    font-size: {fs}pt;
}}
QMenuBar {{ background-color: #000000; color: #ffffff; border-bottom: 1px solid #5c6773; }}
QMenuBar::item:selected {{ background-color: #1f6feb; }}
QMenu {{ background-color: #0b0d10; border: 1px solid #7d8590; }}
QMenu::item:selected {{ background-color: #1f6feb; color: #ffffff; }}
QToolBar {{ background-color: #10141a; border-bottom: 1px solid #5c6773; spacing: 4px; padding: 3px 6px; }}
QToolButton {{
    background-color: #161b22;
    color: #ffffff;
    border: 1px solid #6e7681;
    border-radius: 3px;
    padding: 4px 8px;
}}
QToolButton:hover {{ background-color: #26303d; border-color: #79c0ff; }}
QToolButton:checked {{ background-color: #1f6feb; border-color: #a5d6ff; color: #ffffff; font-weight: bold; }}
QPushButton {{
    background-color: #161b22;
    color: #ffffff;
    border: 1px solid #6e7681;
    border-radius: 3px;
    padding: 4px 10px;
}}
QPushButton:hover {{ background-color: #26303d; }}
QPushButton#primaryBtn {{
    background-color: #1f6feb;
    border-color: #79c0ff;
    color: #ffffff;
    font-weight: bold;
}}
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox, QListWidget, QPlainTextEdit {{
    background-color: #000000;
    color: #ffffff;
    border: 1px solid #6e7681;
    border-radius: 3px;
    padding: 2px 5px;
}}
QListWidget::item:selected {{ background-color: #1f6feb; color: #ffffff; }}
QGroupBox {{
    border: 1px solid #6e7681;
    border-radius: 4px;
    margin-top: 8px;
    padding-top: 8px;
    font-weight: bold;
    color: #79c0ff;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; }}
QTabWidget::pane {{ border: 1px solid #6e7681; background-color: #0b0d10; }}
QTabBar::tab {{
    background-color: #000000;
    color: #c9d1d9;
    padding: 5px 10px;
    border: 1px solid #6e7681;
    border-bottom: none;
}}
QTabBar::tab:selected {{
    background-color: #161b22;
    color: #ffffff;
    border-top: 2px solid #56d364;
}}
QSplitter::handle {{ background-color: #30363d; }}
QStatusBar {{ background-color: #000000; color: #c9d1d9; border-top: 1px solid #5c6773; }}
"""

    # Default Maya-style dark theme
    return f"""
QMainWindow, QWidget {{
    background-color: #25282c;
    color: #d8dee9;
    font-family: "Yu Gothic UI", "Meiryo", "Segoe UI", sans-serif;
    font-size: {fs}pt;
}}
QMenuBar {{
    background-color: #1e2125;
    color: #d8dee9;
    border-bottom: 1px solid #353941;
}}
QMenuBar::item:selected {{ background-color: #353b45; }}
QMenu {{ background-color: #25282c; border: 1px solid #3c414a; }}
QMenu::item:selected {{ background-color: #3a6ea5; }}
QToolBar {{
    background-color: #2b2f35;
    border-bottom: 1px solid #3b4048;
    spacing: 4px;
    padding: 3px 6px;
}}
QToolButton {{
    background-color: #333840;
    color: #dce2ec;
    border: 1px solid #434954;
    border-radius: 3px;
    padding: 4px 8px;
}}
QToolButton:hover {{ background-color: #404752; border-color: #5a6474; }}
QToolButton:checked {{ background-color: #2f659c; border-color: #58a6ff; color: #ffffff; }}
QPushButton {{
    background-color: #353a42;
    color: #e2e8f0;
    border: 1px solid #474e59;
    border-radius: 3px;
    padding: 4px 10px;
}}
QPushButton:hover {{ background-color: #434a54; }}
QPushButton:pressed {{ background-color: #2d5a88; }}
QPushButton#primaryBtn {{
    background-color: #2f6ca8;
    border-color: #4a90d9;
    font-weight: bold;
}}
QPushButton#primaryBtn:hover {{ background-color: #3a7ec2; }}
QLineEdit, QDoubleSpinBox, QSpinBox, QComboBox, QListWidget, QPlainTextEdit {{
    background-color: #1c1f23;
    color: #e2e8f0;
    border: 1px solid #3b414b;
    border-radius: 3px;
    padding: 2px 5px;
}}
QListWidget::item:selected {{ background-color: #2f659c; color: #ffffff; }}
QGroupBox {{
    border: 1px solid #383e47;
    border-radius: 4px;
    margin-top: 8px;
    padding-top: 8px;
    font-weight: bold;
    color: #9fb0c7;
}}
QGroupBox::title {{ subcontrol-origin: margin; left: 8px; padding: 0 4px; }}
QTabWidget::pane {{ border: 1px solid #383e47; background-color: #25282c; }}
QTabBar::tab {{
    background-color: #1e2125;
    color: #9aa3b2;
    padding: 5px 10px;
    border: 1px solid #353941;
    border-bottom: none;
}}
QTabBar::tab:selected {{
    background-color: #2e333a;
    color: #ffffff;
    border-top: 2px solid #4cd964;
}}
QSplitter::handle {{ background-color: #1a1c20; }}
QStatusBar {{ background-color: #1c1f23; color: #8f9aa8; border-top: 1px solid #333840; }}
"""
