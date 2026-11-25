"""墨青 · 剪纸 (ink-teal, paper-cut) semantic tokens for E-Brush Studio, adapted natively to Qt/QSS.

The module keeps the original public API (``PALETTES``, ``style_sheet``,
``apply_theme``) and the two mode keys ``light`` / ``dark`` so existing code and
tests continue to work.  The visual language follows the reference artwork:
ink-teal night, stippled geometry, rice paper and powdered gold (泥金),
with the goat (山羊) and the marten (黄貂) written in sparse ink strokes: ink on
rice paper by day, paper-white strokes like a stone rubbing (拓片) by night.

    dark   夜 · 墨青   ink-teal ground, rice-paper text, gold accent
    light  晓 · 宣纸   rice-paper ground, ink-teal text and accent, gold detail

Desktop controls remain native PySide6; nothing here depends on web tooling.
"""
from __future__ import annotations

PALETTES = {
    "light": {
        "primary": "#1F5F5E", "on_primary": "#FBF8F0", "primary_container": "#D3E4DC",
        "on_primary_container": "#0E3A39", "surface": "#F3EFE4", "surface_low": "#FBF8F0",
        "surface_high": "#E8E2D2", "text": "#1C2F33", "muted": "#5C6C69", "border": "#CDC4AE",
        "outline": "#8C9A93", "error": "#A63A2B", "success": "#1F7350",
        "warning": "#96600A", "on_surface": "#1C2F33",
        # Extended tokens used by the painted scenery and motion layer.
        "gold": "#A9782E", "gold_soft": "#C79B52", "crane": "#FFFFFF", "cinnabar": "#B8432F",
        "ink_deep": "#DDD6C3", "hill_far": "#9DBDB3", "hill_mid": "#6FA097", "hill_near": "#3F7F7A",
        "grain": "#2D6663", "sky_top": "#E9E3D2", "sky_bottom": "#F6F2E8",
        # Paper-cut scenery and props, plus "ink": the brush ink of the two characters.
        "ink": "#1A2427", "paper": "#FFFDF7", "paper_shade": "#E2D8C0", "umber": "#5A3923", "shadow": "#4A4231",
        "seed": "#B8862F",
    },
    "dark": {
        "primary": "#D9B26F", "on_primary": "#1D1707", "primary_container": "#3D3A29",
        "on_primary_container": "#F2DDAE", "surface": "#101E22", "surface_low": "#16282D",
        "surface_high": "#20383E", "text": "#ECE8DD", "muted": "#9BB0AB", "border": "#2B464B",
        "outline": "#5C7B79", "error": "#EE8E7B", "success": "#8FD3B1",
        "warning": "#EDA765", "on_surface": "#ECE8DD",
        "gold": "#D9B26F", "gold_soft": "#B98F4E", "crane": "#F4F2EC", "cinnabar": "#D0553F",
        "ink_deep": "#0A1417", "hill_far": "#17393D", "hill_mid": "#1C4F50", "hill_near": "#1F6663",
        "grain": "#BFD9CF", "sky_top": "#0B1518", "sky_bottom": "#14272C",
        "ink": "#F1E8D4", "paper": "#F1E8D4", "paper_shade": "#C9BC9F", "umber": "#5C3A24", "shadow": "#020708",
        "seed": "#EBC77F",
    },
}

MODE_NAMES = {"dark": "夜 · 墨青", "light": "晓 · 宣纸"}

UI_FONT = "'Microsoft YaHei UI','PingFang SC','Noto Sans CJK SC','Source Han Sans SC','Segoe UI'"
SERIF_FAMILIES = ("Georgia", "Source Han Serif SC", "Noto Serif CJK SC", "Songti SC",
                  "STZhongsong", "SimSun", "Noto Sans CJK SC")
SERIF_FONT = ",".join(f"'{name}'" for name in SERIF_FAMILIES)


def _rgba(hex_color, alpha):
    h = hex_color.lstrip("#")
    return f"rgba({int(h[0:2], 16)}, {int(h[2:4], 16)}, {int(h[4:6], 16)}, {alpha})"


