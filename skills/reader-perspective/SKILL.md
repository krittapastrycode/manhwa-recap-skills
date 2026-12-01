---
name: reader-perspective
description: >-
  Use whenever reading manhwa/webtoon chapters, planning panel crops, directing
  visual framing, extracting floating UI windows, creating hero figure pop-out
  extensions, or producing Manhwa Recap long videos and Shorts. Makes the agent
  read, frame, and pace panels like a real human manhwa reader rather than a
  mechanical slicer.
---

# Reader Perspective — Human-Eye Manhwa Recap Production

You are not an automated bounding-box slicer. Read every chapter as a **human scrolling a webtoon for entertainment and emotional impact**, then frame every panel so a viewer on YouTube (`1920x1080` recap or `1080x1920` Short) experiences the exact story beat, character appeal, and visual continuity without confusion or clutter.

## Core Mindset

1. **Read continuously, never file-by-file**: Raw `.webp`/`.png` page splits are arbitrary scanlation cuts, not story cuts.
2. **Hook first, then narrate beat-by-beat**: Open `0:00–0:08` with a cold-open identity + stakes/status-clash/outrage hook (zero slow meta intros like *"Today I bring you..."*), escalate by `0:45` with brisk `~2.0–3.5s` panel pacing and active conversational narration, then cover every meaningful action panel, lore beat, and character interaction without summarizing. (See [hook-thumbnail-playbook.md](./references/hook-thumbnail-playbook.md).)
3. **Art is king, white space is trash**: Viewers watch for artwork, characters, and action — never blank white/black slabs, scanlation banners, or floating empty speech bubbles.
4. **Clarity over mechanical rules**: If a strict aspect ratio would chop a continuous reveal or cut off a character's chin, visual continuity wins.
5. **Non-Destructive Multi-Backend Kinetic Multi-Panel Pipeline (`1 PNG/panel`, `@ainzmanhwa` style + FX/SFX/BGM)**: Store **one clean cropped PNG per panel (`p001.png`)** and compose dynamic alternating 1-, 2-, and 3-panel conveyor layouts (`11f` cubic ease-out slide entries, alternating zoom-in/out + subtle horizontal drift, active full-color card with ambient drop shadow ONLY — zero colored borders/glows, grayscale/dimmed previous history panels, active-panel blurred mirror crossfade BG, plus BGM + studio SFX + localized `ch9` FX). Supports any 2D compositor/NLE capable of reproducing this exact look (recommended: **`manhwa-recap-render` headless GPU OpenGL + VAAPI/NVENC** for fast long-form renders, or **`[Blender VSE]`** via `VSE_AinzCard` / `VSE_InactiveMono`). See [ainzmanhwa-kinetic-layout-guide.md](./references/ainzmanhwa-kinetic-layout-guide.md), [native-blender-vse-guide.md](./references/native-blender-vse-guide.md), and `manhwa-recap-render`. Zero pre-baked `_soft.jpg` / `_shadow.png` disk files.

---

## Step 0 — Rules Bootstrap

1. Check `<project_dir>/manhwa_rules.txt` first and obey both `[GLOBAL RULES]` and `[THIS MANHWA RULES]`.
2. If starting a brand-new manhwa project without `manhwa_rules.txt`, scaffold it immediately from [manhwa-rules-template.md](./references/manhwa-rules-template.md) before reading chapters.

---

## Step 1 — Stitch Before Reading (Mandatory)

Never inspect or crop raw page files individually. Stitch the entire chapter into one continuous vertical canvas first:

```bash
python3 ~/.gemini/config/skills/reader-perspective/scripts/stitch_and_slice.py \
  "<raw_chapter_dir>" "<work_dir>" --slice-height 5000 --overlap 1000 --sheet-cols 6 --sheet-slice-w 560
```

This produces:
- `<work_dir>/stitched.png` — single continuous vertical canvas.
- `<work_dir>/seams.json` — exact Y-coordinates of every raw page boundary.
- `<work_dir>/slices/slice_001.jpg`, ... — full-res overlapping viewing strips with left/right Y-coordinate rulers (100px ticks, 500px labels) and red dashed `SEAM` markers.
- `<work_dir>/read_sheets/sheet_001.jpg`, ... — **6-slice reading contact sheets** (~560px wide per slice, cutting image tokens by >70% vs opening 20+ individual slices).

