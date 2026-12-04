#!/usr/bin/env python3
"""Fetch, mosaic, rotate, crop, and composite Sentinel-2 L2A letter tiles via Microsoft Planetary Computer."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import math
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np
import planetary_computer
import pystac_client
import rasterio
from PIL import Image, ImageDraw, ImageFont
from rasterio import transform as rtransform
from rasterio import warp
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
OUTPUT_SIZE = (300, 720)  # 5:12 portrait ratio matching NASA Your Name in Landsat (282x676)
ASPECT_RATIO = OUTPUT_SIZE[0] / OUTPUT_SIZE[1]
METERS_PER_DEG_LAT = 111_320.0

REPO_ROOT = Path(__file__).resolve().parent.parent
IMAGES_DIR = REPO_ROOT / "images"
MANIFEST_PATH = Path(__file__).resolve().parent / "manifest.json"
CONFIG_JS_PATH = REPO_ROOT / "letters_config.js"


@dataclass(frozen=True)
class Candidate:
    id: str
    letter: str
    title: str
    sub: str
    lat: float
    lng: float
    height_deg: float  # half-height of the 5:12 portrait frame in degrees latitude
    rotation: float = 0.0  # counter-clockwise degrees
    months: tuple[str, str] = ("06-01", "09-30")
    composite: str = "cir"  # visual | cir | swir | swir_veg
    years: tuple[int, ...] = (2024, 2023, 2025, 2022, 2021)


COMPOSITE_LAYER = {
    "visual": "1_TRUE_COLOR",
    "cir": "2_FALSE_COLOR",
    "swir": "4-FALSE-COLOR-URBAN",
    "swir_veg": "6-SWIR",
}


CANDIDATES: list[Candidate] = [
    # A
    Candidate("a_0", "A", "Lake Guakhmaz", "Azerbaijan", 40.6590, 47.1100, 0.026, 195.0, ("07-15", "09-30"), "swir"),
    # B
    Candidate("b_0", "B", "Madeira River", "Brazil", -7.6167, -62.9150, 0.135, 0.0, ("06-01", "09-30"), "visual"),
    # C
    Candidate("c_0", "C", "False River, Louisiana", "USA", 30.6440, -91.4580, 0.070, -20.0, ("06-01", "09-30"), "swir"),
    # D
    Candidate("d_0", "D", "Akimiski Island", "Canada", 53.0163, -81.3068, 0.620, -82.0, ("07-01", "09-30"), "visual"),
    # E
    Candidate("e_0", "E", "Jebel Ali Port, Dubai", "UAE", 24.9960, 55.0660, 0.056, -38.0, ("01-01", "12-31"), "visual"),
    # F
    Candidate("f_0", "F", "Mato Grosso", "Brazil", -13.8350, -55.2850, 0.072, -15.0, ("06-01", "08-31"), "cir"),
    # G
    Candidate("g_0", "G", "Amazon River", "Brazil", -2.6650, -67.1600, 0.195, -90.0, ("07-01", "09-30"), "cir"),
    # H
    Candidate("h_0", "H", "Istanbul Airport", "Turkey", 41.2625, 28.7410, 0.012, 0.0, ("06-01", "09-30"), "visual"),
    # I
    Candidate("i_0", "I", "Canandaigua Lake, New York", "USA", 42.7650, -77.3100, 0.135, 16.0, ("06-01", "09-30"), "swir"),
    Candidate("i_1", "I", "Seneca Lake, New York", "USA", 42.6800, -76.9100, 0.160, 0.0, ("06-01", "09-30"), "swir"),
    # J
    Candidate("j_0", "J", "Great Barrier Reef", "Australia", -18.3490, 146.8150, 0.140, 20.0, ("06-01", "09-30"), "visual"),
    # K
    Candidate("k_0", "K", "Samara Oblast", "Russia", 53.3475, 50.8920, 0.015, -8.0, ("06-01", "09-30"), "swir_veg"),
    # L
    Candidate("l_0", "L", "Sakha Republic", "Russia", 71.5368, 144.6610, 0.015, 100.0, ("07-01", "08-31"), "swir"),
    # M
    Candidate("m_0", "M", "Shenandoah River, Virginia", "USA", 38.7740, -78.4040, 0.038, -55.0, ("09-15", "11-15"), "swir"),
    # N
    Candidate("n_0", "N", "Isabela", "Philippines", 16.9010, 122.3365, 0.017, 36.0, ("01-01", "12-31"), "swir"),
    # O
    Candidate("o_0", "O", "Crater Lake, Oregon", "USA", 42.9361, -122.1013, 0.075, 0.0, ("07-15", "09-30"), "visual"),
    Candidate("o_1", "O", "Lake Bosumtwi", "Ghana", 6.5040, -1.4110, 0.085, 0.0, ("11-01", "03-31"), "swir"),
    # P
    Candidate("p_0", "P", "Bolívar State", "Venezuela", 6.9647, -64.8588, 0.013, 2.0, ("12-01", "04-15"), "swir"),
    # Q
    Candidate("q_0", "Q", "Lake Manicouagan, Quebec", "Canada", 51.3000, -68.7000, 0.780, 38.0, ("07-01", "09-25"), "swir"),
    # R
    Candidate("r_0", "R", "Kolyma Lowland, Sakha", "Russia", 66.9752, 151.9640, 0.023, 30.0, ("07-01", "09-10"), "swir"),
    # S
    Candidate("s_0", "S", "Rio Chapare, Bolivia", "Bolivia", -16.9350, -65.2290, 0.025, 10.0, ("06-01", "09-30"), "swir"),
    Candidate("s_1", "S", "Canyonlands The Loop, Utah", "USA", 38.2680, -109.9220, 0.032, 95.0, ("05-01", "10-15"), "swir"),
    # T
    Candidate("t_0", "T", "Liwa Oasis, UAE", "UAE", 23.3100, 53.7950, 0.310, 174.0, ("01-01", "12-31"), "cir"),
    # U
    Candidate("u_0", "U", "Saarschleife, Germany", "Germany", 49.5000, 6.5440, 0.022, 138.0, ("05-01", "09-30"), "swir"),
    Candidate("u_1", "U", "Horseshoe Bend, Arizona", "USA", 36.8790, -111.5090, 0.025, -90.0, ("05-01", "10-15"), "swir"),
    # V
    Candidate("v_0", "V", "Cellina & Meduna Rivers", "Italy", 46.1000, 12.7570, 0.095, -8.0, ("06-01", "09-30"), "visual"),
    # W
    Candidate("w_0", "W", "Goosenecks State Park, Utah", "USA", 37.1700, -109.9270, 0.048, -22.0, ("05-01", "10-15"), "swir"),
    # X
    Candidate("x_0", "X", "San Francisco Airport Runways", "USA", 37.6182, -122.3748, 0.017, -12.0, ("06-01", "10-15"), "visual"),
    # Y
    Candidate("y_0", "Y", "Tasman Glacier", "New Zealand", -43.5221, 170.8316, 0.085, 0.0, ("02-01", "04-15"), "visual"),
    # Z
    Candidate("z_0", "Z", "Tengzhou, Shandong", "China", 35.0882, 117.2092, 0.015, 0.0, ("01-01", "12-31"), "visual"),
    # Digits 0-9 (authentic Sentinel-2 L2A scenes inspired by NASA Your Name in Landsat locations)
    Candidate("0_0", "0", "Lake Waccamaw, North Carolina", "USA", 34.2880, -78.5123, 0.090, 0.0, ("06-01", "09-30"), "cir"),
    Candidate("1_0", "1", "Conesus Lake, New York", "USA", 42.7864, -77.7161, 0.105, 0.0, ("06-01", "09-30"), "visual"),
    Candidate("2_0", "2", "Great Fish River Nature Reserve", "South Africa", -33.0600, 26.8280, 0.058, 112.0, ("05-01", "09-30"), "swir"),
    Candidate("3_0", "3", "Northern Lights County, Alberta", "Canada", 57.8931, -118.0780, 0.0116, -14.0, ("06-01", "09-30"), "visual"),
    Candidate("4_0", "4", "Colorado Springs Airport, Colorado", "USA", 38.8025, -104.6910, 0.020, 0.0, ("05-01", "10-31"), "visual"),
    Candidate("5_0", "5", "Yukon", "Canada", 66.3405, -134.3505, 0.062, 0.0, ("07-01", "09-10"), "swir"),
    Candidate("6_0", "6", "Amazon River", "Peru", -4.1905, -73.3269, 0.085, 0.0, ("07-01", "09-30"), "visual"),
    Candidate("7_0", "7", "Evenkiysky District, Krasnoyarsk", "Russia", 59.9102, 102.6990, 0.0220, -140.0, ("06-15", "09-30"), "swir"),
    Candidate("8_0", "8", "Hudson Bay, Ontario", "Canada", 55.8580, -87.8820, 0.062, 10.0, ("07-15", "09-15"), "swir"),
    Candidate("9_0", "9", "Leipzig, Saxony", "Germany", 51.3060, 12.5495, 0.015, 18.0, ("05-01", "10-15"), "visual"),
]


def utm_epsg_for_point(lat: float, lng: float) -> str:
    zone = int((lng + 180.0) / 6.0) + 1
    code = (32600 if lat >= 0 else 32700) + zone
    return f"EPSG:{code}"


def target_utm_grid(cand: Candidate, grid_px: int) -> tuple[str, object, float, float, float]:
    """Return (dst_crs, dst_transform, half_w_m, half_h_m, pad_m) centered on cand."""
    dst_crs = utm_epsg_for_point(cand.lat, cand.lng)
    xs, ys = warp.transform("EPSG:4326", dst_crs, [cand.lng], [cand.lat])
    cx, cy = xs[0], ys[0]
    half_h_m = cand.height_deg * METERS_PER_DEG_LAT
    half_w_m = half_h_m * ASPECT_RATIO
    pad_m = 1.15 * math.hypot(half_w_m, half_h_m)
    dst_transform = rtransform.from_bounds(
        cx - pad_m, cy - pad_m, cx + pad_m, cy + pad_m, grid_px, grid_px
    )
    return dst_crs, dst_transform, half_w_m, half_h_m, pad_m


def make_search_bbox(lat: float, lng: float, height_deg: float) -> list[float]:
    half_w_deg = height_deg * ASPECT_RATIO
    pad_lat = 1.15 * math.hypot(height_deg, half_w_deg)
    cos_lat = max(math.cos(math.radians(lat)), 0.15)
    pad_lng = pad_lat / cos_lat
    return [lng - pad_lng, lat - pad_lat, lng + pad_lng, lat + pad_lat]


def normalize_band(band: np.ndarray, low_pct: float = 2.0, high_pct: float = 98.0) -> np.ndarray:
    valid = band[band > 0]
    if valid.size == 0:
        return np.zeros_like(band, dtype=np.uint8)
    lo, hi = np.percentile(valid, (low_pct, high_pct))
    if hi <= lo:
        hi = lo + 1.0
    scaled = np.clip((band.astype(np.float32) - lo) / (hi - lo), 0.0, 1.0)
    return (scaled * 255.0).astype(np.uint8)


def normalize_visual_rgb(rgb: np.ndarray) -> np.ndarray:
    valid = rgb[np.any(rgb > 0, axis=-1)]
    if valid.size == 0:
        return rgb.astype(np.uint8)
    lo = float(np.percentile(valid, 0.5))
    hi = float(np.percentile(valid, 99.5))
    if hi - lo < 40.0:
        return rgb.astype(np.uint8)
    stretched = np.clip((rgb.astype(np.float32) - lo) / (hi - lo), 0.0, 1.0) * 255.0
    blended = 0.65 * stretched + 0.35 * rgb.astype(np.float32)
    return np.clip(blended, 0.0, 255.0).astype(np.uint8)


def read_scl_mosaic(items: list, cand: Candidate) -> tuple[list, float, float]:
    """Mosaic SCL across same-date items until full coverage or items exhausted."""
    side = 160
    dst_crs, dst_transform, _, _, _ = target_utm_grid(cand, side)
    mosaic = np.zeros((side, side), dtype=np.uint8)
    used_items = []

    for it in items:
        if "SCL" not in it.assets:
            used_items.append(it)
            continue
        with rasterio.open(it.assets["SCL"].href) as src:
            with WarpedVRT(
                src,
                crs=dst_crs,
                transform=dst_transform,
                width=side,
                height=side,
                resampling=Resampling.nearest,
            ) as vrt:
                arr = vrt.read(1)
        fill_mask = (mosaic == 0) & (arr > 0)
        if np.any(fill_mask):
            mosaic[fill_mask] = arr[fill_mask]
            used_items.append(it)
        if np.count_nonzero(mosaic == 0) / mosaic.size <= 0.01:
            break

    if not used_items:
        used_items = items[:1]

    nodata_f = float(np.count_nonzero(mosaic == 0)) / mosaic.size
    cloud_f = float(np.count_nonzero(np.isin(mosaic, [8, 9, 10]))) / mosaic.size
    return used_items, nodata_f, cloud_f


def select_best_items(catalog: pystac_client.Client, cand: Candidate) -> tuple[list, float, float]:
    """Search seasonal windows and return (same_date_items, nodata_frac, cloud_frac)."""
    bbox = make_search_bbox(cand.lat, cand.lng, cand.height_deg)
    all_items = []
    seen_ids: set[str] = set()

    for yr in cand.years:
        m_start, m_end = cand.months
        # Handle year-wrapping ranges like ("11-15", "03-15")
        if m_start <= m_end:
            dt_range = f"{yr}-{m_start}T00:00:00Z/{yr}-{m_end}T23:59:59Z"
        else:
            dt_range = f"{yr}-{m_start}T00:00:00Z/{yr + 1}-{m_end}T23:59:59Z"
        search = catalog.search(
            collections=["sentinel-2-l2a"],
            bbox=bbox,
            datetime=dt_range,
            query={"eo:cloud_cover": {"lt": 25}},
            max_items=30,
        )
        for it in search.items():
            if it.id not in seen_ids:
                seen_ids.add(it.id)
                all_items.append(it)

    if not all_items:
        search = catalog.search(
            collections=["sentinel-2-l2a"],
            bbox=bbox,
            datetime="2022-01-01/2025-12-31",
            query={"eo:cloud_cover": {"lt": 35}},
            max_items=35,
        )
        all_items = list(search.items())

    if not all_items:
        return [], 1.0, 1.0

    # Group by acquisition date so adjacent MGRS tiles from the same pass can mosaic cleanly
    by_date: dict[str, list] = defaultdict(list)
    for it in all_items:
        by_date[it.datetime.strftime("%Y-%m-%d")].append(it)

    date_groups = sorted(
        by_date.values(),
        key=lambda grp: sum(it.properties.get("eo:cloud_cover", 100.0) for it in grp) / len(grp),
    )

    best_fallback = ([], 1.0, 1.0)
    best_score = 999.0
    for grp in date_groups[:10]:
        grp_sorted = sorted(grp, key=lambda it: it.properties.get("eo:cloud_cover", 100.0))
        used, nodata_f, cloud_f = read_scl_mosaic(grp_sorted, cand)
        score = nodata_f * 5.0 + cloud_f
        if score < best_score:
            best_score = score
            best_fallback = (used, nodata_f, cloud_f)
        if nodata_f <= 0.02 and cloud_f <= 0.08:
            return used, nodata_f, cloud_f

    return best_fallback


def read_square_composite_mosaic(items: list, cand: Candidate, max_grid_px: int = 1350) -> np.ndarray:
    """Read and mosaic same-date Sentinel-2 COGs onto a centered square UTM grid."""
    mode = cand.composite
    _, _, _, _, pad_m = target_utm_grid(cand, 720)
    native_px = int((2.0 * pad_m) / 10.0)
    target_px = max(720, min(max_grid_px, max(native_px, 720)))
    dst_crs, dst_transform, _, _, _ = target_utm_grid(cand, target_px)

    if mode == "visual":
        out = np.zeros((3, target_px, target_px), dtype=np.uint8)
        for it in items:
            with rasterio.open(it.assets["visual"].href) as src:
                with WarpedVRT(
                    src,
                    crs=dst_crs,
                    transform=dst_transform,
                    width=target_px,
                    height=target_px,
                    resampling=Resampling.bilinear,
                ) as vrt:
                    arr = vrt.read([1, 2, 3])
            empty = np.all(out == 0, axis=0)
            valid = np.any(arr > 0, axis=0)
            mask = empty & valid
            if np.any(mask):
                out[:, mask] = arr[:, mask]
            if np.count_nonzero(np.all(out == 0, axis=0)) == 0:
                break
        rgb = np.transpose(out, (1, 2, 0)).astype(np.uint8)
        return normalize_visual_rgb(rgb)

    if mode == "cir":
        bands = ("B08", "B04", "B03")
    elif mode == "swir":
        bands = ("B12", "B11", "B04")
    elif mode == "swir_veg":
        bands = ("B11", "B08", "B04")
    else:
        raise ValueError(f"Unknown composite mode: {mode}")

    channels: list[np.ndarray] = []
    for bname in bands:
        band_out = np.zeros((target_px, target_px), dtype=np.uint16)
        for it in items:
            with rasterio.open(it.assets[bname].href) as src:
                with WarpedVRT(
                    src,
                    crs=dst_crs,
                    transform=dst_transform,
                    width=target_px,
                    height=target_px,
                    resampling=Resampling.bilinear,
                ) as vrt:
                    arr = vrt.read(1)
            mask = (band_out == 0) & (arr > 0)
            if np.any(mask):
                band_out[mask] = arr[mask]
            if np.count_nonzero(band_out == 0) == 0:
                break
        channels.append(normalize_band(band_out, 2.0, 98.0))

    return np.stack(channels, axis=-1)


def rotate_and_crop_portrait(rgb_square: np.ndarray, cand: Candidate) -> Image.Image:
    """Rotate square UTM image and crop centered 5:12 portrait frame, resized to 300x720."""
    side = rgb_square.shape[0]
    img = Image.fromarray(rgb_square, mode="RGB")
    if abs(cand.rotation) > 1e-3:
        img = img.rotate(cand.rotation, resample=Image.Resampling.BICUBIC, expand=False)

    half_h_m = cand.height_deg * METERS_PER_DEG_LAT
    half_w_m = half_h_m * ASPECT_RATIO
    pad_m = 1.15 * math.hypot(half_w_m, half_h_m)

    crop_h = max(10, round(side * (half_h_m / pad_m)))
    crop_w = max(10, round(side * (half_w_m / pad_m)))

    cx = side / 2.0
    cy = side / 2.0
    box = (
        round(cx - crop_w / 2.0),
        round(cy - crop_h / 2.0),
        round(cx + crop_w / 2.0),
        round(cy + crop_h / 2.0),
    )
    cropped = img.crop(box)
    return cropped.resize(OUTPUT_SIZE, Image.Resampling.LANCZOS)


def height_deg_to_zoom(height_deg: float, lat: float, viewport_px: float = 650.0) -> int:
    """Compute Web Mercator zoom where the tile's vertical span fits ~viewport_px."""
    tile_height_m = max(2.0 * height_deg * METERS_PER_DEG_LAT, 200.0)
    cos_lat = max(math.cos(math.radians(lat)), 0.15)
    z = math.log2((156543.03392 * cos_lat * viewport_px) / tile_height_m)
    return max(7, min(16, round(z)))


