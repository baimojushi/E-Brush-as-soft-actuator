# E-Brush Studio v7 · 有符号 XYZ 自然入场线束

## 本轮不再接受“数学对了，画面没变”

v6 的中心线首段切线测试通过，但图像里显著变化像素仅约 0.08%；11 条实际细线未被要求与轴严格同向。这次 v7 **不是继续小范围改中心线**：

- 从 **v3.2 归档几何** 复用 v3.1 的世界 XYZ 数据、平滑趋势、11 条/轴的原有柔性细线束、交织代理、主线宽度、透明度、固定笔杆、纸面正向、背面三维减亮。
- 每个连续有效历史片段中，从有数据依据的世界 X、Y、Z **有符号轴向** 建立三组独立的三维入场曲线；用 7 次 Bézier 曲线构造入场位置与入口方向，在局部与原始线束逐帧接合。不是给三根笔直管道添加装饰曲率。
- **每一条实际细线**的第一离散切线（11 lanes × 3 axes）都沿 `sign(Bk) · e_k`，不是只检查中心线。
- 流线前约 39% 为数据符号约束下的有机入场，后约 61%（包括全部末端）**严格按原数组使用 v3.1 几何**，原始 `spine_xyz`、原始 Hall XYZ 和时间连续性门禁均保持不动。
- 三组三维源端经过真实相机投影，用非箭头文字 `Bx +X`、`By −Y`、`Bz +Z` 标识方向。默认相机纸面前缘水平；因为正视投影下 Y、Z 可能共线，可启用 V 键斜视窗复核。
- 预览的三视图与对照图全部来自 NumPy 顶点和实际渲染管线，并非生成式概念图。

### 代码边界

这些入口位置、线束形态和交织线**是单点三轴时序的明确视觉编码**，不是 Hall 设备测得的空间磁场拓扑，不是多股空间磁力线真实汇入。源点位置属于视觉语法，不代表磁体或磁场源。`axis_correction=False` 供对照：可逐数组复现归档 v3.2/v3.1 主视觉。

### 安装（仅已知基线）

支持已知哈希版本 v3.1、v3.2、v4、v5、v6。未知用户修改必须人工合并，安装器不会强行覆盖、不会修改传感器采集或标定固件。

```bash
python APPLY_PATCH.py --target "你的 E-Brush 工程根目录" --check-only
python APPLY_PATCH.py --target "你的 E-Brush 工程根目录"
```

安装器对每个修改与淘汰文件执行 SHA-256 匹配、原文件备份和失败回滚。旧 v6 的测试和预览脚本会在哈希匹配的情况下安全备份后移除，改用 `tests/test_hall_v7_axis_inlets.py`。

### 独立复核

```bash
python -m pytest -q tests
python tools/review_v7_artifacts.py
python tools/preview_flux_interference.py
```

PySide6 原生 QWidget 烟雾测试：

```bash
set QT_QPA_PLATFORM=offscreen
python -m pytest -q tests/test_hall_direction_qt_smoke.py
```

本发布环境没有 PySide6，已完成可运行 NumPy 三维模型、Pillow 同源投影渲染、项目安全安装模拟，**没有**实际 Windows PySide6/真实 Hall-IMU 联机验收，不可混称全面实机通过。

### 审查证据

- `preview_v7/V7_v31_vs_v7_intertwine.png`：同 112 帧同相机 v3.1 与 v7 实际代码渲染
- `preview_v7/V7_Camera_TwoViews.png`：真实同模型正向纸面／斜视相机
- `preview_v7/V7_PureAxes_Proof.png`：纯 XYZ 三轴各 11 条细线首段世界方向
- `preview_v7/V7_ACCEPTANCE_METRICS.json`：每一轴/场景数值、像素和回归准入结果
- `SOURCE_DIFF_V6_TO_V7.patch`：仅对照实际代码修改

### 保留的风险

v7 必须遵守单点三轴 Hall 不能测量体空间 `B(x,y,z)` 的科学限制；三轴可辨识在正面透视投影存在几何退化，斜视窗口是必要补充。入口曲线的 C² 条件是连续参数模型的几何边界，离散相邻样本仍可能有很小数值导数误差。没有 PySide6 和 Windows 设备的环境无法替代原生联机验收。
