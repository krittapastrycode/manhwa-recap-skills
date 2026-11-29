# `@ainzmanhwa` Kinetic Multi-Panel Layout & Conveyor Engine (+ BGM/SFX/FX Edge)

Blueprint verified directly from frame-by-frame live MP4 playback (`0:00–5:00` + final `2:00` outros) of `@ainzmanhwa`'s latest video (`MhD6GLPF2LI`, *Win With Art*) and 3-day-prior video (`vSpMnuLLga4`, *Invincible Mumu*).

We combine **100% of `@ainzmanhwa`'s dynamic multi-panel conveyor & spatial continuity**, **PLUS** our own clean-crop hygiene, subtle **BGM bed (`0.037`)**, **real studio SFX locked to `offset_f = 0`**, and **localized subject-masked FX** (`eye_glint`, `slash_arc`, `magic_fire_glow`, `injury_pulse`) — which `@ainzmanhwa` lacks.

---

## 1. Visual Styling & Canvas Rules (`1920x1080`, 25fps)

1. **Blurred Mirror Active Backdrop (`ch1+ch2` / `ch3+ch4` alternating crossfade)**:
   - Full-bleed zoomed copy (`scale = cover * 1.18`), dimmed (`color_multiply = 0.50–0.55`), heavily Gaussian-blurred (`110–140px`).
   - Synchronized **10-frame crossfade** (`0.40s`) from previous active panel backdrop to the newly entering panel backdrop every cut.
2. **Active Foreground Panel (`ch7`)**:
   - **Sharp `0px` square corners** (never rounded blobs).
   - **Pure dark ambient outer drop shadow ONLY** (`blur ~30px`, `offset=(0,-12)`, `opacity ~0.78`) via one shared Blender `COMPOSITOR` Node Group (`VSE_AinzCard`) — **NO purple/colored hairline borders or outer glow**.
   - **100% Full Color, Full Contrast, Z-order on TOP, 100% solid opacity (`blend_alpha = 1.0`) from frame `st` (never semi-transparent ghosting over `N-1`)**.
3. **Inactive / History Panels (`ch5` / `ch6`) — THE SIGNATURE RULE**:
   - Any previous panel kept on screen converts smoothly (over 10–12 frames) to **100% Grayscale (`Saturation = 0.0`)** and **Dimmed (`Value = 0.45`)** with soft drop shadow via shared `VSE_InactiveMono` Node Group.
   - Keeps spatial continuity across 2–3 story beats while forcing the viewer's eye straight onto the single full-color active panel.

---

## 2. The 7 Alternating Layout Templates

Never show more than 2–3 `single_center` cuts in a row. Constantly alternate across:

| Layout Key | Composition & Slots (1920×1080 coords relative to center `(0,0)`) | Best When Used |
|---|---|---|
| `single_center` | One active panel centered `(0, 0)`, height `~92–98%` (`990px`) | Opening Hero beat, punchline, sudden reset (`0:00–0:04`, `0:08–0:11`, `0:19`) |
| `conveyor_2_right` | Prev N-1 shifts LEFT (`x ≈ -410`, grayscale+dim, `~82%` height); Active N enters RIGHT (`x ≈ +340`, full color, `~94%` height) | Action → reaction, dialogue ping-pong, beat progression (`0:04–0:08`, `0:11–0:14`) |
| `conveyor_3_strip` | Far-Left N-2 (`x ≈ -790`, grayscale, partially cropped on left edge); Mid-Left N-1 (`x ≈ -290`, grayscale+dim); Right N (`x ≈ +390`, active color, `~94%` H) | Rapid escalation cascade (`0:09–0:17` hook climax!) |
| `overlap_left` | Prev N-1 shifts RIGHT/BEHIND (`x ≈ +330`, grayscale+dim, tilted `+2.5°`, `~82%` scale); Active N sits IN FRONT CENTER-LEFT (`x ≈ -230`, full color, tilted `-1.2°` to `0°`, `~92%` H) | Surprise power clash, body/monster reveal, tense standoff (`0:24`, `2:30`) |
| `floating_tilted` | Single wide/square establishing shot inset (`~72%` W / `~84%` H) with generous blurred margins on all 4 sides, **tilted `-1.4°` CCW** | Widescreen halls, castles, landscapes (`p054`), key dramatic reveals |
| `vertical_inset_slash` | Prev wide panel stays behind (`~75%` H, grayscale+dim, tilted `+2.5°`); Active narrow vertical strip (`h/w > 1.3`) slams IN FRONT center-left (`x ≈ -140`, `~95%` H, full color) | Narrow vertical slash / eye close-up (`p016`, `p035a`, `p052b`, Climax hits) |
| `full_bleed` | Zero borders/sidebars — art fills 100% edge-to-edge `1920x1080` (slow `1.00 -> 1.03` zoom) | Capped 1–2 Tier-3 climax hits per chapter (`p045a`) |

