"""工作台模块协议 v1：外壳与模块之间唯一的约定（文档 + 校验，不依赖 Qt）。

模块由 ``create_module(host)`` 构造。双方只交换 QWidget、字符串、数字、路径与 dict，
任何一方都不导入对方的类，所以两个仓库可以各自演进、各自独立运行。

模块必须提供
    id, title                      稳定标识与显示名
    pages() -> [ {key, title, icon, order} ]
    widget(page_key) -> QWidget    首次调用时再创建；可先返回占位页
    activate(page_key, target)     外壳切到该页时调用；target 例如 {"section": "camera"}
    summary() -> dict              必须很快（读缓存）；见 SUMMARY_KEYS
    apply_theme(mode, tokens)
    shutdown()
模块可以提供
    stages() / shortcuts()         首页流程节点与“其他模块”磁贴
    chrome() -> {banner, indicators, splash, backdrop}   外壳的顶栏、开场与底纹
    style_sheet(mode, tokens) -> str                      只写本模块对象名的 QSS
    accepts() -> set[str], handle(event, payload)         跨模块请求，例如 data.import
    set_motion(enabled), help_target(page), busy(), device_action(name)

外壳（host）提供
    theme_mode, tokens, motion_enabled, module_args(id)
    make_side_panel(key, title) -> 收纳栏（add_section / set_footer / reveal / set_collapsed）
    icon(name, size, role), bind_icon(widget, name, size, role)
    publish(event, payload), navigate(page, target), show_message(text, timeout_ms)
publish/navigate/show_message 只能在 GUI 线程调用。
"""
from __future__ import annotations

CONTRACT = 1

REQUIRED = ("id", "title", "pages", "widget", "activate", "summary", "apply_theme", "shutdown")
OPTIONAL = ("contract", "stages", "shortcuts", "chrome", "style_sheet", "accepts", "handle",
            "set_motion", "help_target", "busy", "device_action")

EVENTS = {
    "handoff.created": "采集端写好了移交清单：{manifest, source}",
    "data.import": "请求把一个采集文件或移交清单导入训练：{path}",
    "status": "状态栏消息：{text, timeout_ms}",
    "navigate": "切换页面：{page, target}",
    "page.sync": "模块内部换了视图，外壳只同步标签：{page}",
    "summary.changed": "首页数据有变化：{}",
}

STAGE_STATES = ("idle", "active", "done", "blocked")
LEVELS = ("good", "warning", "error", "idle")
SUMMARY_KEYS = ("stages", "device", "status")

# Design-token names a module may rely on (values come from design/tokens.json).
TOKEN_NAMES = ("surface", "surface_low", "surface_high", "text", "muted", "border", "outline",
               "primary", "on_primary", "primary_container", "on_primary_container",
               "gold", "cinnabar", "error", "success", "warning")


def validate_module(module) -> list:
    """Problems that keep ``module`` from being hosted; empty when it can be."""
    problems = [f"缺少 {name}" for name in REQUIRED if not hasattr(module, name)]
    version = getattr(module, "contract", CONTRACT)
    if version != CONTRACT:
        problems.append(f"协议版本 {version}，外壳需要 {CONTRACT}")
    if hasattr(module, "pages"):
        try:
            pages = list(module.pages())
        except Exception as exc:          # a module must never take the shell down
            return problems + [f"pages() 出错：{exc}"]
        if not pages:
            problems.append("pages() 为空")
        for page in pages:
            if not isinstance(page, dict) or not page.get("key") or not page.get("title"):
                problems.append(f"页面描述不完整：{page!r}")
    return problems


def merge_stages(stages, summaries):
    """Join static stage specs with the live part each module reports, in order."""
    merged = []
    for spec in stages:
        live = (summaries.get(spec.get("module")) or {}).get("stages", {}).get(spec.get("key"), {})
        item = dict(spec)
        item.update(live)
        if item.get("state") not in STAGE_STATES:
            item["state"] = "idle"
        merged.append(item)
    merged.sort(key=lambda s: (s.get("order", 50), s.get("key", "")))
    return merged
