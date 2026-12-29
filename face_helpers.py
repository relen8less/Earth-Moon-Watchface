#!/usr/bin/env python3
"""
Self-contained helpers for the Astronomy Xiaomi Smart Band 10 (o66, 212x520) watchfaces.
Decouples astronomy-fresh completely from sibling watchface projects.
"""
from __future__ import annotations

import os
import struct
import sys
import zlib
from typing import Dict, List, Tuple

import numpy as np

WORKSPACE = r"f:\MiBandWatchFaces"
sys.path.insert(0, os.path.join(WORKSPACE, ".agents", "skills", "band10-watchface", "scripts"))
import band10_lib  # noqa: E402

W, H = 212, 520

# Minimal 5x7 bitmap font for picker preview telemetry captions
FONT5X7: Dict[str, List[str]] = {
    "A": ["01110", "10001", "10001", "11111", "10001", "10001", "10001"],
    "B": ["11110", "10001", "10001", "11110", "10001", "10001", "11110"],
    "C": ["01111", "10000", "10000", "10000", "10000", "10000", "01111"],
    "D": ["11110", "10001", "10001", "10001", "10001", "10001", "11110"],
    "E": ["11111", "10000", "10000", "11110", "10000", "10000", "11111"],
    "F": ["11111", "10000", "10000", "11110", "10000", "10000", "10000"],
    "G": ["01111", "10000", "10000", "10111", "10001", "10001", "01110"],
    "H": ["10001", "10001", "10001", "11111", "10001", "10001", "10001"],
    "I": ["11111", "00100", "00100", "00100", "00100", "00100", "11111"],
    "K": ["10001", "10010", "10100", "11000", "10100", "10010", "10001"],
    "L": ["10000", "10000", "10000", "10000", "10000", "10000", "11111"],
    "M": ["10001", "11011", "10101", "10101", "10001", "10001", "10001"],
    "N": ["10001", "11001", "10101", "10011", "10001", "10001", "10001"],
    "O": ["01110", "10001", "10001", "10001", "10001", "10001", "01110"],
    "P": ["11110", "10001", "10001", "11110", "10000", "10000", "10000"],
    "R": ["11110", "10001", "10001", "11110", "10100", "10010", "10001"],
    "S": ["01111", "10000", "10000", "01110", "00001", "00001", "11110"],
    "T": ["11111", "00100", "00100", "00100", "00100", "00100", "00100"],
    "U": ["10001", "10001", "10001", "10001", "10001", "10001", "01110"],
    "V": ["10001", "10001", "10001", "10001", "10001", "01010", "00100"],
    "W": ["10001", "10001", "10001", "10101", "10101", "11011", "10001"],
    "X": ["10001", "10001", "01010", "00100", "01010", "10001", "10001"],
    "Y": ["10001", "10001", "01010", "00100", "00100", "00100", "00100"],
    "0": ["01110", "10001", "10011", "10101", "11001", "10001", "01110"],
    "1": ["00100", "01100", "00100", "00100", "00100", "00100", "01110"],
    "2": ["01110", "10001", "00001", "00110", "01000", "10000", "11111"],
    "3": ["11110", "00001", "00001", "01110", "00001", "00001", "11110"],
    "4": ["00010", "00110", "01010", "10010", "11111", "00010", "00010"],
    "5": ["11111", "10000", "10000", "11110", "00001", "00001", "11110"],
    "6": ["01110", "10000", "10000", "11110", "10001", "10001", "01110"],
    "7": ["11111", "00001", "00010", "00100", "01000", "01000", "01000"],
    "8": ["01110", "10001", "10001", "01110", "10001", "10001", "01110"],
    "9": ["01110", "10001", "10001", "01111", "00001", "00001", "01110"],
    "-": ["00000", "00000", "00000", "11111", "00000", "00000", "00000"],
    ":": ["00000", "01100", "01100", "00000", "01100", "01100", "00000"],
    "%": ["11001", "11010", "00100", "00100", "01011", "10011", "00000"],
    ".": ["00000", "00000", "00000", "00000", "00000", "01100", "01100"],
    "°": ["01100", "10010", "10010", "01100", "00000", "00000", "00000"],
    " ": ["00000", "00000", "00000", "00000", "00000", "00000", "00000"],
}


