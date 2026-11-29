#!/usr/bin/env python3
"""Audit cross-page seams, continuous-art splits, skipped art gaps, and reading order."""

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def load_font(size: int) -> ImageFont.ImageFont:
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    ):
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size=size)
            except OSError:
                pass
    return ImageFont.load_default()


def check_seam_split_risk(arr: np.ndarray, seams: list[dict], panels: list[dict]) -> list[dict]:
    issues: list[dict] = []
    h = arr.shape[0]
    for p in panels:
        pid = p["id"]
        y1, y2 = int(p["y1"]), int(p["y2"])
        for seam in seams:
            sy = int(seam["y"])
            if sy < 3 or sy >= h - 3:
                continue
            near_start = abs(y1 - sy) <= 40
            near_end = abs(y2 - sy) <= 40
            if not (near_start or near_end):
                continue
            top_band = arr[max(0, sy - 4) : sy, :, :].astype(np.float32)
            bot_band = arr[sy : min(h, sy + 4), :, :].astype(np.float32)
            band_std = float(max(np.std(top_band), np.std(bot_band)))
            cross_diff = float(np.mean(np.abs(arr[sy - 2].astype(np.float32) - arr[sy + 2].astype(np.float32))))
            if band_std > 15.0 and cross_diff < 45.0:
                issues.append({
                    "severity": "FAIL",
                    "code": "SEAM_SPLIT_RISK",
                    "panel_id": pid,
                    "seam_y": sy,
                    "edge": "y1" if near_start else "y2",
                    "band_std": round(band_std, 1),
                    "cross_diff": round(cross_diff, 1),
                    "message": f"{pid} ends/starts within 40px of seam y={sy} ({seam.get('prev_file')} -> {seam.get('next_file')}) where drawn art appears continuous.",
                })
    return issues


def check_continuous_split_risk(arr: np.ndarray, panels: list[dict]) -> list[dict]:
    issues: list[dict] = []
    h = arr.shape[0]
    ordered = sorted(panels, key=lambda item: (int(item["y1"]), int(item["y2"])))
    for prev, curr in zip(ordered, ordered[1:]):
        gap = int(curr["y1"]) - int(prev["y2"])
        if 0 <= gap <= 35:
            y_a = max(0, min(h - 4, int(prev["y2"]) - 4))
            y_b = max(0, min(h - 4, int(curr["y1"])))
            top_rows = arr[y_a : y_a + 4, :, :].astype(np.float32)
            bot_rows = arr[y_b : y_b + 4, :, :].astype(np.float32)
            std_val = float(min(np.std(top_rows), np.std(bot_rows)))
            diff_val = float(np.mean(np.abs(np.mean(top_rows, axis=0) - np.mean(bot_rows, axis=0))))
            if std_val > 15.0 and diff_val < 50.0:
                issues.append({
                    "severity": "WARN",
                    "code": "CONTINUOUS_SPLIT_RISK",
                    "panel_id": f"{prev['id']}->{curr['id']}",
                    "gap_px": gap,
                    "diff": round(diff_val, 1),
                    "message": f"{prev['id']} (y2={prev['y2']}) and {curr['id']} (y1={curr['y1']}) have gap={gap}px with similar non-blank artwork; verify they are not one continuous tall panel.",
                })
    return issues


def check_skipped_art_gaps(arr: np.ndarray, panels: list[dict], min_gap: int = 800) -> list[dict]:
    issues: list[dict] = []
    h = arr.shape[0]
    intervals = sorted((max(0, int(p["y1"])), min(h, int(p["y2"]))) for p in panels)
    merged: list[list[int]] = []
    for y1, y2 in intervals:
        if y2 <= y1:
            continue
        if not merged or y1 > merged[-1][1]:
            merged.append([y1, y2])
        else:
            merged[-1][1] = max(merged[-1][1], y2)

    uncovered: list[tuple[int, int]] = []
    cursor = 0
    for y1, y2 in merged:
        if y1 - cursor > min_gap:
            uncovered.append((cursor, y1))
        cursor = max(cursor, y2)
    if h - cursor > min_gap:
        uncovered.append((cursor, h))

    for gy1, gy2 in uncovered:
        region = arr[gy1:gy2:4, ::4, :]  # subsample 4x for fast scan on huge chapters
        lum = 0.299 * region[:, :, 0] + 0.587 * region[:, :, 1] + 0.114 * region[:, :, 2]
        art_ratio = float(np.mean((lum > 15.0) & (lum < 242.0)))
        std_val = float(np.std(lum))
        if art_ratio > 0.25 and std_val > 20.0:
            issues.append({
                "severity": "WARN",
                "code": "SKIPPED_ART_GAP",
                "y1": gy1,
                "y2": gy2,
                "height": gy2 - gy1,
                "art_ratio": round(art_ratio, 3),
                "std": round(std_val, 1),
                "message": f"Uncropped {gy2 - gy1}px interval ({gy1}..{gy2}) contains {art_ratio*100:.1f}% non-blank pixels (std={std_val:.1f}); verify no action/dialogue/UI beat was skipped.",
            })
    return issues


def check_order_reversals(panels: list[dict]) -> list[dict]:
    issues: list[dict] = []
    prev_y1 = -1
    prev_id = ""
    for p in panels:
        y1 = int(p["y1"])
        if y1 < prev_y1 and not p.get("flashback", False):
            issues.append({
                "severity": "WARN",
                "code": "ORDER_REVERSAL",
                "panel_id": p["id"],
                "message": f"{p['id']} (y1={y1}) appears above previous panel {prev_id} (y1={prev_y1}) without flashback=true.",
            })
        prev_y1 = y1
        prev_id = p["id"]
    return issues


