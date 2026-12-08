---
name: pinterest-motion-style
description: >-
  Complete step-by-step motion-editing and original-style creation playbook derived from
  3 frame-by-frame analyzed references (Editorial Swiss Collage/Rotoscope, 60fps Dark
  Glassmorphism/Bokeh, and Midnight-Blue Cinematic Tech/Magnifying Matte). Use when
  creating original videos in our derived signature style, replicating reference motion
  frame-by-frame via OpenCV optical flow, sourcing assets from archive.org or Google AI
  Studio, running local cutouts/rotoscoping, or auditing Remotion/AE renders.
---

# Motion Craft Playbook — Derived Signature Style & Frame-Exact Pipeline

- **Single source of truth for palettes, easings & typography:** [tokens.json](./references/tokens.json)
- **Asset recipes, studio prompts & QA failure modes:** [pipeline_qa.md](./references/pipeline_qa.md)
- **Local scripts:** [motion_audit.py](./scripts/motion_audit.py) · [archive_fetch.py](./scripts/archive_fetch.py) · [ai_studio_gen.py](./scripts/ai_studio_gen.py) · [cutout_roto.py](./scripts/cutout_roto.py)

## 1. Visual Pillars & Deriving Our Own Signature Style

Do **not** blindly clone one reference's exact poster layout on original projects. Instead, combine the **motion grammar** below with a fresh art-directed identity per script:
- **Pillar A — Editorial Swiss Collage & Rotoscope:** Warm paper/bone canvas alternating with obsidian/black cuts, **100% desaturated high-contrast B&W cutouts** with tactile shadows, one surgical high-saturation focal accent (crimson, signal vermilion, electric cobalt, or acid lime — 2–5% area), tight-tracked Neo-Grotesque (`-0.045em`) pairing `Light` + `Bold` + micro-HUD scatter.
- **Pillar B — 60fps Dark Glassmorphism & Volumetric Bokeh:** Deep navy void lit by 2–3 massive soft bokeh orbs, frosted-glass pills with 1px luminous specular stroke, Rack-Focus Blur-Zoom bridges on beat drops, 3D-tilted cards with floating metallic accents.
- **Pillar C — Midnight-Blue Cinematic Tech:** Unified cool color grade, text-behind-subject depth sandwiches, glowing UI icon carousels, circular Track-Matte Magnifying Glass reveals (`1.22x` optical magnification + specular rim), screen-blend optical flare wipes.

**How to invent a fresh derived style for any new script:** Pick **1 base canvas polarity flip** (e.g., Warm Bone `#ECEAE4` ↔ Deep Obsidian `#04070F`), **1 surgical accent color** (never rainbow), **2–3 signature mechanics** matched to the narrative beats (e.g., Rightward Canvas Whip-Pan + Rotoscope Depth Sandwich + Magnifying Lens Matte + 60fps Rack-Focus 3D Outro), and **100% original B&W-graded subjects**.

## 2. Non-Negotiable Motion Engineering Rules

1. **Measure, Never Eyeball (when matching a reference):** Extract exact per-frame `(dx, dy, ds)` signs & amplitudes via `motion_audit.py extract` before coding.
2. **Real Directional Shutter Blur:** Use SVG `<feGaussianBlur stdDeviation="bx by" />` driven by instantaneous X/Y velocity — never mushy isotropic `filter: blur(...)` for whip-pans.
3. **Single Unbroken Curves for Accelerations:** Use one continuous polynomial/exponential expression (`Math.pow(t, 2.55)`) across a whip/zoom window instead of stitching two clamps (prevents mid-transition velocity hitches).
4. **Audio-Locked Peaks & Residual Life:** Hit peak velocity/blur cuts on audio transients; never freeze a settled shot 100% static (maintain drift, push-in, or 3D float); clear editorial text ~3 frames before hard cuts.
5. **Explicit Z-Index & Panel Overflow:** Give every kinetic typography layer explicit `zIndex: 10` (GPU `translate3d + filter` cutouts promote above unindexed text) and `overflow: 'hidden'` on multi-panel continuous canvases.

## 3. Step-by-Step Production Pipeline (6 Phases)

### Phase 1 — Script Beat Sheet & Motion Architecture
- Break the script into 6–9 punchy beats (`1.0–2.5s` each), assigning exact cut frames, word reveal frames, polarity flips, and transition mechanics.
- If replicating a reference video's timing, run:
  ```bash
  uv run --with opencv-python-headless --with numpy --with pillow \
    python ./scripts/motion_audit.py extract -i reference.mp4 -o ./motion
  ```

### Phase 2 — Original Visual Asset Sourcing (Zero-Cost First, Studio AI When Needed)
- **Zero-cost archival media (`archive.org`):** Use short `title:(...)` and `--collection nasa` / `metropolitanmuseumofart-gallery` queries via [archive_fetch.py](./scripts/archive_fetch.py).
- **Tailor-made isolated subjects (Google AI Studio):** Always run `--pilot` first to verify quality & cost before batches, and never log API keys. Prompt for clean solid `#C8C4C4` or `#000000` studio backdrops (templates in [pipeline_qa.md](./references/pipeline_qa.md)), run `--pilot` first to inspect quality & `usageMetadata`, then run full batch:
  ```bash
  python3 ./scripts/ai_studio_gen.py --spec prompts.json -o ./assets/raw --task-id <id> --pilot
  python3 ./scripts/ai_studio_gen.py --spec prompts.json -o ./assets/raw --task-id <id>
  ```

### Phase 3 — Local Cutout, Rotoscoping & Gate 1 Checkerboard QA
- Process stills (`cutout-still --editorial-bw`, `--mode dark-on-black --convex-hull` for planets/black-bg hardware, `--suppress-red` for colored halos) or video mattes (`roto-video --temporal-smooth` + `depth-sandwich`) via [cutout_roto.py](./scripts/cutout_roto.py).
- **Mandatory Gate 1:** Generate and visually inspect `cutouts_qa.jpg` via `read_file`:
  ```bash
  uv run --with pillow --with numpy --with opencv-python-headless \
    python ./scripts/cutout_roto.py qa-sheet -d ./assets/cutouts -o ./assets/cutouts_qa.jpg
  ```

### Phase 4 — Interactive 60fps HTML Preview & Gate 2 Chrome QA (Before Paid/Heavy Renders)
- Build playable 9:16 preview (or go straight to Remotion for local zero-credit renders when explicitly requested) and visually inspect keyframe grids captured via local macOS Chrome (`/Applications/Google Chrome.app/Contents/MacOS/Google Chrome`).

### Phase 5 — Final 1080×1920 Render (Remotion 60fps/30fps or After Effects 2027)
- Render locally via Remotion (`--browser-executable="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --crf=16`) or AE `.jsx` + `aerender`.

### Phase 6 — Gate 3 Post-Render Visual & Optical-Flow Self-Audit
- Always verify rendered frames visually via `read_file` before delivering. When matching a reference, close the loop mathematically with:
  ```bash
  uv run --with opencv-python-headless --with numpy --with pillow \
    python ./scripts/motion_audit.py compare --orig reference.mp4 --rep out/final.mp4 -o ./audit
  ```
- Inspect `qa_side_by_side.jpg` (or a 9–12 frame rendered contact sheet for original scripts), fix any overlap, framing, or motion defect, re-render, and confirm clean before approving.