def decode_png_rgba(data: bytes) -> Tuple[int, int, np.ndarray]:
    """Pure-Python + NumPy PNG decoder (non-interlaced 8-bit RGBA, filters 0..4)."""
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Invalid PNG signature")
    pos = 8
    w = h = 0
    idat_parts: List[bytes] = []
    n = len(data)
    while pos < n:
        length = struct.unpack_from(">I", data, pos)[0]
        ctype = data[pos + 4 : pos + 8]
        payload = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if ctype == b"IHDR":
            w, h, bd, ct, comp, filt, inter = struct.unpack(">IIBBBBB", payload)
            if (bd, ct, comp, filt, inter) != (8, 6, 0, 0, 0):
                raise ValueError(f"Unsupported PNG IHDR: {(w, h, bd, ct, comp, filt, inter)}")
        elif ctype == b"IDAT":
            idat_parts.append(payload)
        elif ctype == b"IEND":
            break

    raw = zlib.decompress(b"".join(idat_parts))
    stride = w * 4
    expected = h * (1 + stride)
    if len(raw) != expected:
        raise ValueError(f"PNG raw size {len(raw)} != expected {expected}")

    out = np.empty((h, stride), dtype=np.uint8)
    prev = bytearray(stride)
    for y in range(h):
        row_start = y * (1 + stride)
        ftype = raw[row_start]
        src = raw[row_start + 1 : row_start + 1 + stride]
        if ftype == 0:
            cur = bytearray(src)
        elif ftype == 1:
            arr = np.frombuffer(src, dtype=np.uint8).reshape(w, 4)
            cur = bytearray((np.cumsum(arr, axis=0, dtype=np.uint16) & 0xFF).astype(np.uint8).tobytes())
        elif ftype == 2:
            a = np.frombuffer(src, dtype=np.uint8)
            p = np.frombuffer(prev, dtype=np.uint8)
            cur = bytearray(((a.astype(np.uint16) + p.astype(np.uint16)) & 0xFF).astype(np.uint8).tobytes())
        elif ftype == 3:
            cur = bytearray(stride)
            for x in range(stride):
                left = cur[x - 4] if x >= 4 else 0
                up = prev[x]
                cur[x] = (src[x] + ((left + up) >> 1)) & 0xFF
        elif ftype == 4:
            cur = bytearray(stride)
            for x in range(stride):
                a = cur[x - 4] if x >= 4 else 0
                b = prev[x]
                c = prev[x - 4] if x >= 4 else 0
                p = a + b - c
                pa = p - a if p >= a else a - p
                pb = p - b if p >= b else b - p
                pc = p - c if p >= c else c - p
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                cur[x] = (src[x] + pr) & 0xFF
        else:
            raise ValueError(f"Unsupported PNG filter type {ftype}")
        out[y] = np.frombuffer(cur, dtype=np.uint8)
        prev = cur

    return w, h, out.reshape(h, w, 4)


def _quantize_indexed8_raw(rgba: np.ndarray, quantizer) -> bytes:
    pal, idx = quantizer(rgba, max_colors=255, reserve_zero_transparent=True)
    pal_bytes = bytearray(1024)
    for i, bgra in enumerate(pal):
        pal_bytes[i * 4 : i * 4 + 4] = bytes(bgra)
    return bytes(pal_bytes) + idx.tobytes()


def encode_tbl2_image(rgba: np.ndarray, quantizer) -> bytes:
    h, w, _ = rgba.shape
    rle = band10_lib.encode_rle_v2(_quantize_indexed8_raw(rgba, quantizer))
    return bytes((0x10, 0x04, 0x00, 0x00)) + struct.pack("<HHI", w, h, len(rle)) + rle


def encode_tbl3_image_array(frames_rgba: List[np.ndarray], quantizer) -> bytes:
    cnt = len(frames_rgba)
    assert cnt > 0
    h, w, _ = frames_rgba[0].shape
    rle_frames: List[bytes] = []
    for f in frames_rgba:
        assert f.shape == (h, w, 4), f"Frame size mismatch: {f.shape} != {(h, w, 4)}"
        rle_frames.append(band10_lib.encode_rle_v2(_quantize_indexed8_raw(f, quantizer)))
    sizes = [len(rf) for rf in rle_frames]
    total_sz = 12 + cnt * 4 + sum(sizes)
    hdr = bytes((0x10, cnt, 0x04, 0x00)) + struct.pack("<HHI", w, h, total_sz)
    return hdr + struct.pack(f"<{cnt}I", *sizes) + b"".join(rle_frames)


def make_digital_widget(
    src_hex: bytes, max_digits: int, leading_zero: bool, ref_id: int, is_time: bool = False
) -> bytes:
    assert len(src_hex) == 2
    b3 = 0x15 if leading_zero else 0x11
    u12 = 0x00000100 if is_time else 0x00000000
    return src_hex + bytes((max_digits, b3)) + struct.pack("<IIII", 0x03E80000, ref_id, u12, 0)


