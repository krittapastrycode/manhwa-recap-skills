#!/usr/bin/env python3
"""Automated pacing, VO WAV integrity, and SFX loudness/sync QC gate."""

import argparse
import json
import sys
import wave
from pathlib import Path

import numpy as np

FPS = 25


def inspect_wav(path: Path) -> tuple[dict, str | None]:
    if not path.is_file():
        return {}, f"Missing WAV: {path}"
    with wave.open(str(path), "rb") as w:
        ch = w.getnchannels()
        sw = w.getsampwidth()
        sr = w.getframerate()
        nf = w.getnframes()
        raw = np.frombuffer(w.readframes(nf), dtype=np.int16).astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(raw ** 2))) if len(raw) else 0.0
    frames_25fps = round(nf / sr * FPS)
    return {
        "channels": ch,
        "sampwidth": sw,
        "samplerate": sr,
        "rms": rms,
        "frames_25fps": frames_25fps,
        "dur_s": nf / max(1, sr),
    }, None


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify pacing holds, VO WAV integrity, and SFX loudness/sync.")
    ap.add_argument("--plan", type=Path, required=True)
    ap.add_argument("--vo-manifest", type=Path, required=True)
    ap.add_argument("--vo-dir", type=Path, required=True)
    ap.add_argument("--sfx-dir", type=Path, required=True)
    ap.add_argument("--is-ch1", action="store_true", help="Enforce 0:00-0:45 Cold-Open Hook pacing gate")
    ap.add_argument("--max-hold", type=float, default=6.0)
    ap.add_argument("--min-hold", type=float, default=0.72)
    ap.add_argument("--hook-max-avg", type=float, default=3.5)
    ap.add_argument("--hook-max-single", type=float, default=4.5)
    ap.add_argument("--json-out", type=Path, default=None)
    args = ap.parse_args()

    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    vo_map = json.loads(args.vo_manifest.read_text(encoding="utf-8"))
    beats = plan.get("beats", [])

    fails: list[str] = []
    panel_timings: list[dict] = []
    sfx_checked: dict[str, float] = {}

    cur = 1
    for beat in beats:
        bid = beat["id"]
        if bid not in vo_map:
            fails.append(f"VO manifest missing beat {bid}")
            continue
        vo_f = int(vo_map[bid])
        wav_p = args.vo_dir / f"{bid}.wav"
        info, err = inspect_wav(wav_p)
        if err:
            fails.append(err)
        else:
            if info["samplerate"] != 24000 or info["channels"] != 1 or info["sampwidth"] != 2:
                fails.append(f"VO {bid}.wav format {info['samplerate']}Hz ch={info['channels']} sw={info['sampwidth']} (expected 24kHz 1ch 16-bit)")
            if info["rms"] < 0.04:
                fails.append(f"VO {bid}.wav near-silent RMS={info['rms']:.4f} (<0.04)")
            if info["frames_25fps"] != vo_f:
                fails.append(f"VO {bid}.wav frames={info['frames_25fps']} != manifest {vo_f}")

        # Match build_master_blend.py beat duration & sub-panel distribution
        gap = 6
        beat_dur = vo_f + gap + 2
        b0 = cur
        b1 = cur + beat_dur
        sub_ids = beat.get("panels", [bid])
        n_sub = len(sub_ids)
        pcur = b0
        for pi, pid in enumerate(sub_ids):
            pdur = (b1 - pcur) if (pi == n_sub - 1) else max(1, beat_dur // n_sub)
            dur_s = pdur / FPS
            panel_timings.append({"beat": bid, "panel": pid, "start_f": pcur, "frames": pdur, "sec": round(dur_s, 2)})
            if dur_s > args.max_hold:
                fails.append(f"HOLD_TOO_LONG {pid} (beat {bid}): {dur_s:.2f}s ({pdur}f) > {args.max_hold:.2f}s")
            if dur_s < args.min_hold:
                fails.append(f"HOLD_TOO_SHORT {pid} (beat {bid}): {dur_s:.2f}s ({pdur}f) < {args.min_hold:.2f}s")
            pcur += pdur

        for sx in beat.get("sfx", []):
            fn = sx["fx"]
            p_idx = sx.get("panel", 0)
            off = sx.get("offset_f", 0)
            if off != 0:
                fails.append(f"SFX {fn} on beat {bid} has offset_f={off} (expected 0)")
            if not (0 <= p_idx < n_sub):
                fails.append(f"SFX {fn} on beat {bid} has invalid panel idx={p_idx} (n_sub={n_sub})")
            if fn not in sfx_checked:
                sp = args.sfx_dir / fn
                sinfo, serr = inspect_wav(sp)
                if serr:
                    fails.append(serr)
                    sfx_checked[fn] = 0.0
                else:
                    sfx_checked[fn] = sinfo["rms"]
                    if sinfo["rms"] < 0.025:
                        fails.append(f"SFX {fn} too quiet RMS={sinfo['rms']:.4f} (<0.025)")

        cur = b1

    hook_panels = [p for p in panel_timings if p["start_f"] < 1125]
    hook_avg = (sum(p["sec"] for p in hook_panels) / len(hook_panels)) if hook_panels else 0.0
    hook_max = max((p["sec"] for p in hook_panels), default=0.0)
    if args.is_ch1 and hook_panels:
        if hook_avg > args.hook_max_avg:
            fails.append(f"HOOK_AVG_SLOW: 0-45s avg={hook_avg:.2f}s/panel > {args.hook_max_avg:.2f}s ({len(hook_panels)} panels)")
        for p in hook_panels:
            if p["sec"] > args.hook_max_single:
                fails.append(f"HOOK_HOLD_SLOW {p['panel']}: {p['sec']:.2f}s > {args.hook_max_single:.2f}s")

    max_hold = max((p["sec"] for p in panel_timings), default=0.0)
    min_hold = min((p["sec"] for p in panel_timings), default=0.0)
    report = {
        "total_beats": len(beats),
        "total_panels": len(panel_timings),
        "total_sec": round((cur - 1) / FPS, 2),
        "min_hold_s": min_hold,
        "max_hold_s": max_hold,
        "hook_panels_0_45s": len(hook_panels),
        "hook_avg_s": round(hook_avg, 2),
        "hook_max_s": hook_max,
        "fails": fails,
    }
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(
        f"PACING_AUDIO_QC: beats={len(beats)}, panels={len(panel_timings)}, "
        f"hold={min_hold:.2f}s..{max_hold:.2f}s, hook_0_45s={len(hook_panels)} (avg={hook_avg:.2f}s, max={hook_max:.2f}s), "
        f"FAIL={len(fails)}"
    )
    for f in fails:
        print(f"  [FAIL] {f}")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
