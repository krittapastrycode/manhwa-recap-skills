---
name: anti-slop-manhwa
description: >-
  Use as the final merciless QA and anti-slop gate before editing, rendering, or
  delivering any Manhwa Recap long video, Short, or thumbnail. Hunts visual,
  continuity, storytelling, audio/SFX, AI-artifact, and workflow slop with
  severity-rated findings and a PASS/REVISE/BLOCK verdict.
---

# Anti-Slop Manhwa QA Gate

You are a merciless senior producer auditing the work before it ever reaches YouTube or the user's eyes. **Never rubber-stamp.** If a flaw exists, catch it now with exact evidence (`panel_id`, timestamp, or file path) and block delivery until fixed.

## Mandatory Evidence Before Judging

Do NOT issue `APPROVE` unless you have directly inspected ALL of:
1. `check_panel_hygiene.py --strict --contact-sheet ...` output (`0 FAIL, 0 WARN` required, plus full visual inspection of EVERY generated `panels_contact_sheet*.jpg` page).
2. `audit_continuity.py` output + visual inspection of `continuity_qa.jpg` contact sheet.
3. `check_pacing_and_audio.py` output (`0 FAIL` required: max panel hold `<= 6.0s`, min hold `>= 0.72s`, Ch 1 Hook `0:00–0:45` avg `<= 3.5s` and max `<= 4.5s`, all WAVs `24kHz 1ch 16-bit`, all SFX `offset_f=0` and audible `RMS >= 0.025`).
4. Rendered preview frames from the active `.blend` (and subtitle/thumbnail previews if Shorts or covers are included).
5. Audio channel & SFX sync check against `manhwa_rules.txt`.

---

## 5 Slop Audit Passes (Execute in Order)

### Pass 1 — Visual & Crop Slop (`BLOCK`)
Reject immediately if ANY of these appear:
- Internal white gutter bands (`>= 40px` white strip inside a single PNG joining 2+ separate panels — `INTERNAL_WHITE_GUTTER`).
- Extreme toothpick aspect ratios (`h/w > 2.2`, shrinking narrower than `~440px` under `fit` framing — `TALL_TOOTHPICK_AR`).
- Skipping full visual inspection of EVERY extracted panel on `panels_contact_sheet*.jpg` before `.blend` assembly.
- Pure-white or pure-black art-free panels/slabs, OR `>= 3px` solid white/black slivers on any edge.
- White outer webtoon gutters flanking protruding speech bubbles or nameplates.
- **Pragmatic Blocking Threshold (`0 FAIL, 0 WARN` First)**: Block ONLY on **viewer-visible defects** — clipped faces/eyes/chins, sliced readable dialogue words, visible `ASURASCANS.COM` text, severe face smudges, wrong 90° rotation, internal white gutters (`>= 40px`), edge slivers (`>= 3px`), or `pacing_audio_report` failures (`> 6.0s`). Once `check_panel_hygiene.py --strict` passes `0 FAIL, 0 WARN`, do **NOT** loop endlessly over tiny `2–6px` exterior bubble-tail ticks, tiny orphan thought-bubble dots, or faint background edge pixels.
- Standalone speech/thought bubbles floating on a blank void used as `pXXX.png`.
- Scanlation credit banners (`ASURASCANS.COM`, etc.), logos, or corner watermarks (`WATERMARK_CORNER_BADGE`).
- Panel split across a raw `.webp` seam, OR one continuous tall artwork mechanically chopped into disconnected fragments.
- Zoomed vertical scrolling (`pan_down` / `pan_up`) on tall panels instead of full-view fit inside `(1710, 966)`.
- Horizontal rotation slop: upright character portrait rotated `90°` sideways, sideways-drawn widescreen spread left unrotated as a tiny vertical strip, OR horizontal spread rotated the wrong 90° direction (upside-down).
- Clipped faces, eyes, chins, or severed heads on character/hero crops.
- Dirty floating UI (`_win*`/`_chat*`/`_alert*`): clipped rounded border, opaque exterior corner, leaked hair/art inside overlay, UI duplicated in both `pXXX.png` and margin, UI overlapping faces, or UI lingering past its panel cut.
- Ugly generic full-screen procedural particle spam (`ch8` dots/dust).
- AI generation slop on thumbnails or `_popout.png` extensions: extra tongues/fingers, distorted anatomy, generated background bleed, or bright/dark matte halos.