def make_imgval_widget(src_hex: bytes, ref_id: int, values: List[int]) -> bytes:
    assert len(src_hex) == 2
    return (
        src_hex
        + bytes((0x00, 0x20))
        + struct.pack("<III", 0x03E80000, ref_id, 0x00000200)
        + struct.pack(f"<{len(values)}i", *values)
    )


def pad_right(rgba: np.ndarray, target_w: int) -> np.ndarray:
    h, w, _ = rgba.shape
    if w >= target_w:
        return rgba
    out = np.zeros((h, target_w, 4), dtype=np.uint8)
    out[:, :w, :] = rgba
    return out


def erode_mask(mask: np.ndarray, radius: int) -> np.ndarray:
    h, w = mask.shape
    padded = np.pad(mask, radius, mode="constant", constant_values=False)
    out = np.ones((h, w), dtype=bool)
    r2 = radius * radius + (1 if radius == 1 else 0.5)
    for dy in range(-radius, radius + 1):
        for dx in range(-radius, radius + 1):
            if dx * dx + dy * dy <= r2:
                out &= padded[radius + dy : radius + dy + h, radius + dx : radius + dx + w]
    return out


def make_hollow_outline(rgba: np.ndarray, rgb: Tuple[int, int, int], thickness: int = 2) -> np.ndarray:
    m = rgba[:, :, 3] >= 120
    edge = m & ~erode_mask(m, thickness)
    out = np.zeros_like(rgba)
    out[edge, 0:3] = rgb
    out[edge, 3] = rgba[edge, 3]
    fringe = (rgba[:, :, 3] > 16) & ~m
    out[fringe, 0:3] = rgb
    out[fringe, 3] = rgba[fringe, 3]
    return out


def make_steps_icon_rgba(rgb: Tuple[int, int, int]) -> np.ndarray:
    pattern = [
        "001100000000",
        "011100000000",
        "011100011000",
        "001100111100",
        "000000111100",
        "011000011000",
        "011000000000",
        "000000011000",
        "000000011000",
        "000000000000",
        "000000000000",
        "000000000000",
    ]
    out = np.zeros((12, 12, 4), dtype=np.uint8)
    for r_i, row in enumerate(pattern):
        for c_i, bit in enumerate(row):
            if bit == "1":
                out[r_i, c_i, 0:3] = rgb
                out[r_i, c_i, 3] = 255
    return out


def make_battery_icon_rgba(rgb: Tuple[int, int, int]) -> np.ndarray:
    """Crisp 16x12 rounded horizontal battery outline (w%4==0), hollow interior for live fill bar."""
    out = np.zeros((12, 16, 4), dtype=np.uint8)
    col = (*rgb, 255)
    out[1, 1:13] = col
    out[10, 1:13] = col
    out[2:10, 0] = col
    out[2:10, 13] = col
    out[4:8, 14:16] = col
    return out


def make_horizon_arc_rgba(rgb: Tuple[int, int, int], top_y: int = 327, radius: float = 210.0) -> Tuple[int, np.ndarray]:
    """Return (y0, rgba_cropped) for the exact Earth/Moon horizon arc."""
    y0, y1 = 324, 364
    h = y1 - y0
    c = np.zeros((h, W, 4), dtype=np.uint8)
    cx = W / 2.0 - 0.5
    cy = top_y + radius - y0
    yy, xx = np.ogrid[:h, :W]
    d = np.sqrt((xx - cx) ** 2 + (yy - cy) ** 2)
    m = (d >= radius - 2.0) & (d <= radius)
    c[m, 0:3] = rgb
    c[m, 3] = 255
    return y0, c


