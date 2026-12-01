#!/usr/bin/env python3
"""[Blender VSE] Render one pruned frame range [start..end] from a large Blender VSE master file (video-only H264)."""

import argparse
import os
import pathlib
import re
import subprocess
import sys
import time

import bpy

STRIP_RE = re.compile(r'(?:strips|sequences)(?:_all)?\["((?:[^"\\]|\\.)*)"\]')


def ffprobe_duration(fp: pathlib.Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(fp),
        ],
        text=True,
    ).strip()
    return float(out)


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=pathlib.Path, required=True)
    ap.add_argument("--start", type=int, required=True)
    ap.add_argument("--end", type=int, required=True)
    ap.add_argument("--out", type=pathlib.Path, required=True)
    ap.add_argument("--threads", type=int, default=4)
    args = ap.parse_args(argv)

    t0 = time.monotonic()
    bpy.ops.wm.open_mainfile(filepath=str(args.blend))
    sc = bpy.context.scene
    sed = sc.sequence_editor
    seqs = getattr(sed, "strips", None) or sed.sequences
    seqs_all = getattr(sed, "strips_all", None) or sed.sequences_all

    f1, f2 = int(args.start), int(args.end)
    pad = 30
    w1, w2 = f1 - pad, f2 + pad

    total_strips = len(seqs_all)
    # 1. Determine overlapping visual strips + transitive effect inputs
    keep = set()
    for s in seqs_all:
        if s.type == "SOUND":
            continue
        st = int(round(s.frame_final_start))
        en = int(round(s.frame_final_end))
        if en >= w1 and st <= w2:
            keep.add(s)

    changed = True
    while changed:
        changed = False
        for s in list(keep):
            for attr in ("input_1", "input_2", "input_3"):
                inp = getattr(s, attr, None)
                if inp is not None and inp not in keep:
                    keep.add(inp)
                    changed = True

    # 2. Remove sound strips and out-of-window visual strips (effects first so no dangling refs)
    to_remove = [s for s in list(seqs_all) if s not in keep]
    effects_rm = [s for s in to_remove if getattr(s, "input_1", None) is not None]
    others_rm = [s for s in to_remove if getattr(s, "input_1", None) is None]
    for s in effects_rm + others_rm:
        try:
            seqs.remove(s)
        except Exception:
            pass

    kept_names = {s.name for s in (getattr(sed, "strips_all", None) or sed.sequences_all)}

    # 3. Prune Blender 5.3 layered Action F-curves (or flat fcurves) for removed strips
    total_fcurves = 0
    kept_fcurves = 0
    ad = sc.animation_data
    act = ad.action if ad else None
    if act is not None:
        bags = []
        if hasattr(act, "layers"):
            for layer in act.layers:
                for st in layer.strips:
                    for cb in getattr(st, "channelbags", []):
                        bags.append(cb.fcurves)
        elif hasattr(act, "fcurves"):
            bags.append(act.fcurves)

        for fcurves in bags:
            total_fcurves += len(fcurves)
            rm_fc = []
            for fc in list(fcurves):
                m = STRIP_RE.search(fc.data_path)
                if m:
                    sname = m.group(1).replace('\\"', '"')
                    if sname not in kept_names:
                        rm_fc.append(fc)
            for fc in rm_fc:
                fcurves.remove(fc)
            kept_fcurves += len(fcurves)

    # 4. Configure video-only H264 MP4 output
    sc.frame_start = f1
    sc.frame_end = f2
    sc.render.threads_mode = "FIXED"
    sc.render.threads = int(args.threads)
    sc.render.image_settings.media_type = "VIDEO"
    sc.render.image_settings.file_format = "FFMPEG"
    sc.render.ffmpeg.format = "MPEG4"
    sc.render.ffmpeg.codec = "H264"
    sc.render.ffmpeg.constant_rate_factor = "MEDIUM"
    sc.render.ffmpeg.ffmpeg_preset = "GOOD"
    sc.render.ffmpeg.gopsize = 25
    sc.render.ffmpeg.audio_codec = "NONE"

    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp_out = args.out.with_name(args.out.stem + ".tmp" + args.out.suffix)
    if tmp_out.exists():
        tmp_out.unlink()
    sc.render.filepath = str(tmp_out)

    print(
        f"CHUNK_PRUNE [{f1}..{f2}] ({f2 - f1 + 1}f): "
        f"KEPT_STRIPS={len(kept_names)}/{total_strips}, KEPT_FCURVES={kept_fcurves}/{total_fcurves}"
    )

    t_ren = time.monotonic()
    bpy.ops.render.render(animation=True)
    elapsed_ren = time.monotonic() - t_ren
    elapsed_tot = time.monotonic() - t0

    assert tmp_out.is_file() and tmp_out.stat().st_size > 1000, f"Missing/empty {tmp_out}"
    dur = ffprobe_duration(tmp_out)
    exp_dur = (f2 - f1 + 1) / float(sc.render.fps)
    assert abs(dur - exp_dur) <= 0.25, f"Duration mismatch: got {dur:.3f}s, expected {exp_dur:.3f}s"
    os.replace(tmp_out, args.out)
    fps_eff = (f2 - f1 + 1) / max(0.01, elapsed_ren)
    print(f"CHUNK_DONE [{f1}..{f2}]: render={elapsed_ren:.2f}s total={elapsed_tot:.2f}s ({fps_eff:.2f} fps) dur={dur:.2f}s -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
