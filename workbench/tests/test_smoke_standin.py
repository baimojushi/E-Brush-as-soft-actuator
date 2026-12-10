"""Run the whole workbench (shell + E-Brush + RC Studio + real RC service) on the Qt stand-in.

    python workbench/tests/test_smoke_standin.py

Exercises: module loading and the contract, home view assembly, painting logic of
the hero card, page switching with targets, the 收纳栏, E-Brush ticks, the handoff ->
"导入到训练" path into RC Studio, theme / motion switches, help routing and shutdown.
It is not GUI acceptance (see qt_standin.py).
"""
import json
import os
import socket
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import qt_standin  # noqa: E402

qt_standin.install()


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main():
    tmp = Path(tempfile.mkdtemp(prefix="workbench-smoke-"))
    os.environ["RCSTUDIO_HOME"] = str(tmp / "rc")
    os.environ["RCSTUDIO_PORT"] = str(free_port())
    from PySide6 import QtWidgets
    from workbench.app import build_parser
    from workbench.shell import ShellWindow
    app = QtWidgets.QApplication([])
    options, rest = build_parser().parse_known_args(
        ["--no-splash", "--camera-backend", "none", "--no-brush", "--agent-port", str(free_port())])
    win = ShellWindow(options, rest)
    qt_standin.process()
    checks = []

    def check(name, ok, detail=""):
        checks.append((name, bool(ok), detail))
        print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail and not ok else ""))

    records = {r.id: r for r in win.records}
    check("both modules hosted", all(r.ok for r in records.values()) and set(records) == {"ebrush", "rcstudio"},
          {k: r.error for k, r in records.items()})
    check("pages in order", [p["key"] for p in win._pages] == ["home", "acquire", "train", "lab"],
          [p["key"] for p in win._pages])
    check("journey banner is the top bar", type(win.topbar).__name__ == "JourneyHeader")
    view = win.collect_view()
    check("three pipeline stages", [s["key"] for s in view["stages"]] == ["capture", "train", "evaluate"],
          [s["key"] for s in view["stages"]])
    check("device panel reports preview mode", (view["device"] or {}).get("state") == "off", view["device"])
    check("six module tiles incl. help", len(view["shortcuts"]) == 6, len(view["shortcuts"]))
    win._heartbeat()
    win.home.hero.paintEvent(None)
    win.home.device.glyph.paintEvent(None)
    win.home.canvas.paintEvent(None)
    check("home painted without errors", len(win.home._cards) == 3)

    ebrush = records["ebrush"].module
    win.show_page("acquire", {"section": "camera"})
    qt_standin.process()
    check("acquire page shows E-Brush", win.pages.currentWidget() is ebrush.win)
    check("section target applied", ebrush.win.navigation.current == "camera", ebrush.win.navigation.current)
    panel = ebrush.panel
    check("收纳栏 sections", [s.key for s in panel.sections()] == ["brush", "sam3", "depth", "mapping", "runtime"])
    for _ in range(3):
        ebrush.win.tick()
    ebrush.win._toggle_sidebars()
    check("Ctrl+B path folds the panel", panel.is_collapsed())
    win._toggle_panel()
    check("shell toggle unfolds it", not panel.is_collapsed())
    ebrush.win._runtime_dock.show()
    check("dock proxy reveals sections", panel.section("sam3").is_expanded())
    ebrush.win.workspace.set_layout_mode("tabs")
    check("compact layout buttons follow mode", ebrush.win.workspace._mode_buttons["tabs"].isChecked())
    ebrush.win.statusBar().showMessage("hello from E-Brush", 3000)
    ebrush.device_action("settings")
    check("device settings opens brush section", panel.section("brush").is_expanded())

    rc = records["rcstudio"].module
    deadline = time.monotonic() + 30
    while rc.client is None and rc.error is None and time.monotonic() < deadline:
        time.sleep(0.2)
    check("RC service started", rc.client is not None, rc.error)
    manifest = tmp / "take.handoff.json"
    manifest.write_text(json.dumps({"schema": "ebrush.handoff.v1"}), encoding="utf-8")
    win.publish("handoff.created", {"manifest": str(manifest), "source": "x.brlog"})
    qt_standin.process()
    check("handoff offers import", win.toast._callback is not None)
    win.toast._run()
    qt_standin.process()
    rc._try_build()
    qt_standin.process()
    check("training page built lazily", rc.win is not None and win.pages.currentWidget() is rc._container)
    check("RC import queued and run", rc.win is not None and rc.win.project_box.currentData() == "ebrush_motion_v1")
    check("RC 收纳栏 sections", [s.key for s in rc.win.sidebar.sections()] == ["project", "data", "params", "topology"])
    win.show_page("lab")
    qt_standin.process()
    check("lab tab -> learn mode", rc.win.shell_mode == "learn")
    win.show_page("train", {"evaluate": True})
    qt_standin.process()
    check("evaluate -> workbench mode", rc.win.shell_mode == "workbench")
    check("tab synced", win.current_page == "train", win.current_page)
    view = win.collect_view()
    check("RC stages live", view["stages"][1].get("metric", {}).get("unit") == "个实验", view["stages"][1])
    check("status chips", {c for c in win._chips} >= {"brush", "camera", "rc"}, list(win._chips))

    # ---- Google-style detail motion -------------------------------------------
    win.pages.show()
    win.show_page("home")
    win._heartbeat()
    card = win.home._cards[0]
    check("cards carry an ink layer and skip paper snips", card.property("clickBloom") is False)
    card.counter.set_value(3)
    card.counter._step(1.0)            # first roll finished (the stand-in does not run timers)
    card.counter.set_value(9)
    card.counter._step(0.5)
    check("count-up rolls through the middle", card.value.text() == "6", card.value.text())
    card.ink.press_at(qt_standin.Null())
    card.ink._grow_step(0.5)
    card.ink.release()
    card.ink._fade_step(1.0)
    card.ink._fade_done()
    card.ink.paintEvent(None)
    check("ripple completes and clears", card.ink._ripple_at is None)
    check("page reveal plays on navigation", win.reveal.play(win.pages, None, True))
    win.reveal._grow_step(0.6)
    win.reveal.paintEvent(None)
    win.reveal._grown()
    hero = win.home.hero
    stages = [dict(s) for s in win.home._stages]
    for s in stages:
        s["state"] = "idle"
    hero.set_content({}, None, stages, win.tokens)
    stages[0]["state"] = "done"
    hero.set_content({}, None, stages, win.tokens)
    check("newly finished stage draws its road", 0 in hero._drawing, hero._drawing)
    hero._draw_step(0.5)
    hero._set_hover(1)
    hero._hover_step(1.0)
    hero.paintEvent(None)
    hero._draw_done()
    check("draw-on finishes", not hero._drawing)
    glyph = win.home.device.glyph
    glyph.show()
    glyph.set_state("scanning", win.tokens)
    glyph.paintEvent(None)
    glyph.set_state("streaming", win.tokens)
    check("device glyph crossfades", glyph._old_pix is not None)
    glyph._blend_step(0.5)
    glyph.paintEvent(None)
    glyph._blend_done()
    section = panel.section("depth")
    section.show()
    section.set_expanded(False)
    section._turn(0.5)
    section._animation_done()
    check("section fold finishes cleanly", section._fade is None and not section.is_expanded())
    panel.show()
    panel.set_collapsed(True)
    panel._fold_step(0.5)
    panel._fold_done()
    panel.set_collapsed(False)
    panel._fold_done()
    check("panel fold animates and lands", not panel.is_collapsed())
    win.toast.show_message("测试", action="导入到训练", callback=lambda: None)
    win.toast.dismiss()
    win.set_motion(False)
    card.counter.set_value(12)
    check("motion off: count jumps", card.value.text() == "12", card.value.text())
    check("motion off: no page reveal", not win.reveal.play(win.pages, None, True))
    card.ink.press_at(qt_standin.Null())
    check("motion off: press shows state layer without ripple", card.ink._ripple_at is None and card.ink.press.value == 1.0)
    card.ink.release()
    win.set_motion(True)

    win.set_theme("light")
    check("theme switched", win.theme_mode == "light" and ebrush.win._theme_mode == "light" and rc.win.theme == "light")
    check("lab skin pushed", bool((rc.win._embed or {}).get("skin")))
    win.set_motion(False)
    win._fill_help_menu()
    check("help menu has both centres", sum("学习中心" in a.text() for a in win.help_menu.actions_) == 2)
    win.show_page("acquire")
    check("F1 routes to E-Brush", win._current_help() is ebrush.win.learning)
    win.show_page("train")
    check("F1 routes to RC", win._current_help() is rc.win.learning)
    check("not busy", ebrush.busy() is None)
    win.closeEvent(type("E", (), {"ignore": lambda self: None, "accept": lambda self: None})())
    check("shutdown", getattr(ebrush.win, "_shut_down", False) and getattr(rc.win, "_shut_down", False))
    failed = [c for c in checks if not c[1]]
    print(f"\n{len(checks) - len(failed)}/{len(checks)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
