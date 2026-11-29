================================================================================
[GLOBAL RULES] — MANHWA RECAP & SHORTS PRODUCTION STANDARDS
================================================================================

1. STORYTELLING & NARRATION
- 0:00–0:45 HIGH-STAKES HOOK: Open cold in `0:00–0:08` with MC identity + immediate status clash, moral outrage, or handicap stakes (ZERO meta intros like "Today I bring you..."). Escalate into the first gripping confrontation by `0:45` at a brisk `~2.0–3.5s/panel` Hook pace (`~3–5 cuts / 10s`) using active conversational narration.
- Beat-by-beat third-person narration (NOT a high-level summary) after the cold open; zero frozen static holds `> 6s`.
- 100% canon-accurate to the source manhwa; never alter plot events or invent details.
- Consistent character names and lore terminology across all chapters, long recaps, and Shorts.
- CROSS-CHAPTER SEAM CONTINUITY & RECAP-OVERLAP GUARD (MULTI-AGENT SAFE): Before TTS or chapter approval, inspect the last 3 beats/panels of `Ch N-1` side-by-side with the first 4 beats/panels of `Ch N`. If `Ch N` opens by replaying `Ch N-1`'s ending cliffhanger/flashback, skip/trim duplicate opening beats so events are never narrated twice, and enforce exact `lore_bible.md` / `continuity_ledger.json` naming across every boundary.

2. CROSS-PAGE STITCHING, VISUAL CONTINUITY & TALL-PANEL RULE
- STITCH BEFORE READING & CROPPING (NEVER READ RAW FILES SEPARATELY): Always stitch ALL consecutive raw `.webp`/`.png` files of a chapter into ONE continuous vertical canvas FIRST (`stitch_and_slice.py`), then read the chapter through overlapping stitched viewing slices before planning crops.
- VISUAL CONTINUITY FIRST (NO BLIND SPLITTING OF CONTINUOUS ARTWORKS): NEVER mechanically slice a single continuous tall illustration (full-body reveals, arm-to-weapon pans, unbroken vertical combat cascades) into disconnected crops just to satisfy an aspect-ratio rule.
- Choose each panel's presentation intentionally by eye:
  1. **FULL-VIEW FIT ONLY (NO ZOOMED VERTICAL SCROLLING & MAX AR `h/w <= 2.2`)**: Display 100% of every panel fitted inside `(1710, 966)` on `1920x1080` with gentle Ken Burns (`1.00 -> 1.04`) — NEVER zoom in and pan vertically (`pan_down`/`pan_up` disabled permanently). NEVER bundle white-gutter-separated panels (`>= 40px` white band) into one PNG, and split any tall art exceeding `h/w > 2.2` at natural beat/visual boundaries so every panel renders `>= 440px` wide on 1080p fit without cutting faces or dialogue.
  2. **90° Horizontal Rotation (`rotate_ccw` / `rotate_cw`)**: For sideways-drawn webtoon spreads, wide scenic landscapes, or wide action panoramas that read naturally as `16:9` horizontal — verify sky/gravity/heads are right-side-up, and never rotate upright character portraits sideways.
  3. **FULL-BLEED IMPACT PANEL**: For a Tier-3 action climax or genuinely wide battle/crowd panel, rotate upright first if needed, then fit edge-to-edge `1920x1080` with ZERO blurred sidebars; keep faces, heads, and SFX text unclipped and cap at 1–2 per chapter.
- Standalone speech or thought bubbles floating on a blank background outside a drawn art panel are NOT accepted as art panels. (Speech/thought bubbles located *inside* a drawn art panel are acceptable.)
- Strip all white webtoon gutters, internal horizontal white bands (`>= 40px`), outer padding margins, scanlation banners/logos/corner watermarks, and blank/pure-color slabs (not even a 3px sliver on any edge).
- WHITE-GUTTER OVERHANG RULE: Strip all white outer webtoon margins flanking protruding black nameplates or speech bubbles so pure art panels have zero white sidebars.
- HERO POP-OUT EXTENSIONS: Reserve transparent `_popout.png`/`_popout.webp` limb/weapon extensions strictly for 1–3 iconic Tier-2/3 character panels per chapter (ZERO generated background art).

3. PURE ART CENTER PANELS, FLOATING OVERLAYS & LOCALIZED FX
- When a UI/System/HUD/Chat window appears floating outside main art, extract it 100% intact (4 rounded borders unclipped, transparent exterior corners via flood-fill, zero attached art/hair), crop it OUT of `pXXX.png`, and float it in margins (`ch5`/`ch6`) strictly while narrated without covering character faces.
- NO generic full-screen procedural particle/VFX spam (`ch8` dust/dots disabled permanently).
- Localized, subject-masked FX/motion (eye glow masked to iris, subtle hair/hand motion, directional slash/tracer aligned to drawn blade/fire path) is reserved ONLY for Impact Tier 2/3 panels within the anti-annoyance budget (max ~10–18% of panels).

4. AUDIO, BGM & SFX DISCIPLINE
- BGM Volume & Zero-Overlap Rule: Keep BGM quiet (`vol = 0.037` for long recaps, `vol = 0.025` for Shorts), single BGM bed with clean 19-frame loop crossfades and ZERO overlapping BGM tracks.
- REAL RECORDED/DOWNLOADED STUDIO SFX ONLY (zero fake NumPy-synthesized audio), physically matched to each specific on-screen action (no random reuse, no random transition whooshes, no gunshot spam).
- PANEL-CUT SFX SYNC RULE: Lock every SFX directly to the exact cut-in frame (`panel_start_frame + 0`) of the panel showing that action.
- Narrator voice: Kokoro `am_puck` (`1.10x` long recap, `1.14x` Shorts), 24kHz mono 16-bit, RMS leveled ~`0.107`.

