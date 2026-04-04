#!/usr/bin/env python3
"""Render a compact Robinson world map showing all 40 Sentinel-2 letter and digit tiles."""

from __future__ import annotations

import json
import math
from pathlib import Path

import cartopy.crs as ccrs
import cartopy.feature as cfeature
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.lines import Line2D

REPO_ROOT = Path(__file__).resolve().parent.parent
MANIFEST_PATH = Path(__file__).resolve().parent / "manifest.json"
OUT_PATH = REPO_ROOT / "assets" / "world_map.png"

LETTER_COLOR = "#111827"
DIGIT_COLOR = "#d9480f"


def resolve_badge_positions(
    anchors: np.ndarray,
    min_dist: float = 920_000.0,
    pull: float = 0.045,
    steps: int = 350,
) -> np.ndarray:
    """Spread overlapping projected points deterministically while keeping short anchors."""
    n = len(anchors)
    pos = anchors.astype(float).copy()

    # Golden-angle deterministic micro-jitter so nearly coincident tiles (e.g. Finger Lakes) separate cleanly
    golden = math.pi * (3.0 - math.sqrt(5.0))
    for i in range(n):
        angle = i * golden
        pos[i, 0] += 40_000.0 * math.cos(angle)
        pos[i, 1] += 40_000.0 * math.sin(angle)

    for _ in range(steps):
        disp = np.zeros_like(pos)
        for i in range(n):
            for j in range(i + 1, n):
                dx = pos[i, 0] - pos[j, 0]
                dy = pos[i, 1] - pos[j, 1]
                d = math.hypot(dx, dy)
                if d < min_dist:
                    if d < 1e-6:
                        dx, dy, d = 1.0, 0.0, 1.0
                    push = 0.55 * (min_dist - d) / d
                    disp[i, 0] += dx * push
                    disp[i, 1] += dy * push
                    disp[j, 0] -= dx * push
                    disp[j, 1] -= dy * push

        pos += disp
        # Gentle spring toward geographic anchor so isolated tiles stay centered on their true location
        pos += pull * (anchors - pos)
        pos[:, 0] = np.clip(pos[:, 0], -1.62e7, 1.62e7)
        pos[:, 1] = np.clip(pos[:, 1], -8.0e6, 8.0e6)

    return pos


def main() -> None:
    records = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    proj = ccrs.Robinson()
    geod = ccrs.PlateCarree()

    lngs = [r["lng"] for r in records]
    lats = [r["lat"] for r in records]
    xyz = proj.transform_points(geod, np.array(lngs), np.array(lats))
    anchors = xyz[:, :2]
    badges = resolve_badge_positions(anchors)

    fig = plt.figure(figsize=(10.5, 5.4), dpi=220, facecolor="white")
    ax = fig.add_subplot(1, 1, 1, projection=proj)
    ax.set_global()
    ax.set_facecolor("#edf3f7")

    ax.add_feature(cfeature.LAND, facecolor="#e1e6ea", edgecolor="none", zorder=1)
    ax.add_feature(cfeature.COASTLINE, edgecolor="#9aa6b2", linewidth=0.55, zorder=2)
    ax.add_feature(cfeature.BORDERS, edgecolor="#cbd3db", linewidth=0.35, zorder=2)

    spine = ax.spines.get("geo")
    if spine is not None:
        spine.set_edgecolor("#aebbc7")
        spine.set_linewidth(0.85)

    for rec, (ax0, ay0), (bx, by) in zip(records, anchors, badges):
        is_digit = rec["letter"].isdigit()
        color = DIGIT_COLOR if is_digit else LETTER_COLOR
        dist = math.hypot(bx - ax0, by - ay0)

        ax.scatter(
            [ax0],
            [ay0],
            s=14,
            c=color,
            edgecolors="white",
            linewidths=0.45,
            zorder=4,
        )
        if dist > 260_000.0:
            ax.plot(
                [ax0, bx],
                [ay0, by],
                color="#475569",
                linewidth=0.75,
                alpha=0.85,
                zorder=3,
            )

        ax.scatter(
            [bx],
            [by],
            s=155,
            c=color,
            edgecolors="white",
            linewidths=1.05,
            zorder=5,
        )
        ax.text(
            bx,
            by,
            rec["letter"],
            color="white",
            fontsize=7.2,
            fontweight="bold",
            fontfamily="DejaVu Sans",
            ha="center",
            va="center_baseline",
            zorder=6,
        )

    n_letters = sum(not r["letter"].isdigit() for r in records)
    n_digits = sum(r["letter"].isdigit() for r in records)
    handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            color="none",
            markerfacecolor=LETTER_COLOR,
            markeredgecolor="white",
            markeredgewidth=1.0,
            markersize=8.5,
            label=f"Letters (A\u2013Z, {n_letters} tiles)",
        ),
        Line2D(
            [0],
            [0],
            marker="o",
            color="none",
            markerfacecolor=DIGIT_COLOR,
            markeredgecolor="white",
            markeredgewidth=1.0,
            markersize=8.5,
            label=f"Numbers (0\u20139, {n_digits} tiles)",
        ),
    ]
    ax.legend(
        handles=handles,
        loc="lower left",
        bbox_to_anchor=(0.015, 0.03),
        frameon=True,
        facecolor="white",
        edgecolor="#cbd3db",
        framealpha=0.94,
        fontsize=8.5,
        handletextpad=0.45,
        borderpad=0.5,
    )

    ax.set_title(
        "Your Name in Sentinel-2 \u2014 Tile Locations",
        fontsize=12.5,
        fontweight="bold",
        color="#0f172a",
        pad=8,
    )

    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(OUT_PATH, bbox_inches="tight", pad_inches=0.12, facecolor="white")
    plt.close(fig)
    print(f"Saved world map ({len(records)} tiles) -> {OUT_PATH}")


if __name__ == "__main__":
    main()
