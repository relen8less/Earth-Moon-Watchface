#!/usr/bin/env python3
"""
Prepare Astronomy v5 assets for Xiaomi Smart Band 10 (o66, 212x520):
  - Download NASA Visible Earth Blue Marble Next Generation (true-color MODIS satellite)
    into textures/earth_bmng.jpg and convert cleanly to 2048x1024 RGBA PNG.
  - Keep cached earth_night.png, earth_clouds.png, moon.png (re-download only if missing).
  - Render 4x-supersampled Space Grotesk Medium (76x86 big clock digits) and
    Space Grotesk (18px small sprites, widths divisible by 4 for direct LVGL9 I8!).
"""
from __future__ import annotations

import os
import subprocess
import sys
import urllib.request

import numpy as np

WORKSPACE = r"f:\MiBandWatchFaces"
sys.path.insert(0, os.path.join(WORKSPACE, ".agents", "skills", "band10-watchface", "scripts"))
import band10_lib  # noqa: E402
sys.path.insert(0, os.path.join(WORKSPACE, "projects", "astronomy-fresh"))
from face_helpers import decode_png_rgba  # noqa: E402

BASE_DIR = os.path.join(WORKSPACE, "projects", "astronomy-fresh")
TEX_DIR = os.path.join(BASE_DIR, "textures")
DIG_DIR = os.path.join(TEX_DIR, "digits")
SMALL_DIR = os.path.join(TEX_DIR, "small_aod")

BMNG_URLS = [
    "https://upload.wikimedia.org/wikipedia/commons/5/56/Blue_Marble_Next_Generation_%2B_topography_%2B_bathymetry.jpg",
    "https://upload.wikimedia.org/wikipedia/commons/c/cd/Land_ocean_ice_2048.jpg",
]

CACHED_TEXTURES = [
    ("2k_earth_nightmap.jpg", "earth_night.png", "https://www.solarsystemscope.com/textures/download/2k_earth_nightmap.jpg"),
    ("2k_earth_clouds.jpg", "earth_clouds.png", "https://www.solarsystemscope.com/textures/download/2k_earth_clouds.jpg"),
    ("2k_moon.jpg", "moon.png", "https://www.solarsystemscope.com/textures/download/2k_moon.jpg"),
]


def download_bmng_and_cached() -> None:
    os.makedirs(TEX_DIR, exist_ok=True)
    # 1. NASA Blue Marble Next Generation (true-color MODIS satellite imagery)
    bmng_jpg = os.path.join(TEX_DIR, "earth_bmng.jpg")
    if os.path.exists(bmng_jpg) and os.path.getsize(bmng_jpg) > 50_000:
        print(f"SKIP (exists) earth_bmng.jpg ({os.path.getsize(bmng_jpg):,d} B)")
    else:
        ok = False
        last_err = None
        for url in BMNG_URLS:
            try:
                print(f"Downloading NASA BMNG from {url} ...")
                req = urllib.request.Request(url, headers={"User-Agent": "MiBandAstronomyTool/1.0"})
                with urllib.request.urlopen(req, timeout=90) as resp:
                    data = resp.read()
                if len(data) < 50_000:
                    raise RuntimeError(f"Unexpected small size: {len(data)} B")
                with open(bmng_jpg, "wb") as f:
                    f.write(data)
                print(f"  OK earth_bmng.jpg ({len(data):,d} B)")
                ok = True
                break
            except Exception as exc:
                last_err = exc
                print(f"  WARN failed: {exc}")
        if not ok:
            raise RuntimeError(f"All NASA BMNG URLs failed: {last_err}")

    # 2. Ensure cached Solar System Scope maps exist
    for jpg_name, _, url in CACHED_TEXTURES:
        dst = os.path.join(TEX_DIR, jpg_name)
        if os.path.exists(dst) and os.path.getsize(dst) > 10_000:
            print(f"SKIP (exists) {jpg_name} ({os.path.getsize(dst):,d} B)")
            continue
        print(f"Downloading {jpg_name} ...")
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            data = resp.read()
        with open(dst, "wb") as f:
            f.write(data)
        print(f"  OK {jpg_name} ({len(data):,d} B)")


def run_dotnet_convert_and_fonts() -> None:
    os.makedirs(DIG_DIR, exist_ok=True)
    os.makedirs(SMALL_DIR, exist_ok=True)

    bmng_src = os.path.join(TEX_DIR, "earth_bmng.jpg").replace("\\", "\\\\")
    bmng_png = os.path.join(TEX_DIR, "earth_bmng.png")
    bmng_dst = bmng_png.replace("\\", "\\\\")

    conv_lines = []
    if not (os.path.exists(bmng_png) and os.path.getsize(bmng_png) > 50_000):
        conv_lines.append(f'Convert-JpgToPng "{bmng_src}" "{bmng_dst}" 2048 1024')
    for jpg_name, png_name, _ in CACHED_TEXTURES:
        p_dst = os.path.join(TEX_DIR, png_name)
        if not os.path.exists(p_dst):
            src = os.path.join(TEX_DIR, jpg_name).replace("\\", "\\\\")
            dst = p_dst.replace("\\", "\\\\")
            conv_lines.append(f'Convert-JpgToPng "{src}" "{dst}" 0 0')

    ps_script = rf"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing

