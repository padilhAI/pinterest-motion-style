<h1><img src="docs/banner.png" alt="pinterest-motion-style: editorial 60fps motion design, measured frame by frame. An agent skill and toolkit for Remotion and After Effects."></h1>

A reusable AI agent skill and local motion-engineering toolkit for creating **60fps editorial motion design videos** (Remotion & After Effects) — combining reverse-engineered visual grammar, OpenCV optical-flow auditing, local neural rotoscoping, zero-cost archival sourcing, and Studio AI cutout generation.

Built by **[Paulo Padilha (`@padilhAI`)](https://github.com/padilhAI)**.

---

## How it works

![Six phases: script, source assets, cut out, preview, render and self-audit, with quality gates after the cutouts, the preview and the final render.](docs/how-it-works.png)

---

## Visual Pillars

Rather than blindly cloning a single template, this skill separates **reusable motion grammar** from **art direction**, letting you derive a fresh signature visual identity for every script:

1. **Editorial Swiss Collage & Rotoscope** — High-contrast B&W studio cutouts, light-bone ↔ obsidian polarity flips, one surgical high-saturation accent (2–5% area), tight-tracked Neo-Grotesque typography + micro-HUD captions.
2. **60fps Dark Glassmorphism & Volumetric Bokeh** — Deep obsidian voids lit by volumetric bokeh orbs, frosted-glass pills with luminous 1px specular rims, Rack-Focus Blur-Zoom bridges, and 3D-tilted outro cards.
3. **Midnight-Blue Cinematic Tech** — Depth-sandwiched text behind rotoscoped subjects, directional SVG shutter blur (`<feGaussianBlur stdDeviation="bx by" />`), circular Track-Matte Magnifying Glass (`1.22x`) reveals, and screen-blend flare wipes.

---

## Repository Structure

```text
pinterest-motion-style/
├── SKILL.md                    # Core 6-phase agent playbook & motion engineering rules
├── references/
│   ├── tokens.json             # Single source of truth: palettes, easings, AE speed graphs, glass specs
│   └── pipeline_qa.md          # archive.org recipes, Studio AI prompt formulas, 11 visual QA failure modes
└── scripts/
    ├── motion_audit.py         # OpenCV optical-flow extractor & frame-by-frame side-by-side QA comparator
    ├── cutout_roto.py          # Local neural/hybrid cutout, video rotoscoping, depth sandwich & checkerboard QA
    ├── archive_fetch.py        # Zero-cost archive.org search & download CLI (Python stdlib only)
    └── ai_studio_gen.py        # Economical Google AI Studio image generator (--pilot mode, retries, usage logs)
```

---

## Quick Install (Agent Skill)

Clone into your agent skills directory (`~/.agents/skills/`):

```bash
git clone https://github.com/padilhAI/pinterest-motion-style.git ~/.agents/skills/pinterest-motion-style
```

---

## CLI Toolkit Usage

All scripts run cleanly with Python 3.10+ (or `uv run --with ...` for zero global pollution).

### 1. Measure Reference Motion (OpenCV Optical Flow)
```bash
uv run --with opencv-python-headless --with numpy --with pillow \
  python scripts/motion_audit.py extract -i reference.mp4 -o ./motion
```

### 2. Source Free Archival Media (`archive.org`)
```bash
python3 scripts/archive_fetch.py search -q "title:(marble) OR title:(statue)" \
  --collection metropolitanmuseumofart-gallery --mediatype image
```

### 3. Generate Studio Cutout Assets (Google AI Studio)
Set `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) in your environment, test 1 asset with `--pilot`, then batch:
```bash
export GEMINI_API_KEY="your-key-here"
python3 scripts/ai_studio_gen.py --spec prompts.json -o ./assets/raw --task-id my-video --pilot
python3 scripts/ai_studio_gen.py --spec prompts.json -o ./assets/raw --task-id my-video
```

### 4. Local Cutouts, Rotoscoping & Checkerboard QA
```bash
uv run --with rembg --with onnxruntime --with pillow --with numpy --with opencv-python-headless \
  python scripts/cutout_roto.py cutout-still -i raw.png -o cutout.png --editorial-bw --shadow

uv run --with pillow --with numpy --with opencv-python-headless \
  python scripts/cutout_roto.py qa-sheet -d ./assets/cutouts -o ./assets/cutouts_qa.jpg
```

### 5. Post-Render Side-by-Side Optical-Flow Audit
```bash
uv run --with opencv-python-headless --with numpy --with pillow \
  python scripts/motion_audit.py compare --orig reference.mp4 --rep out/final.mp4 -o ./audit
```

---

## Non-Negotiable Motion Engineering Rules

- **Measure, never eyeball** when matching a reference cut or whip-pan direction.
- **True directional shutter blur** via SVG `<feGaussianBlur stdDeviation="bx by" />`, never mushy isotropic CSS blur on horizontal/vertical whips.
- **Single unbroken polynomial curves** across acceleration windows (no stitched clamps that cause velocity hitches).
- **Audio-locked transients** and residual life on settled shots.
- **Three mandatory visual QA gates** (Checkerboard Cutout QA → Preview Frame Grid → Post-Render Optical-Flow/Contact-Sheet QA).

---

## License

MIT © 2026 Paulo Padilha (`@padilhAI`)
