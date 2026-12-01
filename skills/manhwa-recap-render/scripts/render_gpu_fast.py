#!/usr/bin/env python3
"""Headless GPU (EGL + OpenGL ES 3.0) + hardware VAAPI/NVENC resumable renderer for Manhwa Recaps."""

import argparse
import bisect
import collections
import concurrent.futures
import ctypes
import json
import os
import pathlib
import subprocess
import sys
import time

import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None

BLEND_MAP = {"REPLACE": 0, "ALPHA_OVER": 1, "ADD": 2}
DEFAULT_VAAPI_DEV = "/dev/dri/renderD128"


def ensure_shared_lib(work_dir: pathlib.Path) -> ctypes.CDLL:
    c_path = pathlib.Path(__file__).resolve().with_name("gpu_vse_renderer.c")
    if not c_path.is_file():
        c_path = work_dir / "gpu_vse_renderer.c"
    so_path = c_path.with_name("libgpu_vse.so")
    if (not so_path.is_file()) or (c_path.stat().st_mtime > so_path.stat().st_mtime):
        subprocess.run(
            ["gcc", "-O3", "-shared", "-fPIC", str(c_path), "-o", str(so_path), "-lEGL", "-lGLESv2", "-lm"],
            check=True,
        )
    lib = ctypes.CDLL(str(so_path))
    lib.gpu_init.argtypes = [ctypes.c_int, ctypes.c_int]
    lib.gpu_init.restype = ctypes.c_int
    lib.gpu_renderer_name.argtypes = []
    lib.gpu_renderer_name.restype = ctypes.c_char_p
    lib.gpu_upload_tex.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
    lib.gpu_upload_tex.restype = ctypes.c_uint32
    lib.gpu_delete_tex.argtypes = [ctypes.c_uint32]
    lib.gpu_delete_tex.restype = None
    lib.gpu_begin_frame.argtypes = []
    lib.gpu_begin_frame.restype = None
    lib.gpu_draw_strip.argtypes = [
        ctypes.c_uint32, ctypes.c_int, ctypes.c_int,
        ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_float, ctypes.c_int, ctypes.c_int,
    ]
    lib.gpu_draw_strip.restype = None
    lib.gpu_draw_bg_blur.argtypes = [
        ctypes.c_uint32, ctypes.c_int, ctypes.c_int,
        ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float,
        ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_float, ctypes.c_int,
    ]
    lib.gpu_draw_bg_blur.restype = None
    lib.gpu_read_nv12.argtypes = [ctypes.c_void_p]
    lib.gpu_read_nv12.restype = None
    lib.gpu_read_rgba.argtypes = [ctypes.c_void_p]
    lib.gpu_read_rgba.restype = None
    lib.gpu_shutdown.argtypes = []
    lib.gpu_shutdown.restype = None
    return lib


def probe_encoder(requested: str, vaapi_dev: str) -> str:
    if requested != "auto":
        return requested
    if pathlib.Path(vaapi_dev).exists():
        for cand in ("av1_vaapi", "h264_vaapi"):
            r = subprocess.run(
                [
                    "ffmpeg", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=black:s=256x256:d=0.1:r=25",
                    "-vaapi_device", vaapi_dev, "-vf", "format=nv12,hwupload",
                    "-c:v", cand, "-f", "null", "-",
                ],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            if r.returncode == 0:
                return cand
    out = subprocess.check_output(["ffmpeg", "-hide_banner", "-encoders"], text=True, stderr=subprocess.DEVNULL)
    for cand in ("h264_nvenc", "libx264", "libopenh264"):
        if cand in out:
            return cand
    raise RuntimeError("No usable video encoder found in ffmpeg")


def ffprobe_duration(fp: pathlib.Path) -> float | None:
    if not fp.is_file() or fp.stat().st_size < 1000:
        return None
    try:
        out = subprocess.check_output(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(fp)],
            text=True, stderr=subprocess.DEVNULL,
        ).strip()
        return float(out)
    except Exception:
        return None


def eval_curve(kps: list, frame: int) -> float:
    if len(kps) == 1 or frame <= kps[0][0]:
        return float(kps[0][1])
    if frame >= kps[-1][0]:
        return float(kps[-1][1])
    # Binary search rightmost keyframe <= frame
    lo, hi = 0, len(kps) - 1
    while lo + 1 < hi:
        mid = (lo + hi) >> 1
        if kps[mid][0] <= frame:
            lo = mid
        else:
            hi = mid
    x0, y0, interp, easing = kps[lo]
    x1, y1, _, _ = kps[lo + 1]
    if x1 <= x0 or interp == "CONSTANT":
        return float(y0)
    t = (frame - x0) / (x1 - x0)
    if interp == "CUBIC":
        if easing == "EASE_OUT":
            t = 1.0 - (1.0 - t) ** 3
        elif easing == "EASE_IN":
            t = t ** 3
        elif easing == "EASE_IN_OUT":
            t = 4.0 * t * t * t if t < 0.5 else 1.0 - ((-2.0 * t + 2.0) ** 3) * 0.5
    return float(y0 + (y1 - y0) * t)