def format_dms(deg: float, is_lat: bool) -> str:
    hemi = ("N" if deg >= 0 else "S") if is_lat else ("E" if deg >= 0 else "W")
    val = abs(deg)
    d = int(val)
    m_float = (val - d) * 60.0
    m = int(m_float)
    s = (m_float - m) * 60.0
    return f"{d}°{m:02d}'{s:04.1f}\" {hemi}"


def fetch_candidate(cand: Candidate) -> dict:
    catalog = pystac_client.Client.open(STAC_URL, modifier=planetary_computer.sign_inplace)
    items, nodata_f, cloud_f = select_best_items(catalog, cand)
    if not items:
        raise RuntimeError(f"No Sentinel-2 L2A scene found for {cand.id} ({cand.title})")

    rgb_square = read_square_composite_mosaic(items, cand)
    portrait = rotate_and_crop_portrait(rgb_square, cand)

    IMAGES_DIR.mkdir(parents=True, exist_ok=True)
    out_path = IMAGES_DIR / f"{cand.id}.jpg"
    portrait.save(out_path, format="JPEG", quality=90, optimize=True)

    primary = items[0]
    acq_date = primary.datetime.strftime("%Y-%m-%d")
    scene_cloud = float(primary.properties.get("eo:cloud_cover", 0.0))
    zoom = height_deg_to_zoom(cand.height_deg, cand.lat)
    return {
        "id": cand.id,
        "letter": cand.letter,
        "title": cand.title,
        "sub": cand.sub,
        "lat": cand.lat,
        "lng": cand.lng,
        "height_deg": cand.height_deg,
        "rotation": cand.rotation,
        "composite": cand.composite,
        "layer": COMPOSITE_LAYER[cand.composite],
        "zoom": zoom,
        "date": acq_date,
        "scene_id": primary.id,
        "tiles_used": len(items),
        "scene_cloud": round(scene_cloud, 2),
        "local_nodata": round(nodata_f, 4),
        "local_cloud": round(cloud_f, 4),
        "coords": f"{format_dms(cand.lat, True)}, {format_dms(cand.lng, False)}",
        "maps": f"https://maps.google.com/?q={cand.lat},{cand.lng}&ll={cand.lat},{cand.lng}&z={zoom}",
    }


