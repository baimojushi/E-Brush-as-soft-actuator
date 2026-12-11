"""Qt style sheets for the shell, built from design tokens (plain strings, no Qt).

Order applied by the shell: ``base`` (generic widgets, used when no module brings
its own) -> each module's ``style_sheet`` -> ``components`` (shell pieces, last so
they win ties).  Selectors that sit inside E-Brush's header carry two ids so they
outrank its ``QWidget#studio_header QToolButton`` rules.
"""
from __future__ import annotations

from .tokens import rgba

SERIF = "'Georgia','Source Han Serif SC','Noto Serif CJK SC','Songti SC','STZhongsong','SimSun'"
SANS = "'Microsoft YaHei UI','PingFang SC','Noto Sans CJK SC','Source Han Sans SC','Segoe UI'"
BARS = ("#studio_header", "#shell_topbar")


def _in_bar(selector):
    return ", ".join(f"{bar} {selector}" for bar in BARS)


def base(t):
    return f"""
    QWidget {{ color: {t['text']}; font-family: {SANS}; }}
    QMainWindow, QDialog, QMenu {{ background-color: {t['surface']}; }}
    QLabel {{ background-color: transparent; }}
    QPushButton, QToolButton {{ background: {rgba(t['surface_high'], .85)}; color: {t['text']};
        padding: 7px 13px; border: 1px solid {t['border']}; border-radius: 6px; font-weight: 600; }}
    QPushButton:hover, QToolButton:hover {{ border-color: {t['primary']}; background: {t['primary_container']};
        color: {t['on_primary_container']}; }}
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit, QTextEdit {{
        background: {t['surface_low']}; border: 1px solid {t['border']}; border-radius: 5px; padding: 5px 8px; }}
    QToolTip {{ background: {t['surface_high']}; color: {t['text']}; border: 1px solid {t['gold']}; padding: 5px 8px; }}
    """


