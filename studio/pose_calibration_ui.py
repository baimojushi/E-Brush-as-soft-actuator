from __future__ import annotations

try:
    from .learning_support import anchor as _help_anchor
except ImportError:
    from learning_support import anchor as _help_anchor

import json
from PySide6 import QtCore, QtWidgets

# Plain-language "what do I do with my hands right now" text, keyed by
# (stage, reference mode). The live one-line status stays in `msg`; this block
# is the instruction the operator actually follows.
STAGE_HELP = {
    ("IDLE", "upright"): (
        "还没开始。点“开始校准”，然后按提示一步一步做。\n"
        "全程大约 1 分钟，中间不要拔插笔。"),
    ("IDLE", "flat"): (
        "还没开始。点“开始校准”，平躺模式会直接从“把笔平放”这一步开始。\n"
        "全程大约 1 分钟，中间不要拔插笔。"),
    ("ON_STAND", "upright"): (
        "① 把笔放到笔架上，手离开。\n"
        "② 等进度条走满（约 1.5 秒）。这一步只是确认笔是静止的，不用摆姿态。"),
    ("PICK_UP", "upright"): (
        "把笔从笔架上拿起来，做一个明显动作（抬起、或左右晃一下）。\n"
        "软件必须看到笔真的动了，才会进入下一步。"),
    ("UP_R0", "upright"): (
        "① 笔尖朝下，笔杆竖直立在纸面上。\n"
        "② 找到笔上的 IMU 模块，它有一排引脚；让“引脚排所在平面的法线”指向你的右边。\n"
        "③ 摆好后点下面的确认按钮，然后保持完全不动 1.5 秒。"),
    ("X_TEST", "upright"): (
        "笔尖仍朝下、笔杆仍竖直，把笔尾朝你的右边压过去，倾斜 15° 以上。\n"
        "软件自动判定，不用点按钮。"),
    ("Y_TEST", "upright"): (
        "笔杆仍竖直，把笔尾朝远离你的方向压过去，倾斜 15° 以上。"),
    ("ROLL_TEST", "upright"): (
        "笔杆保持竖直，捏着笔身绕笔杆自身旋转至少 45°（像拧螺丝那样）。\n"
        "这一步验证的是“相对转动”，不要求绝对角度。"),
    ("REVIEW", "upright"): (
        "七步都通过后，给这次配置起个名字，点“验证通过后保存”。\n"
        "以后启动 Studio 会自动沿用这次零位。"),
    ("COMMITTED", "upright"): "已保存。下次启动会自动恢复这个零位。",

    ("ON_STAND", "flat"): (
        "平躺模式不用笔架：直接把笔平放到纸面上，手离开，等进度条走满。"),
    ("PICK_UP", "flat"): (
        "平躺模式没有这一步，会自动跳过。"),
    ("UP_R0", "flat"): (
        "① 把笔平放在纸面上，笔杆躺平（不要立起来）。\n"
        "② 转动笔身，让 IMU 模块引脚排的法线朝向水平方向、指向你的右边。\n"
        "③ 点下面的确认按钮，然后保持完全不动 1.5 秒。"),
    ("X_TEST", "flat"): (
        "笔保持平放，在桌面上绕竖直方向转动笔身，"
        "让引脚排法线转向你的右边（转过 15° 以上）。"),
    ("Y_TEST", "flat"): (
        "把笔转回刚才的朝向，让引脚排法线重新对准你的右边（偏差 8° 以内）。"),
    ("ROLL_TEST", "flat"): (
        "笔保持平放，绕笔杆自身轴线翻转至少 45°。"),
    ("REVIEW", "flat"): (
        "都通过后起个名字保存。平躺零位会存到单独的档案，"
        "不会覆盖竖直零位。"),
    ("COMMITTED", "flat"): "已保存。平躺零位与竖直零位各自独立保存。",
}


