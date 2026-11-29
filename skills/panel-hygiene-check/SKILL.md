---
name: panel-hygiene-check
description: >-
  Use on every extracted manhwa art panel, floating UI overlay
  (System/ChatGPT/Radio), and breakout pop-out PNG/WebP to detect and eliminate
  blank white/black panels, solid edge slivers, white-gutter overhangs,
  standalone void bubbles, scanlation watermarks, and uncleaned UI corners.
---

# Panel Hygiene Check

Zero tolerance for visual garbage. Pure-white or pure-black art-free panels, solid edge slivers, white outer gutters, scanlation watermarks, and messy UI crops ruin viewer immersion immediately.

## Hygiene Standards

1. **Zero Pure-White / Pure-Black Slabs & Slivers**:
   - Not even a `>= 3px` solid-white or solid-black art-free band is allowed on any edge of any `pXXX.png` or floating overlay.
   - Blank white/black filler panels (`>= 80%` pure white or `>= 85%` pure black) are **REJECTED**.
2. **White-Gutter Overhangs & Rectangular Corner Notches (`TOP_BOT_GUTTER_OVERHANG`, `CORNER_GUTTER_NOTCH`)**:
   - Strip all white outer webtoon margins flanking protruding black nameplates or centered speech bubbles (`>= 8px` top/bottom with pure-white left+right `5%` margins).
   - Strip L-shaped rectangular single-side white corner gutter notches (`>= 12px` tall, `>= 10%` wide, flat edge width) flanking corner bubbles/caption boxes while preserving slanted diagonal manga frames.
3. **No Standalone Void Bubbles**:
   - Speech or thought bubbles floating on a blank white/black background outside drawn artwork are **NOT** accepted as art panels. (Bubbles located *inside* a drawn panel are acceptable.)
4. **No Internal White Gutters (`INTERNAL_WHITE_GUTTER`, FAIL)**:
   - NEVER bundle 2+ vertically stacked panels separated by a `>= 40px` solid-white gutter band inside one PNG. Split every gutter-separated panel cleanly into separate beats/sub-panels (`p038a`, `p038b`, ...).
5. **No Extreme Toothpick Aspect Ratios (`TALL_TOOTHPICK_AR`, FAIL at `h/w > 2.2`)**:
   - Under `fit` framing on `1920x1080`, anything taller than `h/w > 2.2` shrinks narrower than `~440px` and becomes unreadable. Split overly tall panels at natural visual/narrative boundaries so every PNG satisfies `h/w <= 2.2` without chopping faces or text.
6. **No Scanlation Banners / Corner Watermarks (`WATERMARK_CORNER_BADGE`, FAIL)**:
   - Strip all scanlation credit strips (`width > height`, `ASURASCANS.COM`, site logos, chapter end cards) and corner purple pill badges/watermarks (`clean_rects` or tight crop).
7. **Clean Floating UI Overlays (`_win*`, `_chat*`, `_ui*`, `_alert*`, `_popout*`)**:
   - All 4 borders / rounded corners must be **100% intact** (never clipped).
   - Exterior corners must be **100% transparent** (`alpha == 0` via flood-fill, zero opaque white/black corners, zero attached background art/hair).
   - Must be cropped **OUT** of the center `pXXX.png` so it never appears twice.

---

## Procedure

1. Run the hygiene checker AND generate paginated full-panel contact sheets on the extracted panel folder:

```bash
python3 ~/.gemini/config/skills/panel-hygiene-check/scripts/check_panel_hygiene.py \
  "<panels_dir_or_file>" \
  --overlay-glob "*win*,*chat*,*ui*,*alert*,*popout*" \
  --max-ar 2.2 \
  --contact-sheet "<work_dir>/panels_contact_sheet.jpg" \
  --json-out "<work_dir>/hygiene_report.json"
```

2. Fix **every `FAIL`** before moving to continuity QA or Blender assembly:
   - Split every `INTERNAL_WHITE_GUTTER` and `TALL_TOOTHPICK_AR` panel in `crops.json` and re-extract.
   - Add exact `clean_rects` for any `WATERMARK_CORNER_BADGE`.
   - Use the script's exact `trim_box: [x1, y1, x2, y2]` to trim edge white/black slivers or overhang gutters cleanly.
   - Delete blank slabs / standalone void bubbles.
   - Re-extract or flood-fill transparent corners on any UI/pop-out failing `UI_OVERLAY_ALPHA`.
3. **Mandatory Full-Panel Visual Inspection**: Open EVERY generated page of `panels_contact_sheet*.jpg` with `read_file` and verify by eye before `.blend` assembly (plus verify every `WARN` item such as dark night art or edge white overhang).
4. Re-run `check_panel_hygiene.py` until exit code is `0` (`0 FAIL`).
