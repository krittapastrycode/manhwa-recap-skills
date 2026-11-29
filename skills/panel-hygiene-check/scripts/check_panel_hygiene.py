#!/usr/bin/env python3
"""Detect blank slabs, edge slivers, overhangs, corner notches, internal gutters, tall aspect ratios, corner watermarks, banners, and overlay alpha."""

import argparse
import fnmatch
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

Image.MAX_IMAGE_PIXELS = None
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def is_solid_white_line(line: np.ndarray) -> bool:
    mean_ok = float(np.mean(line)) >= 246.0
    std_ok = float(np.std(line)) <= 7.0
    pct_ok = float(np.mean(np.min(line, axis=1) >= 245)) >= 0.97
    return (mean_ok and std_ok) or pct_ok


def is_solid_black_line(line: np.ndarray) -> bool:
    mean_ok = float(np.mean(line)) <= 10.0
    std_ok = float(np.std(line)) <= 7.0
    pct_ok = float(np.mean(np.max(line, axis=1) <= 12)) >= 0.97
    return (mean_ok and std_ok) or pct_ok


def scan_edge_slivers(rgb: np.ndarray) -> dict:
    h, w, _ = rgb.shape

    def count_side(getter, length: int, pred) -> int:
        count = 0
        for idx in range(length):
            if pred(getter(idx)):
                count += 1
            else:
                break
        return count

    top_w = count_side(lambda i: rgb[i, :, :], h, is_solid_white_line)
    bot_w = count_side(lambda i: rgb[h - 1 - i, :, :], h, is_solid_white_line)
    left_w = count_side(lambda i: rgb[:, i, :], w, is_solid_white_line)
    right_w = count_side(lambda i: rgb[:, w - 1 - i, :], w, is_solid_white_line)

    top_b = count_side(lambda i: rgb[i, :, :], h, is_solid_black_line)
    bot_b = count_side(lambda i: rgb[h - 1 - i, :, :], h, is_solid_black_line)
    left_b = count_side(lambda i: rgb[:, i, :], w, is_solid_black_line)
    right_b = count_side(lambda i: rgb[:, w - 1 - i, :], w, is_solid_black_line)

    top = max(top_w, top_b)
    bot = max(bot_w, bot_b)
    left = max(left_w, left_b)
    right = max(right_w, right_b)

    return {
        "white": {"top": top_w, "bottom": bot_w, "left": left_w, "right": right_w},
        "black": {"top": top_b, "bottom": bot_b, "left": left_b, "right": right_b},
        "trim_box": [left, top, max(left + 1, w - right), max(top + 1, h - bot)],
    }


def detect_top_bot_overhang(arr: np.ndarray) -> tuple[int, int]:
    """Detect >= 8 contiguous top/bottom rows with pure-white outer 5% margins flanking nameplates/bubbles."""
    h, w, _ = arr.shape
    if h < 20 or w < 30:
        return 0, 0
    is_w = (arr[:, :, 0] >= 238) & (arr[:, :, 1] >= 238) & (arr[:, :, 2] >= 238)
    m = max(10, int(w * 0.05))
    left_w = is_w[:, :m].mean(axis=1) >= 0.88
    right_w = is_w[:, -m:].mean(axis=1) >= 0.88
    both_w = left_w & right_w
    if float((~both_w).mean()) < 0.45:
        return 0, 0
    top_run = 0
    for r in range(h):
        if both_w[r]:
            top_run += 1
        else:
            break
    bot_run = 0
    for r in range(h - 1, -1, -1):
        if both_w[r]:
            bot_run += 1
        else:
            break
    return (top_run if top_run >= 8 else 0), (bot_run if bot_run >= 8 else 0)