class PoseCalibrationPanel(QtWidgets.QWidget):
    startRequested = QtCore.Signal()
    advanceRequested = QtCore.Signal()
    retryRequested = QtCore.Signal()
    cancelRequested = QtCore.Signal()
    confirmUp0Requested = QtCore.Signal()
    commitRequested = QtCore.Signal(str)
    loadRequested = QtCore.Signal(str)

    def __init__(self):
        super().__init__()
        layout = QtWidgets.QVBoxLayout(self)
        self.title = QtWidgets.QLabel("姿态映射校准 · UP0 / UP_R0")
        self.title.setObjectName("section_heading")
        self.title.setWordWrap(True)
        self.stage = QtWidgets.QLabel("IDLE")
        self.stage.setObjectName("metric_value")
        self.stage.setWordWrap(True)
        self.msg = QtWidgets.QLabel("准备就绪")
        self.msg.setWordWrap(True)

        self.definition = QtWidgets.QLabel(
            "这一步在做什么：教软件认毛笔的“零位”。\n"
            "你要做的：把笔摆成竖直 UP0（笔尖朝下、笔杆立在纸面上），"
            "并让 IMU 模块引脚排的法线朝向你的右边。\n"
            "为什么需要你点确认：六轴 IMU 能判断笔是否竖直、是否静止，"
            "但看不出笔绕自身转了多少度，所以“哪边是右边”只能由你指认。"
        )
        self.definition.setWordWrap(True)
        self.definition.setObjectName("studio_caption")

        # Per-stage plain-language instructions. The short `msg` line above is
        # the live status; this block tells the operator what to do with their
        # hands right now.
        self.stage_help = QtWidgets.QLabel("")
        self.stage_help.setWordWrap(True)
        self.stage_help.setObjectName("studio_caption")

        # Single-source stepper: visual guidance only, never advances the state machine.
        self.step_names = (
            ("ON_STAND", "01  放置笔架 / 静止"),
            ("PICK_UP", "02  拿起毛笔 / 动作"),
            ("UP_R0", "03  UP0 参考 / 人工确认引脚排法向"),
            ("X_TEST", "04  朝你右侧倾斜 / 自动验证"),
            ("Y_TEST", "05  远离你倾斜 / 自动验证"),
            ("ROLL_TEST", "06  轴向旋转 / 自动验证"),
            ("REVIEW", "07  复核 / 保存结果"),
        )
        self.steps = _help_anchor(QtWidgets.QListWidget(), 'eb.pose.steps')
        self.steps.setObjectName("calibration_stepper")
        self.steps.setFocusPolicy(QtCore.Qt.NoFocus)
        self.steps.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.steps.setMinimumHeight(155)
        self.steps.setMaximumHeight(185)
        for _, title in self.step_names:
            self.steps.addItem("○ " + title)
        self._last_step = None
        self.progress = _help_anchor(QtWidgets.QProgressBar(), 'eb.pose.progress')
        self.progress.setRange(0, 100)

        # Long action labels previously occupied a single 700+ px row,
        # silently setting an unusably large minimum width on this pane.
        # Keep every action but use a compact two-column control grid.
        row = QtWidgets.QGridLayout()
        row.setHorizontalSpacing(5)
        row.setVerticalSpacing(5)
        self.start_button = _help_anchor(QtWidgets.QPushButton("开始校准"), 'eb.pose.start')
        self.start_button.clicked.connect(self.startRequested.emit)
        self.up0_button = _help_anchor(QtWidgets.QPushButton("确认引脚排法向朝你右侧，开始采集 UP0"), 'eb.pose.confirm')
        self.up0_button.clicked.connect(self.confirmUp0Requested.emit)
        self.next_button = _help_anchor(QtWidgets.QPushButton("下一步（不可跳过验证）"), 'eb.pose.next')
        self.next_button.clicked.connect(self.advanceRequested.emit)
        self.retry_button = _help_anchor(QtWidgets.QPushButton("重试当前步骤"), 'eb.pose.retry')
        self.retry_button.clicked.connect(self.retryRequested.emit)
        self.cancel_button = _help_anchor(QtWidgets.QPushButton("取消校准"), 'eb.pose.cancel')
        self.cancel_button.clicked.connect(self.cancelRequested.emit)
        self.up0_button.setText("确认引脚排法向朝你右侧，采集 UP0")
        self.next_button.setText("下一步（自动验证）")
        for b in (self.start_button, self.up0_button, self.next_button,
                  self.retry_button, self.cancel_button):
            b.setMinimumWidth(0)
        row.addWidget(self.start_button, 0, 0)
        row.addWidget(self.retry_button, 0, 1)
        row.addWidget(self.up0_button, 1, 0, 1, 2)
        row.addWidget(self.next_button, 2, 0)
        row.addWidget(self.cancel_button, 2, 1)
        row.setColumnStretch(0, 1)
        row.setColumnStretch(1, 1)

        save = QtWidgets.QGridLayout()
        self.name = _help_anchor(QtWidgets.QLineEdit(), 'eb.pose.name')
        self.name.setPlaceholderText("映射配置名称")
        self.commit = _help_anchor(QtWidgets.QPushButton("验证通过后保存"), 'eb.pose.save')
        self.commit.clicked.connect(lambda: self.commitRequested.emit(self.name.text().strip()))
        save.addWidget(self.name, 0, 0)
        save.addWidget(self.commit, 0, 1)
        save.setColumnStretch(0, 2)
        save.setColumnStretch(1, 1)

        versions = QtWidgets.QGridLayout()
        self.profiles = _help_anchor(QtWidgets.QComboBox(), 'eb.pose.profiles')
        self.load = _help_anchor(QtWidgets.QPushButton("加载 / 回退"), 'eb.pose.load')
        self.load.clicked.connect(lambda: self.loadRequested.emit(self.profiles.currentText()))
        versions.addWidget(self.profiles, 0, 0)
        versions.addWidget(self.load, 0, 1)
        versions.setColumnStretch(0, 2)
        versions.setColumnStretch(1, 1)

        self.detail = _help_anchor(QtWidgets.QPlainTextEdit(), 'eb.pose.details')
        self.detail.setReadOnly(True)
        self.detail.setMinimumHeight(100)
        for w in (self.title, self.definition, self.steps, self.stage, self.msg,
                  self.stage_help, self.progress):
            layout.addWidget(w)
        layout.addLayout(row)
        layout.addLayout(save)
        layout.addLayout(versions)
        layout.addWidget(self.detail, 1)
        self.update_state({"stage": "IDLE", "message": "Ready"})

    def set_profiles(self, items):
        current = self.profiles.currentText()
        self.profiles.clear()
        for item in items:
            self.profiles.addItem(item["name"])
        i = self.profiles.findText(current)
        if i >= 0:
            self.profiles.setCurrentIndex(i)

    def update_state(self, state):
        stage = state.get("stage", "?")
        stage_zh = {
            "IDLE": "空闲", "ON_STAND": "第 1 步 · 毛笔在笔架上",
            "PICK_UP": "第 2 步 · 拿起毛笔", "UP_R0": "第 3 步 · UP0 参考姿态",
            "X_TEST": "第 4 步 · +X 倾斜验证", "Y_TEST": "第 5 步 · +Y 倾斜验证",
            "ROLL_TEST": "第 6 步 · 绕笔轴旋转验证",
            "REVIEW": "检查校准结果", "COMMITTED": "已保存",
        }
        msg_zh = {
            "Ready": "准备就绪",
            "Keep brush still on stand": "请将毛笔放在笔架上，保持 1.5 秒静止",
            "Remove brush from stand": "请从笔架拿起毛笔，软件需检测到真实运动",
            "Place brush UP0; face the IMU pin-header normal toward your right": (
                "将笔尖向下、笔杆竖直，让 IMU 模块引脚排的法向朝你的右边（纸面 +X）。"
                "确认无误后点击“确认引脚排法向朝你右侧”，再保持静止 1.5 秒。"),
            "Lay brush flat; face the IMU pin-header normal toward your right": (
                "将毛笔平放纸面：笔杆水平，让 IMU 模块引脚排的法向转向水平方向"
                "（朝你的右边）。确认后点击“确认引脚排法向朝你右侧”，再保持静止 1.5 秒。"),
            "Hold UP0 still until reference locks": (
                "已人工确认引脚排法向朝向。请保持当前姿态静止，等待锁定。"),
            "Tilt brush tail toward your right (+X)": "请将笔尾向你的右边（纸面 +X）倾斜",
            "Tilt brush tail away from you (+Y)": "请将笔尾向远离你的方向（纸面 +Y）倾斜",
            "Keep shaft near vertical and rotate brush about its shaft": (
                "笔杆接近竖直，绕笔杆轴线旋转至少 45°，验证相对旋转"),
            "Review and commit mapping": "确认所有步骤通过，再保存配置",
            "Mapping profile committed": "映射已保存",
            "Reference lost; repeat UP0 confirmation": "参考失效，请重新确认 UP0",
        }
        if state.get("reference_mode") == "horizontal":
            msg_zh.update({
                "Tilt brush tail toward your right (+X)":
                    "保持平放，绕竖直方向转动毛笔，让引脚排法向转向你的右边（≥15°）",
                "Tilt brush tail away from you (+Y)":
                    "把毛笔转回参考朝向，使引脚排法向重新对准你的右边（偏差 ≤8°）",
                "Keep shaft near vertical and rotate brush about its shaft":
                    "保持笔杆水平，绕笔杆自身轴线翻转至少 45°",
            })
        self.stage.setText(stage_zh.get(stage, stage))
        flat = state.get("reference_mode") == "horizontal"
        if flat:
            self.title.setText("姿态映射校准 · 平躺 UP0")
            self.definition.setText(
                "这一步在做什么：教软件认毛笔的“零位”。\n"
                "你要做的：把笔平放在纸面上（笔杆躺平、不要立起来），"
                "转动笔身，让 IMU 模块引脚排的法线朝向水平方向、指向你的右边。\n"
                "为什么需要你点确认：笔杆躺平后重力不再提供方向信息，"
                "软件看不出笔绕自身转了多少度，“哪边是右边”只能由你指认。"
            )
        else:
            self.title.setText("姿态映射校准 · UP0")
            self.definition.setText(
                "这一步在做什么：教软件认毛笔的“零位”。\n"
                "你要做的：把笔竖直立在纸面上（笔尖朝下、笔尾朝上），"
                "让 IMU 模块引脚排的法线朝向你的右边。\n"
                "为什么需要你点确认：六轴 IMU 能判断笔是否竖直、是否静止，"
                "但看不出笔绕自身转了多少度，“哪边是右边”只能由你指认。"
            )
        self.stage_help.setText(STAGE_HELP.get((stage, "flat" if flat else "upright"), ""))
        if stage != self._last_step:
            self._last_step = stage
            active = next((i for i, (name, _) in enumerate(self.step_names) if name == stage), -1)
            if stage == "COMMITTED":
                active = len(self.step_names)
            for i, (_name, title) in enumerate(self.step_names):
                glyph = "✓" if i < active else ("▶" if i == active else "○")
                self.steps.item(i).setText(glyph + "  " + title)
            if 0 <= active < len(self.step_names):
                self.steps.scrollToItem(self.steps.item(active))
        self.msg.setText(msg_zh.get(state.get("message", ""), state.get("message", "")))
        self.progress.setValue(int(state.get("quality_score", 0)))
        self.up0_button.setEnabled(stage == "UP_R0" and state.get("up0_confirmation_required", False))
        self.next_button.setEnabled(False)  # Stages auto-advance only after passing verification.
        self.retry_button.setEnabled(stage not in ("IDLE", "COMMITTED"))
        self.cancel_button.setEnabled(stage not in ("IDLE", "COMMITTED"))
        self.commit.setEnabled(bool(state.get("can_commit")))
        self.detail.setPlainText(json.dumps(state, ensure_ascii=False, indent=2))
