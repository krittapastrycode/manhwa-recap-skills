#!/usr/bin/env python3
"""Stitch consecutive raw chapter images vertically and emit overlapping Y-ruled slices."""

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None
IMAGE_EXTS = {".webp", ".png", ".jpg", ".jpeg"}


def natural_key(path: Path) -> list:
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", path.name)]


def load_font(size: int) -> ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    ]
    for candidate in candidates:
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def collect_images(raw_dir: Path) -> list[Path]:
    files = [p for p in raw_dir.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS]
    return sorted(files, key=natural_key)


def stitch_pages(files: list[Path], out_dir: Path) -> tuple[Image.Image, dict]:
    opened: list[tuple[Path, Image.Image]] = []
    widths: list[int] = []
    for path in files:
        img = Image.open(path).convert("RGB")
        opened.append((path, img))
        widths.append(img.width)

    target_width = Counter(widths).most_common(1)[0][0]
    resized_pages: list[tuple[str, Image.Image]] = []
    total_height = 0
    for path, img in opened:
        if img.width != target_width:
            new_h = max(1, round(img.height * (target_width / img.width)))
            img = img.resize((target_width, new_h), Image.Resampling.LANCZOS)
        resized_pages.append((path.name, img))
        total_height += img.height

    stitched = Image.new("RGB", (target_width, total_height), (255, 255, 255))
    pages_meta = []
    seams = []
    y_cursor = 0
    for idx, (fname, img) in enumerate(resized_pages):
        stitched.paste(img, (0, y_cursor))
        y_end = y_cursor + img.height
        pages_meta.append({
            "file": fname,
            "y_start": y_cursor,
            "y_end": y_end,
            "width": img.width,
            "height": img.height,
        })
        if idx > 0:
            seams.append({
                "y": y_cursor,
                "prev_file": resized_pages[idx - 1][0],
                "next_file": fname,
            })
        y_cursor = y_end
        img.close()

    stitched_path = out_dir / "stitched.png"
    stitched.save(stitched_path, format="PNG")
    seams_data = {
        "width": target_width,
        "total_height": total_height,
        "page_count": len(pages_meta),
        "pages": pages_meta,
        "seams": seams,
    }
    (out_dir / "seams.json").write_text(json.dumps(seams_data, indent=2), encoding="utf-8")
    return stitched, seams_data


def draw_dashed_hline(draw: ImageDraw.ImageDraw, x0: int, x1: int, y: int, color: tuple[int, int, int]) -> None:
    dash = 18
    gap = 12
    x = x0
    while x < x1:
        draw.line([(x, y), (min(x + dash, x1), y)], fill=color, width=2)
        x += dash + gap