5. LONG RECAP FORMAT (1920x1080, 25fps H.264 + AAC — `@ainzmanhwa` KINETIC MULTI-PANEL ENGINE + BGM/SFX/FX)
- NATIVE NON-DESTRUCTIVE VSE PIPELINE (`1 PNG/panel` — zero pre-baked `_soft.jpg` / `_shadow.png` disk bloat):
  ch1+ch2 & ch3+ch4 = alternating active-panel blurred mirror backdrop (`cover * 1.18`, `color_multiply=0.52`, `GAUSSIAN_BLUR 120px`, 10f smooth crossfade)
  ch5 / ch6 = monochrome dimmed history panel slots (`VSE_InactiveMono`: 100% grayscale + `0.45` brightness + shadow) shifting smoothly left or right/behind
  ch7 = active full-color panel (`VSE_AinzCard`: dark ambient outer drop shadow ONLY — zero purple/colored border or glow) using 7 alternating `@ainzmanhwa` layouts (`single_center`, `conveyor_2_right`, `conveyor_3_strip`, `overlap_left`, `floating_tilted`, `vertical_inset_slash`, `full_bleed`), 100% solid `blend_alpha=1.0`, 11f cubic ease-out slide entry + gentle `LINEAR` drift, strictly 2-keyframe `LINEAR` zoom (`1.00 -> 1.035`, zero bouncy scale pumping)
  ch8 = EMPTY (generic procedural particle spam banned permanently)
  ch9 = localized subject-masked FX (`eye_glint`, `slash_arc`, `magic_fire_glow`, `injury_pulse`) or hero `_popout.png` synced to `ch7` keyframes (8–15% max, MC/Heroines/Bosses/Climax only)
  ch10 = in-story floating System/Chat UI overlays ONLY (opening manhwa name/title/chapter lower-third cards BANNED on all series)
  ch11 = Narration VO (`am_puck`)
  ch12/ch13 = Real studio SFX locked to `offset_f = 0` on panel cut-in frame
  ch14/ch15 = Seamless BGM bed (`vol = 0.037`, zero overlap)
- Build all chapters sequentially into ONE master `.blend` file with `Video Editing` workspace active, with Blender 5.3 sharp smooth-preview defaults (`se.use_prefetch = True`, `se.use_cache_final = True`, Preview `proxy_render_size = "SCENE"` for full 1080p sharp preview).

6. VERTICAL SHORTS FORMAT (1080x1920, 25fps H.264 + AAC) & THUMBNAILS
- ONE single full-screen `1080x1920` panel at a time, static `scale = 1.00`, NO cut faces/eyes/chins, NO split 2-panel layouts.
- Subtitles: 1–2 words at a time (`#e7ff00`, thick black stroke + hard drop shadow, centered ~10% below center `offset_y = -192`), synced to exact spoken word timestamps via `faster-whisper`, ONE SINGLE FIXED FONT SIZE and FIXED typographic baseline.
- Ending: Punchy cliffhanger question (e.g., "Will he survive?") — ZERO "watch full recap on our channel" CTA.
- Cover thumbnail embedded at Frames 1–2 (`ch6`); NEVER put `#shorts` in a Short's Title (Description only).
- High-CTR Thumbnails & Titles (`hook-thumbnail-playbook.md`): bright high-contrast visual readable in `0.5s`, instant status/power contrast, `1–3` neon `#FFEE00` outline words + bold yellow arrow (never covering faces), and `[Setup] + [Shocking Twist]` title with `3–5` ALL CAPS trigger words.

7. MANDATORY VISUAL QA & HOOK ARCHIVING
- Run `panel-hygiene-check --strict --contact-sheet ...`, `panel-continuity-check`, sequential **Cross-Chapter Seam Audit** (`Ch N-1 -> Ch N`), `impact-fx-sfx-director`, and `anti-slop-manhwa` on every chapter; visually inspect EVERY panel on `panels_contact_sheet*.jpg`, `continuity_qa.jpg`, AND rendered Blender preview frames before moving on or rendering MP4.
- Tag standout `hook_candidates` (`power_flex`, `disrespect_then_flex`, `disguise_reveal`, `romance`) per chapter in `work/hook_candidates.json` for assembling the opening `ch000` cold-open hook after all chapters complete.


================================================================================
[THIS MANHWA RULES — <MANHWA TITLE>]
================================================================================

1. MASTER BLEND PROJECT STRUCTURE
- Master `.blend`: `<project_dir>/<slug>.blend`

2. UI OVERLAYS & SERIES-SPECIFIC PANEL RULES
- <Specify System Status Windows / Chat Boxes / Magic HUDs / Forbidden pure-black or pure-white panel rules>

3. CANON CHARACTER NAMES, FACTIONS & LORE
- Protagonist: <Name>
- Key Characters (Male/Female Leads, Rivals, Antagonists): <Names>
- Key Locations, Factions & Lore Terms: <Terms>

4. SERIES AUDIO & SFX PALETTE
- <Specific weapons/magic/environment SFX cues unique to this series>

5. THUMBNAILS & SHORTS NOTES
- <Cover concepts, hook scenes, standout Female/Male Lead panels>
