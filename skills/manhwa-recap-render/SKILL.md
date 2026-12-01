---
name: manhwa-recap-render
description: >-
  Use when rendering long-form Manhwa Recaps (5–12 hours, 1–200 chapters) or
  Shorts into final MP4 video and AAC audio. Supports any 2D compositor or NLE
  backend (recommended headless GPU OpenGL ES + VAAPI/NVENC, FFmpeg, or
  [Blender VSE] parallel chunked rendering) that reproduces the exact 2D card
  layout, blur backdrop, drop shadows, monochrome history, FX, and audio sync.
---

# Manhwa Recap Multi-Backend Render & 100–200 Chapter Architecture

This skill decouples **editorial timeline planning** from the **rendering engine**. Any 2D compositor, GPU pipeline, or NLE (`GPU OpenGL + VAAPI/NVENC`, `FFmpeg`, `[Blender VSE]`, DaVinci Resolve, etc.) is valid as long as the rendered frames preserve the exact visual standard (`1920x1080 @ 25fps`, `1 clean PNG/panel`, blurred dimmer mirror backdrop, `VSE_AinzCard` / `VSE_InactiveMono` drop shadows & monochrome history cards, additive FX, and calibrated VO/SFX/BGM sync).

---

## 1. Choosing a Render Backend

| Backend | Speed (1080p25) | Power / Thermal | Best For |
|---|---|---|---|
| **Backend 1 (Recommended): Headless GPU + Hardware VAAPI/NVENC** (`gpu_vse_renderer.c` + `render_gpu_fast.py`) | **~140–250 fps** (~30–40m for a 5h video) | Low CPU load, laptop-safe | All long videos (1–200 chapters), single-pass visual parity with `.blend` timelines |
| **Backend 2 (`[Blender VSE]`): Parallel Chunked Render** (`render_one_chunk.py` + `render_parallel_chunks.py`) | **~3–5 fps** aggregate (`6 workers × 3 threads`) | High CPU (`~1500%`), plug in AC adapter | When rendering directly inside Blender `5.3+` VSE without GPU shader export, or spot-rebuilding custom compositor effects |

*(Audio should ALWAYS be mixed in Python streaming NumPy + FFmpeg via `mix_master_audio_fast.py` (~60–90s for 5 hours) rather than `[Blender VSE]` `bpy.ops.sound.mixdown` which can stall on large strip counts.)*

---

## 2. Backend 1 — Headless GPU (EGL + OpenGL ES 3.0) + Hardware Encode

### Step 2A — Export Visual & Audio Timelines (`[Blender VSE -> JSON]`, or generate JSON directly)

```bash
# 1. Visual timeline JSON (if authoring timeline in [Blender VSE])
flatpak run org.blender.Blender --background --python-exit-code 1 \
  "<master.blend>" \
  --python ~/.gemini/config/skills/manhwa-recap-render/scripts/export_visual_timeline.py \
  -- --out "<work_dir>/visual_timeline.json"

# 2. Audio timeline JSON + fast 48kHz stereo master AAC mix
flatpak run org.blender.Blender --background --python-exit-code 1 \
  "<master.blend>" \
  --python ~/.gemini/config/skills/manhwa-recap-render/scripts/export_audio_timeline.py \
  -- --out "<work_dir>/audio_timeline.json"

python3 ~/.gemini/config/skills/manhwa-recap-render/scripts/mix_master_audio_fast.py \
  --timeline "<work_dir>/audio_timeline.json" \
  --out "<work_dir>/master_audio.aac"
```

### Step 2B — Pre-Render Visual Parity QA (Mandatory on First Run)

Before encoding hours of chunks, extract 2–3 reference frames (or inspect target timestamps) with `--test-frames`:

```bash
python3 ~/.gemini/config/skills/manhwa-recap-render/scripts/render_gpu_fast.py \
  --timeline "<work_dir>/visual_timeline.json" \
  --out "<project_dir>/final.mp4" \
  --test-frames "200,500,1500" \
  --test-dir "<work_dir>/qa_frames"
```