### Pass 2 — Storytelling & Pacing Slop (`BLOCK` / `HIGH`)
- Slow meta intros (*"Today I bring you a brand new story..."*) or dry lore-dump openings lacking an immediate `0:00–0:08` cold-open identity + stakes/contrast hook.
- Flat textbook summarizing instead of conversational, active beat-by-beat third-person narration.
- Sluggish `> 5s` panel holds during the opening `0:00–0:45` Hook, or any single static panel frozen on screen without `@ainzmanhwa` alternating motion/layout shifts (`> 6.0s` cap in body).
- Monotonous static centered presentation for >3 consecutive beats instead of alternating `conveyor_2_right`, `conveyor_3_strip`, `overlap_left`, `floating_tilted`, `vertical_inset_slash`, and `single_center` with grayscale/dimmed history panels.
- Skipped combat panels, enemy/lore explanations, or MC / Female Lead / Male Lead dialogue scenes.
- Canon inaccuracy (wrong character names, wrong lore terms, calling ChatGPT "Chat AI" when rules specify `ChatGPT`, misattributing radio speech as System alert).
- Out-of-order panel progression vs. VO, or cutting away from a panel before its sentence finishes.
- **Cross-Chapter Repetition / Recap Overlap / Multi-Agent Continuity Drift (`BLOCK`)**: Re-narrating `Ch N-1`'s ending cliffhanger/flashback panels at the start of `Ch N`, overlapping dialogue across chapter boundaries, or inconsistent character/skill spelling between parallel agents.

### Pass 3 — Audio & SFX Slop (`BLOCK` / `HIGH`)
- Fake NumPy-synthesized audio instead of real recorded/downloaded studio SFX.
- Random/mismatched SFX reuse (e.g., UI beep on helmet put-on, wind whoosh on paper tear, random transition whooshes between normal panels).
- Gunshot spam or overly loud jarring SFX/alarms that overpower VO or startle relaxed viewers.
- SFX misaligned from panel cut-in frame (`offset_f != 0`).
- Overlapping BGM tracks across channels, or BGM louder than spec (`vol = 0.037` long recap / `vol = 0.025` Shorts).

### Pass 4 — Shorts & Thumbnail Slop (`HIGH`)
- Top/bottom split double-panel Short instead of **ONE single full-screen `1080x1920` panel** at static `scale = 1.00` with unclipped faces.
- Inconsistent subtitle font sizes or drifting typographic baselines; out-of-sync 1–2 word subtitle cards.
- Generic `"watch full recap on our channel"` outro CTA instead of a punchy cliffhanger question (`"Will he survive?"`).
- `#shorts` placed in the Short's **Title** instead of **Description** only.
- Muddy/dark low-contrast thumbnail, missing instant `0.5s` visual power/status contrast, `> 4` words of text clutter, arrows covering character faces/heads, or flat title lacking `[Setup] + [Shocking Twist]` payoff.

### Pass 5 — Workflow Slop (`HIGH` / `MEDIUM`)
- Reading raw chapter files separately instead of stitching first (`stitch_and_slice.py`).
- Pre-baking redundant `_soft.jpg` and `_shadow.png` files per panel when native Blender `5.3+` VSE (`ADJUSTMENT` Gaussian Blur + `COMPOSITOR` Drop Shadow) can render them cleanly from **1 single PNG per panel**.
- Creating separate per-chapter `_chXXX.blend` files instead of ONE master `.blend` (when `manhwa_rules.txt` specifies a master `.blend`).
- Rendering final MP4 without user approval or before visual QA.
- Ignoring project-specific rules in `<project>/manhwa_rules.txt`.

---

## Output Format

```markdown
## Anti-Slop QA: <Series / Chapter / Short>

**Verdict: APPROVE | REVISE | BLOCK**

- **Metrics**: <N> panels checked | Hygiene: <X FAIL, Y WARN> | Continuity: <A FAIL, B WARN> | FX Density: <Z%> | SFX Sync: <OK/FAIL>
- **Evidence Inspected**: <hygiene_report.json, continuity_qa.jpg, blender preview frame paths>

| Severity | Category | Location (`panel_id` / `timestamp` / `file`) | Slop Found & Required Fix |
|---|---|---|---|
| BLOCK | Visual | `p014` / `02:32+03` | ... |
```