def load_image_rgba(path_str: str):
    with Image.open(path_str) as im:
        if im.mode != "RGBA":
            im = im.convert("RGBA")
        w, h = im.size
        return im.tobytes(), w, h


class TextureManager:
    def __init__(self, lib: ctypes.CDLL, max_tex: int = 72):
        self.lib = lib
        self.max_tex = max_tex
        self.cache: collections.OrderedDict[str, tuple[int, int, int]] = collections.OrderedDict()
        self.pool = concurrent.futures.ThreadPoolExecutor(max_workers=2)
        self.pending: dict[str, concurrent.futures.Future] = {}

    def prefetch(self, path_str: str):
        if path_str in self.cache or path_str in self.pending:
            return
        if len(self.pending) > 64:
            return
        self.pending[path_str] = self.pool.submit(load_image_rgba, path_str)

    def get(self, path_str: str) -> tuple[int, int, int]:
        hit = self.cache.get(path_str)
        if hit is not None:
            self.cache.move_to_end(path_str)
            return hit
        fut = self.pending.pop(path_str, None)
        if fut is not None:
            raw, w, h = fut.result()
        else:
            raw, w, h = load_image_rgba(path_str)
        tex = int(self.lib.gpu_upload_tex(ctypes.c_char_p(raw), w, h))
        while len(self.cache) >= self.max_tex:
            _, (old_tex, _, _) = self.cache.popitem(last=False)
            self.lib.gpu_delete_tex(old_tex)
        self.cache[path_str] = (tex, w, h)
        return tex, w, h

    def close(self):
        self.pool.shutdown(wait=False)
        for _, (tex, _, _) in list(self.cache.items()):
            self.lib.gpu_delete_tex(tex)
        self.cache.clear()


def mod_mode_for(strip: dict) -> int:
    mods = strip.get("mods") or []
    if "VSE_InactiveMono" in mods:
        return 2
    if "VSE_AinzCard" in mods:
        return 1
    return 0


def render_frame_gpu(lib: ctypes.CDLL, tex_mgr: TextureManager, active_strips: list[dict], frame: int):
    lib.gpu_begin_frame()
    for s in active_strips:
        imgs = s["images"]
        if not imgs:
            continue
        if len(imgs) == 1:
            img_path = imgs[0]
        else:
            idx = frame - s["raw_start"]
            if idx < 0:
                idx = 0
            elif idx >= len(imgs):
                idx = len(imgs) - 1
            img_path = imgs[idx]

        anim = s["anim"]
        sx0, sy0, ox0, oy0, r0 = s["tf"]
        sx = eval_curve(anim["scale_x"], frame) if "scale_x" in anim else sx0
        sy = eval_curve(anim["scale_y"], frame) if "scale_y" in anim else sy0
        ox = eval_curve(anim["offset_x"], frame) if "offset_x" in anim else ox0
        oy = eval_curve(anim["offset_y"], frame) if "offset_y" in anim else oy0
        rot = eval_curve(anim["rotation"], frame) if "rotation" in anim else r0
        alpha = eval_curve(anim["blend_alpha"], frame) if "blend_alpha" in anim else s["alpha"]
        if alpha <= 0.0005:
            continue

        tex, iw, ih = tex_mgr.get(img_path)
        bmode = BLEND_MAP.get(s["blend"], 1)
        mult = s["mult"]
        if s["type"] == "GAUSSIAN_BLUR":
            bx, by = s["blur"]
            lib.gpu_draw_bg_blur(tex, iw, ih, sx, sy, ox, oy, rot, alpha, mult, bx, by, bmode)
        else:
            lib.gpu_draw_strip(tex, iw, ih, sx, sy, ox, oy, rot, alpha, mult, bmode, mod_mode_for(s))


def make_ffmpeg_cmd(codec: str, vaapi_dev: str, w: int, h: int, fps: int, qp: int, out_path: pathlib.Path) -> list[str]:
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-f", "rawvideo", "-pix_fmt", "nv12", "-s", f"{w}x{h}", "-r", str(fps),
        "-color_range", "tv", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
        "-i", "pipe:0",
    ]
    if codec.endswith("_vaapi"):
        cmd += ["-vaapi_device", vaapi_dev, "-vf", "hwupload", "-c:v", codec, "-qp", str(qp), "-g", str(fps * 2)]
    elif codec == "h264_nvenc":
        cmd += ["-c:v", "h264_nvenc", "-preset", "p4", "-cq", str(qp), "-g", str(fps * 2)]
    elif codec == "libx264":
        cmd += ["-c:v", "libx264", "-preset", "medium", "-crf", str(qp), "-pix_fmt", "yuv420p", "-g", str(fps * 2)]
    elif codec == "libopenh264":
        cmd += ["-c:v", "libopenh264", "-b:v", "6M", "-pix_fmt", "yuv420p", "-g", str(fps * 2)]
    else:
        raise ValueError(f"Unsupported codec: {codec}")
    cmd += ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", str(out_path)]
    return cmd


