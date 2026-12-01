#!/usr/bin/env python3
"""[Blender VSE -> JSON] Extract exact sound strip timeline + animated volume F-curves into JSON."""

import argparse
import json
import pathlib
import re
import sys

import bpy

STRIP_RE = re.compile(r'(?:strips|sequences)(?:_all)?\["((?:[^"\\]|\\.)*)"\]')


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=pathlib.Path, default=None, help="Optional .blend path if not opened on CLI")
    ap.add_argument("--out", type=pathlib.Path, required=True, help="Output audio_timeline.json path")
    args = ap.parse_args(argv)

    if args.blend is not None:
        bpy.ops.wm.open_mainfile(filepath=str(args.blend))

    sc = bpy.context.scene
    sed = sc.sequence_editor
    seqs_all = getattr(sed, "strips_all", None) or sed.sequences_all

    vol_fcurves = {}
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
            for fc in fcurves:
                if fc.data_path.endswith(".volume"):
                    m = STRIP_RE.search(fc.data_path)
                    if m:
                        vol_fcurves[m.group(1).replace('\\"', '"')] = fc

    strips = []
    for s in seqs_all:
        if s.type != "SOUND" or getattr(s, "mute", False) or not s.sound:
            continue
        abs_p = str(pathlib.Path(bpy.path.abspath(s.sound.filepath)).resolve())
        fs = int(round(s.frame_final_start))
        fe = int(round(s.frame_final_end))
        if fe <= fs:
            continue
        off = int(round(getattr(s, "frame_offset_start", 0)))
        item = {
            "name": s.name,
            "channel": int(s.channel),
            "path": abs_p,
            "frame_start": fs,
            "frame_end": fe,
            "offset_start_f": off,
            "volume": float(s.volume),
        }
        if s.name in vol_fcurves:
            fc = vol_fcurves[s.name]
            item["vol_per_frame"] = [float(fc.evaluate(f)) for f in range(fs, fe)]
        strips.append(item)

    strips.sort(key=lambda x: (x["frame_start"], x["channel"]))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(
        json.dumps({"fps": int(sc.render.fps), "frame_end": int(sc.frame_end), "strips": strips}),
        encoding="utf-8",
    )
    print(
        f"EXPORTED_AUDIO_TIMELINE: strips={len(strips)}, "
        f"animated_vol={sum(1 for x in strips if 'vol_per_frame' in x)}, "
        f"frame_end={sc.frame_end} -> {args.out}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
