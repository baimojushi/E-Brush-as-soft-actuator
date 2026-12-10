"""Line icons for the workbench, kept as SVG source (no Qt needed).

Every icon sits on a 24 x 24 grid with round 1.75 strokes, in the spirit of the
Bambu Studio sidebar glyphs, and uses only the SVG Tiny 1.2 subset that QtSvg
renders: path, circle, ellipse, rect and g with presentation attributes.
``svg(name, color)`` returns a whole document; ``group(...)`` returns a placed
<g> for embedding into larger pictures (see art.py).
"""
from __future__ import annotations

STROKE = 1.75
_DOT = 'fill="currentColor" stroke="none"'

_ICONS = {
    "home": '<path d="M4 10.6 12 4.4l8 6.2"/><path d="M6.2 9.2v10.3h11.6V9.2"/><path d="M10.1 19.5v-4.8h3.8v4.8"/>',
    "brush": ('<path d="M20.4 3.6 12.6 11.4"/><path d="M11.4 10.3 13.7 12.6 11.9 14.4 9.6 12.1Z"/>'
              '<path d="M9.6 12.1C7.3 12.9 6 14.6 5.4 16.6 5 18 4.4 19.2 3.6 20.4 4.9 20.1 6.3 19.6 7.5 18.9 '
              '9.6 17.7 11.2 16.2 11.9 14.4"/><path d="M8.2 15.6C7.4 16.6 6.8 17.6 6.3 18.6"/>'),
    "camera": ('<rect x="3" y="6.6" width="18" height="12.8" rx="2.6"/><path d="M8.6 6.6 9.9 4.2h4.2l1.3 2.4"/>'
               f'<circle cx="12" cy="13" r="3.5"/><circle cx="17.4" cy="9.6" r=".8" {_DOT}/>'),
    "target": ('<circle cx="12" cy="12" r="7"/><circle cx="12" cy="12" r="2.4"/>'
               '<path d="M12 2.6v3.2M12 18.2v3.2M2.6 12h3.2M18.2 12h3.2"/>'),
    "pulse": '<path d="M2.6 12.6h4.1l2.2-5.6 4.3 11.1 2.4-6.3h5.8"/>',
    "flow": ('<rect x="3" y="3.8" width="6.6" height="5" rx="1.4"/><rect x="14.4" y="9.5" width="6.6" height="5" rx="1.4"/>'
             '<rect x="3" y="15.2" width="6.6" height="5" rx="1.4"/>'
             '<path d="M9.6 6.3h1.9c1.1 0 1.9.8 1.9 1.9V12h1"/><path d="M9.6 17.7h1.9c1.1 0 1.9-.8 1.9-1.9V12"/>'),
    "handoff": ('<path d="M13.6 4.4h6v6"/><path d="M19.6 4.4 11.2 12.8"/>'
                '<path d="M17.6 13.6v4.1c0 1-.8 1.8-1.8 1.8H6.3c-1 0-1.8-.8-1.8-1.8V8.2c0-1 .8-1.8 1.8-1.8h4.2"/>'),
    "reservoir": ('<circle cx="12" cy="12" r="5.7"/><path d="M2.6 12h3.7M17.7 12h3.2"/><path d="M19.2 10.1 21.1 12l-1.9 1.9"/>'
                  f'<circle cx="10.1" cy="10.4" r=".95" {_DOT}/><circle cx="13.7" cy="10.9" r=".95" {_DOT}/>'
                  f'<circle cx="11.2" cy="13.9" r=".95" {_DOT}/><circle cx="14.1" cy="14.2" r=".7" {_DOT}/>'),
    "lab": (f'<circle cx="6.6" cy="12" r="1.7" {_DOT}/><path d="M10.2 8.6c1.9 1.9 1.9 4.9 0 6.8"/>'
            '<path d="M13.4 6c3.3 3.3 3.3 8.7 0 12"/><path d="M16.6 3.4c4.8 4.8 4.8 12.4 0 17.2"/>'),
    "evaluate": ('<path d="M3.5 19.6h17"/><path d="M4.5 15.6 8.1 11.8l3 2.4 3.8-5"/>'
                 f'<path d="M14.9 9.2 20 6.4" stroke-dasharray="1.6 2.1"/><circle cx="14.9" cy="9.2" r="1.15" {_DOT}/>'),
    "database": ('<ellipse cx="12" cy="6" rx="7" ry="2.8"/><path d="M5 6v12c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V6"/>'
                 '<path d="M5 12c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8"/>'),
    "cube": '<path d="M12 3.2 19.6 7.4v9.2L12 20.8l-7.6-4.2V7.4Z"/><path d="M4.4 7.4 12 11.6l7.6-4.2M12 11.6v9.2"/>',
    "search": '<circle cx="10.7" cy="10.7" r="6.2"/><path d="M15.3 15.3 20.5 20.5"/>',
    "bluetooth": '<path d="M7 7.4 17 16.6 12 21.2V2.8l5 4.6L7 16.6"/>',
    "wifi": ('<path d="M2.8 9.2c5.1-5 13.3-5 18.4 0"/><path d="M5.9 12.5c3.4-3.3 8.8-3.3 12.2 0"/>'
             f'<path d="M9 15.8c1.7-1.6 4.3-1.6 6 0"/><circle cx="12" cy="19.1" r="1.1" {_DOT}/>'),
    "usb": ('<path d="M12 18.4V4.6"/><path d="M9.6 7 12 3.8 14.4 7"/><path d="M12 15.4 7.6 13V10.6"/>'
            '<path d="M12 13.4l4.4-2.3V9"/><circle cx="7.6" cy="9.4" r="1.2"/>'
            '<rect x="15.4" y="7" width="2" height="2" rx=".3"/><circle cx="12" cy="19.9" r="1.4"/>'),
    "magnet": '<path d="M6 3.6v8.4c0 3.3 2.7 6 6 6s6-2.7 6-6V3.6h-3.6v8.4c0 1.3-1.1 2.4-2.4 2.4s-2.4-1.1-2.4-2.4V3.6Z"/><path d="M6 7.4h3.6M14.4 7.4H18"/>',
    "gyro": '<circle cx="12" cy="12" r="8.2"/><ellipse cx="12" cy="12" rx="8.2" ry="3.3"/><path d="M12 3.8v16.4"/>',
    "mask": ('<path d="M8.3 18.9C5.1 17.6 3.6 14 4.8 10.8c1.3-3.5 5.1-5.3 8.6-4.3 2.6.8 3.5 2.9 5.4 3.8 1.9.9 2.4 3.2 1 '
             '4.9-1.9 2.4-5.2 3.7-8.6 3.9" stroke-dasharray="2.4 2"/><path d="M18.4 2.8v3.6M16.6 4.6h3.6"/>'),
    "layers": '<path d="M12 3.6 20.5 8 12 12.4 3.5 8Z"/><path d="M3.5 12.2 12 16.6l8.5-4.4"/><path d="M3.5 16.2 12 20.6l8.5-4.4"/>',
    "axes": ('<path d="M5.2 18.8V4.6"/><path d="M5.2 18.8h14.2"/><path d="M5.2 18.8 13.6 12.4"/>'
             '<path d="M3.4 6.4 5.2 4.6 7 6.4"/><path d="M17.6 17 19.4 18.8 17.6 20.6"/>'),
    "terminal": '<rect x="3" y="4.6" width="18" height="14.8" rx="2.2"/><path d="M7 9.6l3 2.4-3 2.4M12.6 14.8h4.4"/>',
    "chevron-down": '<path d="M6.6 9.4 12 14.8 17.4 9.4"/>',
    "chevron-right": '<path d="M9.4 6.6 14.8 12 9.4 17.4"/>',
    "chevron-left": '<path d="M14.6 6.6 9.2 12 14.6 17.4"/>',
    "panel-close": '<rect x="3.4" y="4.4" width="17.2" height="15.2" rx="2.2"/><path d="M9.4 4.4v15.2"/><path d="M15.6 9.8 13.4 12l2.2 2.2"/>',
    "panel-open": '<rect x="3.4" y="4.4" width="17.2" height="15.2" rx="2.2"/><path d="M9.4 4.4v15.2"/><path d="M13.6 9.8 15.8 12l-2.2 2.2"/>',
    "grid": ('<rect x="3.6" y="3.6" width="7.1" height="7.1" rx="1.5"/><rect x="13.3" y="3.6" width="7.1" height="7.1" rx="1.5"/>'
             '<rect x="3.6" y="13.3" width="7.1" height="7.1" rx="1.5"/><rect x="13.3" y="13.3" width="7.1" height="7.1" rx="1.5"/>'),
    "columns": '<rect x="3.6" y="3.6" width="7.1" height="16.8" rx="1.5"/><rect x="13.3" y="3.6" width="7.1" height="16.8" rx="1.5"/>',
    "rows": '<rect x="3.6" y="3.6" width="16.8" height="7.1" rx="1.5"/><rect x="3.6" y="13.3" width="16.8" height="7.1" rx="1.5"/>',
    "tabs": ('<path d="M3.6 18V6c0-.8.7-1.5 1.5-1.5h4.6l1.8 2.6h7.4c.8 0 1.5.7 1.5 1.5V18c0 .8-.7 1.5-1.5 1.5H5.1'
             'c-.8 0-1.5-.7-1.5-1.5Z"/><path d="M3.6 9.6h16.8"/>'),
    "eye": '<path d="M2.6 12S6 5.6 12 5.6 21.4 12 21.4 12 18 18.4 12 18.4 2.6 12 2.6 12Z"/><circle cx="12" cy="12" r="2.8"/>',
    "reset": '<path d="M4.6 12c0 4.1 3.3 7.4 7.4 7.4s7.4-3.3 7.4-7.4S16.1 4.6 12 4.6c-2 0-3.9.8-5.2 2.2"/><path d="M4.6 4.4v4.2h4.2"/>',
    "sun": ('<circle cx="12" cy="12" r="4"/><path d="M12 2.6v2.2M12 19.2v2.2M2.6 12h2.2M19.2 12h2.2'
            'M5.4 5.4 7 7M17 17l1.6 1.6M5.4 18.6 7 17M17 7l1.6-1.6"/>'),
    "moon": '<path d="M19.4 14.7c-4.2 1.4-8.7-.9-10.1-5.1-.5-1.6-.5-3.4 0-5-4 1.3-6.2 5.7-4.8 9.7 1.3 4 5.7 6.2 9.7 4.8 2.4-.8 4.3-2.6 5.2-4.4Z"/>',
    "wave": '<path d="M2.6 12c1.6-3.1 3.1-3.1 4.7 0s3.1 3.1 4.7 0 3.1-3.1 4.7 0 3.1 3.1 4.7 0"/>',
    "wave-off": '<path d="M2.6 12c1.6-3.1 3.1-3.1 4.7 0s3.1 3.1 4.7 0 3.1-3.1 4.7 0 3.1 3.1 4.7 0"/><path d="M4.4 4.4 19.6 19.6"/>',
    "help": (f'<circle cx="12" cy="12" r="8.8"/><path d="M9.6 9.6c0-1.4 1.1-2.5 2.5-2.5s2.5 1.1 2.5 2.5c0 1-.6 1.9-1.5 2.3'
             f'-.6.3-1 .8-1 1.5v.6"/><circle cx="12" cy="16.9" r=".95" {_DOT}/>'),
    "book": '<path d="M12 6.4C10.4 5 8.2 4.4 4.6 4.6v14c3.6-.2 5.8.4 7.4 1.8 1.6-1.4 3.8-2 7.4-1.8v-14c-3.6-.2-5.8.4-7.4 1.8Z"/><path d="M12 6.4v14"/>',
    "play": f'<path d="M8.2 5.6v12.8l10.2-6.4Z" {_DOT}/>',
    "stop": f'<rect x="6.4" y="6.4" width="11.2" height="11.2" rx="1.8" {_DOT}/>',
    "folder": '<path d="M3.6 7.4c0-.8.7-1.5 1.5-1.5h4.1l2 2.2h7.7c.8 0 1.5.7 1.5 1.5v8.4c0 .8-.7 1.5-1.5 1.5H5.1c-.8 0-1.5-.7-1.5-1.5Z"/>',
    "import": '<path d="M12 3.6v11"/><path d="M7.8 10.6 12 14.8l4.2-4.2"/><path d="M4 15.6v2.9c0 .8.7 1.5 1.5 1.5h13c.8 0 1.5-.7 1.5-1.5v-2.9"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "arrow-right": '<path d="M4.8 12h14"/><path d="M13 6.2 18.8 12 13 17.8"/>',
    "check": '<path d="M5 12.6 9.4 17 19 7.4"/>',
    "alert": f'<path d="M12 4.2 21 19.6H3Z"/><path d="M12 10v4.2"/><circle cx="12" cy="17" r=".95" {_DOT}/>',
    "info": f'<circle cx="12" cy="12" r="8.8"/><path d="M12 11v5.4"/><circle cx="12" cy="7.9" r=".95" {_DOT}/>',
    "clipboard": '<rect x="4.6" y="4.4" width="14.8" height="16.2" rx="2"/><path d="M9 4.4V3h6v1.4"/><path d="M8.4 10h7.2M8.4 13.5h7.2M8.4 17h4.2"/>',
    "sliders": ('<path d="M4 7h8.6M16.6 7H20M4 12h2.8M10.8 12H20M4 17h10.6M18.6 17H20"/>'
                '<circle cx="14.6" cy="7" r="2"/><circle cx="8.8" cy="12" r="2"/><circle cx="16.6" cy="17" r="2"/>'),
    "record": f'<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.5" {_DOT}/>',
    "spark": f'<path d="M12 3c.6 4.4 1.6 5.4 6 6-4.4.6-5.4 1.6-6 6-.6-4.4-1.6-5.4-6-6 4.4-.6 5.4-1.6 6-6Z" {_DOT}/>',
    "power": '<path d="M12 3.6v8"/><path d="M7.2 6.3C4 9 3.6 13.7 6.3 16.9s7.4 3.6 10.6.9 3.6-7.4.9-10.6c-.3-.3-.5-.6-.8-.9"/>',
    "pose": ('<path d="M12 3.4v10.2"/><path d="M10.3 13.6h3.4L12 19.2Z"/>'
             '<path d="M4.6 11.6c0 1.9 3.3 3.5 7.4 3.5s7.4-1.6 7.4-3.5" stroke-dasharray="2 2"/><path d="M17.2 10.2 19.4 11.6 18.2 13.9"/>'),
    "copy": '<rect x="8.4" y="8.4" width="11.6" height="11.6" rx="2"/><path d="M15.6 8.4V5.6c0-.9-.7-1.6-1.6-1.6H5.6c-.9 0-1.6.7-1.6 1.6V14c0 .9.7 1.6 1.6 1.6h2.8"/>',
    "close": '<path d="M6.4 6.4 17.6 17.6M17.6 6.4 6.4 17.6"/>',
    "window": '<rect x="3.4" y="4.6" width="17.2" height="14.8" rx="2.2"/><path d="M3.4 8.6h17.2"/><path d="M13.6 12.6h4M15.6 10.6v4"/>',
    "dot": f'<circle cx="12" cy="12" r="3" {_DOT}/>',
}

