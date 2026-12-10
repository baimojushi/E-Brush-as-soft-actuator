"""Page shown in place of a module that could not be hosted."""
from __future__ import annotations

from PySide6 import QtCore, QtWidgets

from .loader import launch_standalone, standalone_command


class ModuleErrorPage(QtWidgets.QWidget):
    def __init__(self, spec, message, detail, host):
        super().__init__()
        self._spec, self._host = spec, host
        outer = QtWidgets.QVBoxLayout(self)
        outer.setContentsMargins(40, 40, 40, 40)
        outer.addStretch(1)
        card = QtWidgets.QFrame()
        card.setObjectName("module_placeholder")
        card.setMaximumWidth(680)
        column = QtWidgets.QVBoxLayout(card)
        column.setContentsMargins(28, 24, 28, 24)
        column.setSpacing(12)
        head = QtWidgets.QHBoxLayout()
        icon = QtWidgets.QLabel()
        host.bind_icon(icon, "alert", 28, "warning")
        title = QtWidgets.QLabel(f"{spec.get('title', spec['id'])}暂时无法在工作台中打开")
        title.setObjectName("placeholder_title")
        title.setWordWrap(True)
        head.addWidget(icon)
        head.addWidget(title, 1)
        column.addLayout(head)
        text = QtWidgets.QLabel(
            "其他模块照常可用。原因见下方；修好依赖后重新启动工作台即可。"
            "也可以先用它原来的独立窗口继续工作，数据与设置两边通用。\n" + message)
        text.setObjectName("placeholder_text")
        text.setWordWrap(True)
        text.setTextInteractionFlags(QtCore.Qt.TextInteractionFlag.TextSelectableByMouse)
        column.addWidget(text)
        self.detail = QtWidgets.QPlainTextEdit(detail)
        self.detail.setReadOnly(True)
        self.detail.setMaximumHeight(220)
        self.detail.setVisible(False)
        column.addWidget(self.detail)
        buttons = QtWidgets.QHBoxLayout()
        if standalone_command(spec):
            launch = QtWidgets.QPushButton("以独立窗口打开")
            launch.setObjectName("pill_primary")
            host.bind_icon(launch, "window", 16, "on_primary")
            launch.clicked.connect(self._launch)
            buttons.addWidget(launch)
        toggle = QtWidgets.QPushButton("显示技术细节")
        toggle.setObjectName("pill_secondary")
        toggle.setCheckable(True)
        toggle.toggled.connect(self.detail.setVisible)
        copy = QtWidgets.QPushButton("复制错误信息")
        copy.setObjectName("pill_secondary")
        copy.clicked.connect(lambda _checked=False: QtWidgets.QApplication.clipboard().setText(detail))
        buttons.addWidget(toggle)
        buttons.addWidget(copy)
        buttons.addStretch(1)
        column.addLayout(buttons)
        outer.addWidget(card, 0, QtCore.Qt.AlignmentFlag.AlignHCenter)
        outer.addStretch(2)

    def _launch(self):
        try:
            argv = launch_standalone(self._spec)
            self._host.show_message("已启动独立窗口：" + " ".join(argv[1:]), 6000)
        except (OSError, RuntimeError) as exc:
            QtWidgets.QMessageBox.warning(self, "无法启动独立窗口", str(exc))
