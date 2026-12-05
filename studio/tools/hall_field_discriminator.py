# -*- coding: utf-8 -*-
"""2 分钟判别：Hall 的 B 是"笔固连"还是"位置相关"。

四步，每步 4 秒：
  1 位置A 朝向①   2 位置A 朝向②(翻面)
  3 位置B(平移约10cm) 朝向①   4 位置B 朝向②(翻面)

判读：
  B 随朝向变、不随位置变  -> 外部均匀场，硬磁常偏置模型可用
  B 随位置变、不随朝向变  -> 外部场位置相关，常偏置模型无意义
  B 四步都不变            -> 笔固连磁体主导，Hall 不能当罗盘
  其它                     -> 需进一步查 SET/RESET

只读：不写任何项目配置。
"""
from __future__ import annotations

import math
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(r"D:\项目\交互艺术\书法微更新\E-Brush-as-soft-actuator")
sys.path.insert(0, str(ROOT / "studio"))

from sources import BrushSource  # noqa: E402

STEPS = [
    ("A1", "位置A · 朝向①：把笔放到桌面左侧，笔尖朝你的右边，保持不动。"),
    ("A2", "位置A · 朝向②：笔尖不要离开原位，把笔翻个面（约 180°），保持不动。"),
    ("B1", "位置B · 朝向①：把笔整体平移到桌面右侧约 10 cm 处，笔尖朝你的右边，保持不动。"),
    ("B2", "位置B · 朝向②：笔尖不要离开原位，把笔翻个面（约 180°），保持不动。"),
]
SECONDS = 10.0


def beep(freq=1200, ms=120):
    try:
        import winsound
        winsound.Beep(freq, ms)
    except Exception:
        pass


def main():
    src = BrushSource(ROOT, port=None, baud=921600, transport="ble",
                      ble_name="EBrush-C3")
    src.start()
    print("连接 EBrush-C3 ...", flush=True)
    t0 = time.monotonic()
    while time.monotonic() - t0 < 15:
        if src.status().get("streaming_data"):
            break
        time.sleep(0.2)
    if not src.status().get("streaming_data"):
        print("[FATAL] 15 秒内没有数据流")
        src.close()
        return 2

    results = {}
    try:
        for tag, text in STEPS:
            print(f"\n[{tag}] {text}", flush=True)
            print(f"      你有 {SECONDS:.0f} 秒，最后 3 秒会听到倒计时。", flush=True)
            beep(1400, 150)
            buf = []
            t0 = time.monotonic()
            last_count = None
            while time.monotonic() - t0 < SECONDS:
                left = SECONDS - (time.monotonic() - t0)
                if left <= 3.0:
                    c = int(math.ceil(left))
                    if c != last_count and c > 0:
                        last_count = c
                        beep(1000, 60)
                b = src.latest()
                if b and "bx_mT" in b:
                    try:
                        v = np.array([float(b["bx_mT"]), float(b["by_mT"]),
                                      float(b["bz_mT"])])
                        if np.isfinite(v).all():
                            buf.append(v)
                    except (TypeError, ValueError):
                        pass
                time.sleep(0.01)
            beep(700, 200)
            if len(buf) < 50:
                print(f"  [WARN] 样本不足：{len(buf)}", flush=True)
                results[tag] = None
                continue
            arr = np.array(buf)
            results[tag] = arr.mean(axis=0)
            print(f"  B = {np.round(results[tag], 4)}  |B| = {np.linalg.norm(results[tag]):.4f} mT  n={len(buf)}",
                  flush=True)
    finally:
        src.close()

    print("\n=== 判读 ===")
    if any(v is None for v in results.values()):
        print("数据不完整，无法判读。")
        return 3

    A1, A2, B1, B2 = results["A1"], results["A2"], results["B1"], results["B2"]
    d_orient_A = float(np.linalg.norm(A1 - A2))
    d_orient_B = float(np.linalg.norm(B1 - B2))
    d_pos_1 = float(np.linalg.norm(A1 - B1))
    d_pos_2 = float(np.linalg.norm(A2 - B2))
    scale = float(np.mean([np.linalg.norm(v) for v in results.values()]))

    print(f"朝向改变引起的 B 变化：位置A {d_orient_A:.4f} mT, 位置B {d_orient_B:.4f} mT")
    print(f"位置改变引起的 B 变化：朝向① {d_pos_1:.4f} mT, 朝向② {d_pos_2:.4f} mT")
    print(f"参考场强 |B| ≈ {scale:.4f} mT\n")

    if max(d_orient_A, d_orient_B) < 0.05 * scale and max(d_pos_1, d_pos_2) < 0.05 * scale:
        print("→ B 四步都不变：笔固连磁体主导，Hall 不能当罗盘，硬磁常偏置标定无意义。")
    elif max(d_orient_A, d_orient_B) > 2 * max(d_pos_1, d_pos_2):
        print("→ B 随朝向变、几乎不随位置变：外部均匀场，硬磁常偏置模型可用。")
    elif max(d_pos_1, d_pos_2) > 2 * max(d_orient_A, d_orient_B):
        print("→ B 随位置变、几乎不随朝向变：外部场位置相关，常偏置模型无意义。")
    else:
        print("→ 两者都显著：场既不均匀也不单一，需进一步查 SET/RESET 与局部磁源。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())