---

## 3. Exact Motion, Easing & Perpetual Drift Rules (@ 25fps)

1. **Solid Snappy Cubic Ease-Out Conveyor Entry (`11 frames` = `0.44s`)**:
   - Entering panel (`ch7`) starts at **100% solid opacity (`blend_alpha = 1.0`)** — NEVER ghost semi-transparently over `N-1` — and glides with **Cubic Ease-Out** on `offset_x`, `offset_y`, and `rotation` over **11 frames** to its resting slot (`conveyor`: `(tx+240, -140, +1.2°)` → `(tx, 0, 0°)`; `overlap_left`: `(tx-180, -120, -2.0°)` → `(tx, 0, -1.2°)`).
   - Simultaneously, History panel `N-1` (`ch6`) glides smoothly over the same **11 frames** (`CUBIC` `EASE_OUT`) from its prior resting state to its grayscale target (`x ≈ -415` or `+335`).
2. **Continuous Strip Drift (`~14 px/sec`, Never Static!)**:
   - After settling (`frame st + 11` → `st + dur - 1`), multi-panel conveyor layouts (`conveyor_2_right`, `conveyor_3_strip`) continue drifting gently leftward (`LINEAR`, `dx ≈ -14px` per second across BOTH active & history panels).
3. **Pure 2-Keyframe `LINEAR` Zoom (ZERO Bouncy Scale Pumping!)**:
   - **NEVER** animate `scale_x`/`scale_y` with 3+ keyframes, Bezier humps, alternating zoom-in/zoom-out pumping, or scale yo-yoing on `impact_punch`.
   - Every active card (`ch7`) MUST use **strictly 2 `LINEAR` keyframes (`st` -> `end_f`)** for `scale_x`/`scale_y`: consistent gentle forward zoom (`1.00 -> 1.035` standard, `1.00 -> 1.07` `dramatic_push`, `1.02 -> 1.05` `impact_punch`, `1.00 -> 1.03` `full_bleed`).
   - High-impact beats (`impact_punch`) deliver punch via a crisp 4-frame **positional micro-shake** on `offset_x`/`offset_y` at target `(tx, ty)` while scale stays cleanly monotonic.

---

## 4. NO Opening Title Badge & Cliffhanger Outro Formula

1. **HARD BAN — Zero Opening Manhwa Name / Title / Chapter Lower-Third Badge**:
   - **NEVER** put a manhwa name, title card, or chapter number lower-third overlay (`lower_third.png`) at the start of any recap — on ANY series. Jump 100% cold directly into clean full-screen manhwa storytelling from Frame 1. (`ch10` is reserved strictly for in-story System/Chat UI overlays only.)
2. **Episode Ending / Cliffhanger Outro Pattern (Last `60–90s` of full recap)**:
   - Hold final cliffhanger visual on slow zoom-in (`1.00 -> 1.08`).
   - Cliffhanger bridge → 1-sentence recap of active unresolved stakes → explicit numeric Like & Comment goal CTA (*"Drop a like to hit our goal..."*) → Subscribe close.
3. **Our Superior Edge (Never Omitted)**:
   - Quiet continuous BGM (`vol = 0.037`, zero overlap) + physically-matched real studio SFX (`offset_f = 0`) + 8–15% localized subject-masked FX (`eye_glint`, `slash_arc`, `magic_fire_glow`, `injury_pulse`) pixel-locked on `ch9`.
