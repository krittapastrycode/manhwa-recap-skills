#!/usr/bin/env python3
"""Extract 1 clean RGB PNG per manhwa panel using 3-stage border snapping (no _soft.jpg / _shadow.png)."""

import argparse
import json
import os
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

Image.MAX_IMAGE_PIXELS = None


def patch_rects(im: Image.Image, x0_crop: int, y0_crop: int, rects: list) -> Image.Image:
    """Inpaint tiny corner scanlation watermarks using blurred surrounding pixels."""
    if not rects:
        return im
    out = im.copy()
    for (rx0_abs, ry0_abs, rx1_abs, ry1_abs) in rects:
        rx0 = max(0, rx0_abs - x0_crop)
        rx1 = min(out.width, rx1_abs - x0_crop)
        ry0 = max(0, ry0_abs - y0_crop)
        ry1 = min(out.height, ry1_abs - y0_crop)
        if ry1 <= ry0 or rx1 <= rx0:
            continue
        pad = 24
        sx0, sy0 = max(0, rx0 - pad), max(0, ry0 - pad)
        sx1, sy1 = min(out.width, rx1 + pad), min(out.height, ry1 + pad)
        ref_rows = []
        if ry0 > 6:
            ref_rows.append(np.asarray(out.crop((rx0, max(0, ry0 - 12), rx1, ry0))).reshape(-1, 3))
        if ry1 + 6 < out.height:
            ref_rows.append(np.asarray(out.crop((rx0, ry1, rx1, min(out.height, ry1 + 12)))).reshape(-1, 3))
        med = (
            np.median(np.vstack(ref_rows), axis=0).astype(np.uint8)
            if ref_rows
            else np.array([15, 15, 20], dtype=np.uint8)
        )
        patch = Image.new("RGB", (rx1 - rx0, ry1 - ry0), tuple(int(c) for c in med))
        out.paste(patch, (rx0, ry0))
        local = out.crop((sx0, sy0, sx1, sy1)).filter(ImageFilter.GaussianBlur(radius=6))
        out.paste(local, (sx0, sy0))
    return out


def trim_uniform_edges(im: Image.Image) -> Image.Image:
    """Stage 1: Strip solid-white or solid-black outer bands from all 4 sides."""
    arr = np.asarray(im.convert("RGB"))
    mean = arr.mean(axis=(1, 2))
    std = arr.std(axis=(1, 2))
    content_y = np.where(~(((mean >= 246.0) & (std <= 8.0)) | ((mean <= 8.0) & (std <= 6.0))))[0]
    y0, y1 = (int(content_y[0]), int(content_y[-1]) + 1) if len(content_y) > 0 else (0, im.height)
    cmean = arr[y0:y1].mean(axis=(0, 2))
    cstd = arr[y0:y1].std(axis=(0, 2))
    content_x = np.where(~(((cmean >= 246.0) & (cstd <= 8.0)) | ((cmean <= 8.0) & (cstd <= 6.0))))[0]
    x0, x1 = (int(content_x[0]), int(content_x[-1]) + 1) if len(content_x) > 0 else (0, im.width)
    return im.crop((x0, y0, x1, y1))


def trim_both_side_overhangs(im: Image.Image) -> Image.Image:
    """Stage 2: Strip top/bottom rows where white gutters flank protruding nameplates or bubbles."""
    arr = np.asarray(im.convert("RGB"))
    h, w, _ = arr.shape
    if h < 16 or w < 32:
        return im
    is_w = (arr[:, :, 0] > 238) & (arr[:, :, 1] > 238) & (arr[:, :, 2] > 238)
    m = max(14, int(w * 0.04))
    left_w = is_w[:, :m].mean(axis=1) > 0.88
    right_w = is_w[:, -m:].mean(axis=1) > 0.88
    row_w = is_w.mean(axis=1)
    overhang = (left_w & right_w) | ((left_w | right_w) & (row_w > 0.78))
    if (~overhang).mean() >= 0.45:
        good = np.where(~overhang)[0]
        if len(good) > 0:
            dy0, dy1 = int(good[0]), int(good[-1]) + 1
            return trim_uniform_edges(im.crop((0, dy0, w, dy1)))
    return im


