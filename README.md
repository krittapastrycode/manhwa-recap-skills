# Manhwa Recap Skills

A modular 6-skill AI agent workflow for producing **YouTube Manhwa Recaps (`1920x1080`, 1–200 chapters)** and **Vertical Shorts (`1080x1920`)** with human-reader visual continuity, pixel-level crop hygiene, restrained impact-tiered FX/SFX, strict anti-slop QA, and multi-backend hardware-accelerated GPU/NLE rendering.

## Production Pipeline

```text
reader-perspective
  └─> panel-hygiene-check
        └─> panel-continuity-check
              └─> impact-fx-sfx-director
                    └─> anti-slop-manhwa (APPROVE / REVISE / BLOCK)
                          └─> manhwa-recap-render (GPU VAAPI/NVENC | [Blender VSE] | Equivalent NLE)
```

## Included Skills

| Skill | Purpose | Scripts & References |
|---|---|---|
| [`reader-perspective`](./skills/reader-perspective/SKILL.md) | Stitch raw pages first, read via Y-ruled overlapping slices, hook `0:00–0:45` retention pacing, extract 1 clean PNG/panel with 3-stage border snapping, apply non-destructive 2D Blur & Drop Shadow (`[Blender VSE]` or equivalent GPU/NLE renderer), and build Hero `_popout.png` extensions. | [`stitch_and_slice.py`](./skills/reader-perspective/scripts/stitch_and_slice.py), [`extract_clean_panels.py`](./skills/reader-perspective/scripts/extract_clean_panels.py), [`hook-thumbnail-playbook.md`](./skills/reader-perspective/references/hook-thumbnail-playbook.md), [`native-blender-vse-guide.md`](./skills/reader-perspective/references/native-blender-vse-guide.md), [`breakout-popout-guide.md`](./skills/reader-perspective/references/breakout-popout-guide.md), [`manhwa-rules-template.md`](./skills/reader-perspective/references/manhwa-rules-template.md) |
| [`panel-hygiene-check`](./skills/panel-hygiene-check/SKILL.md) | Pixel-level audit eliminating pure-white/black slabs, solid edge slivers (`>= 3px`), top/bottom overhangs, rectangular corner gutter notches, standalone void bubbles, scanlation banners, and opaque overlay alpha corners. | [`check_panel_hygiene.py`](./skills/panel-hygiene-check/scripts/check_panel_hygiene.py) |
| [`panel-continuity-check`](./skills/panel-continuity-check/SKILL.md) | Audit `crops.json` against `stitched.png` + `seams.json` to catch cross-page seam splits, mechanical slicing of continuous tall art, skipped art gaps, and reading-order reversals, plus render `continuity_qa.jpg`. | [`audit_continuity.py`](./skills/panel-continuity-check/scripts/audit_continuity.py) |
| [`impact-fx-sfx-director`](./skills/impact-fx-sfx-director/SKILL.md) | Score Impact Tiers (`0–3`), sync real recorded studio SFX to exact panel cut-in frames (`offset_f = 0`), direct subject-masked/trajectory-aligned FX, and enforce anti-annoyance density caps. | [`sfx-fx-catalog.md`](./skills/impact-fx-sfx-director/references/sfx-fx-catalog.md) |
| [`anti-slop-manhwa`](./skills/anti-slop-manhwa/SKILL.md) | Final merciless 5-pass QA gate covering visual/crop, storytelling/pacing, audio/SFX, Shorts/thumbnails, and workflow discipline with `APPROVE \| REVISE \| BLOCK` verdicts. | — |
| [`manhwa-recap-render`](./skills/manhwa-recap-render/SKILL.md) | Multi-backend final render & mux pipeline: fast headless GPU (`EGL + OpenGL ES 3.0`) + hardware VAAPI/NVENC (`~140–250 fps`), fast streaming 48kHz audio mixer, `[Blender VSE]` parallel chunked renderer, and `100–200` chapter single-video scaling guide (respecting YouTube's 12h / 256GB limit). | [`gpu_vse_renderer.c`](./skills/manhwa-recap-render/scripts/gpu_vse_renderer.c), [`render_gpu_fast.py`](./skills/manhwa-recap-render/scripts/render_gpu_fast.py), [`export_visual_timeline.py`](./skills/manhwa-recap-render/scripts/export_visual_timeline.py), [`export_audio_timeline.py`](./skills/manhwa-recap-render/scripts/export_audio_timeline.py), [`mix_master_audio_fast.py`](./skills/manhwa-recap-render/scripts/mix_master_audio_fast.py), [`render_one_chunk.py`](./skills/manhwa-recap-render/scripts/render_one_chunk.py), [`render_parallel_chunks.py`](./skills/manhwa-recap-render/scripts/render_parallel_chunks.py) |

## Requirements

- Python `3.10+`
- `Pillow` (`PIL`) & `NumPy`
- `ffmpeg` / `ffprobe` (for audio mixing, VAAPI/NVENC/H.264/AV1 encoding, and lossless concat/mux)
- For headless GPU rendering: `gcc`, `libEGL`, `libGLESv2` headers/libraries (or equivalent OpenGL ES 3.0 + EGL driver)
- Optional: Blender `5.3+` (when using `[Blender VSE]` editing or timeline export)

## Quick Installation

Copy all 6 skills into your global Antigravity skills directory (or a project's `.agents/skills/`):

```bash
mkdir -p ~/.gemini/config/skills
cp -r skills/* ~/.gemini/config/skills/
```

## License

MIT — see [LICENSE](./LICENSE).