def make_plush_flare_core_rgba(glow_rgb: Tuple[int, int, int], w: int = W, h: int = 128) -> np.ndarray:
    """Layer A — thick plush R=210 wave (sigma 15/21px, inner 7.5px core), zero edge clipping."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = 210.0
    dx = xx - (w / 2.0 - 0.5)
    arc_y = 46.0 + (r - np.sqrt(np.maximum(1.0, r * r - dx * dx)))
    d = yy - arc_y
    sigma = np.where(d <= 0.0, 15.0, 21.0)
    halo = np.exp(-(d * d) / (2.0 * sigma * sigma))
    core = np.exp(-(d * d) / (2.0 * 7.5 * 7.5))
    gr, gg, gb = float(glow_rgb[0]), float(glow_rgb[1]), float(glow_rgb[2])
    cr = gr + (235.0 - gr) * core * 0.72
    cg = gg + (238.0 - gg) * core * 0.72
    cb = gb + (248.0 - gb) * core * 0.72
    alpha = 128.0 * halo + 72.0 * core
    fade_top = np.clip((yy - 2.0) / 14.0, 0.0, 1.0)
    fade_bot = np.clip((h - 3.0 - yy) / 18.0, 0.0, 1.0)
    alpha = np.where(alpha * fade_top * fade_bot < 3.0, 0.0, alpha * fade_top * fade_bot)
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[:, :, 0] = np.clip(cr + 0.5, 0, 255).astype(np.uint8)
    out[:, :, 1] = np.clip(cg + 0.5, 0, 255).astype(np.uint8)
    out[:, :, 2] = np.clip(cb + 0.5, 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(alpha + 0.5, 0, 255).astype(np.uint8)
    return out


def make_diffused_flare_veil_rgba(glow_rgb: Tuple[int, int, int], w: int = W, h: int = 212) -> np.ndarray:
    """Layer B — ultra-diffused pure-Gaussian R=210 mist (sigma 34/44px, zero wire), zero edge clipping."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = 210.0
    dx = xx - (w / 2.0 - 0.5)
    arc_y = 84.0 + (r - np.sqrt(np.maximum(1.0, r * r - dx * dx)))
    d = yy - arc_y
    sigma = np.where(d <= 0.0, 34.0, 44.0)
    halo = np.exp(-(d * d) / (2.0 * sigma * sigma))
    lift = np.exp(-(d * d) / (2.0 * 20.0 * 20.0)) * 0.35
    gr, gg, gb = float(glow_rgb[0]), float(glow_rgb[1]), float(glow_rgb[2])
    cr = gr + (235.0 - gr) * lift
    cg = gg + (238.0 - gg) * lift
    cb = gb + (248.0 - gb) * lift
    alpha = 175.0 * halo
    fade_top = np.clip((yy - 2.0) / 24.0, 0.0, 1.0)
    fade_bot = np.clip((h - 3.0 - yy) / 28.0, 0.0, 1.0)
    alpha = np.where(alpha * fade_top * fade_bot < 3.0, 0.0, alpha * fade_top * fade_bot)
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[:, :, 0] = np.clip(cr + 0.5, 0, 255).astype(np.uint8)
    out[:, :, 1] = np.clip(cg + 0.5, 0, 255).astype(np.uint8)
    out[:, :, 2] = np.clip(cb + 0.5, 0, 255).astype(np.uint8)
    out[:, :, 3] = np.clip(alpha + 0.5, 0, 255).astype(np.uint8)
    return out


def make_curved_eclipse_rgba(w: int = W, h: int = 116) -> np.ndarray:
    """Split R=210 orbital dawn shadow crest (212x116): 46px smooth terminator + >=35px opaque black base."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    r = 210.0
    cx = w / 2.0 - 0.5
    dx = xx - cx
    term_y = 52.0 + (r - np.sqrt(np.maximum(1.0, r * r - dx * dx)))
    t = np.clip((yy - term_y + 46.0) / 46.0, 0.0, 1.0)
    out = np.zeros((h, w, 4), dtype=np.uint8)
    out[:, :, 3] = np.clip(255.0 * t * t * (3.0 - 2.0 * t) + 0.5, 0, 255).astype(np.uint8)
    return out


def render_text_sprite(text: str, rgb: Tuple[int, int, int], scale: int = 2, gap: int = 2) -> np.ndarray:
    tw = len(text) * (5 * scale) + max(0, len(text) - 1) * gap
    th = 7 * scale
    out = np.zeros((th, tw, 4), dtype=np.uint8)
    cx = 0
    for ch in text:
        g = FONT5X7.get(ch, FONT5X7.get(ch.upper(), FONT5X7[" "]))
        for r_i, row in enumerate(g):
            for c_i, bit in enumerate(row):
                if bit == "1":
                    out[r_i * scale : (r_i + 1) * scale, cx + c_i * scale : cx + (c_i + 1) * scale, 0:3] = rgb
                    out[r_i * scale : (r_i + 1) * scale, cx + c_i * scale : cx + (c_i + 1) * scale, 3] = 255
        cx += 5 * scale + gap
    return out


def _new_face_tables():
    return {t: [] for t in range(10)}


def _add_t2(tables, idx: int, blob: bytes) -> int:
    eid = 0x02000000 + idx
    tables[2].append((eid, 0, blob))
    return eid


def _add_t3(tables, idx: int, blob: bytes) -> int:
    eid = 0x03000000 + idx
    tables[3].append((eid, 0, blob))
    return eid


def _add_t7(tables, idx: int, blob: bytes) -> int:
    eid = 0x07000000 + idx
    tables[7].append((eid, 0, blob))
    return eid


def _place(tables, wid: int, x: int, y: int) -> None:
    eid = len(tables[0])
    tables[0].append((eid, 0, struct.pack("<IhhII", wid, x, y, 0, 0)))


def _make_face(tables) -> dict:
    return {"hdr": bytearray(0x58), "preview": None, "tables": tables}