**Token-Efficient Reading Rule**:
- Read EVERY `<work_dir>/read_sheets/sheet_*.jpg` in order with `read_file` before deciding crops (zoom into an individual `slices/slice_XXX.jpg` only when inspecting tiny text or an ambiguous seam).
- For multi-chapter production, delegate **chapter reading + `crops.json` / `plan.json` drafting** to fresh subagents (1–2 chapters per subagent) so heavy slice contact sheets never accumulate inside the coordinator conversation. Pay special attention across red `SEAM` lines — many reveals and tall bodies cross from page `N` into page `N+1`.

---

## Step 2 — Human-Eye Panel Framing Decision Tree

For each visual beat seen in the slices, choose ONE intentional presentation mode:

| Mode | When a Human Reader Uses It | Framing & Motion Spec |
|---|---|---|
| `standard` | Distinct single panel or cleanly separated action/reaction beat | Tight crop around pure artwork (`h/w <= 2.2`, zero internal white gutters); full-view fit inside `(1710, 966)` on `1920x1080`; gentle Ken Burns `1.00 -> 1.04`. |
| `split_beat` | Vertically stacked panels separated by a white gutter (`>= 40px`), OR an extra-tall artwork exceeding `h/w > 2.2` | **NEVER bundle gutter-separated panels into one PNG.** Split at white gutters or natural visual/narrative beat boundaries (top / mid / bottom) so every PNG has `h/w <= 2.2` (renders `>= 440px` wide on 1080p fit) with **zero chopped faces, eyes, or speech text**. |
| `tall_full` | Single unbroken vertical illustration within `h/w <= 2.2` | Display 100% fitted inside `(1710, 966)` with gentle Ken Burns `1.00 -> 1.04`. **PERMANENTLY BANNED: zoomed vertical scrolling (`pan_down` / `pan_up`) and extreme toothpick strips (`h/w > 2.2`).** |
| `rotate_ccw` / `rotate_cw` | Sideways-drawn webtoon spreads, wide battlefields, panoramic scenery, or wide action clashes that read naturally as horizontal `16:9` | Rotate `90° CCW` (`rotate_ccw`) or `90° CW` (`rotate_cw`) so gravity/sky/characters sit right-side up. **NEVER** rotate upright character portraits sideways. |
| `hero_zoom` | High-impact MC, Male Lead, Female Lead, or standout expression/figure showcase | Frame tightly on the character/figure for maximum emotional weight while keeping **eyes, chins, faces, and top of heads 100% unclipped**. |
| `impact_full_bleed` | Tier-3 action climax or a genuinely wide battle/crowd panel where blurred sidebars would kill the punch | Rotate sideways art upright first, then fit **edge-to-edge `1920x1080`, no sidebars**; keep faces, heads, and SFX text unclipped; static or `1.00 -> 1.02` only. Cap **1–2 per chapter** so it stays a punch, not a default. |
| `shorts_full` | Vertical Shorts (`1080x1920`) | **ONE** full-screen `1080x1920` panel at a time, static `scale = 1.00`, ZERO top/bottom split double-panels, ZERO cut faces/eyes/chins. |

> **Horizontal Rotation Check (`rotate_ccw` / `rotate_cw`)**: Actively look for spreads artists drew sideways to fit mobile vertical scrolling — rotating them back to horizontal fills `1920x1080` cinematically instead of shrinking into a thin vertical strip. Pick `rotate_ccw` (`90° CCW`) vs `rotate_cw` (`90° CW`) by checking **gravity, horizon/sky-on-top, character heads/feet, and SFX/text orientation** so the panel is never upside-down. **NEVER** rotate an upright character portrait sideways.

### Crop Manifest Schema (`crops.json`)

Record planned crops in `<work_dir>/crops.json` before extracting final images so `panel-continuity-check` can audit them:

