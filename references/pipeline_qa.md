# Asset Sourcing, Studio Prompting & Visual QA Reference

## 1. Curated `archive.org` Query Recipes (Zero API Cost)

`archive.org` applies `AND` between words, so **short 1–2 word `title:(...)` queries** and curated collections (`--collection nasa`, `--collection metropolitanmuseumofart-gallery`) beat long phrases. Run with `python3 ./scripts/archive_fetch.py search ... --mediatype image`.

| Visual Need | Proven `archive.org` Query / Collection | Best Cutout Mode |
| :--- | :--- | :--- |
| **Classical Sculpture / Editorial Heads** | `-q "title:(marble) OR title:(statue)" --collection metropolitanmuseumofart-gallery` | `cutout-still --editorial-bw --shadow` |
| **Space / Earth / Planets** | `-q "Blue Marble NASA"` or `-q "earth" --collection nasa` (`VE-IMG-1597`) | `cutout-still --mode dark-on-black --convex-hull --editorial-bw` |
| **Astronauts / Sci-Fi Helmets** | `-q "astronaut" --collection nasa` (`S66-17475`, `AS11-40-5903`, `SPD-SLRSY-1753`) | `cutout-still --editorial-bw --shadow` |
| **Telescopes / Optical Hardware** | `-q "title:(telescope)" --collection nasa` (`SPD-SLRSY-1867`) | `cutout-still --mode dark-on-black --editorial-bw` |
| **Classic Cinema & Cartoons** | `-q "Charlie Chaplin"`, `-q "Betty Boop"` (check `licenseurl`) | `cutout-still --editorial-bw --shadow` |
| **Archival B-Roll Footage** | `--mediatype movies -q "prelinger"` or `"NASA mission control"` | Midnight-Blue grade + `roto-video --temporal-smooth` |

---

## 2. Google AI Studio Prompt Formula (`ai_studio_gen.py`)

When generating custom subjects via `models/gemini-2.5-flash-image` (~$0.039/image; always run `--pilot` first to inspect quality & token usage before full batches):
- **For light-paper / colored-accent scenes (`--mode neural`):** End prompt with:
  `Dramatic high-contrast black and white fine-art studio photography, crisp rim lighting, isolated cleanly on a plain uniform solid neutral light gray studio background, zero clutter, zero text, zero watermark.` *(Never write literal `#HEX` codes in image prompts — image models sometimes render the hex string in a corner.)*
- **For dark/black void scenes (`--mode dark-on-black`):** End prompt with:
  `Dramatic high-contrast monochrome black and white studio photograph with crisp silver specular rim highlights, isolated cleanly on a pure solid pitch-black studio background, zero text, zero watermark.`

---

## 3. Cutout, Motion & Remotion QA Failure Modes (Learned in Practice)

Check `cutouts_qa.jpg` (Gate 1) and the rendered contact sheet / side-by-side grid (Gates 2 & 3) via `read_file`:

1. **Baked-in text on video-extracted frames:** Scrub 2–10 frames earlier/later to pick a text-free frame before running `cutout-still`.
2. **Crimson/colored halo bleed:** Pass `--suppress-red` after neural cutout.
3. **Neural saliency dropping dark props (chairs, desks, suits):** Switch to `--mode hybrid-dark`.
4. **Semi-transparent dark interiors on black backgrounds (planets, dark CCTV):** Never raw luma-key alone; use `--mode dark-on-black` (with `--convex-hull` for spheres).
5. **Hard rectangular crop seam on edge-anchored cutouts:** Soften with CSS radial `mask-image: radial-gradient(circle at 22% 72%, #000 62%, transparent 94%)`.
6. **GPU stacking context hiding typography behind cutouts:** `<Img>` with `transform: translate3d(...)` + `filter: drop-shadow(...)` promotes above unindexed sibling divs in Chromium/Remotion — **always set explicit `zIndex: 10` on foreground text and `zIndex: 2..4` on subjects.**
7. **Adjacent panel bleed on continuous canvas:** Always set `overflow: 'hidden'` on each panel container.
8. **Narrow vertical cutouts overflowing height (e.g., monoliths):** Size tall slim cutouts with `height: 1140, width: 'auto'` instead of fixed `width`.
9. **Wrong whip-pan sign (`+dx` vs `-dx`) or velocity hitch:** Verify sign directly from `motion_audit.py extract`; drive whip accelerations with **one unbroken polynomial** (`Math.pow(t, 2.55)`) + **SVG directional blur** (`<feGaussianBlur stdDeviation="bx by" />`), never two stitched clamps or isotropic CSS blur.
10. **Rotoscope occlusion & magnifying glass legibility:** Overlap only the lower 15–35% of occluded headline letters; align hidden icons with the apex of the magnifying glass `clip-path: circle(R at lx ly)` arc.
11. **White typography over bright metallic cutouts & single-line lockups:** Add a soft radial dark contrast scrim (`zIndex: 9`) behind white headlines sitting over bright silver cutouts, and apply `whiteSpace: 'nowrap'` on mixed sans+serif hero lockups to prevent awkward line breaks or margin clipping.

---

## 4. Headless Chrome Storyboard QA Capture (Local macOS Chrome)

Reuse `/Applications/Google Chrome.app/Contents/MacOS/Google Chrome` via `uv run --with playwright --with pillow` (zero extra browser download) to capture an HTML preview stage (`#stage`) by stepping `page.evaluate('render(t)')` across all beats and tiling into `storyboard_qa.jpg` for inspection via `read_file`.