def components(t):
    card = t["card"]          # opaque: nothing behind the home page may show through a card
    hair = rgba(t["gold"], .45)
    border = rgba(t["border"], .85)
    return f"""
    /* ---- top bar ---- */
    QWidget#shell_brand_block, QWidget#shell_controls {{ background: transparent; }}
    QWidget#shell_topbar {{ background: {rgba(t['surface_low'], .92)}; border: 1px solid {border};
        border-top: 1px solid {hair}; border-radius: 6px; }}
    QLabel#shell_brand {{ font-family: {SERIF}; font-size: 19px; font-weight: 700; letter-spacing: 3px;
        color: {t['text']}; }}
    QLabel#shell_brand_sub {{ color: {t['gold']}; font-size: 11px; letter-spacing: 2px; }}
    {_in_bar("QToolButton#shell_tab")} {{ background: transparent; border: none; border-radius: 0px;
        padding: 8px 12px 12px 10px; color: {t['muted']}; font-size: 14px; font-weight: 600; }}
    {_in_bar("QToolButton#shell_tab:hover")} {{ background: transparent; color: {t['text']}; }}
    {_in_bar("QToolButton#shell_tab:checked")} {{ background: transparent; color: {t['primary']}; }}
    {_in_bar("QToolButton#shell_icon")} {{ background: {rgba(t['surface'], .6)}; border: 1px solid {hair};
        border-radius: 17px; padding: 7px; }}
    {_in_bar("QToolButton#shell_icon:hover")} {{ background: {rgba(t['gold'], .22)}; border-color: {t['gold']}; }}
    QToolButton#shell_icon::menu-indicator {{ image: none; width: 0px; }}
    {_in_bar("QPushButton#pill_primary")}, QPushButton#pill_primary {{ background: {t['primary']};
        color: {t['on_primary']}; border: none; border-radius: 17px; padding: 8px 18px 8px 14px; font-weight: 700; }}
    {_in_bar("QPushButton#pill_primary:hover")}, QPushButton#pill_primary:hover {{
        background: {t['primary_container']}; color: {t['on_primary_container']}; }}
    QPushButton#pill_secondary {{ background: transparent; color: {t['text']}; border: 1px solid {t['border']};
        border-radius: 17px; padding: 8px 16px; font-weight: 600; }}
    QPushButton#pill_secondary:hover {{ border-color: {t['primary']}; color: {t['primary']}; background: transparent; }}

    /* ---- 收纳栏 ---- */
    QFrame#side_panel {{ background: {rgba(t['surface_low'], .90)}; border: 1px solid {border};
        border-top: 1px solid {hair}; border-radius: 8px; }}
    QWidget#side_panel_head {{ background: transparent; border-bottom: 1px solid {rgba(t['border'], .7)}; }}
    QLabel#side_panel_title {{ font-family: {SERIF}; font-size: 15px; font-weight: 700; letter-spacing: 1px; }}
    QScrollArea#side_scroll, QScrollArea#side_scroll > QWidget, QWidget#side_panel_content,
    QWidget#side_rail, QWidget#side_section_body {{ background: transparent; border: none; }}
    QFrame#side_section {{ background: transparent; border: none; border-bottom: 1px solid {rgba(t['border'], .55)}; }}
    QPushButton#side_section_header {{ background: transparent; border: none; border-radius: 0px; padding: 0px; }}
    QPushButton#side_section_header:hover, QPushButton#side_section_header:focus {{ background: transparent; }}
    QLabel#side_section_title {{ font-size: 13px; font-weight: 700; color: {t['text']}; }}
    QLabel#side_badge {{ border-radius: 9px; padding: 1px 8px; font-size: 11px; font-weight: 600;
        background: {t['surface_high']}; color: {t['muted']}; }}
    QLabel#side_badge[level="good"] {{ background: {rgba(t['success'], .14)}; color: {t['success']}; }}
    QLabel#side_badge[level="warning"] {{ background: {rgba(t['warning'], .16)}; color: {t['warning']}; }}
    QLabel#side_badge[level="error"] {{ background: {rgba(t['error'], .14)}; color: {t['error']}; }}
    QWidget#side_footer {{ background: {rgba(t['surface_high'], .55)}; border-top: 1px solid {rgba(t['border'], .7)};
        border-bottom-left-radius: 8px; border-bottom-right-radius: 8px; }}
    QToolButton#side_rail_button, QToolButton#side_icon_button {{ background: transparent; border: none;
        border-radius: 8px; padding: 7px; }}
    QToolButton#side_rail_button:hover {{ background: transparent; }}
    QToolButton#side_icon_button:hover {{ background: {rgba(t['primary_container'], .7)}; }}
    QFrame#side_rail_sep {{ background: {rgba(t['border'], .8)}; border: none; }}
    QWidget#side_grip {{ background: transparent; }}
    QWidget#side_grip:hover {{ background: {rgba(t['gold'], .35)}; }}
    QGroupBox[flat="true"] {{ border: none; background: transparent; margin-top: 0px; padding: 0px; }}

    /* ---- workbench toolbars inside module pages ---- */
    QToolButton#workspace_mode_button, QToolButton#workspace_icon_button, QPushButton#workspace_icon_button {{
        background: transparent; border: 1px solid transparent; border-radius: 8px; padding: 5px; }}
    QToolButton#workspace_mode_button:hover, QToolButton#workspace_icon_button:hover,
    QPushButton#workspace_icon_button:hover {{ background: {rgba(t['primary_container'], .6)}; }}
    QToolButton#workspace_mode_button:checked {{ background: {rgba(t['primary_container'], .9)};
        border-color: {rgba(t['primary'], .5)}; }}
    QToolButton#workspace_views_button {{ background: transparent; border: 1px solid {t['border']};
        border-radius: 15px; padding: 5px 12px; }}
    QToolButton#workspace_views_button::menu-indicator {{ image: none; width: 0px; }}

    /* ---- home ---- */
    QScrollArea#home_scroll, QScrollArea#home_scroll > QWidget, QWidget#home_canvas {{ background: transparent;
        border: none; }}
    QPushButton#stat_card {{ background: {card}; border: 1px solid {border}; border-top: 1px solid {hair};
        border-radius: 14px; padding: 0px; }}
    QPushButton#stat_card:hover {{ border-color: {rgba(t['primary'], .45)}; }}
    QLabel#stat_icon, QLabel#module_icon {{ background: {t['tile_bg']}; border-radius: 10px; }}
    QLabel#stat_tag {{ background: {t['tag_bg']}; color: {t['muted']}; border-radius: 10px; padding: 2px 10px;
        font-size: 11px; font-weight: 700; }}
    QLabel#stat_title {{ font-size: 15px; font-weight: 700; color: {t['text']}; }}
    QLabel#stat_value {{ font-family: {SERIF}; font-size: 42px; font-weight: 700; color: {t['text']}; }}
    QLabel#stat_unit {{ font-size: 14px; font-weight: 600; color: {t['muted']}; padding-bottom: 8px; }}
    QToolButton#stat_link {{ background: transparent; border: none; color: {t['muted']}; font-size: 13px;
        font-weight: 600; padding: 2px 0px; }}
    QToolButton#stat_link:hover {{ color: {t['primary']}; background: transparent; }}
    QLabel#device_title {{ font-family: {SERIF}; font-size: 20px; font-weight: 700; color: {t['text']}; }}
    QLabel#device_desc {{ font-size: 13px; color: {t['muted']}; }}
    QLabel#device_chip {{ background: {rgba(t['surface_high'], .85)}; border: 1px solid {rgba(t['border'], .7)};
        border-radius: 11px; padding: 3px 10px; font-size: 12px; }}
    QLabel#device_chip[level="good"] {{ color: {t['success']}; }}
    QLabel#device_chip[level="warning"] {{ color: {t['warning']}; }}
    QLabel#device_chip[level="error"] {{ color: {t['error']}; }}
    QLabel#hub_section_title {{ font-family: {SERIF}; font-size: 16px; font-weight: 700; letter-spacing: 1px; }}
    QPushButton#module_tile {{ background: {t['card']}; border: 1px solid {rgba(t['border'], .8)};
        border-radius: 11px; padding: 0px; }}
    QPushButton#module_tile:hover {{ border-color: {rgba(t['primary'], .45)}; }}
    QLabel#module_title {{ font-size: 14px; font-weight: 700; color: {t['text']}; }}
    QLabel#module_desc {{ font-size: 12px; color: {t['muted']}; }}

    /* ---- status line, toast, placeholders ---- */
    QStatusBar#shell_status {{ background: transparent; color: {t['muted']}; border-top: 1px solid {t['border']}; }}
    QLabel#status_idle {{ color: {t['muted']}; padding: 0px 6px; }}
    QLabel#status_chip {{ border-radius: 9px; padding: 1px 9px; margin: 2px 3px; font-size: 11px;
        background: {rgba(t['surface_high'], .8)}; color: {t['muted']}; }}
    QLabel#status_chip[level="good"] {{ color: {t['success']}; }}
    QLabel#status_chip[level="warning"] {{ color: {t['warning']}; }}
    QLabel#status_chip[level="error"] {{ color: {t['error']}; }}
    QFrame#shell_toast {{ background: {t['toast_bg']}; border-radius: 12px; border: 1px solid {hair}; }}
    QLabel#toast_text {{ color: {t['toast_ink']}; font-weight: 600; }}
    QPushButton#toast_action {{ background: {t['hero_gold']}; color: #1D1707; border: none; border-radius: 13px;
        padding: 5px 14px; font-weight: 700; }}
    QToolButton#toast_close {{ background: transparent; border: none; padding: 4px; }}
    QFrame#module_placeholder {{ background: {card}; border: 1px solid {border}; border-top: 1px solid {hair};
        border-radius: 14px; }}
    QLabel#placeholder_title {{ font-family: {SERIF}; font-size: 20px; font-weight: 700; }}
    QLabel#placeholder_text {{ color: {t['muted']}; font-size: 13px; }}
    """
