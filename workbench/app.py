"""Start the workbench: ``python -m workbench [--page acquire] [E-Brush options ...]``.

Options the shell does not know (for example ``--camera-backend none --no-brush``)
are passed to the modules, so the familiar E-Brush start-up flags keep working.
"""
from __future__ import annotations

import argparse
import logging
import sys

from . import __version__


def build_parser():
    parser = argparse.ArgumentParser(prog="workbench", description="E·Brush 工作台：采集、训练与预测评估")
    parser.add_argument("--page", choices=("home", "acquire", "train", "lab"), help="启动后打开的页面")
    parser.add_argument("--theme", choices=("light", "dark"), help="本次使用的配色")
    parser.add_argument("--no-splash", action="store_true", help="跳过开场")
    parser.add_argument("--modules", help="只载入这些模块，逗号分隔，例如 ebrush")
    parser.add_argument("--version", action="version", version=__version__)
    return parser


def main(argv=None):
    options, module_argv = build_parser().parse_known_args(sys.argv[1:] if argv is None else argv)
    logging.basicConfig(level=logging.INFO, format="[%(name)s] %(message)s")
    from PySide6 import QtCore, QtWidgets
    # The training lab (QtWebEngine) and the 3-D scene (OpenGL) share one process:
    # both need shared GL contexts, and WebEngine must load before QApplication.
    QtCore.QCoreApplication.setAttribute(QtCore.Qt.ApplicationAttribute.AA_ShareOpenGLContexts, True)
    try:
        import PySide6.QtWebEngineWidgets  # noqa: F401
    except ImportError:
        pass                                # RC Studio then uses its native lab panel
    app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([sys.argv[0]])
    app.setStyle("Fusion")
    app.setApplicationName("E-Brush Workbench")
    app.setOrganizationName("E-Brush")
    from .shell import ShellWindow
    window = ShellWindow(options, module_argv)
    window.show()
    return app.exec()