def resolve_panel_image(stitched: Image.Image, panel: dict, panels_dir: Path | None) -> Image.Image:
    pid = panel["id"]
    if panels_dir and panels_dir.is_dir():
        for ext in (".png", ".webp", ".jpg", ".jpeg"):
            for candidate in (panels_dir / f"{pid}{ext}", panels_dir / f"{pid}_art{ext}"):
                if candidate.exists():
                    return Image.open(candidate).convert("RGB")
        matches = sorted(p for p in panels_dir.iterdir() if p.is_file() and p.stem.startswith(pid) and p.suffix.lower() in IMAGE_EXTS)
        if matches:
            return Image.open(matches[0]).convert("RGB")

    x1 = max(0, int(panel.get("x1", 0)))
    x2 = min(stitched.width, int(panel.get("x2", stitched.width)))
    y1 = max(0, int(panel["y1"]))
    y2 = min(stitched.height, int(panel["y2"]))
    crop = stitched.crop((x1, y1, max(x1 + 1, x2), max(y1 + 1, y2)))
    mode = panel.get("mode", "")
    if mode == "rotate_ccw":
        crop = crop.transpose(Image.Transpose.ROTATE_90)
    elif mode == "rotate_cw":
        crop = crop.transpose(Image.Transpose.ROTATE_270)
    return crop


def render_contact_sheet(
    stitched: Image.Image,
    panels: list[dict],
    issues: list[dict],
    panels_dir: Path | None,
    out_path: Path,
) -> None:
    cols = 4
    cell_w, cell_h = 380, 320
    pad = 16
    header_h = 52
    rows = max(1, (len(panels) + cols - 1) // cols)
    sheet = Image.new("RGB", (cols * cell_w + (cols + 1) * pad, rows * cell_h + (rows + 1) * pad), (22, 24, 29))
    draw = ImageDraw.Draw(sheet)
    font = load_font(14)

    flags_by_panel: dict[str, list[str]] = {}
    for iss in issues:
        pid = iss.get("panel_id", "")
        for part in str(pid).split("->"):
            if part:
                flags_by_panel.setdefault(part, []).append(iss["severity"])

    for idx, p in enumerate(panels):
        r = idx // cols
        c = idx % cols
        x0 = pad + c * (cell_w + pad)
        y0 = pad + r * (cell_h + pad)
        pid = p["id"]
        thumb = resolve_panel_image(stitched, p, panels_dir)
        orig_w, orig_h = thumb.size
        thumb.thumbnail((cell_w - 16, cell_h - header_h - 12), Image.Resampling.LANCZOS)

        border_col = (70, 74, 85)
        sevs = flags_by_panel.get(pid, [])
        if "FAIL" in sevs:
            border_col = (225, 65, 65)
        elif "WARN" in sevs:
            border_col = (235, 185, 50)

        draw.rectangle([(x0, y0), (x0 + cell_w, y0 + cell_h)], fill=(34, 37, 44), outline=border_col, width=3)
        px = x0 + (cell_w - thumb.width) // 2
        py = y0 + header_h + ((cell_h - header_h - thumb.height) // 2)
        sheet.paste(thumb, (px, py))
        thumb.close()

        mode = p.get("mode", "std")
        ar = orig_w / max(1, orig_h)
        line1 = f"{pid} [{mode}] {orig_w}x{orig_h} ({ar:.2f})"
        line2 = f"y:{p['y1']}-{p['y2']} T{p.get('impact_tier', 0)}"
        if sevs:
            line2 += f" [{'/'.join(sorted(set(sevs)))}]"
        draw.text((x0 + 8, y0 + 6), line1[:44], fill=(240, 242, 248), font=font)
        draw.text((x0 + 8, y0 + 26), line2[:44], fill=(255, 220, 110) if sevs else (165, 175, 195), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="JPEG", quality=90)
    sheet.close()


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit manhwa panel crops for seam splits, continuous slicing, and skipped beats.")
    parser.add_argument("--stitched", type=Path, required=True, help="Path to stitched.png")
    parser.add_argument("--seams", type=Path, required=True, help="Path to seams.json")
    parser.add_argument("--manifest", type=Path, required=True, help="Path to crops.json manifest")
    parser.add_argument("--panels-dir", type=Path, default=None, help="Optional extracted panels directory for contact sheet")
    parser.add_argument("--contact-sheet", type=Path, default=None, help="Optional output path for continuity_qa.jpg")
    args = parser.parse_args()

    for req in (args.stitched, args.seams, args.manifest):
        if not req.exists():
            print(f"ERROR: Missing required input: {req}", file=sys.stderr)
            return 1

    stitched = Image.open(args.stitched).convert("RGB")
    arr = np.asarray(stitched)
    seams_data = json.loads(args.seams.read_text(encoding="utf-8"))
    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    panels = manifest.get("panels", [])

    issues: list[dict] = []
    issues.extend(check_seam_split_risk(arr, seams_data.get("seams", []), panels))
    issues.extend(check_continuous_split_risk(arr, panels))
    issues.extend(check_skipped_art_gaps(arr, panels))
    issues.extend(check_order_reversals(panels))

    if args.contact_sheet:
        render_contact_sheet(stitched, panels, issues, args.panels_dir, args.contact_sheet)
    stitched.close()

    fail_count = sum(1 for i in issues if i["severity"] == "FAIL")
    warn_count = sum(1 for i in issues if i["severity"] == "WARN")
    report = {
        "chapter": manifest.get("chapter", "unknown"),
        "panel_count": len(panels),
        "fail_count": fail_count,
        "warn_count": warn_count,
        "contact_sheet": str(args.contact_sheet) if args.contact_sheet else None,
        "issues": issues,
    }
    print(json.dumps(report, indent=2))
    return 1 if fail_count > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
