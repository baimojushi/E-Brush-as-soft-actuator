"""Keep workbench/design/tokens.json in step with studio/material_theme.py.

The shell reads its palette from tokens.json so it never imports studio code;
this script copies E-Brush's palette in (and ``--check`` fails when they differ).
Shell-only tokens (hero card, cards, constellation) live in SHELL below.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "workbench" / "design" / "tokens.json"

SHELL = {
    "light": {
        "hero_top": "#22514F", "hero_bottom": "#0E2729", "hero_glow": "#3A7772", "hero_ink": "#F6F1E4",
        "hero_muted": "#A9C1BA", "hero_gold": "#D9B26F", "node_fill": "#153B3C",
        "road": "#F6F1E4", "road_alpha": 0.075, "dash": "#F6F1E4", "dash_alpha": 0.55,
        "card": "#FBF8F0", "tile_bg": "#D3E4DC", "tile_fg": "#1F5F5E", "tag_bg": "#E8E2D2",
        "disc": "#E8E2D2", "disabled": "#A4ACA6", "star": "#A9782E", "star_alpha": 0.42,
        "line": "#3F7F7A", "line_alpha": 0.12, "toast_bg": "#1C2F33", "toast_ink": "#FBF8F0",
        "range_far": "#9DBDB3", "range_near": "#6FA097", "range_alpha": 0.20,
    },
    "dark": {
        "hero_top": "#1C3B40", "hero_bottom": "#0A1518", "hero_glow": "#2C5A57", "hero_ink": "#F1E8D4",
        "hero_muted": "#9BB0AB", "hero_gold": "#D9B26F", "node_fill": "#12292D",
        "road": "#F1E8D4", "road_alpha": 0.06, "dash": "#F1E8D4", "dash_alpha": 0.45,
        "card": "#16282D", "tile_bg": "#20383E", "tile_fg": "#D9B26F", "tag_bg": "#20383E",
        "disc": "#1A3036", "disabled": "#5C7B79", "star": "#D9B26F", "star_alpha": 0.40,
        "line": "#BFD9CF", "line_alpha": 0.075, "toast_bg": "#ECE8DD", "toast_ink": "#101E22",
        "range_far": "#2A5C5B", "range_near": "#2F6B67", "range_alpha": 0.19,
    },
}


def studio_palettes():
    sys.path.insert(0, str(ROOT / "studio"))
    from material_theme import PALETTES  # Qt-free at import time
    return PALETTES


def build():
    return {"source": "studio/material_theme.py PALETTES + SHELL in tools/sync_design_tokens.py",
            "palettes": studio_palettes(), "shell": SHELL}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    data = build()
    text = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    if args.check:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current != text:
            print("tokens.json is out of date: run python tools/sync_design_tokens.py")
            return 1
        print("tokens.json matches studio/material_theme.py")
        return 0
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text, encoding="utf-8")
    print("wrote", TARGET.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