def _check_single_side_notch(is_w: np.ndarray, from_top: bool, side_left: bool) -> int:
    h, w = is_w.shape
    max_n = min(int(h * 0.25), h // 3)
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
    if float(np.std(np.asarray(widths, dtype=np.float32))) >= 0.06 * w:
        return 0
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


def detect_corner_notch(arr: np.ndarray) -> tuple[int, int]:
    """Detect rectangular single-side white gutter notches at top/bottom."""
    is_w = (arr[:, :, 0] >= 238) & (arr[:, :, 1] >= 238) & (arr[:, :, 2] >= 238)
    top_n = max(_check_single_side_notch(is_w, True, True), _check_single_side_notch(is_w, True, False))
    bot_n = max(_check_single_side_notch(is_w, False, True), _check_single_side_notch(is_w, False, False))
    return top_n, bot_n


def detect_internal_white_gutters(arr: np.ndarray, min_band_px: int = 40) -> list[list[int]]:
    """Detect solid-white horizontal gutter bands strictly inside [5, h - 5]."""
    h, _w, _ = arr.shape
    if h < min_band_px + 12:
        return []
    is_w_row = np.mean(np.min(arr, axis=2) >= 245, axis=1) >= 0.96
    bands: list[list[int]] = []
    start: int | None = None
    for y, is_w in enumerate(is_w_row):
        if is_w and start is None:
            start = y
        elif not is_w and start is not None:
            if y - start >= min_band_px and start > 5 and y < h - 5:
                bands.append([start, y, y - start])
            start = None
    return bands


def detect_watermark_badge(arr: np.ndarray) -> list[dict]:
    """Detect localized purple corner scanlation pill badges (e.g., ASURASCANS.COM)."""
    h, w, _ = arr.shape
    if w < 300 or h < 50:
        return []
    r = arr[:, :, 0].astype(np.int16)
    g = arr[:, :, 1].astype(np.int16)
    b = arr[:, :, 2].astype(np.int16)
    purple = (b - g >= 35) & (r - g >= 22) & (b >= r) & (b >= 75) & (b <= 220) & (g <= 110)

    y_candidates: list[int] = []
    top_end = min(h - 27, 100)
    bot_start = max(0, h - 100)
    seen: set[int] = set()
    for y in list(range(0, max(0, top_end + 1), 4)) + list(range(bot_start, max(0, h - 27), 4)):
        if y not in seen:
            seen.add(y)
            y_candidates.append(y)

    hits: list[dict] = []
    for side, x0, x1 in (("left", 0, min(270, w)), ("right", max(0, w - 270), w)):
        row_p = purple[:, x0:x1].mean(axis=1)
        idx = 0
        while idx < len(y_candidates):
            y = y_candidates[idx]
            if float(row_p[y : y + 28].mean()) >= 0.48:
                mid = arr[y + 5 : y + 23, x0 + 10 : x1 - 10].astype(np.float32)
                if mid.shape[1] >= 20:
                    lum = 0.299 * mid[:, :, 0] + 0.587 * mid[:, :, 1] + 0.114 * mid[:, :, 2]
                    edge_frac = float((np.abs(np.diff(lum, axis=1)) > 22.0).mean())
                    top_clear = (y < 8) or (float(row_p[max(0, y - 12) : y].mean()) < 0.20)
                    bot_clear = (y + 36 >= h - 8) or (float(row_p[y + 32 : min(h, y + 44)].mean()) < 0.20)
                    if edge_frac >= 0.14 and top_clear and bot_clear:
                        hits.append({
                            "side": side,
                            "y1": int(y),
                            "y2": int(min(h, y + 38)),
                            "purple_ratio": round(float(row_p[y : y + 28].mean()), 2),
                            "edge_frac": round(edge_frac, 2),
                        })
                        while idx < len(y_candidates) and y_candidates[idx] < y + 44:
                            idx += 1
                        continue
            idx += 1
    return hits


def matches_any_glob(name: str, patterns: list[str]) -> bool:
    lname = name.lower()
    return any(fnmatch.fnmatch(lname, pat.strip().lower()) for pat in patterns if pat.strip())


def inspect_image(path: Path, overlay_patterns: list[str], strict: bool, max_ar: float = 2.2) -> dict:
    img = Image.open(path)
    w, h = img.size
    mode = img.mode
    is_overlay = matches_any_glob(path.name, overlay_patterns)
    findings: list[dict] = []

    if is_overlay:
        rgba = img.convert("RGBA")
        if "A" not in mode and mode != "P":
            findings.append({
                "severity": "FAIL",
                "code": "UI_OVERLAY_ALPHA",
                "detail": f"Overlay image has mode={mode} with no alpha channel.",
            })
        else:
            alpha = np.asarray(rgba)[:, :, 3]
            if w >= 4 and h >= 4:
                corners = {
                    "top_left": int(np.max(alpha[:4, :4])),
                    "top_right": int(np.max(alpha[:4, -4:])),
                    "bottom_left": int(np.max(alpha[-4:, :4])),
                    "bottom_right": int(np.max(alpha[-4:, -4:])),
                }
                bad = {k: v for k, v in corners.items() if v > 0}
                if bad:
                    findings.append({
                        "severity": "FAIL",
                        "code": "UI_OVERLAY_ALPHA",
                        "detail": f"Opaque exterior corners remain (max alpha > 0): {bad}",
                    })
        rgba.close()
        img.close()
        return {
            "file": str(path),
            "name": path.name,
            "size": [w, h],
            "is_overlay": True,
            "trim_box": None,
            "findings": findings,
        }

    # Unwrap non-transparent bounding box if non-overlay PNG carries alpha padding
    ox0, oy0 = 0, 0
    if "A" in mode:
        rgba = img.convert("RGBA")
        alpha = np.asarray(rgba)[:, :, 3]
        ys = np.where(alpha.max(axis=1) > 10)[0]
        xs = np.where(alpha.max(axis=0) > 10)[0]
        if len(ys) > 0 and len(xs) > 0:
            ox0, oy0 = int(xs[0]), int(ys[0])
            arr = np.asarray(rgba)[oy0:int(ys[-1]) + 1, ox0:int(xs[-1]) + 1, :3]
        else:
            arr = np.asarray(rgba.convert("RGB"))
        rgba.close()
    else:
        rgb = img.convert("RGB")
        arr = np.asarray(rgb)
        rgb.close()
    img.close()

    ah, aw, _ = arr.shape

    # 1. Blank white / black slab check
    pure_white_ratio = float(np.mean(np.min(arr, axis=2) >= 245))
    pure_black_ratio = float(np.mean(np.max(arr, axis=2) <= 12))
    if pure_white_ratio >= 0.80:
        findings.append({
            "severity": "FAIL",
            "code": "BLANK_SLAB_WHITE",
            "detail": f"{pure_white_ratio*100:.1f}% pure-white pixels (blank slab or standalone void bubble).",
        })
    elif pure_black_ratio >= 0.85:
        findings.append({
            "severity": "FAIL",
            "code": "BLANK_SLAB_BLACK",
            "detail": f"{pure_black_ratio*100:.1f}% pure-black pixels (blank slab or void panel).",
        })

    # 2. Solid white/black edge sliver check (>= 3px)
    slivers = scan_edge_slivers(arr)
    white_hits = {k: v for k, v in slivers["white"].items() if v >= 3}
    black_hits = {k: v for k, v in slivers["black"].items() if v >= 3}
    if white_hits:
        findings.append({
            "severity": "FAIL",
            "code": "EDGE_WHITE_SLIVER",
            "detail": f"Solid white edge band >=3px: {white_hits}",
        })
    if black_hits:
        findings.append({
            "severity": "FAIL",
            "code": "EDGE_BLACK_SLIVER",
            "detail": f"Solid black edge band >=3px: {black_hits}",
        })

    # 3a. Top/bottom both-sides pure-white gutter overhang (protruding nameplates/bubbles)
    top_ov, bot_ov = detect_top_bot_overhang(arr)
    trim_box = None
    if white_hits or black_hits:
        tb = slivers["trim_box"]
        trim_box = [ox0 + tb[0], oy0 + tb[1], ox0 + tb[2], oy0 + tb[3]]

    if top_ov or bot_ov:
        findings.append({
            "severity": "FAIL",
            "code": "TOP_BOT_GUTTER_OVERHANG",
            "detail": f"White outer 5% gutters flanking protruding box/bubble (top={top_ov}px, bottom={bot_ov}px).",
        })
        trim_box = [ox0, oy0 + top_ov, ox0 + aw, oy0 + ah - bot_ov]

    # 3b. Single-side flat rectangular corner gutter notch
    top_n, bot_n = detect_corner_notch(arr)
    if (top_n or bot_n) and not (top_ov or bot_ov):
        max_n = max(top_n, bot_n)
        sev = "FAIL" if (strict or max_n >= 18) else "WARN"
        findings.append({
            "severity": sev,
            "code": "CORNER_GUTTER_NOTCH",
            "detail": f"Rectangular white corner gutter notch (top={top_n}px, bottom={bot_n}px).",
        })
        if trim_box is None:
            trim_box = [ox0, oy0 + top_n, ox0 + aw, oy0 + ah - bot_n]

    # 3c. Legacy outer 8% vertical column white overhang check
    band_cols = max(3, int(aw * 0.08))
    left_col_white = np.mean(np.min(arr[:, :band_cols, :], axis=2) >= 245, axis=0)
    right_col_white = np.mean(np.min(arr[:, -band_cols:, :], axis=2) >= 245, axis=0)
    max_overhang = float(max(np.max(left_col_white), np.max(right_col_white)))
    if max_overhang >= 0.60 and not white_hits.get("left") and not white_hits.get("right") and not (top_ov or bot_ov):
        findings.append({
            "severity": "FAIL" if strict else "WARN",
            "code": "WHITE_GUTTER_OVERHANG",
            "detail": f"Outer 8% column has {max_overhang*100:.1f}% pure-white pixels (possible overhang margin).",
        })

    # 3d. Internal horizontal white gutter bands (>= 40px strictly inside art)
    internal_bands = detect_internal_white_gutters(arr, min_band_px=40)
    if internal_bands:
        band_desc = ", ".join(f"{b[0]}..{b[1]} ({b[2]}px)" for b in internal_bands[:6])
        findings.append({
            "severity": "FAIL",
            "code": "INTERNAL_WHITE_GUTTER",
            "detail": f"Internal white gutter band(s) >=40px inside panel [split required]: {band_desc}",
        })

    # 3e. Extreme tall toothpick aspect ratio (renders thin on 16:9 full-view fit)
    ar_v = ah / max(1, aw)
    if max_ar > 0.0 and ar_v > max_ar:
        fit_w = int(966.0 / ar_v)
        findings.append({
            "severity": "FAIL",
            "code": "TALL_TOOTHPICK_AR",
            "detail": f"{aw}x{ah} (h/w={ar_v:.2f} > {max_ar:.2f}; renders only {fit_w}px wide on 1080p fit).",
        })

    # 3f. Localized corner scanlation watermark badges (e.g. ASURASCANS.COM)
    badge_hits = detect_watermark_badge(arr)
    if badge_hits:
        b_desc = ", ".join(f"{b['side']} y={b['y1']}..{b['y2']}" for b in badge_hits)
        findings.append({
            "severity": "FAIL",
            "code": "WATERMARK_CORNER_BADGE",
            "detail": f"Scanlation watermark badge detected in corner: {b_desc}",
        })

    # 4. Suspect scanlation banner
    if (aw / max(1, ah)) > 2.2 and ah < 480:
        findings.append({
            "severity": "WARN",
            "code": "SUSPECT_BANNER",
            "detail": f"Wide short dimensions {aw}x{ah} (AR={aw/max(1,ah):.2f}); verify not a scanlation credit banner.",
        })

    # 5. Tiny low-res panel
    if min(aw, ah) < 180:
        findings.append({
            "severity": "WARN",
            "code": "LOW_RES_TINY",
            "detail": f"Small panel dimension {aw}x{ah} (<180px).",
        })

    return {
        "file": str(path),
        "name": path.name,
        "size": [w, h],
        "is_overlay": False,
        "trim_box": trim_box,
        "findings": findings,
    }


def _load_font(size: int) -> ImageFont.ImageFont:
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


def render_contact_sheets(results: list[dict], out_path: Path, per_page: int = 36) -> list[Path]:
    """Render paginated 320px-cell contact sheets showing every panel, dimensions, AR, and status."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    font = _load_font(15)
    cols = 6
    cell_w, hdr_h, body_h, pad = 320, 38, 320, 12
    cell_h = hdr_h + body_h
    n_pages = max(1, (len(results) + per_page - 1) // per_page)
    saved: list[Path] = []

    for page_idx in range(n_pages):
        chunk = results[page_idx * per_page : (page_idx + 1) * per_page]
        rows = max(1, (len(chunk) + cols - 1) // cols)
        sheet_w = pad + cols * (cell_w + pad)
        sheet_h = pad + rows * (cell_h + pad)
        canvas = Image.new("RGB", (sheet_w, sheet_h), (18, 20, 26))
        draw = ImageDraw.Draw(canvas)

        for idx, r in enumerate(chunk):
            gx, gy = idx % cols, idx // cols
            x0 = pad + gx * (cell_w + pad)
            y0 = pad + gy * (cell_h + pad)
            has_fail = any(f["severity"] == "FAIL" for f in r["findings"])
            has_warn = any(f["severity"] == "WARN" for f in r["findings"])
            hdr_col = (165, 36, 42) if has_fail else ((170, 118, 24) if has_warn else (32, 125, 68))
            status = "FAIL" if has_fail else ("WARN" if has_warn else "PASS")

            draw.rectangle([x0, y0, x0 + cell_w, y0 + cell_h], fill=(30, 34, 42), outline=hdr_col, width=2)
            draw.rectangle([x0, y0, x0 + cell_w, y0 + hdr_h], fill=hdr_col)

            pw, ph = r["size"]
            ar = ph / max(1, pw)
            label = f"{r['name']} | {pw}x{ph} | AR={ar:.2f} [{status}]"
            draw.text((x0 + 8, y0 + 10), label, fill=(255, 255, 255), font=font)

            with Image.open(r["file"]) as im:
                rgb = im.convert("RGB")
                rgb.thumbnail((cell_w - 8, body_h - 8), Image.Resampling.LANCZOS)
                px = x0 + (cell_w - rgb.width) // 2
                py = y0 + hdr_h + (body_h - rgb.height) // 2
                canvas.paste(rgb, (px, py))

        page_path = (
            out_path
            if n_pages == 1
            else out_path.with_name(f"{out_path.stem}_p{page_idx + 1}{out_path.suffix}")
        )
        canvas.save(page_path, quality=92)
        saved.append(page_path)
    return saved


def collect_targets(target: Path) -> list[Path]:
    if target.is_file():
        return [target] if target.suffix.lower() in IMAGE_EXTS else []
    if target.is_dir():
        return sorted(p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description="Check manhwa panels and UI overlays for hygiene defects.")
    parser.add_argument("target", type=Path, help="Panel image file or directory of extracted panels")
    parser.add_argument("--overlay-glob", type=str, default="*win*,*chat*,*ui*,*alert*,*popout*", help="Comma-separated filename globs treated as transparent overlays")
    parser.add_argument("--max-ar", type=float, default=2.2, help="Max vertical aspect ratio (h/w); 0 disables (default: 2.2)")
    parser.add_argument("--contact-sheet", type=Path, default=None, help="Optional contact sheet JPEG/PNG path (paginated _p1/_p2 if >36 images)")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional JSON report output path")
    parser.add_argument("--strict", action="store_true", help="Treat warnings like overhangs/notches as FAIL")
    args = parser.parse_args()

    files = collect_targets(args.target)
    if not files:
        print(f"ERROR: No images found at {args.target}", file=sys.stderr)
        return 1

    overlay_patterns = [p.strip() for p in args.overlay_glob.split(",") if p.strip()]
    results = [inspect_image(f, overlay_patterns, args.strict, max_ar=args.max_ar) for f in files]

    fail_files = sum(1 for r in results if any(x["severity"] == "FAIL" for x in r["findings"]))
    warn_files = sum(1 for r in results if any(x["severity"] == "WARN" for x in r["findings"]))
    report = {
        "target": str(args.target),
        "total_images": len(results),
        "fail_images": fail_files,
        "warn_images": warn_files,
        "max_ar": args.max_ar,
        "results": results,
    }

    if args.contact_sheet:
        sheets = render_contact_sheets(results, args.contact_sheet)
        report["contact_sheets"] = [str(s) for s in sheets]
        print(f"Saved {len(sheets)} contact sheet(s): {', '.join(str(s) for s in sheets)}")

    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"Checked {len(results)} image(s): {fail_files} FAIL, {warn_files} WARN")
    for r in results:
        if not r["findings"]:
            continue
        trim_msg = f" | trim_box={r['trim_box']}" if r["trim_box"] else ""
        print(f"- {r['name']} ({r['size'][0]}x{r['size'][1]}){trim_msg}")
        for f in r["findings"]:
            print(f"    [{f['severity']}] {f['code']}: {f['detail']}")

    return 1 if fail_files > 0 else 0


if __name__ == "__main__":
    raise SystemExit(main())
