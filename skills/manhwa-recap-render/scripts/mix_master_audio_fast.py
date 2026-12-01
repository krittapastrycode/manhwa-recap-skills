#!/usr/bin/env python3
"""Fast sample-exact 48kHz stereo streaming audio mixer -> AAC."""

import argparse
import collections
import json
import pathlib
import subprocess
import time
import wave

import numpy as np

SR = 48000


def decode_ffmpeg_f32(path: str) -> np.ndarray:
    raw = subprocess.check_output(
        ["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "2", "-ar", str(SR), "pipe:1"],
    )
    return np.frombuffer(raw, dtype=np.float32).reshape(-1, 2)


def load_audio_48k_stereo(path: str, cache: dict[str, np.ndarray], cacheable: bool) -> np.ndarray:
    if path in cache:
        return cache[path]
    if path.lower().endswith(".wav"):
        try:
            with wave.open(path, "rb") as wf:
                if wf.getcomptype() == "NONE" and wf.getsampwidth() == 2:
                    sr_in = wf.getframerate()
                    n_ch = wf.getnchannels()
                    raw = wf.readframes(wf.getnframes())
                    data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
                    data = data.reshape(-1, n_ch)
                    if n_ch == 1:
                        data = np.repeat(data, 2, axis=1)
                    elif n_ch > 2:
                        data = data[:, :2]
                    if sr_in != SR and data.shape[0] > 1:
                        n_out = max(1, int(round(data.shape[0] * SR / sr_in)))
                        idx = np.linspace(0.0, data.shape[0] - 1, n_out, dtype=np.float64)
                        lo = np.floor(idx).astype(np.int64)
                        hi = np.minimum(lo + 1, data.shape[0] - 1)
                        frac = (idx - lo).astype(np.float32)[:, None]
                        data = data[lo] * (1.0 - frac) + data[hi] * frac
                    if cacheable:
                        cache[path] = data
                    return data
        except Exception:
            pass
    data = decode_ffmpeg_f32(path)
    if cacheable:
        cache[path] = data
    return data


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--timeline", type=pathlib.Path, required=True, help="audio_timeline.json path")
    ap.add_argument("--out", type=pathlib.Path, required=True, help="Output .aac path")
    ap.add_argument("--bitrate", type=str, default="192k")
    args = ap.parse_args()

    t0 = time.monotonic()
    tl = json.loads(args.timeline.read_text(encoding="utf-8"))
    fps = float(tl["fps"])
    frame_end = int(tl["frame_end"])
    strips = tl["strips"]

    counts = collections.Counter(s["path"] for s in strips)
    reused = {p for p, c in counts.items() if c > 1}
    cache: dict[str, np.ndarray] = {}
    for p in sorted(reused):
        load_audio_48k_stereo(p, cache, cacheable=True)
    print(f"PREDECODED_REUSED: {len(cache)} files in {time.monotonic() - t0:.2f}s (total strips={len(strips)})", flush=True)

    spf = SR / fps
    total_samples = int(round(frame_end * spf))
    block_samples = 480000

    events = []
    for s in strips:
        s_start = max(0, int(round((s["frame_start"] - 1) * spf)))
        s_end = min(total_samples, int(round((s["frame_end"] - 1) * spf)))
        if s_end <= s_start:
            continue
        src_off = max(0, int(round(s["offset_start_f"] * spf)))
        events.append((s_start, s_end, src_off, s["path"], float(s["volume"]), s.get("vol_per_frame")))

    events.sort(key=lambda x: x[0])

    args.out.parent.mkdir(parents=True, exist_ok=True)
    tmp_aac = args.out.with_name(args.out.stem + ".tmp" + args.out.suffix)
    if tmp_aac.exists():
        tmp_aac.unlink()

    proc = subprocess.Popen(
        [
            "ffmpeg", "-y", "-v", "error",
            "-f", "s16le", "-ar", str(SR), "-ac", "2", "-i", "pipe:0",
            "-c:a", "aac", "-b:a", args.bitrate, str(tmp_aac),
        ],
        stdin=subprocess.PIPE,
    )

    active = []
    ev_i = 0
    n_ev = len(events)
    for b0 in range(0, total_samples, block_samples):
        b1 = min(total_samples, b0 + block_samples)
        while ev_i < n_ev and events[ev_i][0] < b1:
            active.append(events[ev_i])
            ev_i += 1
        active = [ev for ev in active if ev[1] > b0]

        mix = np.zeros((b1 - b0, 2), dtype=np.float32)
        for s_start, s_end, src_off, path, vol, vpf in active:
            ov0 = max(b0, s_start)
            ov1 = min(b1, s_end)
            if ov1 <= ov0:
                continue
            src = load_audio_48k_stereo(path, cache, cacheable=(path in reused))
            src_i0 = src_off + (ov0 - s_start)
            if src_i0 >= src.shape[0]:
                continue
            avail = min(ov1 - ov0, src.shape[0] - src_i0)
            seg = src[src_i0 : src_i0 + avail]
            if vpf:
                f_idx = np.clip(((ov0 - s_start + np.arange(avail)) / spf).astype(np.int64), 0, len(vpf) - 1)
                gains = np.asarray(vpf, dtype=np.float32)[f_idx][:, None]
                mix[ov0 - b0 : ov0 - b0 + avail] += seg * gains
            else:
                mix[ov0 - b0 : ov0 - b0 + avail] += seg * vol

        np.clip(mix, -1.0, 1.0, out=mix)
        pcm = (mix * 32767.0).astype("<i2")
        proc.stdin.write(pcm.tobytes())

    proc.stdin.close()
    rc = proc.wait()
    assert rc == 0 and tmp_aac.is_file() and tmp_aac.stat().st_size > 1_000_000, f"ffmpeg failed rc={rc}"
    tmp_aac.replace(args.out)
    print(f"MIX_DONE in {time.monotonic() - t0:.2f}s -> {args.out} ({args.out.stat().st_size/1e6:.2f} MB)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
