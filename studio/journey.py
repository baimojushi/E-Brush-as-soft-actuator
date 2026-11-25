"""The acquisition journey of the goat (山羊) and the marten (黄貂).

Qt-free and side-effect-free: ``JourneyDirector.update`` reads the same
dictionaries the Studio already publishes (brush link status, acquisition
quality, acquisition session) and answers which chapter of the story is on
screen.  The story only *reports* state; every number it carries comes from
the receiver counters or the session record, never from animation time.

    rest      歇脚  brush not connected         goat lies down, marten asleep on its back
    wake      醒来  connected, no valid DATA     marten sits up and looks around
    walk      上路  DATA flowing, quality good   the two set off over the hills
    headwind  逆风  DATA flowing, quality warns  goat leans into the wind, marten holds on
    gather    拾穗  a recording is running       marten gathers seeds into the basket
    arrive    到站  recording saved              basket set down, the seal is stamped
    scatter   散落  recording failed / aborted   basket tips, the friends look back

``arrive`` and ``scatter`` are short story beats (``hold_s``), after which the
chapter follows the live link again.
"""
from __future__ import annotations

from dataclasses import dataclass, field

REST, WAKE, WALK, HEADWIND, GATHER, ARRIVE, SCATTER = (
    "rest", "wake", "walk", "headwind", "gather", "arrive", "scatter")

CHAPTERS = {
    REST: {"title": "歇脚", "status": "毛笔未连接", "level": "off",
           "line": "山羊卧在草坡上，黄貂在它背上睡着了。连接毛笔后它们会醒来。"},
    WAKE: {"title": "醒来", "status": "等待数据", "level": "warning",
           "line": "黄貂醒了，竖起耳朵张望：设备已连接，正在等第一批合法 DATA。"},
    WALK: {"title": "上路", "status": "数据流动", "level": "good",
           "line": "两位朋友出发了。山羊的步频跟随实际接收速率。"},
    HEADWIND: {"title": "逆风", "status": "质量需关注", "level": "warning",
               "line": "起风了：数据在流动，但采集质量需要检查。"},
    GATHER: {"title": "拾穗", "status": "录制中", "level": "good",
             "line": "黄貂沿路拾起金色的种子放进竹篓；每颗种子代表一批已写入日志的数据帧。"},
    ARRIVE: {"title": "到站", "status": "日志已保存", "level": "good",
             "line": "竹篓放下，盖上朱印：原始日志已关闭，移交清单已生成。"},
    SCATTER: {"title": "散落", "status": "录制未保存", "level": "warning",
              "line": "竹篓翻了，种子散了一地：这次录制没有生成移交清单。"},
}
ORDER = (REST, WAKE, WALK, HEADWIND, GATHER, ARRIVE, SCATTER)

FRAMES_PER_SEED = 100          # one gathered seed per 100 logged frames (0.5 s at 200 Hz)
DESIGN_HZ = 200.0


@dataclass(frozen=True)
class GatherProgress:
    frames: int
    minimum_frames: int
    elapsed_s: float
    max_s: float
    seeds: int

    @property
    def enough(self):
        return self.frames >= self.minimum_frames

    @property
    def trip(self):
        """Share of the safety time limit already used, 0..1."""
        return max(0.0, min(1.0, self.elapsed_s / self.max_s)) if self.max_s > 0 else 0.0


@dataclass(frozen=True)
class JourneyView:
    chapter: str
    entered_at: float
    previous: str | None
    speed: float = 0.0                    # walking pace, 1.0 = design rate
    gather: GatherProgress | None = None
    outcome: dict = field(default_factory=dict)
    detail: str = ""

    @property
    def title(self):
        return CHAPTERS[self.chapter]["title"]

    @property
    def lamp_level(self):
        return CHAPTERS[self.chapter]["level"]

    @property
    def lamp_text(self):
        return f"{self.title} · {CHAPTERS[self.chapter]['status']}"

    @property
    def tooltip(self):
        lines = [f"{self.title}：{CHAPTERS[self.chapter]['line']}"]
        if self.detail:
            lines.append(self.detail)
        lines.append("动画只作概览；判断数据质量请以“采集质量”面板为准。")
        return "\n".join(lines)


def _finish_key(session):
    if not session or session.get("active") or session.get("state") not in ("saved", "failed", "aborted"):
        return None
    return (session.get("workflow_id"), session.get("recording_index"), session.get("finished_unix"))


class JourneyDirector:
    def __init__(self, minimum_frames=150, hold_s=6.0):
        self.minimum_frames = int(minimum_frames)
        self.hold_s = float(hold_s)
        self._view = None
        self._seen_finish = None
        self._first = True
        self._beat = None               # (chapter, started, outcome)

    @property
    def view(self):
        return self._view

    def update(self, *, link=None, quality=None, session=None, now=0.0):
        link, quality, session = link or {}, quality or {}, session or {}
        now = float(now)
        finish = _finish_key(session)
        if self._first:
            # A recording that ended before this window opened is history, not a beat.
            self._seen_finish, self._first = finish, False
        elif finish is not None and finish != self._seen_finish:
            self._seen_finish = finish
            chapter = ARRIVE if session.get("state") == "saved" else SCATTER
            self._beat = (chapter, now, {
                "state": session.get("state"), "frames": int(session.get("frames") or 0),
                "reason": session.get("reason") or "", "manifest": session.get("manifest")})
        if self._beat and now - self._beat[1] >= self.hold_s:
            self._beat = None

        speed, gather, detail, outcome = 0.0, None, "", {}
        if session.get("active") or session.get("state") == "recording":
            chapter = GATHER
            gather = self._gather(session)
            self._beat = None
            detail = (f"已写入 {gather.frames} 帧，用时 {gather.elapsed_s:.1f} / {gather.max_s:.0f} 秒；"
                      + ("已达到最少帧数。" if gather.enough else f"至少需要 {gather.minimum_frames} 帧。"))
            speed = self._speed(quality)
        elif self._beat:
            chapter, _started, outcome = self._beat
            detail = (f"共写入 {outcome['frames']} 帧。" if chapter == ARRIVE
                      else (outcome["reason"] or "录制已结束但未保存。"))
        elif link.get("streaming_data"):
            warn = quality.get("severity") == "warning"
            chapter = HEADWIND if warn else WALK
            speed = self._speed(quality)
            hz = quality.get("host_receive_hz")
            detail = (quality.get("summary") or "") if warn else (
                f"接收速率 {hz} Hz（设计目标 {DESIGN_HZ:.0f} Hz）。" if hz is not None else "接收速率测量中。")
        elif link.get("connected"):
            chapter = WAKE
        else:
            chapter = REST

        prev = self._view
        if prev is None or prev.chapter != chapter:
            entered, previous = now, (prev.chapter if prev else None)
        else:
            entered, previous = prev.entered_at, prev.previous
        self._view = JourneyView(chapter, entered, previous, speed, gather, outcome, detail)
        return self._view

    def _gather(self, session):
        frames = max(0, int(session.get("frames") or 0))
        started = session.get("started_unix")
        now_unix = session.get("now_unix")
        elapsed = 0.0
        if started is not None:
            import time
            elapsed = max(0.0, float(now_unix if now_unix is not None else time.time()) - float(started))
        return GatherProgress(frames, self.minimum_frames, elapsed,
                              float(session.get("max_duration_seconds") or 60.0), frames // FRAMES_PER_SEED)

    @staticmethod
    def _speed(quality):
        hz = quality.get("host_receive_hz")
        if hz is None:
            return 0.8
        return max(0.25, min(1.2, float(hz) / DESIGN_HZ))
