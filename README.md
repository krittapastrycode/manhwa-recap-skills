# Manhwa Recap Skills

A modular 5-skill AI agent workflow for producing **YouTube Manhwa Recaps (`1920x1080`)** and **Vertical Shorts (`1080x1920`)** with human-reader visual continuity, pixel-level crop hygiene, restrained impact-tiered FX/SFX, and strict anti-slop QA.

## Production Pipeline

```text
reader-perspective
  └─> panel-hygiene-check
        └─> panel-continuity-check
              └─> impact-fx-sfx-director
                    └─> anti-slop-manhwa (APPROVE / REVISE / BLOCK)
```

## Included Skills

| Skill | Purpose | Scripts & References |
|---|---|---|
| [`reader-perspective`](./skills/reader-perspective/SKILL.md) | Stitch raw pages first, read via Y-ruled overlapping slices, hook `0:00–0:45` retention pacing, extract 1 clean PNG/panel with 3-stage border snapping, use native Blender `5.3+` VSE Blur & Compositor Drop Shadow, and build Hero `_popout.png` extensions. | [`stitch_and_slice.py`](./skills/reader-perspective/scripts/stitch_and_slice.py), [`extract_clean_panels.py`](./skills/reader-perspective/scripts/extract_clean_panels.py), [`hook-thumbnail-playbook.md`](./skills/reader-perspective/references/hook-thumbnail-playbook.md), [`native-blender-vse-guide.md`](./skills/reader-perspective/references/native-blender-vse-guide.md), [`breakout-popout-guide.md`](./skills/reader-perspective/references/breakout-popout-guide.md), [`manhwa-rules-template.md`](./skills/reader-perspective/references/manhwa-rules-template.md) |
| [`panel-hygiene-check`](./skills/panel-hygiene-check/SKILL.md) | Pixel-level audit eliminating pure-white/black slabs, solid edge slivers (`>= 3px`), top/bottom overhangs, rectangular corner gutter notches, standalone void bubbles, scanlation banners, and opaque overlay alpha corners. | [`check_panel_hygiene.py`](./skills/panel-hygiene-check/scripts/check_panel_hygiene.py) |
| [`panel-continuity-check`](./skills/panel-continuity-check/SKILL.md) | Audit `crops.json` against `stitched.png` + `seams.json` to catch cross-page seam splits, mechanical slicing of continuous tall art, skipped art gaps, and reading-order reversals, plus render `continuity_qa.jpg`. | [`audit_continuity.py`](./skills/panel-continuity-check/scripts/audit_continuity.py) |
| [`impact-fx-sfx-director`](./skills/impact-fx-sfx-director/SKILL.md) | Score Impact Tiers (`0–3`), sync real recorded studio SFX to exact panel cut-in frames (`offset_f = 0`), direct subject-masked/trajectory-aligned FX, and enforce anti-annoyance density caps. | [`sfx-fx-catalog.md`](./skills/impact-fx-sfx-director/references/sfx-fx-catalog.md) |
| [`anti-slop-manhwa`](./skills/anti-slop-manhwa/SKILL.md) | Final merciless 5-pass QA gate covering visual/crop, storytelling/pacing, audio/SFX, Shorts/thumbnails, and workflow discipline with `APPROVE \| REVISE \| BLOCK` verdicts. | — |

## Requirements

- Python `3.10+`
- `Pillow` (`PIL`)
- `NumPy`

## Quick Installation

Copy all 5 skills into your global Antigravity skills directory (or a project's `.agents/skills/`):

```bash
mkdir -p ~/.gemini/config/skills
cp -r skills/* ~/.gemini/config/skills/
```

## License

MIT — see [LICENSE](./LICENSE).
