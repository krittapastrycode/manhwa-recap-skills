#!/usr/bin/env python3
"""[Blender VSE] Parallel resumable chunked renderer + lossless ffmpeg concat & audio mux."""

import argparse
import concurrent.futures
import pathlib
import subprocess
import threading
import time


def ffprobe_duration(fp: pathlib.Path) -> float | None:
    if not fp.is_file() or fp.stat().st_size < 1000:
        return None
    try:
        out = subprocess.check_output(
            [
                "ffprobe", "-v", "error",
                "-show_entries", "format=duration",
                "-of", "default=noprint_wrappers=1:nokey=1",
                str(fp),
            ],
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        return float(out)
    except Exception:
        return None


def probe_blend_frames_fps(blend_path: pathlib.Path) -> tuple[int, int]:
    out = subprocess.check_output(
        [
            "flatpak", "run", "org.blender.Blender", "--background", "--python-exit-code", "1",
            str(blend_path), "--python-expr",
            "import bpy; sc=bpy.context.scene; print(f'BLEND_META:{sc.frame_end}:{sc.render.fps}')",
        ],
        text=True,
    )
    for line in out.splitlines():
        if line.startswith("BLEND_META:"):
            _, fe, fps = line.split(":")
            return int(fe), int(fps)
    raise RuntimeError(f"Could not read frame_end/fps from {blend_path}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=pathlib.Path, required=True)
    ap.add_argument("--audio", type=pathlib.Path, default=None)
    ap.add_argument("--chunk-dir", type=pathlib.Path, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--worker-script", type=pathlib.Path, default=pathlib.Path(__file__).resolve().with_name("render_one_chunk.py"))
    ap.add_argument("--chunks", type=int, default=60)
    ap.add_argument("--workers", type=int, default=6)
    ap.add_argument("--threads", type=int, default=3)
    ap.add_argument("--total-frames", type=int, default=None)
    ap.add_argument("--fps", type=int, default=None)
    args = ap.parse_args()

    assert args.blend.is_file(), f"Missing {args.blend}"
    args.chunk_dir.mkdir(parents=True, exist_ok=True)

    if args.total_frames is None or args.fps is None:
        fe, fps_det = probe_blend_frames_fps(args.blend)
        total = args.total_frames or fe
        fps = args.fps or fps_det
    else:
        total, fps = args.total_frames, args.fps

    n = args.chunks
    step = (total + n - 1) // n
    ranges = []
    cur = 1
    for i in range(n):
        nxt = min(total, cur + step - 1) if i < n - 1 else total
        ranges.append((i + 1, cur, nxt))
        cur = nxt + 1

    todo = []
    done_count = 0
    for idx, f1, f2 in ranges:
        out_p = args.chunk_dir / f"chunk_{idx:03d}.mp4"
        dur = ffprobe_duration(out_p)
        exp = (f2 - f1 + 1) / float(fps)
        if dur is not None and abs(dur - exp) <= 0.25:
            done_count += 1
        else:
            if out_p.exists():
                out_p.unlink()
            todo.append((idx, f1, f2, out_p))

    print(
        f"PARALLEL_RENDER INIT: total={total}f, chunks={n}, already_done={done_count}, "
        f"todo={len(todo)}, workers={args.workers}x{args.threads}t",
        flush=True,
    )
    t_start = time.monotonic()
    lock = threading.Lock()
    completed_this_run = 0
    frames_rendered_this_run = 0

    def run_chunk(item):
        nonlocal done_count, completed_this_run, frames_rendered_this_run
        idx, f1, f2, out_p = item
        t0 = time.monotonic()
        cmd = [
            "nice", "-n", "5",
            "flatpak", "run", "org.blender.Blender",
            "--background", "--python-exit-code", "1",
            "--python", str(args.worker_script),
            "--",
            "--blend", str(args.blend),
            "--start", str(f1),
            "--end", str(f2),
            "--out", str(out_p),
            "--threads", str(args.threads),
        ]
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(
                f"chunk_{idx:03d} [{f1}..{f2}] failed rc={res.returncode}:\n{res.stdout[-500:]}\n{res.stderr[-500:]}"
            )
        dt = time.monotonic() - t0
        n_f = f2 - f1 + 1
        with lock:
            done_count += 1
            completed_this_run += 1
            frames_rendered_this_run += n_f
            wall = time.monotonic() - t_start
            agg_fps = frames_rendered_this_run / max(0.01, wall)
            rem_chunks = len(todo) - completed_this_run
            rem_frames = sum(r[2] - r[1] + 1 for r in todo[completed_this_run:])
            eta_min = (rem_frames / max(0.01, agg_fps)) / 60.0 if completed_this_run else 0.0
            print(
                f"[{done_count:02d}/{n}] chunk_{idx:03d} [{f1}..{f2}] finished in {dt:.1f}s ({n_f/dt:.2f} fps/worker) "
                f"| agg={agg_fps:.2f} fps | remaining={rem_chunks} chunks (~{eta_min:.1f}m)",
                flush=True,
            )

    if todo:
        with concurrent.futures.ThreadPoolExecutor(max_workers=args.workers) as ex:
            futs = [ex.submit(run_chunk, it) for it in todo]
            for f in concurrent.futures.as_completed(futs):
                f.result()

    concat_txt = args.chunk_dir / "chunks_list.txt"
    with concat_txt.open("w", encoding="utf-8") as fh:
        for idx, _, _ in ranges:
            fh.write(f"file '{args.chunk_dir / f'chunk_{idx:03d}.mp4'}'\n")

    tmp_mp4 = args.out.with_name(args.out.stem + ".muxing.mp4")
    if tmp_mp4.exists():
        tmp_mp4.unlink()
    mux_cmd = ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt)]
    if args.audio is not None:
        mux_cmd += ["-i", str(args.audio), "-c:v", "copy", "-c:a", "copy"]
    else:
        mux_cmd += ["-c:v", "copy", "-an"]
    mux_cmd += ["-movflags", "+faststart", str(tmp_mp4)]
    subprocess.run(mux_cmd, check=True)
    tmp_mp4.replace(args.out)
    dur = ffprobe_duration(args.out)
    print(
        f"FINAL_MP4_OK: {args.out} size={args.out.stat().st_size} bytes "
        f"({args.out.stat().st_size/1e9:.2f} GB) dur={dur:.2f}s",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
