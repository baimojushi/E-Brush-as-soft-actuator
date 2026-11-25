# E-Brush 完整代码库 · 已集成三轴自然线束 v7

本包是**可直接解压的完整项目源码**，不是必须先手工合并才能使用的补丁。
基于你此前提供的 `E-Brush-as-soft-actuator-main_merged.zip`，按源码安装器的
受保护版本链完成 **v2 → v3 → v3.1 → v7** 四次实际安装，并在整合后运行测试。

## 项目内容

- `studio/`：PySide6 Studio（Hall/IMU、画笔数据、标定、可视化、采集等）
- `studio/hall_flux_interference.py`：已集成 v7 真实世界 XYZ 自然入口线束
- `studio/hall_direction_widget.py`：正交纸面、静止笔杆、前后深度分层等视图
- `src/`, `include/`, `firmware/`, `platformio.ini`：原项目固件与 C++ 源码
- `hp60c_ndi_sender/`, `hp60c_v13/`：原项目相机相关源码和工具
- `rcstudio/`, `touchdesigner/`, `tools/`：其他工程模块、脚本和工具
- `tests/`, `studio/tests/`：原测试以及本次 Hall v7 回归测试
- `preview_v7/`：与当前源码对应的合成数据真实程序渲染、验收 JSON
- `docs/HALL_XYZ_V7_README_CN.md`：v7 专项技术说明
- `SOURCE_RELEASE_AUDIT.json`、`FILE_MANIFEST_SHA256.json`：来源与逐文件哈希

## Windows 安装和运行

1. 解压后进入 **`E-Brush-as-soft-actuator-main`** 项目根目录。
2. 安装 Python（优先按照原工程 README 和 Studio requirements 配置）。
3. PowerShell 环境运行 `./SETUP_STUDIO.ps1`，创建项目独立 `.venv`。
4. 无硬件查看界面：`./START_UI_PREVIEW.ps1`。
5. 按原工程的 `RUN_STUDIO.bat`、`README.md` 与 C3 固件说明进行真实采集。
6. v7 纯代码几何、视觉回归：
   `python -m pytest -q tests/test_hall_axis_synthesis.py tests/test_hall_direction_field.py tests/test_hall_flux_interference.py tests/test_hall_paper_facing.py tests/test_hall_paper_facing_code.py tests/test_hall_v7_axis_inlets.py tests/test_hall_direction_qt_smoke.py`
7. 程序实际生成 v7 图像：`python tools/review_v7_artifacts.py`。

原有采集、BLE、Hall 外参、PoseMapper 和固件代码均来自用户提供的合并工程；
此次版本链修改范围限定在历史可视化补丁允许的文件及其相关测试/工具。
**没有替你自动刷写固件或改变硬件标定数据。**

## 审查状态与已知问题

- 合并工程 → v2 → v3 → v3.1 → v7：4 轮补丁预检查与实际安装全部通过。
- 组合后的 Hall / XYZ 相关测试：**68 passed, 1 skipped**（Qt 模块因为本机无 PySide6）。
- `python tools/review_v7_artifacts.py`：三种合成输入的 v7 数值与渲染自审通过。
- 151 份 Python 文件完成语法扫描，其中 149 份通过。
- 两份**原工程自带的、非独立模块代码片段**
  `hp60c_ndi_sender/fixed_section.py`、`hp60c_ndi_sender/new_section.py`
  因顶层缩进无法作为完整 Python 文件编译，已与原 ZIP 哈希核实一致。
  为保护原工程，没有擅自重写或删除。
- **没有**运行全仓库所有测试、Windows 原生 PySide6 GUI 测试、
  真实 Hall/IMU/BLE 或相机联机测试，也没有完成硬件固件编译。

**科学边界：** v7 的三轴细线是单点 Hall 世界三轴时序的空间视觉编码，
不代表已经测得真实空间中的三维磁力线 `B(x,y,z)`。