def render_range_to_mp4(
    lib: ctypes.CDLL, tex_mgr: TextureManager, strips_sorted: list[dict], starts: list[int],
    w: int, h: int, fps: int, f1: int, f2: int, out_path: pathlib.Path,
    codec: str, vaapi_dev: str, qp: int, log_prefix: str = ""
) -> float:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = out_path.with_name(out_path.stem + ".tmp" + out_path.suffix)
    if tmp_out.exists():
        tmp_out.unlink()

    cmd = make_ffmpeg_cmd(codec, vaapi_dev, w, h, fps, qp, tmp_out)
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    nv12_buf = np.empty(((w * h * 3) // 2,), dtype=np.uint8)
    nv12_ptr = nv12_buf.ctypes.data

    # Initialize sweep-line state at f1
    idx = bisect.bisect_right(starts, f1)
    active = [s for s in strips_sorted[:idx] if s["end"] > f1]
    n_total = len(strips_sorted)
    prefetch_ptr = idx

    t0 = time.monotonic()
    n_frames = f2 - f1 + 1
    try:
        for step_i, f in enumerate(range(f1, f2 + 1)):
            while idx < n_total and strips_sorted[idx]["start"] <= f:
                if strips_sorted[idx]["end"] > f:
                    active.append(strips_sorted[idx])
                idx += 1
            active = [s for s in active if s["end"] > f]
            active.sort(key=lambda s: s["channel"])

            # Prefetch upcoming 24 strips asynchronously
            while prefetch_ptr < min(n_total, idx + 24):
                for im in strips_sorted[prefetch_ptr]["images"][:2]:
                    tex_mgr.prefetch(im)
                prefetch_ptr += 1

            render_frame_gpu(lib, tex_mgr, active, f)
            lib.gpu_read_nv12(nv12_ptr)
            proc.stdin.write(memoryview(nv12_buf))

            if (step_i + 1) % 2500 == 0:
                dt = time.monotonic() - t0
                print(f"{log_prefix}  frame {f}/{f2} ({step_i+1}/{n_frames}, {(step_i+1)/dt:.1f} fps)", flush=True)

        proc.stdin.close()
        rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg exited with code {rc} on {tmp_out}")
    except Exception:
        if proc.stdin and not proc.stdin.closed:
            proc.stdin.close()
        proc.kill()
        proc.wait()
        raise

    dur = ffprobe_duration(tmp_out)
    exp = n_frames / float(fps)
    if dur is None or abs(dur - exp) > 0.25:
        raise RuntimeError(f"Duration check failed for {tmp_out}: got {dur}, expected {exp:.2f}s")
    os.replace(tmp_out, out_path)
    return n_frames / max(0.01, time.monotonic() - t0)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeline", type=pathlib.Path, required=True)
    ap.add_argument("--audio", type=pathlib.Path, default=None)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--chunk-dir", type=pathlib.Path, default=None)
    ap.add_argument("--chunks", type=int, default=30)
    ap.add_argument("--codec", type=str, default="auto")
    ap.add_argument("--vaapi-device", type=str, default=DEFAULT_VAAPI_DEV)
    ap.add_argument("--qp", type=int, default=24)
    ap.add_argument("--test-frames", type=str, default=None)
    ap.add_argument("--test-dir", type=pathlib.Path, default=None)
    ap.add_argument("--range", type=str, default=None, help="Single frame range start:end -> --out")
    args = ap.parse_args()

    tl = json.loads(args.timeline.read_text(encoding="utf-8"))
    w, h, fps = int(tl["width"]), int(tl["height"]), int(tl["fps"])
    total_frames = int(tl["frame_end"])
    strips = tl["strips"]
    strips.sort(key=lambda s: (s["start"], s["channel"]))
    starts = [s["start"] for s in strips]

    lib = ensure_shared_lib(args.timeline.parent)
    if not lib.gpu_init(w, h):
        raise RuntimeError("gpu_init failed")
    ren_name = lib.gpu_renderer_name().decode("utf-8", errors="replace")
    print(f"GPU_RENDERER: {ren_name}", flush=True)
    if "llvmpipe" in ren_name.lower() or "softpipe" in ren_name.lower():
        raise RuntimeError(f"Refusing software rasterizer: {ren_name}")

    tex_mgr = TextureManager(lib, max_tex=72)
    try:
        if args.test_frames:
            out_dir = args.test_dir or args.out.parent
            out_dir.mkdir(parents=True, exist_ok=True)
            rgba = np.empty((h, w, 4), dtype=np.uint8)
            for tok in args.test_frames.split(","):
                f = int(tok.strip())
                active = sorted([s for s in strips if s["start"] <= f < s["end"]], key=lambda s: s["channel"])
                render_frame_gpu(lib, tex_mgr, active, f)
                lib.gpu_read_rgba(rgba.ctypes.data)
                # glReadPixels is bottom-up, flipud -> top-down
                img = Image.fromarray(np.flipud(rgba), mode="RGBA").convert("RGB")
                fp = out_dir / f"gpu_frame_{f:06d}.png"
                img.save(fp)
                print(f"TEST_FRAME_SAVED: {fp}", flush=True)
            return 0

        codec = probe_encoder(args.codec, args.vaapi_device)
        print(f"GPU_ENCODER: codec={codec}, qp={args.qp}, total_frames={total_frames}, fps={fps}", flush=True)

        if args.range:
            s_f1, s_f2 = args.range.split(":")
            f1, f2 = int(s_f1), int(s_f2)
            fps_eff = render_range_to_mp4(
                lib, tex_mgr, strips, starts, w, h, fps, f1, f2, args.out, codec, args.vaapi_device, args.qp
            )
            print(f"RANGE_DONE [{f1}..{f2}] -> {args.out} ({fps_eff:.2f} fps)", flush=True)
            return 0

        chunk_dir = args.chunk_dir or (args.out.parent / "work/render_chunks_gpu")
        chunk_dir.mkdir(parents=True, exist_ok=True)
        n = args.chunks
        step = (total_frames + n - 1) // n
        ranges = []
        cur = 1
        for i in range(n):
            nxt = min(total_frames, cur + step - 1) if i < n - 1 else total_frames
            ranges.append((i + 1, cur, nxt))
            cur = nxt + 1

        done_count = 0
        todo = []
        for idx, f1, f2 in ranges:
            cp = chunk_dir / f"chunk_{idx:03d}.mp4"
            dur = ffprobe_duration(cp)
            exp = (f2 - f1 + 1) / float(fps)
            if dur is not None and abs(dur - exp) <= 0.25:
                done_count += 1
            else:
                if cp.exists():
                    cp.unlink()
                todo.append((idx, f1, f2, cp))

        print(f"GPU_RENDER INIT: chunks={n}, already_done={done_count}, todo={len(todo)}", flush=True)
        t_all = time.monotonic()
        frames_done_run = 0
        total_todo_frames = sum(r[2] - r[1] + 1 for r in todo)

        for idx, f1, f2, cp in todo:
            nf = f2 - f1 + 1
            fps_chunk = render_range_to_mp4(
                lib, tex_mgr, strips, starts, w, h, fps, f1, f2, cp,
                codec, args.vaapi_device, args.qp, log_prefix=f"[chunk {idx:02d}/{n}]",
            )
            done_count += 1
            frames_done_run += nf
            agg_fps = frames_done_run / max(0.01, time.monotonic() - t_all)
            rem_f = total_todo_frames - frames_done_run
            eta_m = (rem_f / max(0.01, agg_fps)) / 60.0
            print(
                f"[{done_count:02d}/{n}] chunk_{idx:03d} [{f1}..{f2}] OK ({fps_chunk:.1f} fps) "
                f"| agg={agg_fps:.1f} fps | eta={eta_m:.1f}m",
                flush=True,
            )

        concat_txt = chunk_dir / "chunks_list.txt"
        with concat_txt.open("w", encoding="utf-8") as fh:
            for idx, _, _ in ranges:
                fh.write(f"file '{chunk_dir / f'chunk_{idx:03d}.mp4'}'\n")

        tmp_mux = args.out.with_name(args.out.stem + ".muxing.mp4")
        if tmp_mux.exists():
            tmp_mux.unlink()
        mux_cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(concat_txt)]
        if args.audio is not None:
            mux_cmd += ["-i", str(args.audio), "-c:v", "copy", "-c:a", "copy"]
        else:
            mux_cmd += ["-c:v", "copy", "-an"]
        mux_cmd += ["-movflags", "+faststart", str(tmp_mux)]
        subprocess.run(mux_cmd, check=True)
        os.replace(tmp_mux, args.out)
        dur = ffprobe_duration(args.out)
        sz = args.out.stat().st_size
        print(f"FINAL_MP4_OK: {args.out} size={sz} ({sz/1e9:.2f} GB) dur={dur:.2f}s", flush=True)
        return 0
    finally:
        tex_mgr.close()
        lib.gpu_shutdown()


if __name__ == "__main__":
    raise SystemExit(main())