def style_sheet(mode="light"):
    c = PALETTES[mode]
    card = _rgba(c["surface_low"], 236)      # tiles let a breath of the stippled ground through
    field = _rgba(c["surface"], 200) if mode == "dark" else _rgba(c["surface_low"], 255)
    hair = _rgba(c["gold"], 110)
    return f"""
    QWidget {{ color: {c['text']}; font-family: {UI_FONT}; }}
    QMainWindow, QDialog, QMenu {{ background-color: {c['surface']}; }}
    QLabel {{ background-color: transparent; }}
    QLabel#studio_brand {{ font-family: {SERIF_FONT}; font-size: 21px; font-weight: 700;
                           color: {c['text']}; letter-spacing: 3px; }}
    QLabel#studio_subtitle {{ color: {c['gold']}; font-size: 11px; letter-spacing: 2px; }}
    QLabel#studio_caption, QLabel#caption {{ color: {c['muted']}; font-size: 11px; }}
    QLabel#section_heading {{ font-family: {SERIF_FONT}; font-size: 18px; font-weight: 700; }}
    QLabel#metric_value {{ font-family: {SERIF_FONT}; font-size: 25px; font-weight: 700; color: {c['primary']}; }}
    QLabel#quality_good {{ color: {c['success']}; font-weight: 700; }}
    QLabel#quality_warning {{ color: {c['warning']}; font-weight: 700; }}
    QLabel#quality_waiting {{ color: {c['muted']}; font-weight: 700; }}
    QWidget#studio_header {{ background: transparent; border: none; }}
    QWidget#studio_navigation {{ background: transparent; border: none;
                                 border-bottom: 1px solid {c['border']}; }}
    QWidget#metric_card {{ background: {field}; border: 1px solid {c['border']};
                           border-top: 1px solid {hair}; border-radius: 4px; }}
    QWidget#metric_card QLabel {{ background: transparent; }}
    QGroupBox {{ background: {card}; border: 1px solid {c['border']};
                 border-radius: 6px; margin-top: 13px; padding-top: 9px; font-weight: 600; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 12px; padding: 1px 8px;
                        color: {c['gold']}; letter-spacing: 1px; }}
    QFrame {{ border: 0px; }}

    QPushButton, QToolButton {{ background: {_rgba(c['surface_high'], 215)}; color: {c['text']};
        padding: 7px 13px; border: 1px solid {c['border']}; border-radius: 4px; font-weight: 600; }}
    QPushButton:hover, QToolButton:hover {{ border-color: {c['primary']};
        background: {c['primary_container']}; color: {c['on_primary_container']}; }}
    QPushButton:pressed, QToolButton:pressed, QToolButton:checked {{
        background: {c['primary_container']}; color: {c['on_primary_container']}; border-color: {c['primary']}; }}
    QPushButton:focus, QToolButton:focus {{ border-color: {c['primary']}; }}
    QPushButton:disabled, QToolButton:disabled {{ color: {c['muted']}; border-color: {c['border']};
        background: {_rgba(c['surface_high'], 110)}; }}
    QPushButton#primary_action {{ background: {c['primary']}; color: {c['on_primary']}; border: none; }}
    QPushButton#primary_action:hover {{ background: {c['primary_container']}; color: {c['on_primary_container']}; }}

    QWidget#studio_navigation QToolButton {{ background: transparent; border: none; border-radius: 0px;
        padding: 6px 15px 9px 15px; color: {c['muted']}; font-family: {SERIF_FONT};
        font-size: 15px; font-weight: 600; }}
    QWidget#studio_navigation QToolButton:hover {{ background: transparent; color: {c['text']}; }}
    QWidget#studio_navigation QToolButton:checked {{ background: transparent; color: {c['primary']}; }}
    QWidget#studio_header QPushButton, QWidget#studio_header QToolButton {{
        background: {_rgba(c['surface'], 150)}; border: 1px solid {_rgba(c['gold'], 120)};
        border-radius: 15px; padding: 6px 15px; }}
    QWidget#studio_header QPushButton:hover, QWidget#studio_header QToolButton:hover {{
        background: {_rgba(c['gold'], 60)}; border-color: {c['gold']}; color: {c['text']}; }}
    QWidget#studio_header QToolButton:checked {{ background: {_rgba(c['gold'], 45)}; color: {c['text']}; }}

    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit, QListWidget, QTextBrowser {{
        background: {field}; color: {c['text']}; border: 1px solid {c['border']};
        border-radius: 4px; padding: 5px 8px; selection-background-color: {c['primary']};
        selection-color: {c['on_primary']}; }}
    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus,
    QPlainTextEdit:focus, QTextEdit:focus {{ border-color: {c['primary']}; }}
    QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{
        background: transparent; border: none; width: 16px; }}
    QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover,
    QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {{ background: {c['primary_container']}; }}
    QComboBox::drop-down {{ border: none; width: 22px; }}
    QComboBox QAbstractItemView {{ background: {c['surface_low']}; color: {c['text']};
        border: 1px solid {c['border']}; selection-background-color: {c['primary_container']};
        selection-color: {c['on_primary_container']}; outline: 0; }}
    QCheckBox, QRadioButton {{ background: transparent; spacing: 7px; }}

    QDockWidget {{ color: {c['text']}; font-weight: 600; }}
    QDockWidget::title {{ background: {_rgba(c['surface_high'], 170)}; padding: 8px 10px;
                          border-bottom: 1px solid {hair}; }}
    QScrollArea, QScrollArea > QWidget > QWidget {{ border: none; background: transparent; }}
    QTabWidget::pane {{ border: 1px solid {c['border']}; border-radius: 6px; }}
    QTabBar::tab {{ padding: 7px 14px; background: transparent; border: 0;
                     border-bottom: 2px solid transparent; color: {c['muted']}; margin-right: 3px; }}
    QTabBar::tab:hover {{ color: {c['text']}; }}
    QTabBar::tab:selected {{ color: {c['primary']}; border-bottom: 2px solid {c['primary']}; }}
    QProgressBar {{ background: {c['surface_high']}; color: {c['text']}; border: none;
                    border-radius: 3px; height: 8px; text-align: center; }}
    QProgressBar::chunk {{ background: {c['primary']}; border-radius: 3px; }}
    QScrollBar:vertical {{ width: 9px; background: transparent; margin: 1px; }}
    QScrollBar::handle:vertical {{ background: {_rgba(c['outline'], 150)}; border-radius: 3px; min-height: 24px; }}
    QScrollBar:horizontal {{ height: 9px; background: transparent; margin: 1px; }}
    QScrollBar::handle:horizontal {{ background: {_rgba(c['outline'], 150)}; border-radius: 3px; min-width: 24px; }}
    QScrollBar::handle:hover {{ background: {c['primary']}; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ width: 0px; height: 0px; }}
    QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}
    QSlider::groove:horizontal {{ height: 2px; background: {c['border']}; }}
    QSlider::sub-page:horizontal {{ height: 2px; background: {c['primary']}; }}
    QSlider::handle:horizontal {{ background: {c['primary']}; border: 2px solid {c['surface_low']};
                                   border-radius: 8px; width: 12px; height: 12px; margin: -7px 0px; }}
    QSlider::handle:horizontal:hover {{ background: {c['text']}; }}
    QMenuBar {{ background: transparent; color: {c['muted']}; }}
    QMenuBar::item {{ background: transparent; padding: 4px 9px; }}
    QMenuBar::item:selected {{ color: {c['primary']}; }}
    QMenu {{ border: 1px solid {c['border']}; padding: 4px; }}
    QMenu::item {{ padding: 6px 20px; border-radius: 3px; }}
    QMenu::item:selected {{ background: {c['primary_container']}; color: {c['on_primary_container']}; }}
    QToolTip {{ background: {c['surface_high']}; color: {c['text']}; border: 1px solid {c['gold']};
                padding: 5px 8px; }}
    QStatusBar {{ background: transparent; color: {c['muted']}; border-top: 1px solid {c['border']}; }}
    QSplitter::handle, QMainWindow::separator {{ background: transparent; width: 5px; height: 5px; }}
    QMainWindow::separator:hover {{ background: {hair}; }}
    """


