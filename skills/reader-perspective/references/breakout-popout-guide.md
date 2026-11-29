# Hero Figure Breakout / Panel Pop-Out Guide (`_popout.png` / `_popout.webp`)

Use this technique **sparingly** to give iconic character/figure reveals a 3D "breaking out of the panel frame" look — without generating fake backgrounds.

---

## 1. When to Use (Strict Rarity Cap)

- **Eligible**: Tier-2 or Tier-3 standout panels featuring the **MC, Male Lead, Female Lead, or a major character figure** where a dramatic pose, limb, weapon, or coat/hair is cleanly cropped by the panel border (e.g., knees/boots cut off below frame, outstretched armored gauntlet, sniper rifle barrel extending past frame).
- **Budget**: Maximum **1–3 panels per chapter** (~3–5% of total panels). Overuse ruins the surprise and invites AI anatomy artifacts.
- **Forbidden**: Normal dialogue panels, crowded group panels, panels that already show the full body cleanly inside frame, or extending scenery/backgrounds.

---

## 2. Core Rules (No Background Art)

1. **Foreground Subject Extension ONLY**: Generate *only* the missing continuation of the character's cut-off anatomy or gear (lower legs, boots, hands, gauntlets, weapon barrel/blade tip, hair/cape edge) from visual probability.
2. **ZERO Generated Background**: Do NOT paint extra sky, clouds, rooms, floor tiles, or battlegrounds. Everything outside the extended foreground limb/weapon must be **100% transparent (`alpha = 0`)**.
3. **Exact Style & Scale Match**: Line weight, cel-shading contrast, lighting direction, rim light, and costume palette must match the source `pXXX.png` seamlessly at the cut border.

---

## 3. Generation & Matting Workflow

1. **Prepare Reference Canvas**:
   - Pad the source `pXXX.png` on the side(s) where the breakout occurs (e.g., `+25%` canvas padding below for legs/boots, or `+20%` right/top for a rifle barrel/hand) filled with a flat chroma color (e.g., `#00FF00` or pure white `#FFFFFF` — whichever contrasts sharply against the character's boots/weapon edge).
2. **Prompt Blueprint** (for `image-generator` or outpaint):
   > "Exact 2D Korean manhwa cel-shaded continuation of ONLY the cut-off foreground [lower legs & combat boots / outstretched mechanical gauntlet / sniper rifle stock & barrel] of the character in the reference image. Match exact line art thickness, shading colors, and rim lighting seamlessly across the bottom/side seam. Place the extended foreground limb/weapon on a 100% flat solid [chroma green #00FF00 / pure white] background with ZERO scenery, ZERO floor, ZERO smoke, ZERO extra background elements, and clean crisp silhouette edges. Keep normal human/mechanical anatomy (exact 5 fingers, symmetrical armor)."
3. **Alpha Extraction & Cleanup**:
   - Crop ONLY the extended overhang strip (plus a `4–8px` overlap strip inside the original panel seam for seamless blending) OR keep full padded canvas dimensions aligned to `pXXX.png`.
   - Flood-fill / key out the flat background to `alpha = 0`, apply a `1px` edge defringe / anti-alias feather so zero green/white halo remains.
   - Save as RGBA `<panel_id>_popout.png` or `<panel_id>_popout.webp`.

---

## 4. Blender VSE Compositing Spec (`1920x1080`)

| Channel | Strip | Notes |
|---|---|---|
| `ch1` | duplicate of `pXXX.png` + `GAUSSIAN_BLUR` effect (`input1` = duplicate) | Native blurred ambient background — no `_soft.jpg` |
| `ch2` | `ADJUSTMENT` strip + `BRIGHT_CONTRAST` modifier | Dims only the BG below to `~0.55–0.65` brightness |
| `ch3` | `pXXX.png` + `COMPOSITOR` Drop Shadow modifier | Crisp main art panel fitted inside `(1710, 966)` — no `_shadow.png` |
| `ch4` | `_popout.png` / `_popout.webp` | Extended limb/weapon layer **in front of** panel border & native shadow, using the **exact same position/scale keyframes (`1.00 -> 1.04`)** as `ch3` so it stays 100% locked during Ken Burns |

---

## 5. Mandatory Anatomy & Seam QA Checklist

Reject and regenerate/fix if ANY of these fail:
- [ ] **Anatomy integrity**: Correct finger count, natural joint proportions, matching armor plates/boots, zero extra limbs/tongues/distortions.
- [ ] **Zero background bleed**: No clouds, floor shadows, gradients, or floating debris baked into the pop-out.
- [ ] **Seam alignment**: No visible step, color shift, or thickness jump where `_popout` meets `pXXX.png`.
- [ ] **Alpha cleanliness**: `check_panel_hygiene.py` passes with `alpha == 0` exterior corners and zero bright/dark edge halo against `ch1` ambient BG.
