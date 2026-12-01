#!/usr/bin/env python3
"""[Blender VSE -> JSON] Export visual strip timeline + keyframes from a Blender VSE .blend."""

import argparse
import collections
import json
import pathlib
import re
import sys

import bpy

STRIP_RE = re.compile(r'(?:strips|sequences)(?:_all)?\["((?:[^"\\]|\\.)*)"\]')
TRACKED_PROPS = {
    "transform.scale_x": "scale_x",
    "transform.scale_y": "scale_y",
    "transform.offset_x": "offset_x",
    "transform.offset_y": "offset_y",
    "transform.rotation": "rotation",
    "blend_alpha": "blend_alpha",
}


def serialize_fcurve(fc):
    """Convert a Blender F-curve into compact exact keyframes (sampling BEZIER segments per frame)."""
    kps = list(fc.keyframe_points)
    if not kps:
        return []
    out = []
    n = len(kps)
    for i, kp in enumerate(kps):
        fx = float(kp.co[0])
        vy = float(kp.co[1])
        interp = str(kp.interpolation)
        easing = str(kp.easing)
        if i < n - 1 and interp not in ("LINEAR", "CONSTANT", "CUBIC"):
            x0 = int(round(fx))
            x1 = int(round(kps[i + 1].co[0]))
            out.append([fx, vy, "LINEAR", "AUTO"])
            for f in range(x0 + 1, x1):
                out.append([float(f), float(fc.evaluate(float(f))), "LINEAR", "AUTO"])
        else:
            out.append([fx, vy, interp, easing])
    return out


def collect_fcurves(scene):
    """Collect F-curves keyed by (strip_name, short_prop) supporting Blender 5.3 Layered Actions."""
    out = collections.defaultdict(dict)
    ad = scene.animation_data
    act = ad.action if ad else None
    if act is None:
        return out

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
            m = STRIP_RE.search(fc.data_path)
            if not m:
                continue
            sname = m.group(1).replace('\\"', '"')
            prop_full = fc.data_path.split("].", 1)[-1]
            short = TRACKED_PROPS.get(prop_full)
            if short:
                out[sname][short] = serialize_fcurve(fc)
    return out


def get_tf(strip):
    t = getattr(strip, "transform", None)
    if t is None:
        return [1.0, 1.0, 0.0, 0.0, 0.0]
    return [
        float(t.scale_x),
        float(t.scale_y),
        float(t.offset_x),
        float(t.offset_y),
        float(t.rotation),
    ]


def resolve_images(strip):
    if strip.type != "IMAGE":
        return []
    base = bpy.path.abspath(strip.directory)
    return [str((pathlib.Path(base) / el.filename).resolve()) for el in strip.elements]


def main() -> int:
    argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--blend", type=pathlib.Path, default=None, help="Optional .blend path if not opened on CLI")
    ap.add_argument("--out", type=pathlib.Path, required=True, help="Output visual_timeline.json path")
    args = ap.parse_args(argv)

    if args.blend is not None:
        bpy.ops.wm.open_mainfile(filepath=str(args.blend))

    sc = bpy.context.scene
    sed = sc.sequence_editor
    seqs_all = list(getattr(sed, "strips_all", None) or sed.sequences_all)
    fcurve_map = collect_fcurves(sc)

    consumed = set()
    for s in seqs_all:
        if s.type == "SOUND" or getattr(s, "mute", False):
            continue
        inp = getattr(s, "input_1", None)
        if inp is not None:
            consumed.add(inp.name)

    strips_out = []
    missing_paths = set()
    img_cache_seen = set()

    for s in seqs_all:
        if s.type == "SOUND" or getattr(s, "mute", False):
            continue
        if s.name in consumed:
            continue
        fs = int(round(s.frame_final_start))
        fe = int(round(s.frame_final_end))
        if fe <= fs:
            continue

        if s.type == "GAUSSIAN_BLUR":
            inp = getattr(s, "input_1", None)
            if inp is None or getattr(inp, "mute", False):
                continue
            imgs = resolve_images(inp)
            tf = get_tf(inp)
            raw_start = int(round(inp.frame_start))
            mult = float(inp.color_multiply) * float(s.color_multiply)
            inp_anim = fcurve_map.get(inp.name, {})
        elif s.type == "IMAGE":
            imgs = resolve_images(s)
            tf = get_tf(s)
            raw_start = int(round(s.frame_start))
            mult = float(s.color_multiply)
            inp_anim = {}
        else:
            raise RuntimeError(f"Unsupported visual strip type: {s.type} ({s.name})")

        for p in imgs:
            if p not in img_cache_seen:
                img_cache_seen.add(p)
                if not pathlib.Path(p).is_file():
                    missing_paths.add(p)

        mods = []
        for m in s.modifiers:
            if not getattr(m, "mute", False) and m.type == "COMPOSITOR" and m.node_group:
                mods.append(m.node_group.name)

        anim = dict(fcurve_map.get(s.name, {}))
        for k, v in inp_anim.items():
            if k not in anim:
                anim[k] = v

        item = {
            "name": s.name,
            "type": s.type,
            "channel": int(s.channel),
            "start": fs,
            "end": fe,
            "raw_start": raw_start,
            "offset_start": int(round(getattr(s, "frame_offset_start", 0))),
            "blend": str(s.blend_type),
            "alpha": float(s.blend_alpha),
            "mult": mult,
            "sat": float(s.color_saturation),
            "tf": tf,
            "mods": mods,
            "images": imgs,
            "anim": anim,
        }
        if s.type == "GAUSSIAN_BLUR":
            item["blur"] = [float(s.size_x), float(s.size_y)]
        strips_out.append(item)

    strips_out.sort(key=lambda x: (x["start"], x["channel"]))
    payload = {
        "width": int(sc.render.resolution_x),
        "height": int(sc.render.resolution_y),
        "fps": int(sc.render.fps),
        "frame_start": int(sc.frame_start),
        "frame_end": int(sc.frame_end),
        "strips": strips_out,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")

    print(
        f"EXPORTED_VISUAL_TIMELINE: strips={len(strips_out)}, consumed={len(consumed)}, "
        f"unique_imgs={len(img_cache_seen)}, missing_imgs={len(missing_paths)}, "
        f"frame_end={sc.frame_end} -> {args.out}"
    )
    if missing_paths:
        print("MISSING_SAMPLE:", list(missing_paths)[:10], file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