def _detect_flat_notch_cut(is_w: np.ndarray, from_top: bool, side_left: bool) -> int:
    """Detect rectangular single-side pure-white notch rows (not diagonal manga slopes)."""
    h, w = is_w.shape
    max_n = min(int(h * 0.22), h // 3)
    if max_n < 12 or w < 40:
        return 0
    band_w = max(12, int(w * 0.10))
    widths = []
    n_rows = 0
    for step in range(max_n):
        r = step if from_top else (h - 1 - step)
        row = is_w[r]
        edge = row[:band_w] if side_left else row[-band_w:]
        if float(edge.mean()) < 0.92:
            break
        # Measure contiguous white run from that outer edge
        if side_left:
            non_w = np.where(~row)[0]
            run = int(non_w[0]) if len(non_w) > 0 else w
        else:
            non_w = np.where(~row[::-1])[0]
            run = int(non_w[0]) if len(non_w) > 0 else w
        widths.append(run)
        n_rows += 1

    if n_rows < 12:
        return 0
    w_arr = np.asarray(widths, dtype=np.float32)
    if float(np.std(w_arr)) >= 0.06 * w:
        return 0
    # Verify abrupt transition right after notch rows (< 2% white in next 3 rows on that edge)
    after_indices = [
        (n_rows + k) if from_top else (h - 1 - n_rows - k)
        for k in range(3)
        if 0 <= ((n_rows + k) if from_top else (h - 1 - n_rows - k)) < h
    ]
    if not after_indices:
        return 0
    after_band = np.mean([
        (is_w[idx, :band_w] if side_left else is_w[idx, -band_w:]).mean()
        for idx in after_indices
    ])
    if float(after_band) >= 0.02:
        return 0
    return n_rows


def trim_flat_corner_notches(im: Image.Image) -> Image.Image:
    """Stage 3: Trim L-shaped rectangular single-side white gutter notches at top or bottom."""
    arr = np.asarray(im.convert("RGB"))
    h, w, _ = arr.shape
    is_w = (arr[:, :, 0] > 238) & (arr[:, :, 1] > 238) & (arr[:, :, 2] > 238)
    top_cut = max(
        _detect_flat_notch_cut(is_w, from_top=True, side_left=True),
        _detect_flat_notch_cut(is_w, from_top=True, side_left=False),
    )
    bot_cut = max(
        _detect_flat_notch_cut(is_w, from_top=False, side_left=True),
        _detect_flat_notch_cut(is_w, from_top=False, side_left=False),
    )
    if top_cut + bot_cut > 0 and (h - top_cut - bot_cut) >= int(h * 0.50):
        return trim_uniform_edges(im.crop((0, top_cut, w, h - bot_cut)))
    return im


def snap_panel_borders(im: Image.Image, keep_white_bg: bool = False) -> Image.Image:
    """Apply 3-stage border snapping (Stage 1 only when keep_white_bg=True)."""
    out = trim_uniform_edges(im)
    if keep_white_bg:
        return out
    out = trim_both_side_overhangs(out)
    out = trim_flat_corner_notches(out)
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description="Extract 1 clean PNG per manhwa panel from stitched.png + crops.json.")
    ap.add_argument("--crops", type=Path, required=True, help="Path to crops.json")
    ap.add_argument("--out-dir", type=Path, required=True, help="Output directory for clean PNG panels")
    ap.add_argument("--stitched", type=Path, default=None, help="Override stitched_path in crops.json")
    ap.add_argument("--manifest-out", type=Path, default=None, help="Optional panels_manifest.json output path")
    args = ap.parse_args()

    data = json.loads(args.crops.read_text(encoding="utf-8"))
    stitched_path = args.stitched or Path(data["stitched_path"])
    full = Image.open(stitched_path).convert("RGB")

    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest_entries = []

    for p in data["panels"]:
        pid = p["id"]
        x1 = max(0, int(p.get("x1", 0)))
        y1 = max(0, int(p["y1"]))
        x2 = min(full.width, int(p.get("x2", full.width)))
        y2 = min(full.height, int(p["y2"]))
        crop = full.crop((x1, y1, x2, y2))
        crop = patch_rects(crop, x1, y1, p.get("clean_rects", []))

        mode = p.get("mode", "standard")
        if mode == "rotate_ccw":
            crop = crop.transpose(Image.Transpose.ROTATE_90)
        elif mode == "rotate_cw":
            crop = crop.transpose(Image.Transpose.ROTATE_270)

        clean = snap_panel_borders(crop, keep_white_bg=bool(p.get("keep_white_bg", False)))
        out_path = args.out_dir / f"{pid}.png"
        clean.save(out_path)
        manifest_entries.append({
            "id": pid,
            "file": str(out_path),
            "mode": mode,
            "width": clean.width,
            "height": clean.height,
        })

    full.close()

    if args.manifest_out:
        args.manifest_out.parent.mkdir(parents=True, exist_ok=True)
        args.manifest_out.write_text(
            json.dumps({"chapter": data.get("chapter"), "panels": manifest_entries}, indent=2),
            encoding="utf-8",
        )

    print(f"EXTRACTED_CLEAN_PANELS: {len(manifest_entries)} PNG(s) -> {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