function Convert-JpgToPng([string]$src, [string]$dst, [int]$tw, [int]$th) {{
    $img = [System.Drawing.Image]::FromFile($src)
    try {{
        $w = if ($tw -gt 0) {{ $tw }} else {{ $img.Width }}
        $h = if ($th -gt 0) {{ $th }} else {{ $img.Height }}
        $bmp = New-Object System.Drawing.Bitmap($w, $h, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        try {{
            $g = [System.Drawing.Graphics]::FromImage($bmp)
            try {{
                $g.CompositingMode = [System.Drawing.Drawing2D.CompositingMode]::SourceCopy
                $g.InterpolationMode = [System.Drawing.Drawing2D.InterpolationMode]::HighQualityBicubic
                $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
                $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
                $g.DrawImage($img, 0, 0, $w, $h)
            }} finally {{ $g.Dispose() }}
            $bmp.Save($dst, [System.Drawing.Imaging.ImageFormat]::Png)
            Write-Host "PNG OK: $dst ($($img.Width)x$($img.Height) -> $($w)x$($h))"
        }} finally {{ $bmp.Dispose() }}
    }} finally {{ $img.Dispose() }}
}}

{chr(10).join(conv_lines)}

$installed = (New-Object System.Drawing.Text.InstalledFontCollection).Families.Name
$bigCandidates = @('Space Grotesk Medium', 'Space Grotesk', 'SF Pro Display')
$bigName = $null
foreach ($c in $bigCandidates) {{ if ($installed -contains $c) {{ $bigName = $c; break }} }}
if (-not $bigName) {{ throw 'Space Grotesk font not found!' }}
Write-Host "BIG DIGIT FONT: $bigName"

$smallCandidates = @('Space Grotesk', 'Space Grotesk Medium', 'SF Pro Display')
$smallName = $null
foreach ($c in $smallCandidates) {{ if ($installed -contains $c) {{ $smallName = $c; break }} }}
if (-not $smallName) {{ throw 'Space Grotesk small font not found!' }}
Write-Host "SMALL FONT: $smallName"

$brush = New-Object System.Drawing.SolidBrush([System.Drawing.Color]::White)
$sf = [System.Drawing.StringFormat]::GenericTypographic

# 1. Big 4x-SSAA Space Grotesk Medium digits (304x344 -> 76x86)
$digDir = "{DIG_DIR.replace(chr(92), chr(92)*2)}"
$fBig = New-Object System.Drawing.Font($bigName, 360, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
try {{
    $ff = $fBig.FontFamily; $st = [int]$fBig.Style
    for ($d = 0; $d -le 9; $d++) {{
        $bmp = New-Object System.Drawing.Bitmap(304, 344, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        try {{
            $g = [System.Drawing.Graphics]::FromImage($bmp)
            try {{
                $g.Clear([System.Drawing.Color]::Transparent)
                $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
                $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
                $gp = New-Object System.Drawing.Drawing2D.GraphicsPath
                try {{
                    $gp.AddString([string]$d, $ff, $st, [float]376.0, (New-Object System.Drawing.PointF(0, 0)), $sf)
                    $b = $gp.GetBounds()
                    $m = New-Object System.Drawing.Drawing2D.Matrix
                    $m.Translate([float]((304 - $b.Width) / 2.0 - $b.X), [float]((344 - $b.Height) / 2.0 - $b.Y))
                    $gp.Transform($m)
                    $g.FillPath($brush, $gp)
                }} finally {{ $gp.Dispose() }}
            }} finally {{ $g.Dispose() }}
            $bmp.Save((Join-Path $digDir ("raw_" + (48 + $d) + ".png")), [System.Drawing.Imaging.ImageFormat]::Png)
        }} finally {{ $bmp.Dispose() }}
    }}
}} finally {{ $fBig.Dispose() }}
Write-Host "RAW BIG DIGITS OK"

# 2. Small 4x-SSAA Space Grotesk sprites (widths divisible by 4 for direct LVGL9 I8!)
$smDir = "{SMALL_DIR.replace(chr(92), chr(92)*2)}"
$fSm = New-Object System.Drawing.Font($smallName, 58, [System.Drawing.FontStyle]::Regular, [System.Drawing.GraphicsUnit]::Pixel)
try {{
    $ff = $fSm.FontFamily; $st = [int]$fSm.Style; $em = [float]58.0; $H4 = 72
    $gp0 = New-Object System.Drawing.Drawing2D.GraphicsPath
    $gp0.AddString('0', $ff, $st, $em, (New-Object System.Drawing.PointF(0, 0)), $sf)
    $b0 = $gp0.GetBounds()
    $yShift = [float](($H4 - $b0.Height) / 2.0 - $b0.Y)
    $gp0.Dispose()

    function Render-Small([string]$text, [int]$W4, [string]$fname) {{
        $bmp = New-Object System.Drawing.Bitmap($W4, $H4, [System.Drawing.Imaging.PixelFormat]::Format32bppArgb)
        try {{
            $g = [System.Drawing.Graphics]::FromImage($bmp)
            try {{
                $g.Clear([System.Drawing.Color]::Transparent)
                $g.SmoothingMode = [System.Drawing.Drawing2D.SmoothingMode]::HighQuality
                $g.PixelOffsetMode = [System.Drawing.Drawing2D.PixelOffsetMode]::HighQuality
                $gp = New-Object System.Drawing.Drawing2D.GraphicsPath
                try {{
                    $gp.AddString($text, $ff, $st, $em, (New-Object System.Drawing.PointF(0, 0)), $sf)
                    $b = $gp.GetBounds()
                    $m = New-Object System.Drawing.Drawing2D.Matrix
                    $m.Translate([float](($W4 - $b.Width) / 2.0 - $b.X), $yShift)
                    $gp.Transform($m)
                    $g.FillPath($brush, $gp)
                }} finally {{ $gp.Dispose() }}
            }} finally {{ $g.Dispose() }}
            $bmp.Save((Join-Path $smDir $fname), [System.Drawing.Imaging.ImageFormat]::Png)
        }} finally {{ $bmp.Dispose() }}
    }}

    $wds = @('SUN','MON','TUE','WED','THU','FRI','SAT')
    for ($i = 0; $i -lt $wds.Length; $i++) {{ Render-Small $wds[$i] 160 ("raw_wd_" + $i + ".png") }}
    for ($d = 0; $d -le 9; $d++) {{ Render-Small ([string]$d) 48 ("raw_sd_" + $d + ".png") }}
    Render-Small '-' 48 'raw_sd_minus.png'
    Render-Small ([string]([char]0x00B0) + 'C') 96 'raw_degc.png'
    Render-Small '%' 64 'raw_pct.png'
}} finally {{ $fSm.Dispose() }}
$brush.Dispose()
Write-Host "RAW SMALL SPRITES OK"
"""
    ps_path = os.path.join(TEX_DIR, "_gen_v3_assets.ps1")
    with open(ps_path, "w", encoding="utf-8") as f:
        f.write(ps_script)
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", ps_path],
            capture_output=True,
            text=True,
            timeout=120,
        )
        print(res.stdout.strip())
        if res.returncode != 0:
            print(res.stderr.strip(), file=sys.stderr)
            raise RuntimeError(f"PowerShell failed with exit code {res.returncode}")
    finally:
        if os.path.exists(ps_path):
            os.remove(ps_path)


def align_and_downsample_digits() -> None:
    raw_digits = {}
    y0_global, y1_global = 9999, 0
    for d in range(10):
        p = os.path.join(DIG_DIR, f"raw_{48 + d}.png")
        w, h, arr = decode_png_rgba(open(p, "rb").read())
        assert (w, h) == (304, 344)
        raw_digits[d] = arr
        ys, _ = np.where(arr[:, :, 3] > 8)
        y0_global = min(y0_global, int(ys.min()))
        y1_global = max(y1_global, int(ys.max()))

    target_h = 276.0
    src_h = float(y1_global - y0_global + 1)
    print(f"Raw 4x Space Grotesk digit height span: {int(src_h)}px (y={y0_global}..{y1_global})")

    for d in range(10):
        arr = raw_digits[d]
        ys, xs = np.where(arr[:, :, 3] > 8)
        gx0, gx1, gy0, gy1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
        gh, gw = gy1 - gy0 + 1, gx1 - gx0 + 1
        scale = target_h / src_h
        nw, nh = max(1, int(round(gw * scale))), max(1, int(round(gh * scale)))
        crop = arr[gy0 : gy1 + 1, gx0 : gx1 + 1].astype(np.float32)

        ry, rx = np.linspace(0, gh - 1, nh), np.linspace(0, gw - 1, nw)
        iy0, ix0 = np.floor(ry).astype(int), np.floor(rx).astype(int)
        iy1, ix1 = np.minimum(iy0 + 1, gh - 1), np.minimum(ix0 + 1, gw - 1)
        wy, wx = (ry - iy0)[:, None, None], (rx - ix0)[None, :, None]
        resized = (
            (crop[iy0][:, ix0] * (1 - wx) + crop[iy0][:, ix1] * wx) * (1 - wy)
            + (crop[iy1][:, ix0] * (1 - wx) + crop[iy1][:, ix1] * wx) * wy
        )

        canvas = np.zeros((344, 304, 4), dtype=np.float32)
        dst_y = max(0, min(344 - nh, int(round((344 - target_h) / 2.0 + (gy0 - y0_global) * scale))))
        dst_x = max(0, min(304 - nw, int(round((304 - nw) / 2.0))))
        canvas[dst_y : dst_y + nh, dst_x : dst_x + nw] = resized

        a = canvas[:, :, 3:4] / 255.0
        rgb_pm = canvas[:, :, :3] * a
        a_ds = a.reshape(86, 4, 76, 4, 1).mean(axis=(1, 3))
        rgb_pm_ds = rgb_pm.reshape(86, 4, 76, 4, 3).mean(axis=(1, 3))
        rgb_ds = np.where(a_ds > 1e-4, rgb_pm_ds / np.maximum(a_ds, 1e-4), 255.0)
        out = np.zeros((86, 76, 4), dtype=np.uint8)
        out[:, :, :3] = np.clip(rgb_ds + 0.5, 0, 255).astype(np.uint8)
        out[:, :, 3] = np.clip(a_ds[:, :, 0] * 255.0 + 0.5, 0, 255).astype(np.uint8)

        band10_lib.write_png(os.path.join(DIG_DIR, f"n{48 + d}.png"), 76, 86, out.tobytes())
        os.remove(os.path.join(DIG_DIR, f"raw_{48 + d}.png"))
        dys, dxs = np.where(out[:, :, 3] > 16)
        print(f"  digit {d}: n{48+d}.png 76x86 ink_w={int(dxs.max()-dxs.min()+1)} ink_h={int(dys.max()-dys.min()+1)} y={int(dys.min())}..{int(dys.max())}")


def downsample_small_sprites() -> None:
    def ds4(raw_name: str, out_name: str, target_w: int, target_h: int = 18) -> None:
        assert target_w % 4 == 0, f"{out_name} width {target_w} must be divisible by 4 for I8!"
        rp = os.path.join(SMALL_DIR, raw_name)
        w, h, arr = decode_png_rgba(open(rp, "rb").read())
        assert (w, h) == (target_w * 4, target_h * 4), f"{raw_name}: {(w, h)}"
        f_arr = arr.astype(np.float32)
        a = f_arr[:, :, 3:4] / 255.0
        rgb_pm = f_arr[:, :, :3] * a
        a_ds = a.reshape(target_h, 4, target_w, 4, 1).mean(axis=(1, 3))
        rgb_pm_ds = rgb_pm.reshape(target_h, 4, target_w, 4, 3).mean(axis=(1, 3))
        rgb_ds = np.where(a_ds > 1e-4, rgb_pm_ds / np.maximum(a_ds, 1e-4), 255.0)
        out = np.zeros((target_h, target_w, 4), dtype=np.uint8)
        out[:, :, :3] = np.clip(rgb_ds + 0.5, 0, 255).astype(np.uint8)
        out[:, :, 3] = np.clip(a_ds[:, :, 0] * 255.0 + 0.5, 0, 255).astype(np.uint8)
        band10_lib.write_png(os.path.join(SMALL_DIR, out_name), target_w, target_h, out.tobytes())
        os.remove(rp)
        ys, xs = np.where(out[:, :, 3] > 20)
        assert len(ys) > 0, f"Empty {out_name}"
        clipped = (int(xs.min()) == 0 and int(out[:, 0, 3].max()) > 128) or (int(xs.max()) == target_w - 1 and int(out[:, -1, 3].max()) > 128)
        if clipped:
            raise RuntimeError(f"Clipping detected in {out_name}!")
        print(f"  {out_name:14s} {target_w}x{target_h}  ink_w={int(xs.max()-xs.min()+1):2d}  y={int(ys.min()):2d}..{int(ys.max()):2d}")

    print("Downsampling Space Grotesk small sprites (w%4==0):")
    for i in range(7):
        ds4(f"raw_wd_{i}.png", f"wd_{i}.png", 40, 18)
    for d in range(10):
        ds4(f"raw_sd_{d}.png", f"sd_{d}.png", 12, 18)
    ds4("raw_sd_minus.png", "sd_minus.png", 12, 18)
    ds4("raw_degc.png", "degc.png", 24, 18)
    ds4("raw_pct.png", "pct.png", 16, 18)


def main() -> None:
    download_bmng_and_cached()
    run_dotnet_convert_and_fonts()
    align_and_downsample_digits()
    downsample_small_sprites()
    print("ALL ASTRONOMY V5 ASSETS PREPARED OK!")


if __name__ == "__main__":
    main()
