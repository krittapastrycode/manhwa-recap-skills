---
name: impact-fx-sfx-director
description: >-
  Use when planning visual effects (FX), localized motion, hero pop-outs, and
  sound effects (SFX) for a Manhwa Recap or Short. Classifies panel Impact Tiers
  (0-3), matches real studio SFX to exact physical actions on cut-in frames,
  directs tasteful localized character/action FX, and enforces anti-annoyance
  density caps.
---

# Impact, FX & SFX Director

Restraint is what creates impact. If every panel flashes, glows, shakes, or blasts random whooshes, viewers tune out from sensory fatigue. Earn every effect by scoring each panel's **Impact Tier (0–3)** and honoring strict density caps.

## 1. The 4-Tier Impact Matrix

| Tier | Scene Type | Visual FX / Motion | Sound Effects (SFX) |
|---|---|---|---|
| **Tier 0** | Quiet exposition, normal dialogue, calm transitions | Clean gentle Ken Burns (`1.00 -> 1.04`) only. **ZERO FX.** | Silent or whisper-quiet ambient/prop foley ONLY if a physical cue is unmistakably shown. |
| **Tier 1** | Physical action, prop interaction, UI/Alert pop | Clean full-view panel + floating UI margin pop if applicable. | **Real studio SFX** matched to the exact on-screen physical object/action (fireball, magic circle, door/trunk, weapon-class gunshot, cloth/gear put-on, water splash, radio static, distinct UI pop) locked to `offset_f = 0`. |
| **Tier 2** | Character introduction, MC / Male Lead / Female Lead figure showcase, emotional reveal, reaching hand | **Subject-masked localized FX/motion ONLY** on the focal feature: masked iris **Eye Glow** (60–80% opacity, never neon blobs), subtle **Hair/Fabric Sway**, **Hand/Gauntlet Micro-Motion**, weapon glint, or **Hero Breakout Pop-Out** (`_popout.png`). | Subtle atmospheric rise, sharp cloth/leather tension, or quiet power hum matching the reveal mood. |
| **Tier 3** | Peak action climax, signature slash/shot, explosion, monstrous reveal | **Trajectory-aligned directional FX**: slash arc following the exact drawn blade direction, bullet tracer + sparks along the exact line of fire, localized magic circle/shockwave glow + optional 2–4 frame micro-impact shake. | Punchy layered **real studio SFX** locked to `offset_f = 0` (never overpowering narration VO). |

---

## 2. Anti-Annoyance Budget (Hard Pacing Caps)

- **Visual FX / Localized Motion Cap**: Maximum **10–18% of panels** per chapter.
- **Hero Showcase Cooldown**: Minimum **3–5 panels (or ~15–20 seconds)** between non-combat Tier-2 character FX beats so signature reveals feel earned.
- **Hero Breakout Pop-Out Cap**: Maximum **1–3 per chapter** (strictly Tier-2/3 iconic figures/poses; see `reader-perspective/references/breakout-popout-guide.md`).
- **Generic Particle Ban**: Full-screen random procedural particle overlays (`ch8` floating dots/dust sprayed blindly over half the screen) are **PERMANENTLY BANNED**. Every visual FX must be either **masked to a subject feature** (eyes, visor, magic circle) or **aligned to an actual drawn motion vector** (blade slash arc, bullet trajectory).
- **No SFX Spam**:
  - **Zero random transition whooshes** between normal panels.
  - **Sparse gunshot discipline**: 1–2 crisp shots or 1 clean burst per gun beat — never rapid overlapping noise.
  - **Distinct UI/Alert audio**: Never reuse a System Status chime for a Red Emergency Alarm or Radio Comms — each UI type keeps its own consistent sound.
  - **Zero mismatched reuse**: Never put a sci-fi laser/UI sound on a helmet put-on, cloth rustle, or paper tear.

---

## 3. Audio Sync & Mix Hierarchy

1. **Real Studio SFX Only**: Never use fake NumPy-synthesized bleeps/noise. Download or source real recorded studio `.wav` SFX matched to the physical material (railgun vs. gunpowder rifle, heavy steel gate vs. wooden door, submerged water bubbles vs. surface splash).
2. **Panel-Cut Sync (`offset_f = 0`)**: Lock every SFX directly to the exact cut-in frame of the panel showing that action — never offset with arbitrary `vo_f * frac`.
3. **Mix Hierarchy**:
   - **Narration VO** (`100%` anchor — Kokoro `am_puck`, RMS ~`0.107`).
   - **Subtle Foley SFX** (cloth, steps, door, water): gentle & immersive — never loud enough to startle a relaxed viewer.
   - **Action SFX** (slash, gunfire, fireball, explosion): crisp & energetic without clipping or drowning VO.
   - **BGM**: Single non-overlapping bed (`vol = 0.037` long recap, `vol = 0.025` Shorts) with clean 19-frame loop crossfades and **ZERO overlapping BGM tracks**.

For concrete scene-to-SFX/FX recipes, consult [sfx-fx-catalog.md](./references/sfx-fx-catalog.md).
