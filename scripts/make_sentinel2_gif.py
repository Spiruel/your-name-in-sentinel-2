#!/usr/bin/env python3
"""Generate an animated GIF reproducing the staggered SENTINEL2 tile pop-up animation."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

REPO_ROOT = Path(__file__).resolve().parent.parent
IMAGES_DIR = REPO_ROOT / "images"
OUT_PATH = REPO_ROOT / "assets" / "sentinel2_popup.gif"

TILE_IDS = ["s_0", "e_0", "n_0", "t_0", "i_0", "n_0", "e_0", "l_0", "2_0"]

BG_COLOR = (245, 245, 245)  # #f5f5f5 from assets/style.css
TILE_W = 80
TILE_H = 192
GAP = 8
PAD_X = 24
PAD_Y = 32

CANVAS_W = PAD_X * 2 + len(TILE_IDS) * TILE_W + (len(TILE_IDS) - 1) * GAP  # 832 px
CANVAS_H = PAD_Y * 2 + TILE_H  # 256 px

MAX_SHIFT_Y = 18
FRAME_MS = 50  # 20 fps

IN_STAGGER_MS = 150
IN_DUR_MS = 500
SETTLED_HOLD_MS = 2000
OUT_STAGGER_MS = 120
OUT_DUR_MS = 400
BLANK_HOLD_MS = 250


def ease_in_out(x: float) -> float:
    """Evaluate CSS cubic-bezier(0.42, 0.0, 0.58, 1.0) at normalized time x in [0, 1]."""
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0

    p1x, p1y = 0.42, 0.0
    p2x, p2y = 0.58, 1.0

    # Solve B_x(u) = x via bisection for monotonic mapping u -> x
    lo, hi = 0.0, 1.0
    for _ in range(20):
        u = 0.5 * (lo + hi)
        inv = 1.0 - u
        bx = 3.0 * inv * inv * u * p1x + 3.0 * inv * u * u * p2x + u * u * u
        if bx < x:
            lo = u
        else:
            hi = u

    u = 0.5 * (lo + hi)
    inv = 1.0 - u
    return 3.0 * inv * inv * u * p1y + 3.0 * inv * u * u * p2y + u * u * u


def render_frame(tiles: list[Image.Image], progresses: list[float]) -> Image.Image:
    """Composite tiles onto #f5f5f5 at progress p in [0, 1] per tile."""
    canvas = Image.new("RGB", (CANVAS_W, CANVAS_H), BG_COLOR)
    bg_alpha_base = canvas.convert("RGBA")

    for idx, (tile, raw_p) in enumerate(zip(tiles, progresses)):
        p = ease_in_out(raw_p)
        if p <= 0.002:
            continue
        x = PAD_X + idx * (TILE_W + GAP)
        y = PAD_Y + int(round(MAX_SHIFT_Y * (1.0 - p)))

        if p >= 0.998:
            bg_alpha_base.paste(tile, (x, y))
        else:
            layer = tile.copy()
            layer.putalpha(int(round(255 * p)))
            bg_alpha_base.alpha_composite(layer, (x, y))

    return bg_alpha_base.convert("RGB")


def build_timeline(tiles: list[Image.Image]) -> tuple[list[Image.Image], list[int]]:
    frames: list[Image.Image] = []
    durations: list[int] = []
    n = len(tiles)

    # 1. Brief blank initial hold matching page load before first tile pops up
    frames.append(render_frame(tiles, [0.0] * n))
    durations.append(BLANK_HOLD_MS)

    # 2. Staggered pop-in (150ms stagger, 500ms slide+fade each)
    total_in_ms = (n - 1) * IN_STAGGER_MS + IN_DUR_MS
    for t_ms in range(FRAME_MS, total_in_ms, FRAME_MS):
        progs = [
            max(0.0, min(1.0, (t_ms - idx * IN_STAGGER_MS) / IN_DUR_MS))
            for idx in range(n)
        ]
        frames.append(render_frame(tiles, progs))
        durations.append(FRAME_MS)

    # 3. Hold completely settled SENTINEL2 view
    frames.append(render_frame(tiles, [1.0] * n))
    durations.append(SETTLED_HOLD_MS)

    # 4. Staggered pop-out (120ms stagger, 400ms fade+drop each)
    total_out_ms = (n - 1) * OUT_STAGGER_MS + OUT_DUR_MS
    for t_ms in range(FRAME_MS, total_out_ms, FRAME_MS):
        progs = [
            max(0.0, min(1.0, 1.0 - (t_ms - idx * OUT_STAGGER_MS) / OUT_DUR_MS))
            for idx in range(n)
        ]
        frames.append(render_frame(tiles, progs))
        durations.append(FRAME_MS)

    return frames, durations


def main() -> None:
    tiles = [
        Image.open(IMAGES_DIR / f"{tid}.jpg")
        .convert("RGBA")
        .resize((TILE_W, TILE_H), Image.Resampling.LANCZOS)
        for tid in TILE_IDS
    ]

    rgb_frames, durations = build_timeline(tiles)

    # Build one shared 256-color palette from the full settled view so fades never shimmer
    settled = render_frame(tiles, [1.0] * len(tiles))
    palette_master = settled.quantize(colors=256, method=Image.Quantize.MEDIANCUT)
    p_frames = [
        f.quantize(palette=palette_master, dither=Image.Dither.FLOYDSTEINBERG)
        for f in rgb_frames
    ]

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    p_frames[0].save(
        OUT_PATH,
        format="GIF",
        save_all=True,
        append_images=p_frames[1:],
        duration=durations,
        loop=0,
        optimize=True,
    )
    size_kb = OUT_PATH.stat().st_size / 1024.0
    total_sec = sum(durations) / 1000.0
    print(
        f"Saved GIF: {OUT_PATH} | {CANVAS_W}x{CANVAS_H} | "
        f"{len(p_frames)} frames | {total_sec:.2f}s loop | {size_kb:.1f} KB"
    )


if __name__ == "__main__":
    main()
