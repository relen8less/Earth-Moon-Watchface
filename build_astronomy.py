#!/usr/bin/env python3
"""
Astronomy v7 (Final Zero-Allocation Hot-Path Optimization) Watchfaces for Xiaomi Smart Band 10 (o66, 212x520):
  - astronomy-earth-v7.bin (ID 267632701)
  - astronomy-moon-v7.bin  (ID 267632702)
  - Final sweep over v6:
      * Pre-baked WAKE_F frame table (yc, co, yw, wo, sy, dp) — zero curve math inside stepFast()
      * Reusable TX/TY/TBO/TIO/TS tables + zero-closure pcall() hot paths + cached DIR
      * Unhides im_flare / im_flare_w AFTER setting y & opa (zero 1-frame stale flash)
      * Per-digit diff caches (st_dlast, bt_dlast) for Steps & Battery %
      * Zero-allocation star twinkle + hoisted math locals (floor, abs, min, max, sin, cos)
"""
from __future__ import annotations

import math
import os
import struct
import sys
from typing import Dict, List, Tuple

import numpy as np

WORKSPACE = r"f:\MiBandWatchFaces"
sys.path.insert(0, os.path.join(WORKSPACE, ".agents", "skills", "band10-watchface", "scripts"))
import band10_lib  # noqa: E402

BASE_DIR = os.path.join(WORKSPACE, "projects", "astronomy-fresh")
sys.path.insert(0, BASE_DIR)
import face_helpers as fh  # noqa: E402

TEX_DIR = os.path.join(BASE_DIR, "textures")
DIG_DIR = os.path.join(TEX_DIR, "digits")
SMALL_DIR = os.path.join(TEX_DIR, "small_aod")

W, H = 212, 520
TOP_Y = 327
R = 210.0
CY_SPHERE = TOP_Y + R     # 537.0
PLANET_Y = 324
PLANET_H = H - PLANET_Y   # 196
OV_Y = 314
OV_H = H - OV_Y           # 206 (13px outer glow headroom above y=327)
OV_CY = CY_SPHERE - OV_Y  # 223.0

EARTH_P = 720             # 2.0 px/deg (~16% smaller than 896, same 16 px/s speed @ T_ROT=45s)
EARTH_TEX_W = 936         # >= 720 + 212, divisible by 4
MOON_TEX_W = 500          # divisible by 4

BEZIER = (0.42, 0.00, 0.18, 1.00)
WAKE_MS = 480
WAKE_N = max(1, int(round(WAKE_MS / 16.0)))  # 30 frames @ 16ms

EARTH_ID = "267632701"
MOON_ID = "267632702"

STAR_COORDS_AOD = [(26, 36), (184, 42), (18, 166), (194, 174)]

# 36 brightest real Hipparcos catalog stars {ra_deg, dec_deg, mag, color_hex}
CAT_STARS = [
    (101.29, -16.72, -1.46, 0xDCEBFF), (95.99, -52.70, -0.74, 0xFFF6E6), (213.92, 19.18, -0.05, 0xFFCE9E),
    (279.23, 38.78, 0.03, 0xDCEBFF),   (79.17, 46.00, 0.08, 0xFFF0C8),   (78.63, -8.20, 0.13, 0xCFE4FF),
    (114.83, 5.23, 0.34, 0xF8F6EE),    (88.79, 7.41, 0.42, 0xFFBE8A),    (297.70, 8.87, 0.76, 0xEAF2FF),
    (68.98, 16.51, 0.86, 0xFFC896),    (247.35, -26.43, 0.96, 0xFFB480), (201.30, -11.16, 0.97, 0xC8E0FF),
    (116.33, 28.03, 1.14, 0xFFDCAA),   (344.41, -29.62, 1.16, 0xEAF2FF), (310.36, 45.28, 1.25, 0xF2F6FF),
    (152.09, 11.97, 1.35, 0xD2E6FF),   (104.66, -28.97, 1.50, 0xC8E0FF), (113.65, 31.89, 1.58, 0xDCEBFF),
    (81.28, 6.35, 1.64, 0xC8E0FF),     (81.57, 28.61, 1.65, 0xC8E0FF),   (165.93, 61.75, 1.79, 0xFFDCA6),
    (84.05, -1.20, 1.69, 0xC8E0FF),    (85.19, -1.94, 1.77, 0xC8E0FF),   (83.00, -0.30, 2.23, 0xC8E0FF),
    (193.51, 55.96, 1.77, 0xEAF2FF),   (206.89, 49.31, 1.86, 0xD2E6FF),  (200.98, 54.93, 2.04, 0xEAF2FF),
    (165.46, 56.38, 2.37, 0xEAF2FF),   (178.46, 53.69, 2.44, 0xEAF2FF),  (183.86, 57.03, 3.31, 0xEAF2FF),
    (37.95, 89.26, 1.98, 0xFFF0C8),    (2.30, 59.15, 2.27, 0xF6F0E0),    (10.13, 56.54, 2.23, 0xFFDCA6),
    (14.18, 60.72, 2.15, 0xC8E0FF),    (21.45, 60.24, 2.68, 0xF6F4EA),   (56.87, 24.11, 2.87, 0xCFE4FF),
]


# ---------------------------------------------------------------------------
# Cubic-Bezier LUT Solver
# ---------------------------------------------------------------------------
def bezier_sample(x: float, x1: float, y1: float, x2: float, y2: float) -> float:
    if x <= 0.0:
        return 0.0
    if x >= 1.0:
        return 1.0
    t = x
    for _ in range(8):
        u = 1.0 - t
        bx = 3.0 * u * u * t * x1 + 3.0 * u * t * t * x2 + t * t * t
        dbx = 3.0 * u * u * x1 + 6.0 * u * t * (x2 - x1) + 3.0 * t * t * (1.0 - x2)
        if abs(dbx) < 1e-6:
            break
        t = max(0.0, min(1.0, t - (bx - x) / dbx))
    u = 1.0 - t
    return 3.0 * u * u * t * y1 + 3.0 * u * t * t * y2 + t * t * t


def make_wake_lut(n_frames: int, bezier: Tuple[float, float, float, float]) -> List[float]:
    return [round(bezier_sample((i + 1) / n_frames, *bezier), 4) for i in range(n_frames)]


def make_wake_frames(
    n_frames: int, bezier: Tuple[float, float, float, float]
) -> List[Tuple[int, int, int, int, int, int]]:
    """Pre-bake (y_core, co, y_wide, wo, sy, dp) for all wake frames — zero curve math in Lua."""
    frames: List[Tuple[int, int, int, int, int, int]] = []
    for f in range(1, n_frames + 1):
        e = bezier_sample(f / n_frames, *bezier)
        y_core = int(round(304.0 - e * 444.0))
        c_in = min(1.0, e / 0.14)
        c_in = c_in * c_in * (3.0 - 2.0 * c_in)
        c_out = 1.0 if e <= 0.22 else max(0.0, 1.0 - (e - 0.22) / 0.62)
        co = int(round(100.0 * c_in * c_out))
        y_wide = y_core - 38 + int(round(e * 28.0))
        w_in = max(0.0, min(1.0, (e - 0.08) / 0.42))
        w_in = w_in * w_in * (3.0 - 2.0 * w_in)
        w_out = 1.0 if e <= 0.75 else max(0.0, 1.0 - (e - 0.75) / 0.30)
        wo = int(round(100.0 * w_in * w_out))
        sy = int(round(-49.0 + e * 250.0))
        td = min(1.0, (f / n_frames) / 0.78)
        dp = int(round(56.0 * (1.0 - td) * (1.0 - td)))
        frames.append((y_core, co, y_wide, wo, sy, dp))
    return frames


