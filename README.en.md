<sub><a href="README.md">中文</a> · 🌐 English</sub>

<div align="center">

# GIS Track → 3D Terrain Animation

**One track file. Three commands. A 4K satellite terrain film.**

![License](https://img.shields.io/badge/License-MIT-green) ![Blender](https://img.shields.io/badge/Blender-4.2%2B%20%2F%205.x-orange) ![Python](https://img.shields.io/badge/Python-3.10%2B-blue) ![ffmpeg](https://img.shields.io/badge/ffmpeg-required-9cf) ![API Key](https://img.shields.io/badge/API%20Key-none-lightgrey)

</div>

Turn a GPS track (**GPX / KML** — exports from 两步路 (2bulu), Strava, Garmin, etc.) into a **cinematic 3D terrain route animation**: real DEM elevation terrain textured with Esri World Imagery, valley fog, a glowing route line drawn progressively, place-name labels, and a "Day X｜Place · Distance · Elevation · Time" title composited in post via ffmpeg (2D overlay — zero jitter). Output: 4K MP4.

**No GUI, no panels, no API keys.** One skill, three commands. Install into any coding agent (Claude Code / Cursor / ZCode…), then just say:

> "Turn this track into a 3D route video"

**Why Blender instead of a web map?** Web maps (Leaflet / MapLibre) can only do flat 2D route animations. This skill builds **real 3D terrain** from elevation data inside Blender and shoots your track like a movie. It was born from a real production project — a 9-day, 100 km hiking trip in Altay, Xinjiang, where all 7 daily episodes were delivered straight from this pipeline. This is not a demo; it's a production pipeline.

<div align="center">
<br>

## Showcase · Day 5, Kanas → Baihaba, Altay, Xinjiang

<img src="assets/demo_baihaba_preview.gif" width="86%" alt="GIS track 3D terrain animation preview"></img>

<sub>▲ 241 frames / 8-second orbit shot, rendered natively in 4K ｜ <a href="https://github.com/Allenfanng/gis-track-video/blob/main/assets/demo_baihaba_1080p.mp4">▶ Play the full 1080p</a> · <a href="https://github.com/Allenfanng/gis-track-video/releases/download/v1.0.0/day5_baihaba_3d_4k.mp4">⬇ Download the 4K original (Release)</a></sub>

<br><br>

| **Real DEM terrain + satellite imagery** | **Glowing route + 3D place labels** |
|:---:|:---:|
| ![Real DEM terrain + satellite imagery](assets/demo_baihaba_poster.jpg) | ![Glowing route + 3D place labels](assets/demo_baihaba_still.jpg) |

</div>

---

**Contents**: [Install](#install) · [Quick Start](#quick-start-with-the-bundled-day-5-example-track) · [What It Can Do](#what-it-can-do) · [How It Works](#how-it-works) · [Battle Scars](#battle-scars-highlights) · [Limitations](#limitations) · [Repo Structure](#repo-structure) · [Origin Story](#origin-story) · [License](#license)

---

## Install

### Option 1 · skills CLI

```bash
npx skills add Allenfanng/gis-track-video
```

### Option 2 · git clone

```bash
git clone https://github.com/Allenfanng/gis-track-video.git
```

Then place the whole directory into your agent's skills directory (`~/.agents/skills/` or `~/.claude/skills/`).

### Dependencies (no API keys — everything free, verified reachable from mainland China)

| Tool | Purpose | Check |
|---|---|---|
| Blender 4.2+ / 5.x | 3D scene & rendering | `blender --version` |
| Python 3.10+ (numpy / Pillow / scipy) | Data prep | `python -c "import numpy, PIL, scipy"` |
| ffmpeg | PNG sequence → MP4, title post-composite | `ffmpeg -version` |

## Quick Start (using the bundled Day-5 example track)

```bash
# ① Data prep: parse track + mosaic DEM/imagery tiles (3–5 min)
python scripts/prep_track.py example/day5_baihaba.kml day5 --day 5 --name "Baihaba" --work ./work

# ② 3D render: 241 frames (try `--preview` first — 5 keyframes in ~30s, then swap to --render4k)
GIS_VIDEO_WORK=./work GIS_VIDEO_OUT=./output \
  blender -b --python scripts/run_day.py -- day5 --render4k

# ③ Post-composite the title (ffmpeg 2D overlay, seconds, zero jitter)
python scripts/make_title_overlay.py output/frames_day5_4k output/day5_baihaba_4k.mp4 ./work/day5/meta.json

# ④ Optional: place labels (edit the DAYS spec at the top of scripts/make_labels.py, then re-run ②)
```

More options (fly-through camera, single stills, 1080p, per-day camera overrides via `orbit.json`, batch multi-day) in [SKILL.md](SKILL.md).

---

## What It Can Do

| Capability | Details |
|---|---|
| 🎥 Two camera modes | `orbit` (default; ORBIT_AUTO derives radius/pitch automatically) · `fly` (dive along the track) |
| 🎨 Sketch style | `sketch_style.py` converts the scene to ink-on-paper style (optional) |
| 📍 Place labels | Ground dot + leader line + floating text (callout) / flat labels laid onto water (flat) · Amap POI → WGS-84 conversion with track-snapping |
| 🎬 Title overlay | "Day X｜Place · Distance · Elevation · Time" via ffmpeg post-composite — text changes take seconds |
| 🌍 Fully automatic data | AWS terrarium elevation tiles + Esri World Imagery, no API keys, direct connectivity from mainland China |
| 📦 Batch multi-day | All days share one CONFIG for consistent style; per-day differences via `orbit.json` |
| 4K / 1080p | 4K: 2.5–11 s/frame (RTX 4070), 1080p ≈ 1.5 s/frame |

## How It Works

```text
KML / GPX
   │  prep_track.py
   │  · 2bulu KML / standard GPX parsing
   │  · AWS terrarium elevation mosaic (1024² DEM)
   │  · Esri World Imagery mosaic
   │  · Water-body invalid elevation auto-repair (critical!)
   ▼
<work>/<slug>/ : meta.json · track.json · dem.npy · texture.jpg
   │  run_day.py → scene_lib.py
   │  · Blender 5.x headless rendering: terrain + route tube + fog + sun
   │  · ORBIT_AUTO orbit camera / fly dive / sketch style
   │  · 3D place labels (callout / flat)
   ▼
frames_<slug>_<tag>/ PNG sequence
   │  make_title_overlay.py
   │  · ffmpeg drawtext title (2D overlay → zero jitter by construction)
   ▼
day5_baihaba_4k.mp4
```

Three key design decisions:

1. **Why the title lives in ffmpeg post, not the 3D scene** — 3D text edges blend with moving terrain every frame, so high-frequency flicker is inherent to the 3D pipeline; a 2D overlay is zero-jitter by construction (measured 0.1% frame-diff over 30 frames). Changing title text/size/position only re-runs step ③ — takes seconds.
2. **Water-body DEM repair**: along rivers/lakes, terrarium elevation is an extreme negative (measured −5675 m), which inflates relief to 16,000 m, pushes the camera to 30,000 m, and fills the frame with white haze. prep_track patches this (nearest-neighbor fill + clip). Don't break it.
3. **ORBIT_AUTO**: orbit radius derived from track bounding radius (R ≈ 7.2×, clamped 4.5–18 km), ~13° pitch, look-at height — decent framing on tracks of any size without manual tuning.

## Battle Scars (highlights — all hit in production)

1. **The route tube must be lifted ~60 m above terrain**: a tube hugging the ground at +12 m gets fully occluded by the terrain itself at shallow camera pitch (visible up close, disappears in wide shots — brutal to debug).
2. **AOI must be expanded**: under the orbit camera the DEM rectangle edge shows like a hanging cloth; the camera radius can exceed the DEM half-width → "island in a sea of clouds" sandbox look — fix with `--margin-min`.
3. **Keep the title out of the 3D scene**: see How It Works.
4. **Blender 5.x API traps**: GN modifier inputs use `mod.properties.inputs.Socket_X.value`; headless has no FFMPEG output → PNG sequence + external ffmpeg; `bpy.ops.wm.open_mainfile` silently fails in some background scripts → open .blend via CLI argument. Full list in [SKILL.md](SKILL.md).

## Limitations

- **Fonts**: labels and title use Windows fonts (YaHei/KaiTi/SimHei, hardcoded in `scripts/scene_lib.py` and `scripts/make_title_overlay.py`). macOS/Linux users must edit font paths in those two files.
- **Blender version**: written against Blender 5.x API (compatible with 4.2+); older versions not guaranteed.
- **Default shot**: 241 frames / 8-second orbit at 30 fps. Longer shots require editing the CONFIG in `scene_lib.py`.
- **Example track**: `example/day5_baihaba.kml` is the author's real September 2026 hike — reproduce the showcase, or plug in your own track.

## Repo Structure

```text
gis-track-video/
├── README.md                  # 中文文档
├── README.en.md               # English (this file)
├── SKILL.md                   # Full agent-facing skill doc (triggers, iteration modes, full battle-scar list)
├── scripts/
│   ├── prep_track.py          #   Track parsing + DEM/imagery tile download & mosaic
│   ├── run_day.py             #   Blender headless render entry
│   ├── scene_lib.py           #   Scene library (all CONFIG defaults live here)
│   ├── make_title_overlay.py  #   ffmpeg post title
│   ├── make_labels.py         #   Label template (Altay 7-day spec included as worked example)
│   └── sketch_style.py        #   Optional sketch-style render
├── example/
│   └── day5_baihaba.kml       # Day 5 real track (2bulu export), ready to reproduce
└── assets/
    ├── demo_baihaba_preview.gif # README inline animation (autoplay)
    ├── demo_baihaba_1080p.mp4   # Showcase video (1080p preview; 4K original on Releases)
    ├── demo_baihaba_poster.jpg  # Showcase poster frame
    └── demo_baihaba_still.jpg   # Showcase process still
```

## Origin Story

This skill was born from a September 2026 hiking-video project in Altay, Xinjiang. Before the trip, the author wanted to turn GPS tracks into "satellite-imagery 3D terrain + glowing route" animations (inspired by the map videos of the WeChat account 「半夏的蜗牛」), first prototyped as a Leaflet/MapLibre web map — quickly confirmed that web maps can't do real 3D, so the pipeline moved to Blender full-3D. All 7 hiking days were delivered straight from this pipeline, and every pitfall hit along the way went into the battle-scar list in SKILL.md — **this repo is its own best case study.**

## License

MIT © 2026 Allenfanng. Free to use, modify, and redistribute — if this pipeline shipped your video, an issue showing your work is always welcome.
