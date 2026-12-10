"""E-Brush 工作台外壳（Workbench Shell）。

外壳只负责“体验”：统一窗口、首页、顶栏、收纳栏、主题、帮助入口与模块之间的事件。
采集（E-Brush Studio，本仓库 studio/）与训练（RC Studio，子模块 rcstudio/）是两个
独立跟踪的仓库；外壳只通过 contract.py 描述的协议与它们交互，从不导入它们的内部实现。
"""
from __future__ import annotations

from pathlib import Path

__version__ = "1.0.0"
CONTRACT = 1
PACKAGE_DIR = Path(__file__).resolve().parent
REPO_ROOT = PACKAGE_DIR.parent
