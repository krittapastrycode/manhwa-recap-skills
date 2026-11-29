# SFX & Localized FX Catalog

Use this catalog to pair **real studio SFX** and **restrained localized visual FX** cleanly to what is actually drawn on screen. Every SFX must lock to the panel cut-in frame (`offset_f = 0`).

---

## 1. Magic & Fantasy

| Scene Trigger | Tier | Real Studio SFX Cue | Localized Visual FX (If Earned) | Forbidden Slop |
|---|---|---|---|---|
| **Fireball cast / launch** | Tier 1–3 | `fireball_cast.wav` / `fire_whoosh_ignite.wav` + `fire_burning.wav` | Warm localized glow/ember trail masked strictly around the drawn fireball & hand | Full-screen orange snow particles |
| **Magic circle activation** | Tier 1–3 | `magic_circle_activate.wav` (crystalline chime + low mana hum) | Subtle radial pulse/glow masked strictly to the drawn rune ring | Covering character faces with bright flares |
| **Mana / aura burst** | Tier 2–3 | `aura_surge_deep.wav` | Subject-masked rim glow around silhouette | Random sparkles across empty corners |
| **Teleport / portal snap** | Tier 1–2 | `portal_warp.wav` | Brief 3-frame localized warp/flash on portal ring | Loud ear-piercing screech |

---

## 2. Sci-Fi, Firearms & Military

| Scene Trigger | Tier | Real Studio SFX Cue | Localized Visual FX (If Earned) | Forbidden Slop |
|---|---|---|---|---|
| **Gunpowder rifle / pistol shot** | Tier 1–3 | `gunshot_single.wav` (gunpowder crack) + optional `bullet_flyby.wav` | Muzzle flash + bullet tracer aligned strictly to drawn barrel/trajectory | Gunshot spam on every cut; using railgun zap on gunpowder |
| **Railgun / energy rifle** | Tier 1–3 | `railgun_shot.wav` + electric discharge | Directional tracer line along exact barrel axis | Unaligned tracers pointing wrong direction |
| **Gun cock / reload / dry click** | Tier 1 | `gun_click.wav` / `gun_reload.wav` | None (clean crisp cut) | Using a full explosion/whoosh |
| **Bullet ricochet / armor deflect** | Tier 1–3 | `bullet_ricochet.wav` | Localized sparks strictly at the drawn impact point on armor/wall | Sparks floating in mid-air away from impact |
| **Helmet put-on / seal lock** | Tier 1 | `helmet_puton.wav` + `steam_hiss.wav` | None | Using generic UI chime for a physical helmet |
| **Visor / HUD eye activation** | Tier 1–2 | `visor_activate.wav` | Masked glow strictly inside the visor slit / cyber eye | Glowing half the character's cheek |
| **Airlock / heavy metal gate** | Tier 1 | `metal_gate_open.wav` + `steam_hiss.wav` | None | Wooden door creak on sci-fi bulkhead |

---

## 3. Melee & Combat Action

| Scene Trigger | Tier | Real Studio SFX Cue | Localized Visual FX (If Earned) | Forbidden Slop |
|---|---|---|---|---|
| **Sword / dagger draw** | Tier 1 | `sword_draw.wav` (metallic ring) | Optional subtle glint sliding along blade edge | Adding draw sound when blade is already drawn |
| **Sword / claw slash strike** | Tier 3 | `sword_slash.wav` (+ `heavy_impact.wav` on hit) | **Directional slash arc** (`slash_arc_dl` / `dr`) rotated & scaled to match the exact drawn swing path + 2–4 frame impact shake | Horizontal slash FX on a vertical downward chop |
| **Heavy punch / body slam** | Tier 2–3 | `heavy_impact.wav` | 3-frame micro-shake on cut-in | Shake lasting 20+ frames |
| **High-speed dash / blitz** | Tier 1–2 | `fast_dash.wav` | Subtle directional motion blur along movement axis | Random whooshes on slow walking |
| **Armor / bone / helmet shatter** | Tier 3 | `helmet_shatter.wav` + debris | Localized shard burst strictly at fracture zone | Soft thud on catastrophic break |

---

## 4. Everyday Immersion & Physical Foley

| Scene Trigger | Tier | Real Studio SFX Cue | Localized Visual FX (If Earned) | Forbidden Slop |
|---|---|---|---|---|
| **Door / trunk / crate open** | Tier 1 | `door_open_wood.wav` / `trunk_latch_open.wav` / `crate_unlock.wav` | None | Loud slam when door opens gently |
| **Putting on clothes / jacket / gear** | Tier 0–1 | `cloth_rustle_puton.wav` / `leather_strap.wav` | None | Silence during prominent dressing beat, or jarring loud fabric snap |
| **Submerged / water splash / bubbles** | Tier 1 | `water_splash.wav` / `underwater_bubbles.wav` + `oxygen_breath.wav` | Subtle caustic ripple if submerged tank showcase | Dry room tone on underwater tank |
| **Paper / card / ticket tear** | Tier 1 | `paper_rip.wav` | None | Wind whoosh instead of crisp paper tear |
| **Can pop / soda / drink** | Tier 1 | `can_pop_fizz.wav` | None | Generic UI pop |
| **Vehicle drive / engine hum** | Tier 1 | `vehicle_engine_drive.wav` | None | Using system alert during driving transition |

---

## 5. UI, Comms & Alerts

| Scene Trigger | Tier | Real Studio SFX Cue | Localized Visual FX (If Earned) | Forbidden Slop |
|---|---|---|---|---|
| **System Status Window** | Tier 1 | `ui_base.wav` + `status.wav` | Clean margin pop-in (`ch5`/`ch6`) synced to spoken mention | Keeping window visible after panel cuts |
| **ChatGPT / AI Phone Box** | Tier 1 | `chat_ai_pop.wav` | Clean margin pop-in (`ch5`/`ch6`) with 100% intact rounded borders | Leaving Chat box inside `_art.png` too |
| **Emergency Red Alert** | Tier 1–2 | Single crisp `alarm_siren.wav` (distinct from generic warning, never spammed 3x) | Clean red alert box in margin (`ch5`/`ch6`) | Deafening 3-repeat siren drowning narration |
| **Radio / Comms Transmission** | Tier 1 | `radio_static_click.wav` | Clean radio box in margin | Mistaking soldier radio call for a System alert |

---

## 6. Character & Figure Showcase Motion (Tier 2 — Strict Budget!)

| Showcase Element | Eligible Moment | Localized Visual FX / Motion | Guardrail |
|---|---|---|---|
| **Masked Eye Glow** | MC / Male Lead / Female Lead cold glare, awakening, power reveal | Soft additive/screen glow **strictly masked to iris/pupil**, 60–80% opacity | Never bleed onto eyelids/hair; respect 3–5 panel cooldown |
| **Subtle Hair / Coat Sway** | Dramatic wind-swept stance, figure reveal | Gentle 2–4% localized warp/mesh sway on hair tips or coat hem only | Keep face & anatomy rock-solid |
| **Hand / Finger Micro-Motion** | Reaching hand ("take my hand"), clenching gauntlet, finger on trigger | Subtle 2–3° localized puppet pivot or zoom focus on hand | Never distort finger count |
| **Hero Breakout Pop-Out** | Iconic pose cropped at border (boots/legs, rifle barrel, outstretched arm) | Transparent `_popout.png` / `_popout.webp` on `ch4` matching `ch3` Ken Burns | Max 1–3 per chapter; ZERO generated background |
