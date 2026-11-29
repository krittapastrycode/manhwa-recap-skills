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
    """Inpaint tiny scanlation watermarks smoothly using vectorized Laplace harmonic diffusion."""
    if not rects:
        return im
    arr = np.asarray(im.convert("RGB"), dtype=np.float32).copy()
    h, w, _ = arr.shape
    for (rx0_abs, ry0_abs, rx1_abs, ry1_abs) in rects:
        rx0 = max(0, rx0_abs - x0_crop)
        rx1 = min(w, rx1_abs - x0_crop)
        ry0 = max(0, ry0_abs - y0_crop)
        ry1 = min(h, ry1_abs - y0_crop)
        rw, rh = rx1 - rx0, ry1 - ry0
        if rh <= 0 or rw <= 0:
            continue

        # Grab 1px exterior ring around the rectangle where valid
        bx0 = max(0, rx0 - 1)
        by0 = max(0, ry0 - 1)
        bx1 = min(w, rx1 + 1)
        by1 = min(h, ry1 + 1)
        patch = arr[by0:by1, bx0:bx1, :].copy()
        ph, pw, _ = patch.shape

        iy0 = ry0 - by0
        iy1 = iy0 + rh
        ix0 = rx0 - bx0
        ix1 = ix0 + rw

        has_top = ry0 > 0
        has_bot = ry1 < h
        has_left = rx0 > 0
        has_right = rx1 < w

        # Initialize interior via directional linear interpolation from valid borders
        init_y = None
        if has_top and has_bot:
            t_v = patch[0:1, ix0:ix1, :]
            b_v = patch[ph - 1 : ph, ix0:ix1, :]
            alpha_y = np.linspace(0.0, 1.0, rh, dtype=np.float32)[:, None, None]
            init_y = (1.0 - alpha_y) * t_v + alpha_y * b_v
        elif has_top:
            init_y = np.repeat(patch[0:1, ix0:ix1, :], rh, axis=0)
        elif has_bot:
            init_y = np.repeat(patch[ph - 1 : ph, ix0:ix1, :], rh, axis=0)

        init_x = None
        if has_left and has_right:
            l_v = patch[iy0:iy1, 0:1, :]
            r_v = patch[iy0:iy1, pw - 1 : pw, :]
            alpha_x = np.linspace(0.0, 1.0, rw, dtype=np.float32)[None, :, None]
            init_x = (1.0 - alpha_x) * l_v + alpha_x * r_v
        elif has_left:
            init_x = np.repeat(patch[iy0:iy1, 0:1, :], rw, axis=1)
        elif has_right:
            init_x = np.repeat(patch[iy0:iy1, pw - 1 : pw, :], rw, axis=1)

        if init_y is not None and init_x is not None:
            patch[iy0:iy1, ix0:ix1, :] = 0.5 * (init_y + init_x)
        elif init_y is not None:
            patch[iy0:iy1, ix0:ix1, :] = init_y
        elif init_x is not None:
            patch[iy0:iy1, ix0:ix1, :] = init_x

        # Mirror exterior edges at domain borders so boundary ring stays Neumann-free
        if not has_top and rh > 1:
            patch[0, ix0:ix1, :] = patch[1, ix0:ix1, :]
        if not has_bot and rh > 1:
            patch[ph - 1, ix0:ix1, :] = patch[ph - 2, ix0:ix1, :]
        if not has_left and rw > 1:
            patch[iy0:iy1, 0, :] = patch[iy0:iy1, 1, :]
        if not has_right and rw > 1:
            patch[iy0:iy1, pw - 1, :] = patch[iy0:iy1, pw - 2, :]

        # Vectorized 200-iteration Laplace harmonic relaxation strictly on interior
        u = patch
        for _ in range(200):
            u[1:-1, 1:-1] = 0.25 * (
                u[:-2, 1:-1] + u[2:, 1:-1] + u[1:-1, :-2] + u[1:-1, 2:]
            )
            if not has_top and ph > 1:
                u[0, ix0:ix1] = u[1, ix0:ix1]
            if not has_bot and ph > 1:
                u[ph - 1, ix0:ix1] = u[ph - 2, ix0:ix1]
            if not has_left and pw > 1:
                u[iy0:iy1, 0] = u[iy0:iy1, 1]
            if not has_right and pw > 1:
                u[iy0:iy1, pw - 1] = u[iy0:iy1, pw - 2]

        arr[ry0:ry1, rx0:rx1, :] = u[iy0:iy1, ix0:ix1, :]
    return Image.fromarray(np.clip(np.round(arr), 0, 255).astype(np.uint8), mode="RGB")


def trim_uniform_edges(im: Image.Image) -> Image.Image:
    """Stage 1: Strip solid-white or solid-black outer bands from all 4 sides."""
    arr = np.asarray(im.convert("RGB"))
    mean = arr.mean(axis=(1, 2))
    std = arr.std(axis=(1, 2))
    content_y = np.where(~(((mean >= 246.0) & (std <= 8.0)) | ((mean <= 12.0) & (std <= 7.0))))[0]
    y0, y1 = (int(content_y[0]), int(content_y[-1]) + 1) if len(content_y) > 0 else (0, im.height)
    cmean = arr[y0:y1].mean(axis=(0, 2))
    cstd = arr[y0:y1].std(axis=(0, 2))
    content_x = np.where(~(((cmean >= 246.0) & (cstd <= 8.0)) | ((cmean <= 12.0) & (cstd <= 7.0))))[0]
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