def render_slices(
    stitched: Image.Image,
    seams_data: dict,
    out_dir: Path,
    slice_height: int,
    overlap: int,
    ruler_width: int,
) -> list[Path]:
    slices_dir = out_dir / "slices"
    slices_dir.mkdir(parents=True, exist_ok=True)
    total_h = stitched.height
    step = max(1, slice_height - overlap)
    font = load_font(16)
    small_font = load_font(12)

    y_starts = list(range(0, total_h, step))
    if not y_starts:
        y_starts = [0]

    created: list[Path] = []
    for idx, y0 in enumerate(y_starts, start=1):
        y1 = min(total_h, y0 + slice_height)
        crop = stitched.crop((0, y0, stitched.width, y1))
        canvas_w = stitched.width + ruler_width * 2
        canvas_h = crop.height
        canvas = Image.new("RGB", (canvas_w, canvas_h), (24, 24, 28))
        canvas.paste(crop, (ruler_width, 0))
        draw = ImageDraw.Draw(canvas)

        # Ruler borders
        draw.line([(ruler_width - 1, 0), (ruler_width - 1, canvas_h)], fill=(90, 90, 100), width=1)
        draw.line([(ruler_width + stitched.width, 0), (ruler_width + stitched.width, canvas_h)], fill=(90, 90, 100), width=1)

        # Y-ticks every 100px, labels every 500px
        first_tick = ((y0 + 99) // 100) * 100
        for y_abs in range(first_tick, y1, 100):
            y_rel = y_abs - y0
            is_major = (y_abs % 500 == 0)
            tick_len = 22 if is_major else 10
            color = (255, 225, 80) if is_major else (160, 160, 170)
            draw.line([(ruler_width - tick_len, y_rel), (ruler_width - 1, y_rel)], fill=color, width=2 if is_major else 1)
            draw.line([(ruler_width + stitched.width, y_rel), (ruler_width + stitched.width + tick_len, y_rel)], fill=color, width=2 if is_major else 1)
            if is_major:
                label = str(y_abs)
                draw.text((6, max(0, y_rel - 9)), label, fill=(255, 235, 110), font=font)
                draw.text((ruler_width + stitched.width + 26, max(0, y_rel - 9)), label, fill=(255, 235, 110), font=font)

        # Raw page seam markers
        for seam in seams_data["seams"]:
            sy = seam["y"]
            if y0 <= sy < y1:
                y_rel = sy - y0
                draw_dashed_hline(draw, ruler_width, ruler_width + stitched.width, y_rel, (255, 70, 70))
                tag = f"SEAM {sy}"
                box_y0 = y_rel - 18 if y_rel >= 18 else min(y_rel + 2, max(0, canvas_h - 16))
                box_y1 = box_y0 + 16
                draw.rectangle([(4, box_y0), (ruler_width - 3, box_y1)], fill=(150, 25, 25))
                draw.text((6, box_y0 + 1), tag, fill=(255, 255, 255), font=small_font)

        slice_path = slices_dir / f"slice_{idx:03d}.jpg"
        canvas.save(slice_path, format="JPEG", quality=92)
        created.append(slice_path)
        if y1 >= total_h:
            break

    return created


def render_read_sheets(
    slices: list[Path],
    total_h: int,
    slice_height: int,
    overlap: int,
    out_dir: Path,
    cols: int = 6,
    slice_w: int = 560,
) -> list[Path]:
    """Pack consecutive vertical slices into horizontal 6-column contact sheets for low-token reading."""
    sheets_dir = out_dir / "read_sheets"
    sheets_dir.mkdir(parents=True, exist_ok=True)
    for old in sheets_dir.glob("sheet_*.jpg"):
        old.unlink()

    step = max(1, slice_height - overlap)
    y_starts = list(range(0, total_h, step)) or [0]
    font = load_font(18)
    hdr_h, pad = 34, 10
    sheets: list[Path] = []

    for s_idx in range(0, len(slices), cols):
        chunk = list(enumerate(slices[s_idx : s_idx + cols], start=s_idx))
        resized: list[tuple[int, int, int, Image.Image]] = []
        max_h = 0
        for g_idx, spath in chunk:
            y0 = y_starts[g_idx]
            y1 = min(total_h, y0 + slice_height)
            with Image.open(spath) as im:
                rgb = im.convert("RGB")
                new_h = max(1, round(rgb.height * (slice_w / rgb.width)))
                scaled = rgb.resize((slice_w, new_h), Image.Resampling.LANCZOS)
            max_h = max(max_h, new_h)
            resized.append((g_idx + 1, y0, y1, scaled))

        n_cols = len(resized)
        canvas_w = pad + n_cols * (slice_w + pad)
        canvas_h = pad + hdr_h + max_h + pad
        canvas = Image.new("RGB", (canvas_w, canvas_h), (20, 22, 28))
        draw = ImageDraw.Draw(canvas)

        for c_idx, (num, y0, y1, sim) in enumerate(resized):
            x0 = pad + c_idx * (slice_w + pad)
            y_top = pad
            draw.rectangle([x0, y_top, x0 + slice_w, y_top + hdr_h], fill=(44, 54, 78))
            draw.text((x0 + 10, y_top + 7), f"S{num:02d} | y={y0}..{y1}", fill=(255, 232, 110), font=font)
            canvas.paste(sim, (x0, y_top + hdr_h))
            sim.close()

        sheet_path = sheets_dir / f"sheet_{len(sheets) + 1:03d}.jpg"
        canvas.save(sheet_path, format="JPEG", quality=88)
        sheets.append(sheet_path)

    print(f"READ_SHEETS: {len(sheets)} sheets -> {sheets_dir}")
    return sheets


def main() -> int:
    parser = argparse.ArgumentParser(description="Stitch raw manhwa chapter pages and emit Y-ruled overlapping slices.")
    parser.add_argument("raw_chapter_dir", type=Path, help="Directory containing raw consecutive chapter pages")
    parser.add_argument("output_dir", type=Path, help="Output directory for stitched.png, seams.json, and slices/")
    parser.add_argument("--slice-height", type=int, default=4500, help="Vertical height of each viewing slice (default: 4500)")
    parser.add_argument("--overlap", type=int, default=1800, help="Vertical overlap between slices (default: 1800)")
    parser.add_argument("--ruler-width", type=int, default=90, help="Left/right ruler margin width in pixels (default: 90)")
    parser.add_argument("--sheet-cols", type=int, default=6, help="Slices packed per reading contact sheet (default: 6)")
    parser.add_argument("--sheet-slice-w", type=int, default=560, help="Scaled slice width in reading contact sheets (default: 560)")
    parser.add_argument("--no-sheets", action="store_true", help="Skip generating 6-slice reading contact sheets")
    args = parser.parse_args()

    if not args.raw_chapter_dir.is_dir():
        print(f"ERROR: raw_chapter_dir not found: {args.raw_chapter_dir}", file=sys.stderr)
        return 1
    if args.overlap >= args.slice_height:
        print("ERROR: --overlap must be smaller than --slice-height", file=sys.stderr)
        return 1

    files = collect_images(args.raw_chapter_dir)
    if not files:
        print(f"ERROR: No images ({', '.join(sorted(IMAGE_EXTS))}) found in {args.raw_chapter_dir}", file=sys.stderr)
        return 1

    args.output_dir.mkdir(parents=True, exist_ok=True)
    stitched, seams_data = stitch_pages(files, args.output_dir)
    slices = render_slices(
        stitched,
        seams_data,
        args.output_dir,
        args.slice_height,
        args.overlap,
        args.ruler_width,
    )
    stitched.close()

    read_sheets: list[Path] = []
    if not args.no_sheets and slices:
        read_sheets = render_read_sheets(
            slices,
            seams_data["total_height"],
            args.slice_height,
            args.overlap,
            args.output_dir,
            cols=args.sheet_cols,
            slice_w=args.sheet_slice_w,
        )

    print(
        json.dumps(
            {
                "pages": seams_data["page_count"],
                "width": seams_data["width"],
                "total_height": seams_data["total_height"],
                "seams": len(seams_data["seams"]),
                "slices": len(slices),
                "read_sheets": len(read_sheets),
                "stitched_path": str(args.output_dir / "stitched.png"),
                "seams_path": str(args.output_dir / "seams.json"),
                "slices_dir": str(args.output_dir / "slices"),
                "read_sheets_dir": str(args.output_dir / "read_sheets"),
            },
            indent=2,
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