# ---------------------------------------------------------------------------
# Clean Zero-Walking-Noise Quantizer (NO Bayer 4x4!)
# ---------------------------------------------------------------------------
def quantize_clean(
    rgba: np.ndarray,
    max_colors: int = 255,
    reserve_zero_transparent: bool = True,
    dither_strength: float = 0.0,
) -> Tuple[List[Tuple[int, int, int, int]], np.ndarray]:
    h, w, _ = rgba.shape
    flat = np.ascontiguousarray(rgba).reshape(-1, 4)
    u32 = flat.view(np.uint32).ravel()

    palette: List[Tuple[int, int, int, int]] = [(0, 0, 0, 0)] * 256
    indices = np.zeros(flat.shape[0], dtype=np.uint8)

    if reserve_zero_transparent:
        mask = flat[:, 3] > 0
        if not np.any(mask):
            return palette, indices.reshape(h, w)
        target_u32 = u32[mask]
        offset = 1
    else:
        mask = None
        target_u32 = u32
        offset = 0

    uniq_u32, inv, counts = np.unique(target_u32, return_inverse=True, return_counts=True)
    uniq_rgba = uniq_u32.view(np.uint8).reshape(-1, 4)
    n_uniq = len(uniq_u32)

    if n_uniq <= max_colors:
        for i in range(n_uniq):
            r, g, b, a = int(uniq_rgba[i, 0]), int(uniq_rgba[i, 1]), int(uniq_rgba[i, 2]), int(uniq_rgba[i, 3])
            palette[offset + i] = (b, g, r, a)
        mapped = (inv + offset).astype(np.uint8)
        if mask is not None:
            indices[mask] = mapped
        else:
            indices[:] = mapped
        return palette, indices.reshape(h, w)

    u_f = uniq_rgba.astype(np.float64)

    def make_box(idxs: np.ndarray):
        if len(idxs) <= 1:
            return (idxs, 0.0, 0)
        vals = uniq_rgba[idxs]
        ranges = vals.max(axis=0).astype(np.float64) - vals.min(axis=0).astype(np.float64)
        weighted = ranges.copy()
        weighted[3] *= 1.8
        axis = int(np.argmax(weighted))
        max_r = float(weighted[axis])
        if max_r <= 0.0:
            return (idxs, 0.0, 0)
        tot = float(counts[idxs].sum())
        return (idxs, max_r * float(np.log2(tot + 1.0)), axis)

    boxes = [make_box(np.arange(n_uniq, dtype=np.int32))]
    while len(boxes) < max_colors:
        best_i, best_score = -1, 0.0
        for bi, (_, sc, _) in enumerate(boxes):
            if sc > best_score:
                best_score, best_i = sc, bi
        if best_i < 0:
            break
        idxs, _, axis = boxes.pop(best_i)
        s_idxs = idxs[np.argsort(uniq_rgba[idxs, axis], kind="mergesort")]
        cs = np.cumsum(counts[s_idxs])
        split = max(1, min(len(s_idxs) - 1, int(np.searchsorted(cs, cs[-1] // 2))))
        boxes.append(make_box(s_idxs[:split]))
        boxes.append(make_box(s_idxs[split:]))

    n_pal = len(boxes)
    centroids = np.empty((n_pal, 4), dtype=np.float32)
    for bi, (idxs, _, _) in enumerate(boxes):
        w_cnt = counts[idxs].astype(np.float64)
        mean = (u_f[idxs] * w_cnt[:, None]).sum(axis=0) / w_cnt.sum()
        r, g, b, a = [int(np.clip(round(v), 0, 255)) for v in mean]
        palette[offset + bi] = (b, g, r, a)
        centroids[bi] = (r, g, b, a)

    src_px = (flat[mask] if mask is not None else flat).astype(np.float32)

    if dither_strength > 0.0:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        ign = (52.9829189 * ((0.06711056 * xx + 0.00583715 * yy) % 1.0)) % 1.0 - 0.5
        d_vals = ign.reshape(-1)[mask] if mask is not None else ign.reshape(-1)
        lum = 0.299 * src_px[:, 0] + 0.587 * src_px[:, 1] + 0.114 * src_px[:, 2]
        active_rgb = (lum >= 28.0) & (src_px[:, 3] > 8.0)
        active_a = (src_px[:, 3] > 8.0) & (src_px[:, 3] < 248.0)
        src_px[:, 0] += np.where(active_rgb, d_vals * dither_strength, 0.0)
        src_px[:, 1] += np.where(active_rgb, d_vals * dither_strength, 0.0)
        src_px[:, 2] += np.where(active_rgb, d_vals * dither_strength, 0.0)
        src_px[:, 3] += np.where(active_a, d_vals * dither_strength, 0.0)
        np.clip(src_px, 0.0, 255.0, out=src_px)

    n_px = src_px.shape[0]
    mapped = np.empty(n_px, dtype=np.uint8)
    wts = np.array([1.0, 1.0, 1.0, 1.8], dtype=np.float32)
    c_w = centroids * wts
    c_norm2 = np.sum(c_w * c_w, axis=1)[None, :]
    for s in range(0, n_px, 4096):
        e = min(s + 4096, n_px)
        dist = c_norm2 - 2.0 * ((src_px[s:e] * wts) @ c_w.T)
        mapped[s:e] = (np.argmin(dist, axis=1) + offset).astype(np.uint8)

    if mask is not None:
        indices[mask] = mapped
    else:
        indices[:] = mapped

    return palette, indices.reshape(h, w)


def encode_i8_clean(rgba: np.ndarray, dither_strength: float = 0.0) -> bytes:
    h, w, _ = rgba.shape
    pw = (w + 3) & ~3
    if pw != w:
        padded = np.zeros((h, pw, 4), dtype=np.uint8)
        padded[:, :w, :] = rgba
        rgba = padded
    pal, idx = quantize_clean(rgba, max_colors=255, reserve_zero_transparent=True, dither_strength=dither_strength)
    hdr = struct.pack("<BBHHHHH", band10_lib.LVGL9_MAGIC, band10_lib.LVGL9_CF_I8, 0, pw, h, pw, 0)
    pal_bytes = bytearray(1024)
    for i, bgra in enumerate(pal):
        pal_bytes[i * 4 : i * 4 + 4] = bytes(bgra)
    blob = hdr + bytes(pal_bytes) + idx.tobytes()
    band10_lib.decode_lvgl9_i8(blob)
    return blob


def encode_rle_bg_or_preview(rgba: np.ndarray, dither_strength: float = 0.0) -> bytes:
    h, w, _ = rgba.shape
    pal, idx = quantize_clean(rgba, max_colors=256, reserve_zero_transparent=False, dither_strength=dither_strength)
    pal_bytes = bytearray(1024)
    for i, bgra in enumerate(pal):
        pal_bytes[i * 4 : i * 4 + 4] = bytes(bgra)
    rle = band10_lib.encode_rle_v2(bytes(pal_bytes) + idx.tobytes())
    return bytes((0x10, 0x04, 0x00, 0x00)) + struct.pack("<HHI", w, h, len(rle)) + rle


def quantize_aod_wrapper(rgba: np.ndarray, max_colors: int = 255, reserve_zero_transparent: bool = True):
    return quantize_clean(rgba, max_colors=max_colors, reserve_zero_transparent=reserve_zero_transparent, dither_strength=0.0)


# ---------------------------------------------------------------------------
# Native tbl[2] Milky Way Galactic Arm Backdrop (0% 60 FPS cost!)
# ---------------------------------------------------------------------------
def _smooth_fbm(h: int, w: int, seed: int = 42) -> np.ndarray:
    rng = np.random.default_rng(seed)
    acc = np.zeros((h, w), dtype=np.float32)
    amp_sum = 0.0
    for gh, gw, amp in ((10, 5, 0.45), (20, 9, 0.28), (40, 17, 0.17), (80, 33, 0.10)):
        grid = rng.random((gh, gw), dtype=np.float32)
        ys = np.linspace(0, gh - 1.001, h, dtype=np.float32)
        xs = np.linspace(0, gw - 1.001, w, dtype=np.float32)
        y0, x0 = np.floor(ys).astype(int), np.floor(xs).astype(int)
        wy, wx = (ys - y0)[:, None], (xs - x0)[None, :]
        wy = wy * wy * (3.0 - 2.0 * wy)
        wx = wx * wx * (3.0 - 2.0 * wx)
        v = (
            (grid[y0][:, x0] * (1 - wx) + grid[y0][:, x0 + 1] * wx) * (1 - wy)
            + (grid[y0 + 1][:, x0] * (1 - wx) + grid[y0 + 1][:, x0 + 1] * wx) * wy
        )
        acc += v * amp
        amp_sum += amp
    return acc / amp_sum


def make_milky_way_bg_rgba() -> np.ndarray:
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    x1, y1, x2, y2 = 195.0, 28.0, 18.0, 295.0
    vx, vy = x2 - x1, y2 - y1
    vlen = math.hypot(vx, vy)
    nx, ny = -vy / vlen, vx / vlen
    dist_plane = (xx - x1) * nx + (yy - y1) * ny
    along = np.clip(((xx - x1) * vx + (yy - y1) * vy) / (vlen * vlen), 0.0, 1.0)

    fbm1 = _smooth_fbm(H, W, seed=101)
    fbm2 = _smooth_fbm(H, W, seed=202)
    d_w = dist_plane + (fbm1 - 0.5) * 26.0
    band = np.exp(-(d_w * d_w) / (2.0 * 38.0 * 38.0))
    cloud = band * (0.42 + 0.72 * fbm1) * (0.68 + 0.45 * fbm2)

    rift_d = dist_plane + (fbm2 - 0.5) * 14.0 + 3.0
    cloud *= 1.0 - 0.58 * np.exp(-(rift_d * rift_d) / (2.0 * 10.5 * 10.5))

    fade_top = np.clip((yy - 16.0) / 36.0, 0.0, 1.0)
    fade_bot = np.clip((320.0 - yy) / 48.0, 0.0, 1.0)
    env = cloud * fade_top * (fade_bot * fade_bot * (3.0 - 2.0 * fade_bot))

    bulge = np.clip(along, 0.0, 1.0) ** 1.6 * 0.72
    rgba = np.zeros((H, W, 4), dtype=np.uint8)
    rgba[:, :, 0] = np.clip(env * (22.0 + 13.0 * bulge), 0.0, 36.0).astype(np.uint8)
    rgba[:, :, 1] = np.clip(env * (28.0 + 6.0 * bulge), 0.0, 36.0).astype(np.uint8)
    rgba[:, :, 2] = np.clip(env * (43.0 - 5.0 * bulge), 0.0, 36.0).astype(np.uint8)
    rgba[:, :, 3] = 255

    rng = np.random.default_rng(77)
    placed = 0
    for _ in range(320):
        if placed >= 46:
            break
        sx = int(rng.integers(8, W - 8))
        sy = int(rng.integers(24, 314))
        if 20 <= sx <= 192 and 76 <= sy <= 268:
            continue
        if rng.random() < 0.25 + 0.75 * float(band[sy, sx]):
            br = int(rng.integers(30, 56))
            rgba[sy, sx, 0] = min(255, rgba[sy, sx, 0] + br)
            rgba[sy, sx, 1] = min(255, rgba[sy, sx, 1] + br)
            rgba[sy, sx, 2] = min(255, rgba[sy, sx, 2] + min(58, br + 6))
            placed += 1
    return rgba


# ---------------------------------------------------------------------------
# Single Atomic Spherically Pre-Projected Planet Textures (ZERO Tearing!)
# ---------------------------------------------------------------------------
def load_equirect_rgb(filename: str) -> np.ndarray:
    w, h, rgba = fh.decode_png_rgba(open(os.path.join(TEX_DIR, filename), "rb").read())
    print(f"  Loaded {filename}: {w}x{h}")
    return rgba[:, :, :3].astype(np.float32) / 255.0


def sample_equirect_bilinear(tex: np.ndarray, lon_frac: np.ndarray, lat_frac: np.ndarray) -> np.ndarray:
    th, tw, _ = tex.shape
    fx = (lon_frac % 1.0) * tw
    fy = np.clip(lat_frac, 0.0, 1.0) * (th - 1.0)
    x0 = np.floor(fx).astype(np.int32) % tw
    x1 = (x0 + 1) % tw
    y0 = np.floor(fy).astype(np.int32)
    y1 = np.minimum(y0 + 1, th - 1)
    wx = (fx - np.floor(fx))[..., None]
    wy = (fy - y0)[..., None]
    return (tex[y0, x0] * (1 - wx) + tex[y0, x1] * wx) * (1 - wy) + (tex[y1, x0] * (1 - wx) + tex[y1, x1] * wx) * wy


def blur3x3_periodic(img: np.ndarray) -> np.ndarray:
    acc = np.zeros_like(img, dtype=np.float32)
    h = img.shape[0]
    for dy in (-1, 0, 1):
        row_s = img[np.clip(np.arange(h) + dy, 0, h - 1)]
        for dx in (-1, 0, 1):
            acc += np.roll(row_s, dx, axis=1)
    return acc / 9.0


def _planet_lat_1d() -> np.ndarray:
    y = np.arange(PLANET_Y, PLANET_Y + PLANET_H, dtype=np.float32)
    dy = (y + 0.5) - CY_SPHERE
    ang_deg = np.degrees(np.arcsin(np.clip(dy / R, -1.0, 1.0)))
    lat_deg = np.clip(-ang_deg * 0.92 - 14.0, -85.0, 85.0)
    return 0.5 - lat_deg / 180.0


def build_earth_atomic_textures(bmng_rgb: np.ndarray, night_rgb: np.ndarray, cloud_rgb: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Single atomic 936x196 textures: Day BMNG, Night streak-free, Translucent Parallax Clouds."""
    lat_1d = _planet_lat_1d()
    u = np.arange(EARTH_TEX_W, dtype=np.float32)
    lon_1d = (u % float(EARTH_P)) / float(EARTH_P)
    lon_g = np.broadcast_to(lon_1d[None, :], (PLANET_H, EARTH_TEX_W))
    lat_g = np.broadcast_to(lat_1d[:, None], (PLANET_H, EARTH_TEX_W))

    day_src = sample_equirect_bilinear(bmng_rgb, lon_g, lat_g)
    lum = 0.299 * day_src[:, :, 0] + 0.587 * day_src[:, :, 1] + 0.114 * day_src[:, :, 2]
    sat = np.clip(lum[:, :, None] + (day_src - lum[:, :, None]) * 1.03, 0.0, 1.0)
    sat = np.clip(np.power(sat, 0.98) * 1.05, 0.0, 1.0)
    gd = np.empty((PLANET_H, EARTH_TEX_W, 4), dtype=np.uint8)
    gd[:, :, :3] = np.clip(sat * 255.0 + 0.5, 0, 255).astype(np.uint8)
    gd[:, :, 3] = 255

    cld = sample_equirect_bilinear(cloud_rgb, lon_g, lat_g)[:, :, 0]
    ca = np.clip((cld - 0.22) / 0.78, 0.0, 1.0) ** 1.25 * 145.0
    ca = np.where(ca < 4.0, 0.0, ca)
    gc = np.zeros((PLANET_H, EARTH_TEX_W, 4), dtype=np.uint8)
    gc[:, :, 0], gc[:, :, 1], gc[:, :, 2] = 245, 249, 255
    gc[:, :, 3] = np.clip(ca + 0.5, 0, 255).astype(np.uint8)

    ocean = (bmng_rgb[:, :, 2] > bmng_rgb[:, :, 0] + 0.04) & (bmng_rgb[:, :, 2] > bmng_rgb[:, :, 1] + 0.02)
    ocean_d = ocean.copy()
    th = ocean.shape[0]
    for dy in (-1, 0, 1):
        rs = ocean[np.clip(np.arange(th) + dy, 0, th - 1)]
        for dx in (-1, 0, 1):
            ocean_d |= np.roll(rs, dx, axis=1)
    land_equirect = (~ocean_d).astype(np.float32)

    base_eq = blur3x3_periodic(bmng_rgb) * np.array([0.032, 0.052, 0.115], dtype=np.float32)
    t_c = np.clip((np.max(night_rgb, axis=2) - 0.18) / (0.34 - 0.18), 0.0, 1.0)
    glow = (t_c * t_c * (3.0 - 2.0 * t_c)) * land_equirect
    night_eq = np.clip(base_eq + np.stack([glow * 1.55, glow * 1.12, glow * 0.56], axis=2), 0.0, 1.0)

    night_samp = sample_equirect_bilinear(night_eq, lon_g, lat_g)
    gn = np.empty((PLANET_H, EARTH_TEX_W, 4), dtype=np.uint8)
    gn[:, :, :3] = np.clip(night_samp * 255.0 + 0.5, 0, 255).astype(np.uint8)
    gn[:, :, 3] = 255
    return gd, gn, gc


def build_moon_atomic_texture(moon_rgb: np.ndarray) -> np.ndarray:
    """Single atomic 500x196 real photographic NASA LRO Near-Side Moon (lon 0.32..0.68)."""
    lat_1d = _planet_lat_1d()
    u = np.arange(MOON_TEX_W, dtype=np.float32)
    lon_1d = 0.32 + (u / float(MOON_TEX_W - 1)) * 0.36
    lon_g = np.broadcast_to(lon_1d[None, :], (PLANET_H, MOON_TEX_W))
    lat_g = np.broadcast_to(lat_1d[:, None], (PLANET_H, MOON_TEX_W))
    m = sample_equirect_bilinear(moon_rgb, lon_g, lat_g)
    g = 0.299 * m[:, :, 0] + 0.587 * m[:, :, 1] + 0.114 * m[:, :, 2]
    g = np.power(np.clip((g - 0.09) / 0.84, 0.0, 1.0), 1.06)
    g = np.clip(0.5 + (g - 0.5) * 1.16, 0.0, 1.0)
    gm = np.empty((PLANET_H, MOON_TEX_W, 4), dtype=np.uint8)
    gm[:, :, 0] = np.clip(g * 1.00 * 255.0 + 0.5, 0, 255).astype(np.uint8)
    gm[:, :, 1] = np.clip(g * 0.99 * 255.0 + 0.5, 0, 255).astype(np.uint8)
    gm[:, :, 2] = np.clip(g * 0.97 * 255.0 + 0.5, 0, 255).astype(np.uint8)
    gm[:, :, 3] = 255
    return gm


# ---------------------------------------------------------------------------
# Google-Earth Atmospheric Scattering & 12-Phase Moon Overlays (212x206 @ y=314)
# ---------------------------------------------------------------------------
def _hemi_grid_v3():
    yy, xx = np.mgrid[0:OV_H, 0:W].astype(np.float32)
    dx = xx - (W / 2.0 - 0.5)
    dy = yy - OV_CY
    r = np.sqrt(dx * dx + dy * dy)
    nx, ny = dx / R, dy / R
    nz = np.sqrt(np.maximum(0.0, 1.0 - nx * nx - ny * ny))
    return yy, r, nx, ny, nz


def _compose_overlay_with_sky_split(
    yy: np.ndarray,
    r: np.ndarray,
    in_r: np.ndarray, in_g: np.ndarray, in_b: np.ndarray, in_a: np.ndarray,
    out_r: np.ndarray, out_g: np.ndarray, out_b: np.ndarray,
) -> np.ndarray:
    t_edge = np.clip((r - (R - 0.75)) / 1.5, 0.0, 1.0)
    halo_max = np.maximum(np.maximum(out_r, out_g), out_b)
    halo_trans_a = np.clip((halo_max / 255.0) * 1.15, 0.0, 1.0) * 255.0 * np.clip(yy / 4.0, 0.0, 1.0)
    out_a = np.where(yy < 10.0, halo_trans_a, 255.0)

    oa_n = np.maximum(out_a / 255.0, 1e-4)
    un_or = np.where(yy < 10.0, np.clip(out_r / oa_n, 0.0, 255.0), out_r)
    un_og = np.where(yy < 10.0, np.clip(out_g / oa_n, 0.0, 255.0), out_g)
    un_ob = np.where(yy < 10.0, np.clip(out_b / oa_n, 0.0, 255.0), out_b)

    final_a = in_a * (1.0 - t_edge) + out_a * t_edge
    ia_n = in_a / 255.0
    pr = in_r * ia_n * (1.0 - t_edge) + un_or * oa_n * t_edge
    pg = in_g * ia_n * (1.0 - t_edge) + un_og * oa_n * t_edge
    pb = in_b * ia_n * (1.0 - t_edge) + un_ob * oa_n * t_edge
    fa_n = np.maximum(final_a / 255.0, 1e-4)

    rgba = np.zeros((OV_H, W, 4), dtype=np.uint8)
    rgba[:, :, 0] = np.clip(pr / fa_n + 0.5, 0, 255).astype(np.uint8)
    rgba[:, :, 1] = np.clip(pg / fa_n + 0.5, 0, 255).astype(np.uint8)
    rgba[:, :, 2] = np.clip(pb / fa_n + 0.5, 0, 255).astype(np.uint8)
    rgba[:, :, 3] = np.clip(final_a + 0.5, 0, 255).astype(np.uint8)
    return rgba


def make_earth_atmo_overlay(k: int) -> np.ndarray:
    yy, r, nx, ny, nz = _hemi_grid_v3()
    dist_out = np.maximum(0.0, r - R)
    halo_dec = np.exp(-dist_out / 4.2) * np.clip((13.0 - dist_out) / 4.0, 0.0, 1.0)
    limb_core = np.exp(-((r - R) / 1.4) ** 2)

    if 3 <= k <= 9:
        sun_az = math.radians((6 - k) * 26.0)
        lx, ly, lz = math.sin(sun_az), -0.58, math.cos(sun_az) * 0.80
        ln = math.sqrt(lx * lx + ly * ly + lz * lz)
        lx, ly, lz = lx / ln, ly / ln, lz / ln

        ndotl = nx * lx + ny * ly + nz * lz
        lit = np.clip((ndotl + 0.14) / 0.36, 0.0, 1.0)
        lit_s = lit * lit * (3.0 - 2.0 * lit)

        sh_a = (1.0 - lit_s) * 218.0
        ir, ig, ib, ia = 3.0 * (sh_a / 255.0), 8.0 * (sh_a / 255.0), 22.0 * (sh_a / 255.0), sh_a / 255.0

        twi_boost = 0.84 if k in (3, 9) else (0.52 if k in (4, 8) else 0.22)
        twi = np.exp(-((ndotl + 0.04) / 0.22) ** 2) * twi_boost * (0.45 + 0.55 * (1.0 - lit_s))
        ta = (twi * 82.0) / 255.0
        ir = ir * (1.0 - ta) + 255.0 * ta
        ig = ig * (1.0 - ta) + 122.0 * ta
        ib = ib * (1.0 - ta) + 52.0 * ta
        ia = ta + ia * (1.0 - ta)

        haze_in = ((1.0 - nz) ** 1.95) * 0.62 * np.clip((ndotl + 0.35) / 0.65, 0.25, 1.0)
        pale = np.clip(1.0 - nz * 3.0, 0.0, 1.0)
        wm = twi * 0.42
        hr = (126.0 * (1.0 - pale) + 210.0 * pale) * (1.0 - wm) + 255.0 * wm
        hg = (196.0 * (1.0 - pale) + 238.0 * pale) * (1.0 - wm) + 162.0 * wm
        hb = (255.0 * (1.0 - pale) + 255.0 * pale) * (1.0 - wm) + 108.0 * wm
        fa = np.clip(haze_in, 0.0, 0.90)
        ir = ir * (1.0 - fa) + hr * fa
        ig = ig * (1.0 - fa) + hg * fa
        ib = ib * (1.0 - fa) + hb * fa
        ia = fa + ia * (1.0 - fa)

        in_r = np.where(ia > 1e-3, ir / np.maximum(ia, 1e-3), 0.0)
        in_g = np.where(ia > 1e-3, ig / np.maximum(ia, 1e-3), 0.0)
        in_b = np.where(ia > 1e-3, ib / np.maximum(ia, 1e-3), 0.0)
        in_a = ia * 255.0

        sun_side = np.clip((nx * lx + ny * ly) * 0.42 + 0.72, 0.32, 1.0)
        out_r = np.clip((88.0 * limb_core + 52.0 * halo_dec) * sun_side, 0, 255)
        out_g = np.clip((178.0 * limb_core + 142.0 * halo_dec) * sun_side, 0, 255)
        out_b = np.clip((255.0 * limb_core + 255.0 * halo_dec) * sun_side, 0, 255)
    else:
        edge_dark = ((1.0 - nz) ** 1.55) * 0.48 + 0.02
        ir, ig, ib, ia = 2.0 * edge_dark, 6.0 * edge_dark, 18.0 * edge_dark, np.clip(edge_dark, 0.0, 0.78)
        fres = ((1.0 - nz) ** 2.2) * 0.56
        ir = ir * (1.0 - fres) + 52.0 * fres
        ig = ig * (1.0 - fres) + 124.0 * fres
        ib = ib * (1.0 - fres) + 238.0 * fres
        ia = fres + ia * (1.0 - fres)

        if k == 10:
            dm = np.clip((-nx - 0.06) / 0.52, 0.0, 1.0) ** 1.4
            ra = np.clip(fres * dm * 1.35, 0.0, 0.85)
            ir = ir * (1.0 - ra) + 242.0 * ra
            ig = ig * (1.0 - ra) + 104.0 * ra
            ib = ib * (1.0 - ra) + 66.0 * ra
            ia = ra + ia * (1.0 - ra)
        elif k == 2:
            dm = np.clip((nx - 0.06) / 0.52, 0.0, 1.0) ** 1.4
            ra = np.clip(fres * dm * 1.40, 0.0, 0.85)
            ir = ir * (1.0 - ra) + 255.0 * ra
            ig = ig * (1.0 - ra) + 148.0 * ra
            ib = ib * (1.0 - ra) + 84.0 * ra
            ia = ra + ia * (1.0 - ra)

        in_r = np.where(ia > 1e-3, ir / np.maximum(ia, 1e-3), 0.0)
        in_g = np.where(ia > 1e-3, ig / np.maximum(ia, 1e-3), 0.0)
        in_b = np.where(ia > 1e-3, ib / np.maximum(ia, 1e-3), 0.0)
        in_a = ia * 255.0

        out_r = np.clip(56.0 * limb_core + 32.0 * halo_dec, 0, 255)
        out_g = np.clip(128.0 * limb_core + 88.0 * halo_dec, 0, 255)
        out_b = np.clip(240.0 * limb_core + 210.0 * halo_dec, 0, 255)

    return _compose_overlay_with_sky_split(yy, r, in_r, in_g, in_b, in_a, out_r, out_g, out_b)


def make_moon_phase_overlay(k: int) -> np.ndarray:
    """212x206 lunar phase terminator for 12 canonical phases (30 deg steps: 0=New, 6=Full)."""
    yy, r, nx, ny, nz = _hemi_grid_v3()
    alpha_rad = math.radians(k * 30.0)
    lx, ly, lz = math.sin(alpha_rad), -0.10, -math.cos(alpha_rad)
    ln = math.sqrt(lx * lx + ly * ly + lz * lz)
    lx, ly, lz = lx / ln, ly / ln, lz / ln

    ndotl = nx * lx + ny * ly + nz * lz
    ls = np.clip(ndotl / (np.maximum(0.0, ndotl) + 0.65 * nz + 0.14), 0.0, 1.0)
    lit = np.clip((ndotl + 0.055) / 0.18, 0.0, 1.0)
    lit_s = lit * lit * (3.0 - 2.0 * lit) * (0.48 + 0.52 * ls)
    if k == 6:
        lit_s = np.clip(lit_s * 1.18 + 0.14, 0.0, 1.0)
    elif k == 0:
        lit_s = np.zeros_like(lit_s)

    sh_a = (1.0 - lit_s) * 228.0
    limb_d = ((1.0 - nz) ** 2.3) * 0.22 * lit_s
    in_a = np.clip(sh_a + limb_d * 170.0, 0.0, 232.0)
    in_r = np.where(in_a > 1, (5.0 * sh_a + 14.0 * limb_d * 170.0) / np.maximum(in_a, 1.0), 0.0)
    in_g = np.where(in_a > 1, (9.0 * sh_a + 16.0 * limb_d * 170.0) / np.maximum(in_a, 1.0), 0.0)
    in_b = np.where(in_a > 1, (18.0 * sh_a + 24.0 * limb_d * 170.0) / np.maximum(in_a, 1.0), 0.0)

    dist_out = np.maximum(0.0, r - R)
    halo_dec = np.exp(-dist_out / 3.4) * np.clip((12.0 - dist_out) / 4.0, 0.0, 1.0)
    rn = np.maximum(np.sqrt(nx * nx + ny * ny), 1e-4)
    limb_ndotl = (nx / rn) * lx + (ny / rn) * ly
    if k == 6:
        lit_limb = np.ones_like(r)
    elif k == 0:
        lit_limb = np.full_like(r, 0.14)
    else:
        lit_limb = np.maximum(np.clip((limb_ndotl + 0.35) / 0.65, 0.0, 1.0), 0.10)
    h_int = halo_dec * lit_limb * 0.65
    return _compose_overlay_with_sky_split(yy, r, in_r, in_g, in_b, in_a, 172.0 * h_int, 182.0 * h_int, 204.0 * h_int)


# ---------------------------------------------------------------------------
# Sprite Loaders
# ---------------------------------------------------------------------------
def load_digits() -> Dict[str, np.ndarray]:
    out = {}
    for d in range(10):
        w, h, arr = fh.decode_png_rgba(open(os.path.join(DIG_DIR, f"n{48 + d}.png"), "rb").read())
        assert (w, h) == (76, 86)
        out[f"n{48 + d}"] = arr
    return out


def load_small() -> Dict[str, np.ndarray]:
    out = {}
    for i in range(7):
        _, _, out[f"wd_{i}"] = fh.decode_png_rgba(open(os.path.join(SMALL_DIR, f"wd_{i}.png"), "rb").read())
    for d in range(10):
        _, _, out[f"sd_{d}"] = fh.decode_png_rgba(open(os.path.join(SMALL_DIR, f"sd_{d}.png"), "rb").read())
    for k, fn in (("sd_minus", "sd_minus.png"), ("degc", "degc.png"), ("pct", "pct.png")):
        _, _, out[k] = fh.decode_png_rgba(open(os.path.join(SMALL_DIR, fn), "rb").read())
    return out


def tint_alpha(rgba: np.ndarray, rgb: Tuple[int, int, int]) -> np.ndarray:
    out = np.zeros_like(rgba)
    out[:, :, 0:3] = rgb
    out[:, :, 3] = rgba[:, :, 3]
    return out


# ---------------------------------------------------------------------------
# Quote-Safe Lua Comment & Blank-Line Stripper (preserves newlines for static check)
# ---------------------------------------------------------------------------
def strip_lua_clean(src: str) -> str:
    out_lines: List[str] = []
    for raw in src.splitlines():
        in_sq = in_dq = esc = False
        cut = len(raw)
        i = 0
        n = len(raw)
        while i < n:
            ch = raw[i]
            if esc:
                esc = False
            elif in_sq:
                if ch == "\\":
                    esc = True
                elif ch == "'":
                    in_sq = False
            elif in_dq:
                if ch == "\\":
                    esc = True
                elif ch == '"':
                    in_dq = False
            else:
                if ch == "'":
                    in_sq = True
                elif ch == '"':
                    in_dq = True
                elif ch == "-" and i + 1 < n and raw[i + 1] == "-":
                    cut = i
                    break
            i += 1
        line = raw[:cut].strip()
        if line:
            out_lines.append(line)
    return "\n".join(out_lines) + "\n"


# ---------------------------------------------------------------------------
# Mode-Specialized Lua 5.4 Engine (2-Gear Timers, Deferred Wake, Single Font Cache)
# ---------------------------------------------------------------------------
def build_lua_src(
    default_accent: str,
    pal_list: List[str],
    wake_frames: List[Tuple[int, int, int, int, int, int]],
    is_earth: bool,
) -> str:
    pal_lua = "{" + ",".join(f"0x{p.lstrip('#').upper()}" for p in pal_list) + "}"
    wf_lua = "{" + ",".join(f"{{{yc},{co},{yw},{wo},{sy},{dp}}}" for yc, co, yw, wo, sy, dp in wake_frames) + "}"
    stars_lua = ",".join(f"{{{ra:.2f},{dec:.2f},{mag:.2f},0x{hx:06X}}}" for ra, dec, mag, hx in CAT_STARS)
    acc_hex = f"0x{default_accent.lstrip('#').upper()}"

    if is_earth:
        planet_decl = f"""local cur_tex = "gd"
local im_planet = planet_box:Image({{ x=0, y=0, src=src("gd") }})
im_planet:clear_flag(CLICKABLE) im_planet:add_flag(BUBBLE)
local im_cloud = planet_box:Image({{ x=0, y=0, src=src("gc") }})
im_cloud:clear_flag(CLICKABLE) im_cloud:add_flag(BUBBLE)
local px_last, cx_last = 1, 1
local cur_k = 5
local im_ov = root:Image({{ x=0, y={OV_Y}, src=src("atmo_05") }})
im_ov:clear_flag(CLICKABLE) im_ov:add_flag(BUBBLE)
local function setOverlayK(k)
  if k == cur_k then return end
  cur_k = k
  local fk = (k == 1 or k == 11) and 0 or k
  setSrc(im_ov, src(string.format("atmo_%02d", fk)))
end
local function setEarthDay(is_day)
  local want = is_day and "gd" or "gn"
  if cur_tex ~= want then cur_tex = want setSrc(im_planet, src(want)) end
  show(im_cloud, is_day)
end"""
        astro_decl = """local E_NAMES = {"MIDNIGHT","LATE NIGHT","PRE-DAWN","SUNRISE","MORNING","LATE AM","DAYLIGHT","AFTERNOON","GOLDEN HR","SUNSET","DUSK","NIGHT"}
local E_HRS = {"00:00","02:00","04:30","06:00","08:00","10:00","12:00","14:30","16:45","18:00","19:15","21:30"}
local function applyAstroK(k, pfx, now)
  setEarthDay(k >= 3 and k <= 9)
  setOverlayK(k)
  if pfx then
    setTel(pfx .. E_HRS[k + 1] .. " · " .. E_NAMES[k + 1])
  else
    local pa = phaseAngle((now or 0) / 86400.0 + 2440587.5)
    local illum = math.floor(50.0 * (1.0 - math.cos(pa * DEG)) + 0.5)
    setTel(E_NAMES[k + 1] .. " · MOON " .. illum .. "%")
  end
end
local function updateCelestial(h24, mi, sr_m, ss_m, now)
  local m = h24 * 60 + mi
  local k
  if m >= sr_m and m <= ss_m then
    k = math.max(3, math.min(9, math.floor(3 + (m - sr_m) / math.max(1, ss_m - sr_m) * 6.0 + 0.5)))
  else
    local frac = ((m - ss_m) % 1440) / math.max(1, 1440 - (ss_m - sr_m))
    local nm = {10,10,11,0,1,2,2}
    k = nm[math.max(1, math.min(7, math.floor(frac * 6.0 + 0.5) + 1))]
  end
  applyAstroK(k, nil, now)
end
local function previewStep()
  preview_k = (preview_k + 1) % 12
  applyAstroK(preview_k, "PREVIEW ", nil)
end"""
        motion_decl = f"""local theta_idle, cloud_theta = 0.62, 0.62
local function applyMotion()
  local nx = -floor((theta_idle * {EARTH_P} - 106) % {EARTH_P} + 0.5)
  if nx ~= px_last then px_last = nx TX.x = nx im_planet:set(TX) end
  if cur_tex == "gd" then
    local cx = -floor((cloud_theta * {EARTH_P} - 106) % {EARTH_P} + 0.5)
    if cx ~= cx_last then cx_last = cx TX.x = cx im_cloud:set(TX) end
  end
end
local function advanceMotion(dt, nudge)
  theta_idle = (theta_idle - dt / 45.0 + nudge * 0.00045) % 1.0
  cloud_theta = (cloud_theta - dt * 1.22 / 45.0 + nudge * 0.00062) % 1.0
  applyMotion()
end
local function imuActive() return abs(imu_vel) > 0.015 end"""
    else:
        planet_decl = f"""local im_planet = planet_box:Image({{ x=-144, y=0, src=src("gm") }})
im_planet:clear_flag(CLICKABLE) im_planet:add_flag(BUBBLE)
local px_last = 1
local cur_k = 5
local im_ov = root:Image({{ x=0, y={OV_Y}, src=src("phase_05") }})
im_ov:clear_flag(CLICKABLE) im_ov:add_flag(BUBBLE)
local function setOverlayK(k)
  if k == cur_k then return end
  cur_k = k
  setSrc(im_ov, src(string.format("phase_%02d", k)))
end"""
        astro_decl = """local M_NAMES = {"NEW MOON","WAXING CRESCENT","WAXING CRESCENT","FIRST QUARTER","WAXING GIBBOUS","WAXING GIBBOUS","FULL MOON","WANING GIBBOUS","WANING GIBBOUS","LAST QUARTER","WANING CRESCENT","WANING CRESCENT"}
local function applyAstroK(k_true, illum, is_p)
  local k_d = (cur_hemi == "southern") and ((12 - k_true) % 12) or k_true
  setOverlayK(k_d)
  if is_p then setTel("PREVIEW · " .. M_NAMES[k_true + 1]) else setTel(M_NAMES[k_true + 1] .. " · " .. illum .. "%") end
end
local function updateCelestial(_, _, _, _, now)
  local pa = phaseAngle((now or 0) / 86400.0 + 2440587.5)
  local illum = math.floor(50.0 * (1.0 - math.cos(pa * DEG)) + 0.5)
  applyAstroK(math.floor((pa + 15.0) / 30.0) % 12, illum, false)
end
local function previewStep()
  preview_k = (preview_k + 1) % 12
  applyAstroK(preview_k, 0, true)
end"""
        motion_decl = """local phase_t, moon_imu_px = 0.0, 0.0
local function applyMotion()
  local nx = -floor(144 + 136 * sin(phase_t * 6.283185 / 64.0) + moon_imu_px + 0.5)
  if nx > 0 then nx = 0 elseif nx < -288 then nx = -288 end
  if nx ~= px_last then px_last = nx TX.x = nx im_planet:set(TX) end
end
local function advanceMotion(dt, nudge)
  phase_t = (phase_t + dt) % 64.0
  local damp = (dt < 0.03) and 0.955 or 0.88
  moon_imu_px = moon_imu_px * damp + nudge * (dt / 0.016) * 0.50
  if moon_imu_px > 18.0 then moon_imu_px = 18.0 elseif moon_imu_px < -18.0 then moon_imu_px = -18.0 end
  if abs(moon_imu_px) < 0.02 then moon_imu_px = 0.0 end
  applyMotion()
end
local function imuActive() return abs(imu_vel) > 0.015 or abs(moon_imu_px) > 0.15 end"""

    raw_lua = f"""local lvgl = require("lvgl")
local HIDDEN, CLICKABLE, SCROLLABLE, BUBBLE = lvgl.FLAG.HIDDEN, lvgl.FLAG.CLICKABLE, lvgl.FLAG.SCROLLABLE, lvgl.FLAG.EVENT_BUBBLE
local floor, abs, min, max, sin, cos = math.floor, math.abs, math.min, math.max, math.sin, math.cos
local DEG = math.pi / 180.0
local ACC = {acc_hex}
local PALETTES = {pal_lua}
local WAKE_N = {len(wake_frames)}
local WAKE_F = {wf_lua}
local CAT_STARS = {{{stars_lua}}}
local TX, TY, TBO, TIO, TS = {{ x = 0 }}, {{ y = 0 }}, {{ bg_opa = 0 }}, {{}}, {{ src = "" }}
local MISANS_W = {{
  287,286,373,710,584,837,724,202,329,329,439,614,284,457,284,415,
  637,433,577,595,601,605,614,537,636,611,284,286,614,614,614,507,
  829,694,678,708,749,600,580,739,734,260,508,685,576,888,737,784,
  641,784,647,618,613,712,695,1003,677,662,613,353,355,353,454,455,
  282,550,607,542,607,568,370,607,587,264,265,544,265,887,587,587,
  607,607,403,491,382,587,544,828,535,553,488,364,238,364,552
}}
local function strw(s)
  local w = 0
  for i = 1, #s do
    local b = string.byte(s, i)
    if b > 31 and b < 127 then w = w + MISANS_W[b - 31] elseif b >= 192 then w = w + 590 end
  end
  return w
end
local DIR = rawget(_G, "SCRIPT_PATH") or ""
if DIR ~= "" and DIR:sub(-1) ~= "/" then DIR = DIR .. "/" end
local function src(name) return DIR .. name .. ".bin" end
local function show(o, on) if on then o:clear_flag(HIDDEN) else o:add_flag(HIDDEN) end end
local function setSrc(im, path)
  if im.set_src then pcall(im.set_src, im, path)
  else TS.src = path pcall(im.set, im, TS) end
end
local function readFile(p)
  local ok, s = pcall(function()
    local f = io.open(p, "r") if not f then return nil end
    local d = f:read("*a") f:close() return d
  end)
  return ok and s or nil
end
local function writeFile(p, s)
  pcall(function() local f = io.open(p, "w") if f then f:write(s) f:close() end end)
end
local function bindTap(o, fn)
  pcall(function() o:add_flag(CLICKABLE) end)
  local ok = false
  if o.onShortClicked then ok = pcall(function() o:onShortClicked(function() pcall(fn) end) end) end
  if not ok and o.onevent and lvgl.EVENT then
    local ev = lvgl.EVENT.SHORT_CLICKED or lvgl.EVENT.CLICKED
    if ev then pcall(function() o:onevent(ev, function() pcall(fn) end) end) end
  end
end
local _f12 = nil
local function sysFont12()
  if _f12 == nil then
    local ok, f = pcall(lvgl.Font, "MiSans-Regular", 12)
    if not (ok and f) then ok, f = pcall(function() return lvgl.BUILTIN_FONT.MONTSERRAT_14 end) end
    _f12 = (ok and f) or false
  end
  return _f12 or nil
end
local root = lvgl.Object(nil, {{ x=0, y=0, w=212, h=520, bg_opa=lvgl.OPA(0), border_width=0, pad_all=0, radius=0 }})
root:clear_flag(SCROLLABLE) root:clear_flag(CLICKABLE) root:add_flag(BUBBLE)
local _DM_SUBS, _DM_VALS, _DM_HOOKED = {{}}, {{}}, {{}}
local function feedof(name, fn, gone)
  if not _DM_SUBS[name] then _DM_SUBS[name] = {{}} end
  _DM_SUBS[name][#_DM_SUBS[name] + 1] = {{ fn = fn, gone = gone }}
  local cv = _DM_VALS[name]
  if cv ~= nil then
    if cv == false then if gone then pcall(gone) end else pcall(fn, cv[1], cv[2]) end
  end
  if _DM_HOOKED[name] then return end
  _DM_HOOKED[name] = true
  local ok, dm = pcall(require, "dataman")
  if ok and type(dm) == "table" and dm.subscribe then
    pcall(dm.subscribe, name, root, function(_, raw)
      if type(raw) ~= "number" then return end
      local v = raw // 256
      if v >= 8388607 or v <= -8388607 then
        _DM_VALS[name] = false
        for _, s in ipairs(_DM_SUBS[name]) do if s.gone then pcall(s.gone) end end
      else
        _DM_VALS[name] = {{ v, raw }}
        for _, s in ipairs(_DM_SUBS[name]) do pcall(s.fn, v, raw) end
      end
    end)
  end
end
local cur_tz, cur_lat, cur_lon, cur_hemi = 6.0, 23.8103, 90.4125, "northern"
local st_lh, st_lm, st_lday, st_rh, st_rm, st_sh, st_sm = nil, nil, nil, nil, nil, nil, nil
local last_tz_hr, last_tz_lh, last_inf_key = -1, nil, nil
local function norm(d) d = d % 360.0 if d < 0 then d = d + 360.0 end return d end
local function clamp1(x) if x > 1 then return 1 elseif x < -1 then return -1 end return x end
local function dayDelta(ld, ud)
  local d = ld - ud
  if d == 0 then return 0 elseif d == 1 or d < -20 then return 1 elseif d == -1 or d > 20 then return -1 end
  return 0
end
local function detectTimezone(now)
  local hr_slot = math.floor((now or 0) / 3600)
  if hr_slot == last_tz_hr and st_lh == last_tz_lh then return end
  last_tz_hr, last_tz_lh = hr_slot, st_lh
  local ok1, lt = pcall(os.date, "*t", now)
  local ok2, ut = pcall(os.date, "!*t", now)
  if ok1 and ok2 and type(lt) == "table" and type(ut) == "table" then
    local diff = dayDelta(lt.day, ut.day) * 1440 + (lt.hour * 60 + lt.min) - (ut.hour * 60 + ut.min)
    if diff ~= 0 then
      local tz_q = math.floor((diff + 7.5) / 15) * 15
      if tz_q >= -720 and tz_q <= 840 then cur_tz = tz_q / 60.0 return end
    end
  end
  if ok2 and type(ut) == "table" and st_lh and st_lm and st_lm >= 1 and st_lm <= 58 then
    local utc_m = ut.hour * 60 + ut.min
    local dd = st_lday and dayDelta(st_lday, ut.day) or nil
    local cands = {{}}
    if st_lh >= 13 or st_lh == 0 then
      local diff = (dd and (dd * 1440) or 0) + (st_lh * 60 + st_lm) - utc_m
      if not dd then if diff < -720 then diff = diff + 1440 elseif diff > 840 then diff = diff - 1440 end end
      cands[#cands + 1] = diff
    else
      local h_am = st_lh % 12
      for _, h24 in ipairs({{ h_am, h_am + 12 }}) do
        local diff = (dd and (dd * 1440) or 0) + (h24 * 60 + st_lm) - utc_m
        if not dd then if diff < -720 then diff = diff + 1440 elseif diff > 840 then diff = diff - 1440 end end
        if diff >= -723 and diff <= 843 then cands[#cands + 1] = diff end
      end
    end
    local best_tz, best_dist = nil, 9999
    for _, diff in ipairs(cands) do
      local tz_q = math.floor((diff + 7.5) / 15) * 15
      if math.abs(diff - tz_q) <= 3 and tz_q >= -720 and tz_q <= 840 then
        local tz_h = tz_q / 60.0
        if math.abs(tz_h - cur_tz) < best_dist then best_dist, best_tz = math.abs(tz_h - cur_tz), tz_h end
      end
    end
    if best_tz then cur_tz = best_tz end
  end
end
local function solarDeclEoT(jd)
  local d = jd - 2451545.0
  local L0 = norm(280.460 + 0.9856474 * d)
  local g = norm(357.528 + 0.9856003 * d)
  local lam = norm(L0 + 1.915 * math.sin(g * DEG) + 0.020 * math.sin(2 * g * DEG))
  local eps = (23.439 - 0.0000004 * d) * DEG
  local lr = lam * DEG
  local ra = norm(math.atan(math.cos(eps) * math.sin(lr), math.cos(lr)) / DEG)
  return math.asin(clamp1(math.sin(eps) * math.sin(lr))) / DEG, (norm(L0 - ra + 180.0) - 180.0) / 15.0
end
local function inferLocation(jd_noon, sr_hr, ss_hr, tz_hr, prev_lat)
  local dec_deg, eot_hr = solarDeclEoT(jd_noon)
  local lon = 15.0 * (12.0 + tz_hr - 0.5 * (sr_hr + ss_hr) - eot_hr)
  while lon > 180.0 do lon = lon - 360.0 end
  while lon < -180.0 do lon = lon + 360.0 end
  local lat = prev_lat
  if math.abs(dec_deg) >= 3.5 then
    local H0 = 0.5 * (ss_hr - sr_hr) * 15.0 * DEG
    local dr = dec_deg * DEG
    local sd, cd, cH, target = math.sin(dr), math.cos(dr), math.cos(H0), math.sin(-0.833 * DEG)
    local function f(phi) local pr = phi * DEG return math.sin(pr) * sd + math.cos(pr) * cd * cH - target end
    local lo, hi = -65.0, 65.0
    local flo, fhi = f(lo), f(hi)
    if flo * fhi <= 0 then
      for _ = 1, 14 do
        local mid = 0.5 * (lo + hi)
        local fm = f(mid)
        if (flo <= 0 and fm < 0) or (flo > 0 and fm > 0) then lo, flo = mid, fm else hi, fhi = mid, fm end
      end
      lat = 0.5 * (lo + hi)
    end
  end
  return lat, lon
end
local function normalizeSunMinutes(rise_m, set_m, local_noon_m, tz_off_m)
  local function gap(x)
    local g = math.abs((x - local_noon_m) % 1440)
    return math.min(g, 1440 - g)
  end
  local s2 = (set_m < rise_m) and (set_m + 1440) or set_m
  local mid_raw = (rise_m + s2) / 2
  if gap(mid_raw + tz_off_m) < 35 and gap(mid_raw + tz_off_m) < gap(mid_raw) then
    rise_m, set_m = (rise_m + tz_off_m) % 1440, (set_m + tz_off_m) % 1440
  end
  if rise_m > 0 and set_m > rise_m and (set_m - rise_m) < 1440 then return rise_m, set_m end
  return nil, nil
end
local function phaseAngle(jd)
  local d = jd - 2451545.0
  local M = norm(357.529 + 0.98560028 * d)
  local L = norm(280.459 + 0.98564736 * d)
  local s = norm(L + 1.915 * math.sin(M * DEG) + 0.020 * math.sin(2 * M * DEG))
  local Lm = norm(218.316 + 13.176396 * d)
  local Mm = norm(134.963 + 13.064993 * d)
  local D = norm(297.850 + 12.190749 * d)
  local F = norm(93.272 + 13.229350 * d)
  local m = norm(Lm + 6.289 * math.sin(Mm * DEG) + 1.274 * math.sin((2 * D - Mm) * DEG)
    + 0.658 * math.sin(2 * D * DEG) + 0.214 * math.sin(2 * Mm * DEG)
    - 0.186 * math.sin(M * DEG) - 0.114 * math.sin(2 * F * DEG))
  return norm(m - s)
end
local function updateLocation(now)
  detectTimezone(now)
  if st_rh and st_rm and st_sh and st_sm then
    local sr_m, ss_m = normalizeSunMinutes(st_rh * 60 + st_rm, st_sh * 60 + st_sm, 720, math.floor(cur_tz * 60 + 0.5))
    if sr_m and ss_m then
      local tz_sec = cur_tz * 3600
      local lday = math.floor((now + tz_sec) / 86400)
      local key = lday .. "_" .. sr_m .. "_" .. ss_m .. "_" .. math.floor(cur_tz * 4 + 0.5)
      if key ~= last_inf_key then
        last_inf_key = key
        local ilat, ilon = inferLocation((lday * 86400 - tz_sec) / 86400 + 2440587.5 + 0.5, sr_m / 60.0, ss_m / 60.0, cur_tz, cur_lat)
        if ilat and ilon then cur_lat, cur_lon, cur_hemi = ilat, ilon, (ilat < 0) and "southern" or "northern" end
      end
      return sr_m, ss_m
    end
  end
  return 360, 1080
end
local star_objs, active_stars, last_star_slot = {{}}, 0, -1
for i = 1, 14 do
  local o = lvgl.Object(root, {{ x=-10, y=-10, w=2, h=2, bg_color=0xFFFFFF, bg_opa=lvgl.OPA(0), border_width=0, pad_all=0, radius=1 }})
  o:clear_flag(SCROLLABLE) o:clear_flag(CLICKABLE) o:add_flag(BUBBLE)
  show(o, false)
  star_objs[i] = o
end
local function updateStars(now, force)
  local slot = math.floor((now or 0) / 300)
  if not force and slot == last_star_slot then return end
  last_star_slot = slot
  local jd = (now or 0) / 86400.0 + 2440587.5
  local lst = norm(280.46061837 + 360.98564736629 * (jd - 2451545.0) + cur_lon)
  local lr = cur_lat * DEG
  local s_lat, c_lat, n = math.sin(lr), math.cos(lr), 0
  for _, st in ipairs(CAT_STARS) do
    local ha, dec = (lst - st[1]) * DEG, st[2] * DEG
    local s_dec, c_dec = math.sin(dec), math.cos(dec)
    local s_alt = s_lat * s_dec + c_lat * c_dec * math.cos(ha)
    local alt = math.asin(clamp1(s_alt)) / DEG
    if alt > 12.0 then
      local c_alt = math.sqrt(math.max(0.0, 1.0 - s_alt * s_alt))
      local az = math.atan(-math.sin(ha) * c_dec, s_dec * c_lat - c_dec * s_lat * math.cos(ha))
      local sx = math.floor(106.0 + 96.0 * (c_alt * math.sin(az)) + 0.5)
      local sy = math.floor(306.0 - 274.0 * (alt / 90.0) + 0.5)
      if not (sx >= 20 and sx <= 192 and sy >= 76 and sy <= 268) and sx >= 10 and sx <= 202 and sy >= 26 and sy <= 308 then
        n = n + 1
        local sz = (st[3] < 1.2) and 2 or 1
        local opa = math.floor(math.max(28, math.min(98, 100 - st[3] * 22)) + 0.5)
        star_objs[n]:set({{ x = sx, y = sy, w = sz, h = sz, bg_color = st[4], bg_opa = lvgl.OPA(opa) }})
        show(star_objs[n], true)
        if n >= 14 then break end
      end
    end
  end
  active_stars = n
  for i = n + 1, 14 do show(star_objs[i], false) end
end
local planet_box = lvgl.Object(root, {{ x=0, y={PLANET_Y}, w=212, h={PLANET_H}, bg_color=0x000000, bg_opa=lvgl.OPA(100), border_width=0, pad_all=0, radius=0 }})
planet_box:clear_flag(SCROLLABLE) planet_box:clear_flag(CLICKABLE) planet_box:add_flag(BUBBLE)
{planet_decl}
local im_wd = root:Image({{ x=38, y=48, src=src("wd_2") }})
local im_dy = {{ root:Image({{ x=80, y=48, src=src("sd_0") }}), root:Image({{ x=92, y=48, src=src("sd_0") }}) }}
local im_tp = {{ root:Image({{ x=116, y=48, src=src("tp_0") }}), root:Image({{ x=128, y=48, src=src("tp_0") }}), root:Image({{ x=140, y=48, src=src("tp_0") }}) }}
local im_degc = root:Image({{ x=140, y=48, src=src("tp_degc") }})
for _, o in ipairs({{ im_wd, im_dy[1], im_dy[2], im_tp[1], im_tp[2], im_tp[3], im_degc }}) do
  o:clear_flag(CLICKABLE) o:add_flag(BUBBLE)
end
show(im_tp[3], false)
local clk_spots = {{ {{26,82}}, {{110,82}}, {{26,176}}, {{110,176}} }}
local clk_imgs, clk_last = {{}}, {{}}
for i, sp in ipairs(clk_spots) do
  local im = root:Image({{ x=sp[1], y=sp[2], src=src("n48") }})
  im:clear_flag(CLICKABLE) im:add_flag(BUBBLE)
  clk_imgs[i] = im
end
local ST_KEYS = {{"steps","heart","temp"}}
local st_idx = tonumber(readFile(DIR .. "stat.cfg") or "") or 1
if st_idx < 1 or st_idx > #ST_KEYS then st_idx = 1 end
local st_vals = {{ steps="--", heart="--", temp="--" }}
local st_ico = root:Image({{ x=26, y=279, src=src("i_steps") }})
st_ico:clear_flag(CLICKABLE) st_ico:add_flag(BUBBLE)
local st_digs, st_dlast = {{}}, {{}}
for i = 1, 5 do
  local im = root:Image({{ x=42 + (i - 1) * 12, y=275, src=src("sd_0") }})
  im:clear_flag(CLICKABLE) im:add_flag(BUBBLE) show(im, false)
  st_digs[i] = im
end
local st_lbl = lvgl.Label(root, {{ x=26, y=278, text="", text_color=0xEBF0F8, text_font=sysFont12() }})
st_lbl:clear_flag(CLICKABLE) st_lbl:add_flag(BUBBLE) show(st_lbl, false)
local bt_ico = root:Image({{ x=120, y=278, src=src("i_batt") }})
bt_ico:clear_flag(CLICKABLE) bt_ico:add_flag(BUBBLE)
local bt_fill = lvgl.Object(root, {{ x=122, y=281, w=8, h=6, bg_color=0x30D158, bg_opa=lvgl.OPA(100), border_width=0, pad_all=0, radius=1 }})
bt_fill:clear_flag(SCROLLABLE) bt_fill:clear_flag(CLICKABLE) bt_fill:add_flag(BUBBLE) show(bt_fill, false)
local bt_digs, bt_dlast = {{}}, {{}}
for i = 1, 3 do
  local im = root:Image({{ x=138 + (i - 1) * 12, y=275, src=src("sd_0") }})
  im:clear_flag(CLICKABLE) im:add_flag(BUBBLE) show(im, false)
  bt_digs[i] = im
end
local bt_pct = root:Image({{ x=162, y=275, src=src("sd_pct") }})
bt_pct:clear_flag(CLICKABLE) bt_pct:add_flag(BUBBLE) show(bt_pct, false)
local bt_lbl = lvgl.Label(root, {{ x=138, y=278, text="--%", text_color=0xEBF0F8, text_font=sysFont12() }})
bt_lbl:clear_flag(CLICKABLE) bt_lbl:add_flag(BUBBLE)
local tel_lbl = lvgl.Label(root, {{ x=20, y=300, text="", text_color=ACC, text_font=sysFont12() }})
tel_lbl:clear_flag(CLICKABLE) tel_lbl:add_flag(BUBBLE)
local last_tel = ""
local function setTel(s)
  if s == last_tel then return end
  last_tel = s
  tel_lbl:set({{ x = floor(106 - strw(s) * 12 / 2000 + 0.5), text = s }})
end
local pal_idx = tonumber(readFile(DIR .. "style.cfg") or "") or 1
if pal_idx < 1 or pal_idx > #PALETTES then pal_idx = 1 end
ACC = PALETTES[pal_idx]
tel_lbl:set({{ text_color = ACC }})
local last_wd, last_day, last_tp, last_st_key, last_bt = -1, "", "", "", "__init__"
local cur_bt_pct, cur_wd_idx, cur_day_str, cur_tp_num = nil, 0, "1", "--"
local function updTop(wd_idx, day_s, tp_s)
  if wd_idx ~= last_wd then last_wd = wd_idx setSrc(im_wd, src("wd_" .. wd_idx)) end
  if day_s ~= last_day then
    last_day = day_s
    for i = 1, 2 do
      local ch = day_s:sub(i, i)
      if ch ~= "" then setSrc(im_dy[i], src("sd_" .. ch)) show(im_dy[i], true) else show(im_dy[i], false) end
    end
  end
  if tp_s ~= last_tp then
    last_tp = tp_s
    local tx = 116
    for i = 1, 3 do
      local ch = tp_s:sub(i, i)
      if ch ~= "" then
        setSrc(im_tp[i], src((ch == "-") and "tp_m" or ("tp_" .. ch)))
        im_tp[i]:set({{ x = tx }}) show(im_tp[i], true) tx = tx + 12
      else
        show(im_tp[i], false)
      end
    end
    im_degc:set({{ x = tx }})
  end
end
local function updStat()
  local k = ST_KEYS[st_idx]
  local s = st_vals[k] or "--"
  local key = k .. "|" .. s
  if key == last_st_key then return end
  last_st_key = key
  if k == "steps" and s:match("^%d+$") then
    show(st_lbl, false) TX.x = 26 st_ico:set(TX) show(st_ico, true)
    local n = min(5, #s)
    for i = 1, 5 do
      if i <= n then
        local ch = s:sub(i, i)
        if st_dlast[i] ~= ch then st_dlast[i] = ch setSrc(st_digs[i], src("sd_" .. ch)) end
        show(st_digs[i], true)
      else
        show(st_digs[i], false)
      end
    end
  elseif k == "steps" then
    TX.x = 26 st_ico:set(TX) show(st_ico, true)
    for i = 1, 5 do show(st_digs[i], false) end
    st_lbl:set({{ x = 42, text = s }}) show(st_lbl, true)
  else
    show(st_ico, false)
    for i = 1, 5 do show(st_digs[i], false) end
    st_lbl:set({{ x = 26, text = s }}) show(st_lbl, true)
  end
end
local function updBatt(pct)
  if pct == nil then
    if last_bt == "nil" then return end
    last_bt = "nil"
    show(bt_fill, false) for i = 1, 3 do show(bt_digs[i], false) end
    show(bt_pct, false) show(bt_lbl, true)
    return
  end
  pct = max(0, min(100, pct))
  local key = tostring(pct)
  if key == last_bt then return end
  last_bt = key
  show(bt_lbl, false)
  local fw = max(1, floor(pct * 10 / 100 + 0.5))
  bt_fill:set({{ w = fw, bg_color = (pct >= 50) and 0x30D158 or ((pct >= 20) and 0xFFD60A or 0xEC2828) }})
  show(bt_fill, true)
  local n = #key
  for i = 1, 3 do
    if i <= n then
      local ch = key:sub(i, i)
      if bt_dlast[i] ~= ch then bt_dlast[i] = ch setSrc(bt_digs[i], src("sd_" .. ch)) end
      show(bt_digs[i], true)
    else
      show(bt_digs[i], false)
    end
  end
  TX.x = 138 + n * 12 bt_pct:set(TX) show(bt_pct, true)
end
local function updClock(h24, m)
  local h12 = h24 % 12
  if h12 == 0 then h12 = 12 end
  local s = string.format("%02d%02d", h12, m)
  for i = 1, 4 do
    local ch = s:sub(i, i)
    if clk_last[i] ~= ch then clk_last[i] = ch setSrc(clk_imgs[i], src("n" .. string.byte(ch))) end
  end
end
local is_awake, dirty_ui, need_astro = true, false, false
local t_c, t_f, t_far = nil, nil, false
local function emitTemp()
  if t_c == nil then
    cur_tp_num, st_vals.temp = "", "--"
  elseif not t_far then
    cur_tp_num = tostring(t_c) st_vals.temp = cur_tp_num .. "°C"
  else
    local w = (t_c * 18 + 325) // 10
    if t_f ~= nil and math.abs(t_f - w) <= 3 then w = t_f end
    cur_tp_num = tostring(w) st_vals.temp = cur_tp_num .. "°F"
  end
  if is_awake then updTop(cur_wd_idx, cur_day_str, cur_tp_num) updStat() else dirty_ui = true end
end
feedof("healthStepCount", function(v) st_vals.steps = tostring(v) if is_awake then updStat() else dirty_ui = true end end, function() st_vals.steps = "--" if is_awake then updStat() else dirty_ui = true end end)
feedof("systemStatusBattery", function(v) cur_bt_pct = v if is_awake then updBatt(v) else dirty_ui = true end end, function() cur_bt_pct = nil if is_awake then updBatt(nil) else dirty_ui = true end end)
feedof("healthHeartRate", function(v) st_vals.heart = v > 0 and (v .. " bpm") or "--" if is_awake then updStat() else dirty_ui = true end end)
feedof("weatherCurrentTemperature", function(v) t_c = v emitTemp() end, function() t_c = nil emitTemp() end)
feedof("weatherTemperatureUnit", function(_, raw) local on = (raw ~= 0) if on ~= t_far then t_far = on emitTemp() end end)
feedof("weatherCurrentTemperatureFahrenheit", function(v) t_f = v if t_far then emitTemp() end end)
feedof("weatherCurrentSunRiseHour", function(v) if v >= 0 and v <= 23 then st_rh = v end end)
feedof("weatherCurrentSunRiseMinute", function(v) if v >= 0 and v <= 59 then st_rm = v end end)
feedof("weatherCurrentSunSetHour", function(v) if v >= 0 and v <= 23 then st_sh = v end end)
feedof("weatherCurrentSunSetMinute", function(v) if v >= 0 and v <= 59 then st_sm = v end end)
feedof("timeHour", function(v) if v >= 0 and v <= 23 then st_lh = v end end)
feedof("timeMinute", function(v) if v >= 0 and v <= 59 then st_lm = v end end)
feedof("dateDay", function(v) if v >= 1 and v <= 31 then st_lday = v end end)
local preview_left, preview_k, last_min_slot = 0, 0, -1
{astro_decl}
local function refreshAstro(force_stars)
  local ok, now = pcall(os.time)
  if not ok or type(now) ~= "number" then now = 0 end
  last_min_slot = math.floor(now / 60)
  local sr_m, ss_m = updateLocation(now)
  updateStars(now, force_stars)
  local d_s, w_s, h_s, mi_s = os.date("%d-%w-%H-%M"):match("(%d+)-(%d+)-(%d+)-(%d+)")
  local h24, mi = tonumber(h_s) or 12, tonumber(mi_s) or 0
  cur_wd_idx, cur_day_str = tonumber(w_s) or 0, tostring(tonumber(d_s) or 1)
  updTop(cur_wd_idx, cur_day_str, cur_tp_num)
  updClock(h24, mi)
  if preview_left > 0 then return end
  updateCelestial(h24, mi, sr_m, ss_m, now)
end
local acc_hit = lvgl.Object(root, {{ x=24, y=24, w=164, h=46, bg_opa=lvgl.OPA(0), border_width=0, pad_all=0, radius=0 }})
acc_hit:clear_flag(SCROLLABLE)
bindTap(acc_hit, function()
  pal_idx = (pal_idx % #PALETTES) + 1
  ACC = PALETTES[pal_idx]
  writeFile(DIR .. "style.cfg", tostring(pal_idx))
  tel_lbl:set({{ text_color = ACC }})
end)
local st_hit = lvgl.Object(root, {{ x=20, y=266, w=96, h=42, bg_opa=lvgl.OPA(0), border_width=0, pad_all=0, radius=0 }})
st_hit:clear_flag(SCROLLABLE)
bindTap(st_hit, function()
  st_idx = (st_idx % #ST_KEYS) + 1
  writeFile(DIR .. "stat.cfg", tostring(st_idx))
  last_st_key = "" updStat()
end)
local pl_hit = lvgl.Object(root, {{ x=0, y=324, w=212, h=196, bg_opa=lvgl.OPA(0), border_width=0, pad_all=0, radius=0 }})
pl_hit:clear_flag(SCROLLABLE)
bindTap(pl_hit, function()
  if preview_left == 0 then preview_k = cur_k end
  preview_left = 6
  previewStep()
end)
local v_dim = lvgl.Object(root, {{ x=0, y=0, w=212, h=324, bg_color=0, bg_opa=lvgl.OPA(0), border_width=0, pad_all=0, radius=0 }})
v_dim:clear_flag(SCROLLABLE) v_dim:clear_flag(CLICKABLE) v_dim:add_flag(BUBBLE)
local im_flare_w = root:Image({{ x=0, y=266, src=src("w_flare_w") }})
im_flare_w:clear_flag(CLICKABLE) im_flare_w:add_flag(BUBBLE)
local im_flare = root:Image({{ x=0, y=304, src=src("w_flare") }})
im_flare:clear_flag(CLICKABLE) im_flare:add_flag(BUBBLE)
local planet_clip = lvgl.Object(root, {{ x=0, y=324, w=212, h=196, bg_opa=lvgl.OPA(0), border_width=0, pad_all=0, radius=0 }})
planet_clip:clear_flag(SCROLLABLE) planet_clip:clear_flag(CLICKABLE) planet_clip:add_flag(BUBBLE)
local shad_blk = lvgl.Object(planet_clip, {{ x=0, y=65, w=212, h=200, bg_color=0x000000, bg_opa=lvgl.OPA(100), border_width=0, pad_all=0, radius=0 }})
shad_blk:clear_flag(SCROLLABLE) shad_blk:clear_flag(CLICKABLE) shad_blk:add_flag(BUBBLE)
local im_shad = planet_clip:Image({{ x=0, y=-49, src=src("w_shad") }})
im_shad:clear_flag(CLICKABLE) im_shad:add_flag(BUBBLE)
local opa_key = "opa"
if not pcall(function() im_flare:set({{ opa = lvgl.OPA(0) }}) end) then
  if pcall(function() im_flare:set({{ img_opa = lvgl.OPA(0) }}) end) then opa_key = "img_opa" else opa_key = nil end
end
local function setImgOpa(im, pct)
  if not opa_key then return end
  TIO[opa_key] = lvgl.OPA(pct)
  pcall(im.set, im, TIO)
end
local l_dim, l_sy, l_cy, l_wy, l_co, l_wo = -1, -999, -999, -999, -1, -1
local wake_f, idle_cnt, fast_mode = WAKE_N, 0, false
local imu_sub, imu_lpf, imu_vel = nil, nil, 0.0
local t_fast, t_idle, t_1s = nil, nil, nil
local function setFastMode(on)
  if on == fast_mode then return end
  fast_mode = on
  if on then
    if t_idle then pcall(t_idle.pause, t_idle) end
    if t_fast then pcall(t_fast.resume, t_fast) end
  else
    if t_fast then pcall(t_fast.pause, t_fast) end
    if t_idle then pcall(t_idle.resume, t_idle) end
  end
end
{motion_decl}
local ok_topic, topic_mod = pcall(require, "topic")
local function imuStart()
  if imu_sub or not (ok_topic and type(topic_mod) == "table" and topic_mod.subscribe) then return end
  imu_lpf = nil
  pcall(function()
    local h = topic_mod.subscribe("sensor_accel", 0, function(_, status, value)
      if status ~= 0 or type(value) ~= "table" or #value == 0 then return end
      local s = value[1]
      if type(s) ~= "table" or type(s.x) ~= "number" then return end
      if imu_lpf == nil then imu_lpf = s.x return end
      local prev = imu_lpf
      imu_lpf = prev + 0.28 * (s.x - prev)
      local dx = imu_lpf - prev
      if abs(dx) < 0.035 then return end
      if dx > 1.6 then dx = 1.6 elseif dx < -1.6 then dx = -1.6 end
      imu_vel = imu_vel + dx * 0.55
      if imu_vel > 2.2 then imu_vel = 2.2 elseif imu_vel < -2.2 then imu_vel = -2.2 end
      if is_awake and wake_f >= WAKE_N then setFastMode(true) end
    end)
    if h and h.frequency then h:frequency(50) end
    imu_sub = h
  end)
end
local function imuStop()
  if imu_sub then
    if imu_sub.unsubscribe then pcall(imu_sub.unsubscribe, imu_sub) end
    imu_sub = nil
  end
  imu_lpf, imu_vel = nil, 0.0
end
local function clearVeil()
  TBO.bg_opa = lvgl.OPA(0) v_dim:set(TBO) show(v_dim, false)
  show(im_flare, false) show(im_flare_w, false)
  show(planet_clip, false)
  l_dim, l_co, l_wo = 0, 0, 0
  if dirty_ui then dirty_ui = false updTop(cur_wd_idx, cur_day_str, cur_tp_num) updStat() updBatt(cur_bt_pct) end
  if need_astro then need_astro = false pcall(refreshAstro, false) end
  imuStart()
  if not imuActive() then setFastMode(false) end
end
local function armVeil()
  TBO.bg_opa = lvgl.OPA(56) v_dim:set(TBO) show(v_dim, true)
  show(im_flare, false) show(im_flare_w, false)
  TY.y = -49 im_shad:set(TY) TY.y = 65 shad_blk:set(TY) show(planet_clip, true)
  l_dim, l_sy, l_cy, l_wy, l_co, l_wo = 56, -49, -999, -999, 0, 0
end
clearVeil()
applyMotion()
local function stepFast()
  if wake_f < WAKE_N then
    wake_f = wake_f + 1
    local f = WAKE_F[wake_f]
    local yc, co, yw, wo, sy, dp = f[1], f[2], f[3], f[4], f[5], f[6]
    if dp ~= l_dim then
      l_dim = dp
      if dp > 0 then TBO.bg_opa = lvgl.OPA(dp) v_dim:set(TBO) else show(v_dim, false) end
    end
    if sy ~= l_sy then
      l_sy = sy
      TY.y = sy im_shad:set(TY)
      TY.y = sy + 114 shad_blk:set(TY)
    end
    if co <= 0 then
      if l_co > 0 then l_co = 0 show(im_flare, false) end
    else
      if yc ~= l_cy then l_cy = yc TY.y = yc im_flare:set(TY) end
      if co ~= l_co then
        local was_off = (l_co <= 0)
        l_co = co setImgOpa(im_flare, co)
        if was_off then show(im_flare, true) end
      end
    end
    if wo <= 0 then
      if l_wo > 0 then l_wo = 0 show(im_flare_w, false) end
    else
      if yw ~= l_wy then l_wy = yw TY.y = yw im_flare_w:set(TY) end
      if wo ~= l_wo then
        local was_off = (l_wo <= 0)
        l_wo = wo setImgOpa(im_flare_w, wo)
        if was_off then show(im_flare_w, true) end
      end
    end
    if wake_f >= WAKE_N then clearVeil() end
  end
  local nudge = imu_vel
  imu_vel = imu_vel * 0.94
  if abs(imu_vel) < 0.001 then imu_vel = 0.0 end
  advanceMotion(0.016, nudge)
  if wake_f >= WAKE_N and not imuActive() then setFastMode(false) end
end
local function stepIdle()
  local nudge = imu_vel
  imu_vel = imu_vel * 0.82
  if abs(imu_vel) < 0.001 then imu_vel = 0.0 end
  advanceMotion(0.050, nudge)
  idle_cnt = idle_cnt + 1
  if idle_cnt % 40 == 0 and active_stars > 0 then
    local idx = (idle_cnt // 40) % active_stars + 1
    TBO.bg_opa = lvgl.OPA(38 + (idle_cnt * 29) % 60)
    star_objs[idx]:set(TBO)
  end
end
local function tick1s()
  if preview_left > 0 then
    preview_left = preview_left - 1
    if preview_left == 0 then pcall(refreshAstro, false) end
    return
  end
  local ok, now = pcall(os.time)
  local m_slot = (ok and type(now) == "number") and floor(now / 60) or -2
  if m_slot == last_min_slot then return end
  pcall(refreshAstro, false)
end
pcall(updBatt, cur_bt_pct)
pcall(updStat)
pcall(refreshAstro, true)
imuStart()
local function cbFast() pcall(stepFast) end
local function cbIdle() pcall(stepIdle) end
local function cb1s() pcall(tick1s) end
t_fast = lvgl.Timer {{ period = 16, cb = cbFast }}
t_idle = lvgl.Timer {{ period = 50, cb = cbIdle }}
t_1s = lvgl.Timer {{ period = 1000, cb = cb1s }}
pcall(t_fast.pause, t_fast)
pageOnPause = function()
  is_awake = false
  imuStop()
  pcall(t_fast.pause, t_fast)
  pcall(t_idle.pause, t_idle)
  pcall(t_1s.pause, t_1s)
  fast_mode = false
  pcall(armVeil)
end
pageOnResume = function()
  is_awake, wake_f, need_astro = true, 0, true
  pcall(armVeil)
  local hm = os.date("%H%M")
  if hm and #hm == 4 then updClock(tonumber(hm:sub(1, 2)) or 12, tonumber(hm:sub(3, 4)) or 0) end
  fast_mode = true
  pcall(t_idle.pause, t_idle)
  pcall(t_fast.resume, t_fast)
  pcall(t_1s.resume, t_1s)
end
"""
    return strip_lua_clean(raw_lua)


# ---------------------------------------------------------------------------
# Native AOD Face 1 (Space Grotesk, Pure Black Sky, FRI #EC2828, R=210 Arc)
# ---------------------------------------------------------------------------
def build_aod_face(
    digits: Dict[str, np.ndarray],
    small: Dict[str, np.ndarray],
    dig_rgb: Tuple[int, int, int],
    sub_rgb: Tuple[int, int, int],
    temp_rgb: Tuple[int, int, int],
    arc_rgb: Tuple[int, int, int],
    star_rgb: Tuple[int, int, int],
) -> dict:
    t = fh._new_face_tables()
    fri_rgb = (0xEC, 0x28, 0x28)

    d_frames = [fh.pad_right(fh.make_hollow_outline(digits[f"n{48 + i}"], dig_rgb, 2), 84) for i in range(10)]
    wd_frames = [tint_alpha(small[f"wd_{i}"], fri_rgb if i == 5 else sub_rgb) for i in range(7)]
    sd_frames = [tint_alpha(small[f"sd_{d}"], sub_rgb) for d in range(10)]
    td_frames = [tint_alpha(small[f"sd_{d}"], temp_rgb) for d in range(10)] + [tint_alpha(small["sd_minus"], temp_rgb)]

    a_clk = fh._add_t3(t, 0, fh.encode_tbl3_image_array(d_frames, quantize_aod_wrapper))
    a_wd = fh._add_t3(t, 1, fh.encode_tbl3_image_array(wd_frames, quantize_aod_wrapper))
    a_sd = fh._add_t3(t, 2, fh.encode_tbl3_image_array(sd_frames, quantize_aod_wrapper))
    a_td = fh._add_t3(t, 3, fh.encode_tbl3_image_array(td_frames, quantize_aod_wrapper))

    i_degc = fh._add_t2(t, 0, fh.encode_tbl2_image(tint_alpha(small["degc"], temp_rgb), quantize_aod_wrapper))
    i_stp = fh._add_t2(t, 1, fh.encode_tbl2_image(fh.make_steps_icon_rgba(sub_rgb), quantize_aod_wrapper))
    arc_y, arc_rgba = fh.make_horizon_arc_rgba(arc_rgb, top_y=TOP_Y, radius=R)
    i_arc = fh._add_t2(t, 2, fh.encode_tbl2_image(arc_rgba, quantize_aod_wrapper))
    i_star = fh._add_t2(t, 3, fh.encode_tbl2_image(np.full((2, 2, 4), (*star_rgb, 255), dtype=np.uint8), quantize_aod_wrapper))
    i_batt = fh._add_t2(t, 4, fh.encode_tbl2_image(fh.make_battery_icon_rgba(sub_rgb), quantize_aod_wrapper))

    w_hr = fh._add_t7(t, 0, fh.make_digital_widget(b"\x08\x11", 2, True, a_clk, is_time=True))
    w_mn = fh._add_t7(t, 1, fh.make_digital_widget(b"\x10\x11", 2, True, a_clk, is_time=True))
    w_wd = fh._add_t7(t, 2, fh.make_imgval_widget(b"\x20\x12", a_wd, [0, 1, 2, 3, 4, 5, 6]))
    w_dy = fh._add_t7(t, 3, fh.make_digital_widget(b"\x18\x12", 2, False, a_sd))
    w_tp = fh._add_t7(t, 4, fh.make_digital_widget(b"\x20\x31", 3, False, a_td))
    w_st = fh._add_t7(t, 5, fh.make_digital_widget(b"\x08\x21", 5, False, a_sd))
    w_bt = fh._add_t7(t, 6, fh.make_digital_widget(b"\x08\x41", 3, False, a_sd))

    fh._place(t, w_wd, 38, 48)
    fh._place(t, w_dy, 80, 48)
    fh._place(t, w_tp, 116, 48)
    fh._place(t, i_degc, 140, 48)
    fh._place(t, w_hr, 26, 82)
    fh._place(t, w_mn, 26, 176)
    fh._place(t, i_stp, 26, 279)
    fh._place(t, w_st, 42, 275)
    fh._place(t, i_batt, 120, 278)
    fh._place(t, w_bt, 138, 275)
    fh._place(t, i_arc, 0, arc_y)
    for sx, sy in STAR_COORDS_AOD:
        fh._place(t, i_star, sx, sy)
    return fh._make_face(t)


def blend_rgba(canvas: np.ndarray, src: np.ndarray, x: int, y: int, clip=None) -> None:
    sh, sw, _ = src.shape
    cx0, cy0, cx1, cy1 = (0, 0, W, H) if clip is None else clip
    dx0, dy0 = max(cx0, x), max(cy0, y)
    dx1, dy1 = min(cx1, x + sw), min(cy1, y + sh)
    if dx0 >= dx1 or dy0 >= dy1:
        return
    sp = src[dy0 - y : dy1 - y, dx0 - x : dx1 - x].astype(np.float32)
    dp = canvas[dy0:dy1, dx0:dx1].astype(np.float32)
    sa = sp[:, :, 3:4] / 255.0
    canvas[dy0:dy1, dx0:dx1, :3] = np.clip(sp[:, :, :3] * sa + dp[:, :, :3] * (1.0 - sa) + 0.5, 0, 255).astype(np.uint8)
    canvas[dy0:dy1, dx0:dx1, 3] = 255


def render_preview_rgba(
    mw_bg: np.ndarray,
    planet_rgba: np.ndarray,
    planet_x: int,
    cloud_rgba: np.ndarray | None,
    ov_rgba: np.ndarray,
    digits: Dict[str, np.ndarray],
    small: Dict[str, np.ndarray],
    steps_ico: np.ndarray,
    batt_ico: np.ndarray,
    acc_rgb: Tuple[int, int, int],
    caption: str,
) -> np.ndarray:
    c = mw_bg.copy()
    for sx, sy, sz, col in (
        (24, 38, 2, (220, 235, 255)), (178, 44, 2, (255, 240, 200)),
        (14, 118, 1, (207, 228, 255)), (196, 128, 2, (255, 200, 150)),
        (18, 232, 1, (234, 242, 255)), (192, 260, 1, (200, 224, 255)),
    ):
        c[sy : sy + sz, sx : sx + sz, :3] = col
    blend_rgba(c, planet_rgba, planet_x, PLANET_Y, clip=(0, PLANET_Y, W, H))
    if cloud_rgba is not None:
        blend_rgba(c, cloud_rgba, planet_x, PLANET_Y, clip=(0, PLANET_Y, W, H))
    blend_rgba(c, ov_rgba, 0, OV_Y)
    blend_rgba(c, tint_alpha(small["wd_2"], (255, 255, 255)), 38, 48)
    blend_rgba(c, tint_alpha(small["sd_2"], (255, 255, 255)), 80, 48)
    blend_rgba(c, tint_alpha(small["sd_9"], (255, 255, 255)), 92, 48)
    blend_rgba(c, tint_alpha(small["sd_2"], acc_rgb), 116, 48)
    blend_rgba(c, tint_alpha(small["sd_1"], acc_rgb), 128, 48)
    blend_rgba(c, tint_alpha(small["degc"], acc_rgb), 140, 48)
    for (dx, dy), ch in zip(((26, 82), (110, 82), (26, 176), (110, 176)), "1009"):
        blend_rgba(c, digits[f"n{ord(ch)}"], dx, dy)
    blend_rgba(c, steps_ico, 26, 279)
    for i, ch in enumerate("2461"):
        blend_rgba(c, tint_alpha(small[f"sd_{ch}"], (235, 240, 248)), 42 + i * 12, 275)
    blend_rgba(c, batt_ico, 120, 278)
    c[281:287, 122:131, :3] = (0x30, 0xD1, 0x58)
    c[281:287, 122:131, 3] = 255
    blend_rgba(c, tint_alpha(small["sd_8"], (235, 240, 248)), 138, 275)
    blend_rgba(c, tint_alpha(small["sd_6"], (235, 240, 248)), 150, 275)
    blend_rgba(c, tint_alpha(small["pct"], (235, 240, 248)), 162, 275)
    cap = fh.render_text_sprite(caption, acc_rgb, 1, 1)
    blend_rgba(c, cap, (W - cap.shape[1]) // 2, 302)
    return c


def assemble_bin(
    out_path: str,
    wf_id: str,
    name: str,
    preview_rgba: np.ndarray,
    mw_bg_blob: bytes,
    i8_items: List[Tuple[str, bytes]],
    lua_src: str,
    aod_face: dict,
) -> dict:
    band10_lib.check_lua54_static(lua_src)
    lua_bytes = lua_src.encode("utf-8")
    print(f"  lua/main.lua size: {len(lua_bytes):,d} B")
    preview_blob = encode_rle_bg_or_preview(preview_rgba, dither_strength=0.0)
    f0_tables: Dict[int, List[Tuple[int, int, bytes]]] = {t: [] for t in range(10)}
    f0_tables[2].append((0x02000000, 0, mw_bg_blob))
    for idx, (bname, blob) in enumerate(i8_items):
        f0_tables[5].append((0x05000000 + idx, 0, band10_lib.pack_tbl5_entry(bname, blob)))
    lua_eid = 0x05000000 + len(i8_items)
    f0_tables[5].append((lua_eid, 0, band10_lib.pack_tbl5_entry("lua/main.lua", lua_bytes)))
    f0_tables[0].append((0, 0, struct.pack("<IhhII", 0x02000000, 0, 0, 0, 0)))
    f0_tables[0].append((1, 0, struct.pack("<IhhII", lua_eid, 0, 0, 0, 0)))

    hdr = bytearray(0xA8)
    hdr[0:4] = band10_lib.MAGIC
    struct.pack_into("<I", hdr, 0x10, 0x00000800)
    struct.pack_into("<HH", hdr, 0x1C, 2, 4)

    wf = band10_lib.WatchFace.__new__(band10_lib.WatchFace)
    wf.raw_main_hdr = hdr
    wf.num_faces = 2
    wf.style_cnt = 4
    wf.named_faces = False
    wf.face_stride = 0x58
    wf.wf_id = wf_id
    wf.name = name
    wf.faces = [{"hdr": bytearray(0x58), "preview": preview_blob, "tables": f0_tables}, aod_face]
    out_bytes = wf.build()
    assert out_bytes.count(wf_id.encode("ascii")) == 1, f"ID {wf_id} not unique"
    open(out_path, "wb").write(out_bytes)
    info = band10_lib.verify_bin(out_path)
    assert info["warnings"] == [], f"{name} warnings: {info['warnings']}"
    assert info["png_assets"] == 0
    assert info["faces"] == 2
    return info


def main() -> None:
    wake_frames = make_wake_frames(WAKE_N, BEZIER)
    print(f"Pre-baked WAKE_F: cubic-bezier{BEZIER} @ {WAKE_MS}ms ({WAKE_N} frames): f1={wake_frames[0]}, f10={wake_frames[9]}, f30={wake_frames[-1]}")

    print("Generating cropped 212x324 native tbl[2] Milky Way backdrop...")
    mw_rgba = make_milky_way_bg_rgba()
    mw_blob = encode_rle_bg_or_preview(mw_rgba[:PLANET_Y, :, :], dither_strength=0.0)
    print(f"  Milky Way tbl[2] (212x{PLANET_Y}) RLE size: {len(mw_blob):,d} B  max_rgb(y>=320)={int(mw_rgba[320:,:,:3].max())}")

    print("Loading textures & Space Grotesk sprites...")
    digits = load_digits()
    small = load_small()
    steps_ico = fh.make_steps_icon_rgba((235, 240, 248))
    batt_ico = fh.make_battery_icon_rgba((235, 240, 248))
    bmng_rgb = load_equirect_rgb("earth_bmng.png")
    night_rgb = load_equirect_rgb("earth_night.png")
    cloud_rgb = load_equirect_rgb("earth_clouds.png")
    moon_rgb = load_equirect_rgb("moon.png")

    def build_common_i8(acc_rgb: Tuple[int, int, int]) -> List[Tuple[str, bytes]]:
        fri_rgb = (0xEC, 0x28, 0x28)
        items = [(f"lua/n{48 + i}.bin", encode_i8_clean(digits[f"n{48 + i}"], 0.0)) for i in range(10)]
        items.append(("lua/i_steps.bin", encode_i8_clean(steps_ico, 0.0)))
        items.append(("lua/i_batt.bin", encode_i8_clean(batt_ico, 0.0)))
        items.append(("lua/sd_pct.bin", encode_i8_clean(tint_alpha(small["pct"], (255, 255, 255)), 0.0)))
        for i in range(7):
            col = fri_rgb if i == 5 else (255, 255, 255)
            items.append((f"lua/wd_{i}.bin", encode_i8_clean(tint_alpha(small[f"wd_{i}"], col), 0.0)))
        for d in range(10):
            items.append((f"lua/sd_{d}.bin", encode_i8_clean(tint_alpha(small[f"sd_{d}"], (255, 255, 255)), 0.0)))
            items.append((f"lua/tp_{d}.bin", encode_i8_clean(tint_alpha(small[f"sd_{d}"], acc_rgb), 0.0)))
        items.append(("lua/tp_m.bin", encode_i8_clean(tint_alpha(small["sd_minus"], acc_rgb), 0.0)))
        items.append(("lua/tp_degc.bin", encode_i8_clean(tint_alpha(small["degc"], acc_rgb), 0.0)))
        items.append(("lua/w_shad.bin", encode_i8_clean(fh.make_curved_eclipse_rgba(W, 116), 0.0)))
        return items

    # 1. ASTRONOMY EARTH v7 (ID 267632701)
    print("\nBuilding Astronomy Earth v7 (ID 267632701)...")
    gd, gn, gc = build_earth_atomic_textures(bmng_rgb, night_rgb, cloud_rgb)
    e_acc = (90, 168, 255)
    earth_i8 = build_common_i8(e_acc)
    earth_i8.append(("lua/gd.bin", encode_i8_clean(gd, dither_strength=1.5)))
    earth_i8.append(("lua/gn.bin", encode_i8_clean(gn, dither_strength=0.0)))
    earth_i8.append(("lua/gc.bin", encode_i8_clean(gc, dither_strength=1.4)))
    atmo_rgba = {}
    for k in (0, 2, 3, 4, 5, 6, 7, 8, 9, 10):
        ov = make_earth_atmo_overlay(k)
        atmo_rgba[k] = ov
        earth_i8.append((f"lua/atmo_{k:02d}.bin", encode_i8_clean(ov, dither_strength=1.4 if (3 <= k <= 9) else 0.0)))
    earth_i8.append(("lua/w_flare.bin", encode_i8_clean(fh.make_plush_flare_core_rgba((108, 196, 255)), 1.5)))
    earth_i8.append(("lua/w_flare_w.bin", encode_i8_clean(fh.make_diffused_flare_veil_rgba((108, 196, 255)), 1.5)))

    earth_lua = build_lua_src(
        "#5AA8FF", ["#5AA8FF", "#64D2FF", "#30D158", "#FFD60A", "#FF9F0A", "#FFFFFF"], wake_frames, is_earth=True
    )
    earth_aod = build_aod_face(
        digits, small,
        dig_rgb=(172, 190, 212), sub_rgb=(132, 150, 172),
        temp_rgb=(124, 176, 232), arc_rgb=(68, 164, 255), star_rgb=(90, 112, 138),
    )
    e_x0 = -int(math.floor((0.62 * EARTH_P - 106) % EARTH_P + 0.5))
    earth_prev = render_preview_rgba(
        mw_rgba, gd, e_x0, gc, atmo_rgba[5], digits, small, steps_ico, batt_ico, e_acc, "DAYLIGHT  MOON 78%"
    )
    earth_out = os.path.join(BASE_DIR, "astronomy-earth-v7.bin")
    e_info = assemble_bin(earth_out, EARTH_ID, "Earth", earth_prev, mw_blob, earth_i8, earth_lua, earth_aod)
    print(f"OK {earth_out}: {e_info}")

    # 2. ASTRONOMY THE MOON v7 (ID 267632702)
    print("\nBuilding Astronomy The Moon v7 (ID 267632702)...")
    gm = build_moon_atomic_texture(moon_rgb)
    m_acc = (199, 208, 224)
    moon_i8 = build_common_i8(m_acc)
    moon_i8.append(("lua/gm.bin", encode_i8_clean(gm, dither_strength=1.5)))
    phase_rgba = {}
    for k in range(12):
        ov = make_moon_phase_overlay(k)
        phase_rgba[k] = ov
        moon_i8.append((f"lua/phase_{k:02d}.bin", encode_i8_clean(ov, dither_strength=1.2)))
    moon_i8.append(("lua/w_flare.bin", encode_i8_clean(fh.make_plush_flare_core_rgba((200, 210, 232)), 1.5)))
    moon_i8.append(("lua/w_flare_w.bin", encode_i8_clean(fh.make_diffused_flare_veil_rgba((200, 210, 232)), 1.5)))

    moon_lua = build_lua_src(
        "#C7D0E0", ["#C7D0E0", "#9EC5FE", "#FFE599", "#30D158", "#FF9F0A", "#FFFFFF"], wake_frames, is_earth=False
    )
    moon_aod = build_aod_face(
        digits, small,
        dig_rgb=(176, 180, 192), sub_rgb=(130, 134, 146),
        temp_rgb=(174, 180, 196), arc_rgb=(140, 146, 162), star_rgb=(96, 100, 112),
    )
    moon_prev = render_preview_rgba(
        mw_rgba, gm, -144, None, phase_rgba[5], digits, small, steps_ico, batt_ico, m_acc, "WAXING GIBBOUS  93%"
    )
    moon_out = os.path.join(BASE_DIR, "astronomy-moon-v7.bin")
    m_info = assemble_bin(moon_out, MOON_ID, "The Moon", moon_prev, mw_blob, moon_i8, moon_lua, moon_aod)
    print(f"OK {moon_out}: {m_info}")
    print("\nBOTH ASTRONOMY V7 WATCHFACES BUILT & VERIFIED WITH 0 WARNINGS!")


if __name__ == "__main__":
    main()
