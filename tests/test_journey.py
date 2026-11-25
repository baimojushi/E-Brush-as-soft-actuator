"""Journey chapters follow real acquisition state (Qt-free, no hardware)."""
from __future__ import annotations

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
import journey as j  # noqa: E402

OFF = {"connected": False, "streaming_data": False}
LINKED = {"connected": True, "streaming_data": False}
FLOW = {"connected": True, "streaming_data": True}
GOOD = {"severity": "good", "host_receive_hz": 198.0}
WARN = {"severity": "warning", "host_receive_hz": 90.0, "summary": "吞吐率或帧缺口需关注"}


def _rec(frames, started=100.0, now=112.5):
    return {"state": "recording", "active": True, "workflow_id": "a" * 16, "recording_index": 1,
            "frames": frames, "started_unix": started, "now_unix": now, "max_duration_seconds": 60}


def _done(state, finished=200.0, frames=2400, reason=""):
    return {"state": state, "active": False, "workflow_id": "a" * 16, "recording_index": 1,
            "frames": frames, "finished_unix": finished, "reason": reason,
            "manifest": "x.handoff.json" if state == "saved" else None}


def test_link_states_map_to_chapters():
    d = j.JourneyDirector()
    assert d.update(link=OFF, now=0).chapter == j.REST
    assert d.update(link=LINKED, now=1).chapter == j.WAKE
    v = d.update(link=FLOW, quality=GOOD, now=2)
    assert v.chapter == j.WALK and abs(v.speed - 0.99) < 1e-6
    v = d.update(link=FLOW, quality=WARN, now=3)
    assert v.chapter == j.HEADWIND and v.speed == 0.45 and "吞吐率" in v.detail
    assert v.lamp_level == "warning" and v.lamp_text == "逆风 · 质量需关注"


def test_entered_at_only_moves_on_chapter_change():
    d = j.JourneyDirector()
    d.update(link=FLOW, quality=GOOD, now=5)
    v = d.update(link=FLOW, quality=GOOD, now=9)
    assert v.entered_at == 5 and v.previous is None
    v = d.update(link=OFF, now=10)
    assert v.entered_at == 10 and v.previous == j.WALK


def test_gather_progress_comes_from_session_counters():
    d = j.JourneyDirector(minimum_frames=150)
    v = d.update(link=FLOW, quality=GOOD, session=_rec(120), now=1)
    assert v.chapter == j.GATHER and not v.gather.enough and v.gather.seeds == 1
    assert abs(v.gather.elapsed_s - 12.5) < 1e-9 and abs(v.gather.trip - 12.5 / 60) < 1e-9
    v = d.update(link=FLOW, quality=GOOD, session=_rec(2450), now=2)
    assert v.gather.enough and v.gather.seeds == 24 and "已达到最少帧数" in v.detail


def test_saved_recording_plays_arrive_beat_then_returns_to_live_state():
    d = j.JourneyDirector(hold_s=6)
    d.update(link=FLOW, quality=GOOD, session=_rec(500), now=0)
    v = d.update(link=FLOW, quality=GOOD, session=_done("saved"), now=1)
    assert v.chapter == j.ARRIVE and v.outcome["frames"] == 2400 and v.lamp_text == "到站 · 日志已保存"
    assert d.update(link=FLOW, quality=GOOD, session=_done("saved"), now=6.9).chapter == j.ARRIVE
    assert d.update(link=FLOW, quality=GOOD, session=_done("saved"), now=7.1).chapter == j.WALK


def test_failed_recording_scatters_with_reason():
    d = j.JourneyDirector()
    d.update(link=FLOW, session=_rec(10), now=0)
    v = d.update(link=OFF, session=_done("failed", reason="连接中断；日志保留待人工检查"), now=1)
    assert v.chapter == j.SCATTER and "连接中断" in v.detail and "连接中断" in v.tooltip


def test_finished_session_from_before_launch_is_not_replayed():
    d = j.JourneyDirector()
    assert d.update(link=FLOW, quality=GOOD, session=_done("saved"), now=0).chapter == j.WALK


def test_new_recording_cuts_a_beat_short():
    d = j.JourneyDirector()
    d.update(link=FLOW, session=_rec(10), now=0)
    d.update(link=FLOW, session=_done("aborted"), now=1)
    assert d.update(link=FLOW, session=_rec(5, started=300, now=301), now=2).chapter == j.GATHER


def test_every_chapter_has_copy():
    for key in j.ORDER:
        meta = j.CHAPTERS[key]
        assert meta["title"] and meta["status"] and meta["line"]
        assert meta["level"] in ("good", "warning", "off", "idle")


if __name__ == "__main__":
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
    print("journey tests passed")