ALIASES = {
    "train": "reservoir", "calibrate": "target", "diagnostics": "pulse", "workflow": "flow",
    "scan": "search", "sam": "mask", "depth": "layers", "mapping": "axes", "status": "terminal",
    "layout-auto": "grid", "layout-two": "columns", "layout-one": "rows", "layout-tabs": "tabs",
    "views": "eye", "motion": "wave", "motion-off": "wave-off", "project": "clipboard",
    "params": "sliders", "data": "database", "model": "cube", "learn": "book", "hall": "magnet",
}


def names():
    return sorted(_ICONS)


def has(name):
    return ALIASES.get(name, name) in _ICONS


def body(name, color):
    """Inner markup of ``name`` (unknown names fall back to a dot)."""
    return _ICONS.get(ALIASES.get(name, name), _ICONS["dot"]).replace("currentColor", color)


def _group_attrs(color, stroke_width):
    return (f'fill="none" stroke="{color}" stroke-width="{stroke_width}" '
            'stroke-linecap="round" stroke-linejoin="round"')


def svg(name, color="#1C2F33", *, size=24, stroke_width=STROKE):
    """A complete SVG document for ``name`` drawn in ``color``."""
    return ('<svg xmlns="http://www.w3.org/2000/svg" version="1.2" baseProfile="tiny" '
            f'width="{size}" height="{size}" viewBox="0 0 24 24">'
            f'<g {_group_attrs(color, stroke_width)}>{body(name, color)}</g></svg>')


def group(name, color, x, y, size, stroke_width=STROKE, opacity=1.0):
    """``name`` placed with its top-left corner at (x, y), ``size`` px wide."""
    scale = size / 24.0
    fade = f' opacity="{opacity:.2f}"' if opacity < 1.0 else ""
    return (f'<g transform="translate({x:.2f},{y:.2f}) scale({scale:.4f})" '
            f'{_group_attrs(color, stroke_width)}{fade}>{body(name, color)}</g>')
