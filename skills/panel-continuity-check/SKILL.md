---
name: panel-continuity-check
description: >-
  Use after planning or extracting manhwa chapter panels to audit cross-page
  visual continuity, prevent mechanical slicing of continuous tall artworks,
  verify 100% narrative beat coverage (no skipped scenes), and check
  chronological VO sync and face-crop safety.
---

# Panel Continuity Check

Never trust raw file boundaries or unverified crop coordinates. This skill verifies that your extracted panels read smoothly as **one unbroken human reading experience** with zero missing beats, zero accidental seam splits, and zero sliced continuous artworks.

## Procedure

### 1. Run the Automated Continuity Auditor

```bash
python3 ~/.gemini/config/skills/panel-continuity-check/scripts/audit_continuity.py \
  --stitched "<work_dir>/stitched.png" \
  --seams "<work_dir>/seams.json" \
  --manifest "<work_dir>/crops.json" \
  --panels-dir "<work_dir>/panels" \
  --contact-sheet "<work_dir>/continuity_qa.jpg"
```

*(If `--panels-dir` is omitted, the script renders the contact sheet directly from `crops.json` slices on `stitched.png`.)*

### 2. Visually Inspect `continuity_qa.jpg` (Mandatory)

Open `<work_dir>/continuity_qa.jpg` with `read_file` and verify every flagged item by eye — numbers detect risk, **your eyes make the final call**.

### 3. Enforce All 5 Continuity Gates

1. **Cross-Page Seam Integrity (`SEAM_SPLIT_RISK`)**:
   - Check every crop whose `y1` or `y2` lands near a red `SEAM` in `seams.json`.
   - If artwork continues across the raw page boundary (e.g., head on page `N`, torso/weapon on page `N+1`), **merge the crop across the seam** on `stitched.png`.
2. **No Blind Slicing of Continuous Art (`CONTINUOUS_SPLIT_RISK`)**:
   - Inspect adjacent crops with tiny vertical gaps (`<= 35px`).
   - If they belong to ONE continuous tall illustration (full-body reveal, arm-to-weapon pan, unbroken vertical combat cascade), merge them into a single `tall_full` panel fitted inside `(1710, 966)`.
   - Actively check for sideways-drawn widescreen spreads (wide battlefields, panoramas, wide clashes) that should be `rotate_ccw` or `rotate_cw` instead of being left tiny & vertical, and verify in `continuity_qa.jpg` that rotated panels sit right-side up (never upside-down and never upright portraits rotated sideways).
   - Conversely, if distinct stacked panels were accidentally merged into one tiny unreadable strip, split them cleanly at their true panel gutters.
3. **100% Narrative Coverage (`SKIPPED_ART_GAP`)**:
   - Inspect every uncropped vertical gap `> 800px` flagged with drawn art variance.
   - Confirm each gap is genuinely non-panel filler (blank gutter, scanlation banner, standalone void bubble, or already-extracted floating UI window).
   - **NEVER** skip combat beats, monster/lore explanations, or MC / Female Lead / Male Lead conversations — restore any skipped narrative art panel immediately.
4. **Reading Order & Pacing (`ORDER_REVERSAL` & Hold Duration)**:
   - Confirm panel order flows monotonically down `stitched.png` (`next.y1 >= prev.y1`), unless explicitly marked `"flashback": true` or intentional intro hook.
   - Ensure no single static panel is frozen on screen for `> 5–6 seconds` in the Hook (`0:00–0:45`) or `> 8–10 seconds` in the body when adjacent unused art panels exist for that beat.
   - Confirm any extracted floating UI window (`ch5`/`ch6`) is NOT duplicated inside `pXXX.png` and does NOT linger after its panel cuts away.
5. **Portrait & Face Integrity**:
   - Check every character crop in `continuity_qa.jpg`: verify eyes, chins, foreheads, and tops of heads are 100% intact (unless an extreme artistic close-up in the original art).
6. **Cross-Chapter Seam Continuity & Multi-Agent Recap-Overlap Audit (Mandatory Before TTS)**:
   - Whenever multiple subagents/waves produce chapters in parallel, NEVER synthesize VO or finalize a batch until a sequential **Cross-Chapter Seam Audit** checks every boundary `Ch N-1 -> Ch N`.
   - Inspect the final 3 beats & closing panel PNGs of `Ch N-1` side-by-side with the opening 4 beats & opening panel PNGs of `Ch N`.
   - **Flashback / Recap Replay Guard**: Many manhwa chapters re-show the ending cliffhanger of `Ch N-1` in the opening 1–3 panels of `Ch N`. If detected, trim/skip those duplicate opening panels from `Ch N`'s `plan.json` (or bridge smoothly in one short clause without re-narrating the exact same event/dialogue twice).
   - **Canon & Pronoun Lock**: Enforce exact character, faction, and skill names from `lore_bible.md` + `continuity_ledger.json`, and fix any abrupt/unintroduced pronoun jumps across the seam before TTS.
