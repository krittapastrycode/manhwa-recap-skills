#!/usr/bin/env python3
"""Detect blank slabs, edge slivers, top/bottom overhangs, flat corner notches, banners, and overlay alpha."""

import argparse
import fnmatch
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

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


def matches_any_glob(name: str, patterns: list[str]) -> bool:
    lname = name.lower()
    return any(fnmatch.fnmatch(lname, pat.strip().lower()) for pat in patterns if pat.strip())


def inspect_image(path: Path, overlay_patterns: list[str], strict: bool) -> dict:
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
    parser.add_argument("--json-out", type=Path, default=None, help="Optional JSON report output path")
    parser.add_argument("--strict", action="store_true", help="Treat warnings like overhangs/notches as FAIL")
    args = parser.parse_args()

    files = collect_targets(args.target)
    if not files:
        print(f"ERROR: No images found at {args.target}", file=sys.stderr)
        return 1

    overlay_patterns = [p.strip() for p in args.overlay_glob.split(",") if p.strip()]
    results = [inspect_image(f, overlay_patterns, args.strict) for f in files]

    fail_files = sum(1 for r in results if any(x["severity"] == "FAIL" for x in r["findings"]))
    warn_files = sum(1 for r in results if any(x["severity"] == "WARN" for x in r["findings"]))
    report = {
        "target": str(args.target),
        "total_images": len(results),
        "fail_images": fail_files,
        "warn_images": warn_files,
        "results": results,
    }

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