Verify card scale, offset, drop shadow spread, `VSE_InactiveMono` grayscale luminance, and `GAUSSIAN_BLUR` BG dimming match reference expectations (`MAE <= 5/255`).

### Step 2C — Full Resumable Chunked GPU Render + Lossless Mux

```bash
python3 ~/.gemini/config/skills/manhwa-recap-render/scripts/render_gpu_fast.py \
  --timeline "<work_dir>/visual_timeline.json" \
  --audio "<work_dir>/master_audio.aac" \
  --out "<project_dir>/final.mp4" \
  --chunk-dir "<work_dir>/render_chunks_gpu" \
  --chunks 30 --codec auto --qp 24
```

- Automatically compiles `gpu_vse_renderer.c` -> `libgpu_vse.so` (`gcc -O3 -shared -fPIC ... -lEGL -lGLESv2 -lm`).
- Probes hardware encoders (`--codec auto`: `av1_vaapi` -> `h264_vaapi` -> `h264_nvenc` -> `libx264` -> `libopenh264`).
- Resumable: every finished `chunk_XXX.mp4` is `ffprobe`-verified (`±0.25s`) and skipped on restart; concats all chunks + muxes `master_audio.aac` with `-c:v copy -c:a copy -movflags +faststart`.

---

## 3. Backend 2 — `[Blender VSE]` Parallel Chunked Render

Use only when intentionally rendering through `[Blender VSE]`:

1. `render_one_chunk.py` opens the `.blend` per chunk `[start..end]`, strips out-of-window visual strips & `SOUND` strips, and prunes out-of-window F-curves in Blender `5.3+` Layered Actions (`act.layers[*].strips[*].channelbags[*].fcurves`) to eliminate depsgraph overhead.
2. `render_parallel_chunks.py` runs N parallel Blender workers (`nice -n 5`, default `6 workers × 3 threads` on 16 cores; drop to `4 × 3` on laptop battery/thermal limits) into resumable `.tmp.mp4` -> `chunk_XXX.mp4`, then losslessly concats + muxes `master_audio.aac`:

```bash
python3 ~/.gemini/config/skills/manhwa-recap-render/scripts/render_parallel_chunks.py \
  --blend "<master.blend>" \
  --audio "<work_dir>/master_audio.aac" \
  --chunk-dir "<work_dir>/render_chunks" \
  --out "<project_dir>/final.mp4" \
  --chunks 60 --workers 6 --threads 3
```

---

## 4. Architecture for 100–200 Chapter Single-Video Recaps

Never put 100–200 chapters into a single `.blend` (`80,000+` strips slows `[Blender VSE]` to a crawl) and never cram 100–200 chapters into a single AI chat context:

1. **One Main Chat per Series + Persistent Disk State**:
   - Store state on disk (`series_bible.json`, per-chapter `chXXX/crops.json`, `chXXX/plan.json`, `chXXX/vo.wav`).
   - Run production in batches of **10–20 chapters** using fresh subagents (`1–2 chapters` per subagent) so heavy contact sheets never bloat the coordinator context.
2. **Per-Chapter / Per-Arc Render -> Lossless Concat**:
   - Build & inspect either per-chapter JSON/MP4s (`ch001.mp4 .. ch200.mp4`) or 10–20 chapter Arcs, plus a single continuous gap-free `master_audio.aac` (or seamless per-chapter audio with matching frame counts).
   - Concatenate all chapter MP4s + mux `master_audio.aac` in under 1 minute with `ffmpeg -f concat -safe 0 -i list.txt -i master_audio.aac -c:v copy -c:a copy -movflags +faststart final.mp4`.
3. **YouTube Single-Upload Ceiling Warning**:
   - YouTube caps a single video at **12 hours** and **256 GB**.
   - At typical pacing (~5.2 min/chapter), 12 hours holds roughly **~130 chapters**. If targeting **150–200 chapters** in a single upload, pace scripts tighter (~3.5–4.2 min/chapter) or verify total duration stays strictly under `11:55:00`.
