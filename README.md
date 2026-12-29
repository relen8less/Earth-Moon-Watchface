# Astronomy Watchfaces for Xiaomi Smart Band 10 (`o66`)

![Platform](https://img.shields.io/badge/Device-Xiaomi%20Smart%20Band%2010%20(o66)-2563EB)
![Resolution](https://img.shields.io/badge/Display-212%C3%97520%20AMOLED-111827)
![Engine](https://img.shields.io/badge/Engine-Lua%205.4%20%2F%20LVGL%209.1%20(60%20FPS%20Burst)-0EA5E9)
![Assets](https://img.shields.io/badge/Assets-100%25%20LVGL9%20I8%20(0%20PNGs)-16A34A)
![License](https://img.shields.io/badge/License-MIT-F59E0B)

Two photorealistic, hardware-optimized **Astronomy** watchfaces—**Earth v7** and **The Moon v7**—engineered specifically for the **Xiaomi Smart Band 10 (`o66`, `212×520` pill AMOLED, Global firmware)**.

Built from scratch for silky-smooth wake transitions and snappy day-to-day responsiveness with **zero V-Sync tearing**, **zero walking noise**, **zero PNG RAM overhead**, a zero-leak **dual-layer progressively diffused sheen**, subtle wrist-movement inertia, zero-allocation Lua hot paths, and pixel-locked **Always-On Display (AOD)** typography.

---

## Preview

![Astronomy v7 Watchfaces Preview](./preview/astronomy-v7-preview.png)

*(Left to right: Earth Active, Earth AOD, The Moon Active, The Moon AOD — decoded directly from the compiled v7 `.bin` files.)*

---

## Highlights & Features

### Earth v7 (`astronomy-earth-v7.bin`)
- **NASA Blue Marble Next Generation** true-color MODIS satellite imagery projected onto a single atomic `936×196` `I8` sphere strip (`720 px` period, `R = 210` semicircular horizon at `y = 327`) for tear-free rotation.
- **Parallax Cloud Deck:** Separate translucent NASA cloud layer scrolling independently at `1.22×` surface speed during daylight.
- **Streak-Free Night Lights:** NASA VIIRS night map filtered through a 1 px-dilated BMNG land-only mask (`smoothstep(0.18, 0.34)`, `dither_strength = 0.0`) to eliminate OLED ocean-floor noise streaks.
- **Google Earth–Style Atmosphere:** 12 live solar-elevation stages backed by 10 deduplicated `I8` overlays (`atmo_00/01/11` shared) with Rayleigh aerial-perspective inner haze and a `13 px` cerulean outer limb glow (`212×206` at `y = 314`, transparent above `y = 324` so stars and Milky Way remain unobstructed).

### The Moon v7 (`astronomy-moon-v7.bin`)
- **NASA LRO Near-Side Imagery:** Single atomic `500×196` `I8` photographic texture centered on the iconic Near Side (`u = 0.50`, `lon = 0°`: Mare Imbrium, Serenitatis, Tranquillitatis, and Crisium).
- **12 Live Astronomical Phases:** Lommel-Seeliger lunar shading (`30°` steps) with subtle ~10% Earthshine, sunlit limb halo, and automatic hemisphere-aware orientation inferred from phone-synced sunrise/sunset.

### Shared Across Both Faces
- **Zero-Leak Dual-Layer Diffused Sheen (`cubic-bezier(0.42, 0.00, 0.18, 1.00)` @ `480 ms`):**
  - **Layer A (`w_flare.bin`, `212×128`, `peak_a = 200` / `78.4%`):** Plush `sigma = 15/21 px` wave (`0% → 100% → 0%`).
  - **Layer B (`w_flare_w.bin`, `212×212`, `peak_a = 175` / `68.6%`):** Pure-Gaussian `sigma = 34/44 px` mist that starts strictly at `0%` through `e ≤ 0.08`, blooms smoothly across the clock, and dissolves off the top bezel.
  - Pre-baked into a 30-frame `WAKE_F` table in Python (zero curve math inside Lua), with `y`/`opa` applied *before* unhiding so there is zero 1-frame stale flash.
- **Split Eclipse Veil & Continuous Wake Motion:** `w_shad.bin` (`212×116` feathered crest, `-56%` size) paired with a native solid black LVGL rect (`2 px` overlap, zero seam, zero bottom sliver at `F0`). Planet and cloud motion run continuously *during* and *after* the wake wipe—eliminating the post-wake snap.
- **Cropped Native Milky Way Backdrop:** Galactic arm with Great Rift dust lane stored in native `tbl[2]` Indexed8 RLE v2 at **`212×324`** (`-38%` decoded RAM, **0% Lua CPU**). Combined with an opaque black `planet_box`, LVGL never redraws `tbl[2]` behind the spinning planet.
- **Live Hipparcos Starfield:** 36 brightest catalog stars projected live via Local Sidereal Time (LST) into a lean 14-star pool with spectral colors (twinkling calmly every `2.0 s` on idle ticks only).
- **Two-Gear Adaptive Timers & Zero-Allocation Hot Paths:**
  - `t_fast` (`16 ms` / 60 FPS) runs *only* during the `480 ms` wake wipe and active IMU wrist flicks.
  - `t_idle` (`50 ms` / 20 FPS exact) runs during normal cruise, advancing Earth & clouds in the same tick.
  - Reusable `TX`/`TY`/`TBO`/`TIO`/`TS` tables, hoisted math locals, cached `DIR`, per-digit diff caches (`st_dlast`, `bt_dlast`), zero `pcall(function()` closures inside hot paths, and minute-gated `tick1s()`.
- **Subtle Wrist-Movement Influence (IMU):** `pcall`-wrapped VelaOS uORB `sensor_accel` listener (`50 ms` / 20 Hz, low-pass filtered & damped) gently nudges Earth spin, cloud parallax, and Moon sway (`±18 px` clamp). Unsubscribes in `pageOnPause()` for zero sleep drain and falls back gracefully if restricted by firmware.
- **Space Grotesk Typography Parity (`0 px` AOD Lock):** 4×-supersampled `Space Grotesk Medium` clock digits (`76×86`, padded to `84×86` for native AOD) and matching `18 px` small sprites shared across Active and Native AOD Face 1.
- **Always-Visible Battery % & Friday Highlight:** Live color-coded battery bar (`#30D158` ≥50%, `#FFD60A` 20–49%, `#EC2828` <20%) paired with Steps at `y = 275` (`99999` + `100%` leaves an `18 px` center gap and `22 px` right margin). Friday (`FRI`) is highlighted in **`#EC2828`**, with `SUN`–`THU` & `SAT` in white.
- **12-Hour Mode & Auto-Location Safe:** Includes a `12h/24h`-safe UTC timezone detector (cached hourly) and infers latitude/longitude from phone-synced weather sunrise/sunset (default fallback: **Dhaka, Bangladesh — `23.8103° N, 90.4125° E, UTC+6`**).

---

## Release Binaries

| Watchface | File | Watchface ID | Size | Faces | `I8` Assets | PNGs | Verifier Warnings |
|---|---|---|---:|---:|---:|---:|---:|
| **Earth v7** | [`astronomy-earth-v7.bin`](./astronomy-earth-v7.bin) | `267632701` | `1,379,824 B` | `2` (Active + AOD) | `58` | `0` | `0` |
| **The Moon v7** | [`astronomy-moon-v7.bin`](./astronomy-moon-v7.bin) | `267632702` | `1,025,272 B` | `2` (Active + AOD) | `58` | `0` | `0` |

Both binaries are 4-byte aligned, use `styleCount = 4`, include a `0x10` Indexed8 picker preview at `data_start`, pass static Lua 5.4 checks, and verify with **0 warnings**.

---

## Interactive Tap Zones

| Zone | Coordinates | Action |
|---|---|---|
| **Top Date / Temp** | `x=24..188, y=24..70` | Cycles through **6 accent palettes** (persisted in `style.cfg`; `FRI` stays `#EC2828`) |
| **Under-Clock Left Stat** | `x=20..116, y=266..308` | Cycles `Steps → Heart Rate → Temperature` (persisted in `stat.cfg`) |
| **Planet Horizon** | `x=0..212, y=324..520` | **6 s interactive preview** cycling through all 12 solar stages (Earth) or 12 lunar phases (Moon) |

---

## Installation

1. Download [`astronomy-earth-v7.bin`](./astronomy-earth-v7.bin) and/or [`astronomy-moon-v7.bin`](./astronomy-moon-v7.bin).
2. Flash to your **Xiaomi Smart Band 10 (`o66`)** using a Band 10 watchface installer (such as Notify for Xiaomi or another compatible custom watchface loader that accepts raw `.bin` watchface files).
3. Both files carry unique 9-digit Watchface IDs (`267632701` and `267632702`) so they install side-by-side without `code-5` conflicts.
4. **AOD tip:** Band 10's *Smart* AOD mode automatically turns AOD off late at night or in dark rooms. If you want AOD always visible, set Band 10 AOD to **All day** or **Scheduled**.

> **Disclaimer:** Installing custom firmware assets is done at your own risk. These faces follow strict Band 10 stability rules (`styleCount=4`, native AOD face, `0x10` preview, and zero large RGBA PNGs) and were verified with `band10_lib.py verify` before release.

---

## Technical Architecture

| Optimization | Problem Solved on Band 10 | Implementation |
|---|---|---|
| **100% LVGL 9.1 `I8` (`cf=0x0a`)** | Large RGBA PNGs exhaust heap and trigger OOM reboots / BLE delete crashes | Every Lua sprite is `1 B/px` `I8` (`w % 4 == 0`), `0` PNGs decoded at runtime |
| **Atomic Pre-Projected Sphere** | Multi-band scrolling clips cause visible OLED V-Sync tearing | Single pre-projected `I8` layer (`gd`/`gn`/`gc` or `gm`) shifted horizontally |
| **Two-Gear Adaptive Timers** | Nonstop 60 Hz Lua wakes hurt swipe/long-press responsiveness | `16 ms` burst only during wake/IMU; `50 ms` (`20 FPS`) idle cruise |
| **Zero-Allocation Hot Paths** | Per-frame Lua tables/closures trigger GC micro-stutters | Reusable `TX/TY/TBO/TIO/TS`, pre-baked `WAKE_F`, hoisted math locals, `0` hot closures |
| **Cropped `tbl[2]` + Opaque `planet_box`** | Full-screen backdrop overdraw under moving planet | `212×324` `tbl[2]` (`-38%` RAM) + opaque black `planet_box` |
| **Split Eclipse Veil** | Solid-black pixels wasted in `212×268` `I8` shadow | `212×116` feathered crest (`-56%` size) + native black LVGL rect |
| **Single `MiSans-12` FreeType Cache** | Multiple vector sizes bloat NuttX font heap | Only 1 FreeType cache (`12 px`); clock, date, temp, steps & battery use `I8` sprites |
| **Zero-Walking-Noise Quantizer** | Periodic Bayer `4×4` dithering beats against moving overlays on OLED | Alpha-weighted median-cut (`1.8×`), optional non-periodic IGN disabled on `lum < 28` & near-binary alpha, `dither_strength = 0.0` for night/shadow masks |
| **Single Flat `_DM_SUBS` Hub** | Duplicate or nested `dataman.subscribe()` calls cause instability | Flat top-level fan-out hub; updates gated by `is_awake` + `dirty_ui` flush |

---

## Building from Source

This project is self-contained via the local [`face_helpers.py`](./face_helpers.py) module (only the shared Band 10 binary codec `band10_lib.py` is imported from the repo skill folder).

### Prerequisites
- **OS:** Windows (used by `prepare_assets.py` for `.NET System.Drawing` 4×-SSAA vector font rasterization)
- **Python:** `3.10+` with `numpy`
- **Fonts:** [`Space Grotesk`](https://github.com/floriankarsten/space-grotesk) (`Space Grotesk Medium` & `Space Grotesk`) installed system-wide
- **Codec library:** `../../.agents/skills/band10-watchface/scripts/band10_lib.py`

### Build Commands

```powershell
# 1. Download NASA Blue Marble / textures & render 4x-SSAA Space Grotesk sprites
python prepare_assets.py

# 2. Build both Earth v7 and The Moon v7 binaries (runs built-in verification)
python build_astronomy.py

# 3. Independently verify the output binaries (must report warnings: [])
python ..\..\.agents\skills\band10-watchface\scripts\band10_lib.py verify astronomy-earth-v7.bin
python ..\..\.agents\skills\band10-watchface\scripts\band10_lib.py verify astronomy-moon-v7.bin
```

### Quick Customization (`build_astronomy.py` / `face_helpers.py`)
- **Wake animation curve & duration:** Edit `BEZIER = (0.42, 0.00, 0.18, 1.00)` and `WAKE_MS = 480` in `build_astronomy.py`.
- **Sheen shape & diffusion:** Edit `make_plush_flare_core_rgba()` and `make_diffused_flare_veil_rgba()` in `face_helpers.py`.
- **Fresh Watchface IDs:** Change `EARTH_ID` and `MOON_ID` to unique 9-digit ASCII strings before flashing a modified build.
- **Fallback location & timezone:** Edit `cur_tz, cur_lat, cur_lon, cur_hemi = 6.0, 23.8103, 90.4125, "northern"` inside `build_lua_src()`.
- **Weekly holiday color:** Edit `fri_rgb = (0xEC, 0x28, 0x28)` (index `5` = `FRI`) inside `build_aod_face()` and `build_common_i8()`.

---

## Credits & Third-Party Assets

- **NASA Visible Earth — Blue Marble Next Generation** (Public Domain): daytime Earth satellite imagery
- **NASA Earth Observatory / Solar System Scope** ([CC BY 4.0](https://www.solarsystemscope.com/textures/)): Earth night lights, cloud map, and NASA LRO Moon equirectangular texture
- **ESA Hipparcos Star Catalog**: star positions, magnitudes, and spectral classes
- **Space Grotesk** by Florian Karsten ([SIL Open Font License 1.1](https://scripts.sil.org/OFL)): clock and UI typography

---

## License

This project's source code, builder scripts, and compiled watchface containers are licensed under the **MIT License** — see the [LICENSE](./LICENSE) file for full details.

Third-party textures and fonts listed under [Credits & Third-Party Assets](#credits--third-party-assets) remain under their respective original licenses.
