"""Live SAM3 segmentation over the streaming WebSocket (`/v1/video/stream`).

Batch `/video/segment` stays the tool for saved clips (see sam3_client.py and
sam3_video_jobs.py). Live interaction uses this per-frame session instead: one
JPEG up, one mask back, ~0.7-1.0 s per frame on the current 6015 service.

The public surface mirrors SAM3Client (submit/latest/health/prompt) so the GUI
can swap implementations without knowing which one it got.
"""
from __future__ import annotations

import asyncio
import base64
import binascii
import json
import threading
import time
from dataclasses import dataclass

import cv2
import numpy as np
import requests

from sam3_client import SamResult

MAX_MASK_BYTES = 16 * 1024 * 1024
SESSION_FRAME_LIMIT = 350          # server caps a session at max_frames=400


@dataclass
class _Frame:
    rgb: np.ndarray
    frame_id: int
    host_ns: int
    camera_context: object
    prompt: str


class Sam3StreamClient:
    """One WebSocket session, latest-frame-wins, no backlog by design."""

    def __init__(self, stream_url: str, api_key: str = "", prompt: str = "brush",
                 jpeg_quality: int = 88, timeout_s: float = 15.0,
                 min_interval_s: float = 0.0, clip_frames: int = 1, clip_fps: int = 30,
                 hold_s: float = 0.5, prob_thresh: float | None = 0.1):
        self.stream_url = stream_url
        self.api_key = api_key or ""
        self.prompt = prompt
        self.jpeg_quality = int(jpeg_quality)
        self.timeout = float(timeout_s)
        self.min_interval = float(min_interval_s)
        # The service's built-in cut is 0.5 and our candidates sit at ~0.52, so an
        # explicit low threshold is what buys margin (measured 0/20 -> 16/20).
        self.prob_thresh = None if prob_thresh is None else float(prob_thresh)
        # Keep the last mask briefly so a single missed frame does not blink the
        # overlay; the result is tagged stale_ms so callers can tell held data.
        self.hold_s = max(0.0, float(hold_s))
        self._last_good = None
        # Kept for GUI compatibility: streaming sends one frame per request.
        self.clip_frames = int(clip_frames)
        self.clip_fps = int(clip_fps)

        self._lock = threading.Lock()
        self._pending: _Frame | None = None
        self._result: SamResult | None = None
        self._stop = threading.Event()
        self._session_id = ""
        self._connected = False
        self._reconnects = 0
        self._frames_sent = 0
        self._health_url = self._http_base(stream_url) + "/health/ready"

        self.thread = threading.Thread(target=self._thread_main, name="SAM3Stream", daemon=True)
        self.thread.start()

    # ---- compatibility surface -------------------------------------------
    @staticmethod
    def _http_base(url: str) -> str:
        for scheme, prefix in (("wss://", "https://"), ("ws://", "http://")):
            if url.startswith(scheme):
                url = prefix + url[len(scheme):]
        return url.rsplit("/v1/", 1)[0] if "/v1/" in url else url.rstrip("/")

    def _headers(self):
        return {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}

    def health(self):
        r = requests.get(self._health_url, headers=self._headers(), timeout=5)
        r.raise_for_status()
        return r.json()

    def submit(self, rgb: np.ndarray, frame_id: int, host_ns: int, camera_context: object = None):
        with self._lock:
            # Latest wins: an unprocessed older frame is worth nothing.
            self._pending = _Frame(np.asarray(rgb).copy(), int(frame_id), int(host_ns),
                                   camera_context, str(self.prompt))

    def latest(self):
        with self._lock:
            return self._result

    def status(self):
        with self._lock:
            return {"mode": "stream", "connected": self._connected,
                    "session_id": self._session_id, "reconnects": self._reconnects,
                    "frames_sent": self._frames_sent, "url": self.stream_url}

    def close(self):
        self._stop.set()
        self.thread.join(timeout=3.0)

    # ---- internals -------------------------------------------------------
    def _publish(self, res: SamResult):
        with self._lock:
            self._result = res

    def _take(self) -> _Frame | None:
        with self._lock:
            item, self._pending = self._pending, None
        return item

    def _thread_main(self):
        try:
            asyncio.run(self._loop())
        except Exception as exc:                       # pragma: no cover - thread guard
            self._publish(SamResult(-1, time.perf_counter_ns(), None, 0, None, 0.0,
                                    f"{type(exc).__name__}: {exc}", self.prompt, None))

    async def _loop(self):
        backoff = 1.0
        while not self._stop.is_set():
            try:
                await self._session()
                backoff = 1.0
            except Exception as exc:
                with self._lock:
                    self._connected = False
                self._publish(SamResult(-1, time.perf_counter_ns(), None, 0, None, 0.0,
                                        f"{type(exc).__name__}: {exc}", self.prompt, None))
                self._stop.wait(backoff)
                backoff = min(backoff * 2, 10.0)
                with self._lock:
                    self._reconnects += 1

    async def _session(self):
        import websockets

        # The prompt is fixed when the session starts; a change needs a new session.
        session_prompt = self.prompt
        kwargs = {"additional_headers": self._headers()} if self.api_key else {}
        try:
            ws = await websockets.connect(self.stream_url, max_size=None, **kwargs)
        except TypeError:                              # older websockets kwarg name
            ws = await websockets.connect(self.stream_url, max_size=None,
                                          extra_headers=self._headers())
        async with ws:
            start_msg = {"type": "start", "prompt": session_prompt}
            if self.prob_thresh is not None:
                start_msg["output_prob_thresh"] = self.prob_thresh
            await ws.send(json.dumps(start_msg))
            ready = json.loads(await asyncio.wait_for(ws.recv(), self.timeout))
            if ready.get("type") != "ready":
                raise RuntimeError(f"unexpected ready message: {str(ready)[:160]}")
            with self._lock:
                self._connected = True
                self._session_id = str(ready.get("session_id", ""))
            sent = 0
            last_send = 0.0
            while not self._stop.is_set():
                if self.prompt != session_prompt:
                    return
                item = self._take()
                if item is None:
                    await asyncio.sleep(0.03)
                    continue
                wait = self.min_interval - (time.perf_counter() - last_send)
                if wait > 0:
                    await asyncio.sleep(wait)
                last_send = time.perf_counter()
                await self._send_frame(ws, item)
                sent += 1
                if sent >= SESSION_FRAME_LIMIT:
                    # Rotate before the server's max_frames; state is per-frame anyway.
                    return

    async def _send_frame(self, ws, item: _Frame):
        t0 = time.perf_counter()
        bgr = np.ascontiguousarray(item.rgb[:, :, ::-1])
        ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, self.jpeg_quality])
        if not ok:
            self._publish(SamResult(item.frame_id, item.host_ns, None, 0, None, 0.0,
                                    "JPEG encode failed", item.prompt, item.camera_context))
            return
        try:
            await ws.send(buf.tobytes())
            raw = await asyncio.wait_for(ws.recv(), self.timeout)
        except asyncio.TimeoutError:
            self._publish(SamResult(item.frame_id, item.host_ns, None, 0, None,
                                    (time.perf_counter() - t0) * 1000,
                                    "stream timeout", item.prompt, item.camera_context))
            raise
        latency = (time.perf_counter() - t0) * 1000
        with self._lock:
            self._frames_sent += 1
        payload = json.loads(raw if isinstance(raw, str) else raw.decode("utf-8"))
        mask, score, bbox, err = self._decode(payload, item.rgb.shape[:2])
        stale_ms = None
        if mask is None and self._last_good is not None:
            age_ms = (time.monotonic() - self._last_good[0]) * 1000.0
            if self.hold_s > 0 and age_ms <= self.hold_s * 1000.0:
                mask, score, bbox = self._last_good[1], self._last_good[2], self._last_good[3]
                stale_ms = round(age_ms, 1)
                err = ""
        elif mask is not None:
            self._last_good = (time.monotonic(), mask, score, bbox)
        self._publish(SamResult(item.frame_id, item.host_ns, mask, score, bbox, latency,
                                err, item.prompt, item.camera_context))

    @staticmethod
    def _decode(payload: dict, source_shape: tuple[int, int]):
        objects = payload.get("objects") or []
        if not isinstance(objects, list) or not objects:
            return None, 0.0, None, "no objects detected"
        best, best_score = None, -1.0
        for obj in objects:
            png = obj.get("mask_png_base64")
            if not png:
                continue
            try:
                raw = base64.b64decode(png, validate=True)
            except (ValueError, binascii.Error):
                continue
            if len(raw) > MAX_MASK_BYTES:
                continue
            m = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
            if m is None:
                continue
            if m.shape != source_shape:
                m = cv2.resize(m, (source_shape[1], source_shape[0]),
                               interpolation=cv2.INTER_NEAREST)
            score = float(obj.get("score", 0.0) or 0.0)
            if score > best_score:
                best, best_score = m > 127, score
        if best is None:
            return None, 0.0, None, "no usable mask in stream response"
        ys, xs = np.nonzero(best)
        if not len(xs):
            return None, 0.0, None, "empty mask"
        return best, best_score, (int(xs.min()), int(ys.min()),
                                  int(xs.max()) + 1, int(ys.max()) + 1), ""
