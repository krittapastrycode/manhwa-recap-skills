#!/usr/bin/env python3
"""Detect blank slabs, white/black edge slivers, white-gutter overhangs, banners, and uncleaned overlay alpha."""

import argparse
import fnmatch
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def is_solid_white_line(line: np.ndarray) -> bool:
    # line shape: (N, 3)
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


def matches_any_glob(name: str, patterns: list[str]) -> bool:
    lname = name.lower()
    return any(fnmatch.fnmatch(lname, pat.strip().lower()) for pat in patterns if pat.strip())


def inspect_image(path: Path, overlay_patterns: list[str], strict: bool) -> dict:
    img = Image.open(path)
    w, h = img.size
    mode = img.mode
    is_overlay = matches_any_glob(path.name, overlay_patterns)
    findings: list[dict] = []

    rgba = img.convert("RGBA") if is_overlay else None
    if is_overlay:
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
        # Composite over mid-gray for slab check only, skip solid edge check on transparent overlays
        bg = Image.new("RGB", (w, h), (128, 128, 128))
        bg.paste(rgba, mask=rgba.split()[3])
        rgb_arr = np.asarray(bg)
        bg.close()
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

    rgb = img.convert("RGB")
    arr = np.asarray(rgb)
    rgb.close()
    img.close()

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

    # 3. White-gutter overhang check (partial vertical white strip in outer 8% columns)
    band_cols = max(3, int(w * 0.08))
    left_col_white = np.mean(np.min(arr[:, :band_cols, :], axis=2) >= 245, axis=0)
    right_col_white = np.mean(np.min(arr[:, -band_cols:, :], axis=2) >= 245, axis=0)
    max_overhang = float(max(np.max(left_col_white), np.max(right_col_white)))
    if max_overhang >= 0.60 and not white_hits.get("left") and not white_hits.get("right"):
        findings.append({
            "severity": "FAIL" if strict else "WARN",
            "code": "WHITE_GUTTER_OVERHANG",
            "detail": f"Outer 8% column has {max_overhang*100:.1f}% pure-white pixels (possible overhang margin next to protruding bubble/nameplate).",
        })

    # 4. Suspect scanlation banner
    if (w / max(1, h)) > 2.2 and h < 480:
        findings.append({
            "severity": "WARN",
            "code": "SUSPECT_BANNER",
            "detail": f"Wide short dimensions {w}x{h} (AR={w/max(1,h):.2f}); verify not a scanlation credit banner.",
        })

    # 5. Tiny low-res panel
    if min(w, h) < 180:
        findings.append({
            "severity": "WARN",
            "code": "LOW_RES_TINY",
            "detail": f"Small panel dimension {w}x{h} (<180px).",
        })

    return {
        "file": str(path),
        "name": path.name,
        "size": [w, h],
        "is_overlay": False,
        "trim_box": slivers["trim_box"] if (white_hits or black_hits) else None,
        "findings": findings,
    }


def collect_targets(target: Path) -> list[Path]:
    if target.is_file():
        return [target] if target.suffix.lower() in IMAGE_EXTS else []
    if target.is_dir():
        return sorted(p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in IMAGE_EXTS)
    return []


def main() -> int:
    parser = argparse.ArgumentParser(description="Check manhwa panels and UI overlays for white/black slivers, blank slabs, overhangs, and alpha cleanliness.")
    parser.add_argument("target", type=Path, help="Panel image file or directory of extracted panels")
    parser.add_argument("--overlay-glob", type=str, default="*win*,*chat*,*ui*,*alert*,*popout*", help="Comma-separated filename globs treated as transparent overlays")
    parser.add_argument("--json-out", type=Path, default=None, help="Optional JSON report output path")
    parser.add_argument("--strict", action="store_true", help="Treat WHITE_GUTTER_OVERHANG as FAIL")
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