def build_contact_sheet(records: list[dict], out_path: Path, cols: int = 8) -> None:
    thumb_w, thumb_h = 150, 360
    pad_x, pad_y, label_h = 12, 12, 46
    rows = math.ceil(len(records) / cols)
    sheet_w = cols * (thumb_w + pad_x) + pad_x
    sheet_h = rows * (thumb_h + label_h + pad_y) + pad_y

    sheet = Image.new("RGB", (sheet_w, sheet_h), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default()

    for idx, rec in enumerate(records):
        img_path = IMAGES_DIR / f"{rec['id']}.jpg"
        if not img_path.exists():
            continue
        r, c = divmod(idx, cols)
        x = pad_x + c * (thumb_w + pad_x)
        y = pad_y + r * (thumb_h + label_h + pad_y)

        tile = Image.open(img_path).resize((thumb_w, thumb_h), Image.Resampling.LANCZOS)
        sheet.paste(tile, (x, y))

        title_short = rec["title"][:21]
        line1 = f"{rec['id']} [{rec['composite']}] r={rec['rotation']:g}"
        line2 = f"{title_short}"
        line3 = f"h={rec['height_deg']} cld={rec['local_cloud']:.2f}"
        draw.text((x + 2, y + thumb_h + 3), line1, fill=(255, 255, 255), font=font)
        draw.text((x + 2, y + thumb_h + 17), line2, fill=(190, 210, 230), font=font)
        draw.text((x + 2, y + thumb_h + 31), line3, fill=(160, 160, 160), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG")
    print(f"Saved contact sheet: {out_path}")


def write_letters_config(records: list[dict]) -> None:
    grouped: dict[str, list[dict]] = {}
    for rec in records:
        key = rec["letter"].lower()
        grouped.setdefault(key, []).append(rec)

    lines = [
        "// Sentinel-2 letter tile configuration (generated from verified Planetary Computer scenes)",
        "const LETTERS_CONFIG = {",
    ]
    for letter in sorted(grouped):
        lines.append(f"  {json.dumps(letter)}: [")
        for rec in grouped[letter]:
            title = (
                f"{rec['title']}, {rec['sub']}"
                if rec["sub"] and rec["sub"] not in rec["title"]
                else rec["title"]
            )
            zoom = height_deg_to_zoom(rec["height_deg"], rec["lat"])
            maps_url = (
                f"https://maps.google.com/?q={rec['lat']},{rec['lng']}"
                f"&ll={rec['lat']},{rec['lng']}&z={zoom}"
            )
            layer = COMPOSITE_LAYER.get(rec.get("composite", ""), rec["layer"])
            entry = {
                "id": rec["id"],
                "title": title,
                "coords": rec["coords"],
                "lat": round(rec["lat"], 4),
                "lng": round(rec["lng"], 4),
                "zoom": zoom,
                "date": rec["date"],
                "layer": layer,
                "maps": maps_url,
            }
            lines.append(f"    {json.dumps(entry, ensure_ascii=False)},")
        lines.append("  ],")
    lines.extend([
        "};",
        "",
        "function copernicusUrl(cfg) {",
        "  const from = cfg.date + 'T00:00:00.000Z';",
        "  const to = cfg.date + 'T23:59:59.999Z';",
        "  const visUrl = 'https://sh.dataspace.copernicus.eu/ogc/wms/a91f72b5-f393-4320-bc0f-990129bd9e63';",
        "  return `https://browser.dataspace.copernicus.eu/?zoom=${cfg.zoom}&lat=${cfg.lat}&lng=${cfg.lng}` +",
        "    `&themeId=DEFAULT-THEME&visualizationUrl=${encodeURIComponent(visUrl)}` +",
        "    `&datasetId=S2_L2A_CDAS&fromTime=${encodeURIComponent(from)}&toTime=${encodeURIComponent(to)}` +",
        "    `&layerId=${cfg.layer}&dateMode=SINGLE`;",
        "}",
        "",
    ])
    CONFIG_JS_PATH.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {CONFIG_JS_PATH}")


def load_existing_manifest() -> dict[str, dict]:
    if MANIFEST_PATH.exists():
        data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        return {r["id"]: r for r in data}
    return {}


def main() -> None:
    parser = argparse.ArgumentParser(description="Fetch Sentinel-2 L2A letter tiles")
    parser.add_argument("--letter", help="Only process candidates for this letter (e.g. a)")
    parser.add_argument("--id", help="Only process a single candidate id (e.g. a_0)")
    parser.add_argument("--skip-existing", action="store_true", help="Skip tiles already on disk")
    parser.add_argument("--workers", type=int, default=4, help="Parallel fetch workers")
    parser.add_argument("--contact-sheet", type=Path, help="Optional path for contact sheet PNG")
    parser.add_argument("--write-config", action="store_true", help="Regenerate letters_config.js")
    args = parser.parse_args()

    targets: Iterable[Candidate] = CANDIDATES
    if args.id:
        targets = [c for c in targets if c.id == args.id]
    elif args.letter:
        targets = [c for c in targets if c.letter.lower() == args.letter.lower()]
    targets = list(targets)

    if not targets:
        raise SystemExit("No matching candidates found.")

    manifest_map = load_existing_manifest()
    to_fetch: list[Candidate] = []
    for c in targets:
        if args.skip_existing and (IMAGES_DIR / f"{c.id}.jpg").exists() and c.id in manifest_map:
            print(f"skip {c.id}")
            continue
        to_fetch.append(c)

    if to_fetch:
        print(f"Fetching {len(to_fetch)} Sentinel-2 tile(s) with {args.workers} worker(s)...")
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as pool:
            futs = {pool.submit(fetch_candidate, c): c for c in to_fetch}
            for fut in concurrent.futures.as_completed(futs):
                cand = futs[fut]
                try:
                    rec = fut.result()
                    manifest_map[rec["id"]] = rec
                    print(
                        f"  OK {rec['id']:4s} {rec['date']} [{rec['composite']:8s}] "
                        f"tiles={rec['tiles_used']} nodata={rec['local_nodata']:.2%} cld={rec['local_cloud']:.2%} -> {rec['title']}"
                    )
                except Exception as exc:
                    print(f"  FAIL {cand.id}: {exc}")

    ordered_ids = [c.id for c in CANDIDATES]
    ordered_records = [manifest_map[cid] for cid in ordered_ids if cid in manifest_map]
    MANIFEST_PATH.write_text(json.dumps(ordered_records, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Saved manifest ({len(ordered_records)} tiles): {MANIFEST_PATH}")

    if args.contact_sheet:
        sheet_records = [manifest_map[c.id] for c in targets if c.id in manifest_map]
        build_contact_sheet(sheet_records, args.contact_sheet)

    if args.write_config:
        write_letters_config(ordered_records)


if __name__ == "__main__":
    main()