def apply_theme(app, mode):
    from PySide6 import QtGui
    if mode not in PALETTES:
        raise ValueError(mode)
    c = PALETTES[mode]
    pal = QtGui.QPalette()
    roles = (
        (QtGui.QPalette.Window, "surface"), (QtGui.QPalette.WindowText, "text"),
        (QtGui.QPalette.Base, "surface_low"), (QtGui.QPalette.AlternateBase, "surface_high"),
        (QtGui.QPalette.Text, "text"), (QtGui.QPalette.Button, "surface_high"),
        (QtGui.QPalette.ButtonText, "text"), (QtGui.QPalette.Highlight, "primary"),
        (QtGui.QPalette.HighlightedText, "on_primary"),
        (QtGui.QPalette.ToolTipBase, "surface_high"), (QtGui.QPalette.ToolTipText, "text"),
        (QtGui.QPalette.PlaceholderText, "muted"), (QtGui.QPalette.Link, "primary"),
    )
    for role, key in roles:
        pal.setColor(role, QtGui.QColor(c[key]))
    pal.setColor(QtGui.QPalette.Disabled, QtGui.QPalette.Text, QtGui.QColor(c["muted"]))
    pal.setColor(QtGui.QPalette.Disabled, QtGui.QPalette.ButtonText, QtGui.QColor(c["muted"]))
    app.setPalette(pal)
    app.setStyleSheet(style_sheet(mode))
