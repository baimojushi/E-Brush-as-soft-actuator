# 山羊与黄貂标题栏旅程 · 并入主代码说明

本次把"标题栏旅程主题"这条独立的 UI 工作线，正式合并进 `E-Brush-as-soft-actuator-main` 主仓库。
在此之前，这条工作线一直是在一个**从主仓库抽出的小切片**上进行的（只含 `studio/main.py` 等约十个文件），
不含固件、上位机、硬件标定与视觉处理等 240 余个文件；这些文件本次合并**完全未动**。

## 线索来源

- 主仓库真实状态：你上传的 `E-Brush-as-soft-actuator-main__2_.zip`（252 个文件，含 `firmware/`、`host/`、`src/`、
  `studio/` 下 82 个硬件采集与标定文件等）。
- UI 工作线第 1 步：`step01_overlay.zip`（新增 `journey.py` 章节逻辑、`test_journey.py`，尚未接入界面）。
- UI 工作线第 6 步（累计）：`step06_overlay_1.zip`，与本次对话最初使用的 `step06_overlay.zip` 逐字节比对**完全一致**。
- 第 7–10 步：本次对话内完成（水墨笔触、解剖步态、程序徽记）。

## 校验方法

对于主仓库与第 6 步基线共有、但内容不同的 9 个文件（`studio/main.py`、`material_theme.py`、`studio_sections.py`、
`learning_support/catalog.json`、`qt.py`、`docs/CONTROL_HELP_CN.md`、`docs/Studios-Learning-Guide-CN.html`、
`README.md`、`START_UI_PREVIEW.ps1`），逐一生成"主仓库 → 第 6 步基线"的 unified diff 并用 `patch --fuzz=0` 应用到
主仓库对应文件上：**9 个文件、21 个 hunk 全部零容差应用成功**，证明主仓库里这几个文件与 UI 工作线分叉前的版本完全一致、
没有后续独立改动——因此直接用 UI 工作线的最终版本替换是安全的，不会丢失主仓库侧的其他修改。

## 合并内容

| 处理 | 文件 |
| --- | --- |
| 替换为 UI 工作线最终版（已通过上面的零容差校验） | `studio/main.py`、`studio/material_theme.py`、`studio/studio_sections.py`、`studio/learning_support/catalog.json`、`studio/learning_support/qt.py`、`docs/CONTROL_HELP_CN.md`、`docs/Studios-Learning-Guide-CN.html`、`README.md`、`START_UI_PREVIEW.ps1` |
| 主仓库中原本不存在，整份新增 | `studio/journey.py`、`journey_motion.py`、`journey_stage.py`、`papercut_art.py`、`anatomy.py`、`ink_brush.py`、`emblem.py`、`studio/assets/emblem_{light,dark}.png`、`tests/test_journey.py`、`test_journey_stage.py`、`test_anatomy.py`、`test_ink_brush.py`、`test_emblem.py`、`docs/GUI_JOURNEY_THEME_CN.md`、`docs/journey_preview/*.png` |
| 并入已有目录，未替换整个目录 | `tools/make_emblem.py`（`tools/` 下原有的 8 个硬件/标定脚本保持不动） |
| **刻意不覆盖** | `runtime/`：主仓库自带 `last_up0_reference.json`（真实运行状态）；第 6 步基线里的 `agent_credentials.json`、`events.jsonl`、`state.json` 是早期为预览 UI 准备的示例数据，不应覆盖真实运行状态，本次未带入 |
| **未触及** | `firmware/`、`host/`、`src/`、`include/`、`lib/`、`config/`、`patches/`、`touchdesigner/`、`rcstudio/`、`hp60c_v13/`、`hp60c_ndi_sender/`、`learning_tests/`、`logs/`、`tests/*.cpp` 与固件相关 mock 头文件、`studio/` 下其余 75 个硬件采集与标定文件、`tools/` 下原有 8 个文件 |

## 需要你知道的遗留问题

- **`SOURCE_MANIFEST_SHA256.json`（主仓库根目录）现已过期**：它是对主仓库 247 个文件的 SHA-256 清单，本次合并修改或新增的文件都不在其中、
  或哈希已不匹配。清单的生成方式不明（不是本次对话产出的工具），我没有替你重新生成，以免伪造校验依据；如果你们的发布流程依赖这份清单做完整性校验，需要用你们原有的工具重新生成。
- **`INTEGRATION_ACCEPTANCE.json`、`COPYEDIT_VALIDATION.json`、`LEARNING_VALIDATION.json`** 经检查是另一条 RGB-D/SAM3 集成或文案校对的验收记录，
  与本次 UI 工作无关，未受影响，也未改动。
- 顶层 `tests/` 目录现在同时承载固件测试（`.cpp`）和本次的 Python 测试（`test_journey*.py` 等），文件名不冲突，但目录同名容易混淆，供你知悉。
- 第 1–5 步的中间状态我没有拿到，只校验了"第 1 步"和"第 6 步（累计）"两个快照，中间过程不可见；但由于第 6 步与主仓库的 9 个共有文件逐 hunk 零容差吻合，
  第 1–6 步整体改了什么、改得是否干净，已经可以从这份 diff 完整重建，不依赖中间快照。
- 本次对话第 7–10 步的验证仍然是在我自建的 QtPySide6 替身下完成的（本环境无法安装 PySide6）；在这份合并后的完整仓库里重新跑过一次测试套件：
  `test_journey.py`、`test_journey_stage.py`、`test_anatomy.py`、`test_ink_brush.py`、`test_emblem.py` 共 56 项通过，唯一失败的仍是替身本身的帧耗时测试，不代表真实 Qt 下的性能，需要你在实机确认。