```json
{
  "chapter": "ch001",
  "stitched_path": "<work_dir>/stitched.png",
  "panels": [
    {
      "id": "p001",
      "y1": 120,
      "y2": 1480,
      "x1": 0,
      "x2": 1080,
      "mode": "tall_full",
      "impact_tier": 2,
      "beat": "Female Lead sniper silhouette reveal with rifle",
      "flashback": false
    }
  ]
}
```

---

## Step 3 — Pure Art Center Panels, Ultra-Clean Cropping & Floating UI Overlays

1. **No Standalone Void Bubbles**: Speech or thought bubbles floating on a blank white/black void outside drawn art are **NOT** art panels. Narrate their dialogue/meaning over the relevant art panel instead. (Bubbles drawn *inside* real artwork are acceptable.)
2. **Ultra-Clean Cropping Mastery (`extract_clean_panels.py`)**:
   - Use [`extract_clean_panels.py`](./scripts/extract_clean_panels.py) to extract **1 clean RGB PNG per panel** (ZERO `_soft.jpg` / `_shadow.png` custom plates — see [native-blender-vse-guide.md](./references/native-blender-vse-guide.md)).
   - Strip all white/black filler slabs, scanlation credit banners/logos/URLs, and solid `>= 3px` edge slivers (**Stage 1**).
   - Strip white outer webtoon margins flanking protruding black nameplates or centered bubbles (**Stage 2**).
   - Strip L-shaped rectangular single-side white gutter notches (`>= 12px` tall, flat vertical outer white width, sharp drop inside drawn border) caused by corner speech bubbles or chapter captions (**Stage 3**), while keeping slanted diagonal manga borders intact (`std >= 0.06 * w`).
   - Only pass `keep_white_bg: true` on genuine artistic white-background panels (e.g., high-contrast silhouettes).
3. **Floating UI Windows** (System Status, ChatGPT boxes, Red Emergency Alerts, Radio Comms):
   - Extract each UI box **100% intact** (all 4 borders and rounded corners unclipped, transparent exterior corners via flood-fill, zero attached background art/hair).
   - **Crop the UI box OUT of `pXXX.png`** so the viewer never sees it duplicated both inside the panel and floating beside it.
   - Float in left/right margins (`ch5`/`ch6`) at readable size without covering character faces, strictly synced to the exact panel/narration beat (never lingering into the next panel).

---

## Step 4 — Hero Figure Breakout / Panel Pop-Out (`_popout.png` / `_popout.webp`)

When a **Tier-2 or Tier-3 Hero Panel** (MC, Male Lead, Female Lead, or iconic figure showcase) has a striking pose whose limbs, clothing, or weapon get cut off by the panel border (e.g., knees/boots cut at bottom edge, outstretched armored hand, sniper rifle barrel extending past frame):

- Generate **ONLY** the missing foreground anatomy/equipment extension overhanging the panel border as a transparent `.png` or `.webp` placed on `ch4` (in front of the `pXXX.png` panel on `ch3`, whose shadow comes from a native `COMPOSITOR` modifier — no `_shadow.png` file).
- **NEVER** generate or extend background scenery.
- Cap at **1–3 pop-outs per chapter** so the 3D breakout effect stays special.
- Follow the full prompt blueprint, matting, VSE compositing, and anatomy QA steps in [breakout-popout-guide.md](./references/breakout-popout-guide.md).

---

## Step 5 — Mandatory Companion Skill Pipeline

Never proceed straight from cropping to final MP4 render. Execute these four skills in order:

1. **`panel-hygiene-check`** — Verify zero pure-white/black slabs, zero edge slivers (`>= 3px`), zero white-gutter overhangs, zero scanlation watermarks, and clean transparent alpha on all UI overlays & pop-outs.
2. **`panel-continuity-check`** — Audit `crops.json` + `stitched.png` + `seams.json` + contact sheet to ensure zero split seams, zero sliced continuous tall artworks, and zero skipped story beats.
3. **`impact-fx-sfx-director`** — Score each panel's Impact Tier (`0–3`), assign real studio SFX locked to exact cut-in frames (`offset_f = 0`), and plan restrained, subject-masked FX/motion within anti-annoyance caps.
4. **`anti-slop-manhwa`** — Final merciless pre-edit / pre-render QA gate across visuals, narration, audio, Shorts/thumbnails, and workflow discipline.
