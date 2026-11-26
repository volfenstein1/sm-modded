# HUD and camera investigation

## Current status

Experimental room projection implemented in `gba/render.iwram.c`.
The camera again uses its original 0..56 gameplay crop range. Hiding the
HUD adds eight to the stored offset, without changing the world-to-screen
mapping below the HUD. No blank margins or shared 24-pixel minimum remain.

For hidden-HUD frames, SNES lines 0..31 temporarily use line 32's room
register state and BG3 scrolling. BG1/BG2 scrolling and window edges retain
their original per-line values. The exact original state indices and BG3
offsets are restored BEFORE the next SnesHw_RunDisplay. This matters because
that function caches its output and skips unchanged runs.

ScrollRuns bypasses cached run metadata for projected lines and explicitly
splits at line 32. That metadata describes the unmodified SNES capture.
Helpers run from ROM to stay within the GBA's tight IWRAM budget.

This improves framing, but does not promise perfect centering at room edges.
The supplied save state had Samus Y=72, radius=24, layer1 Y=0, gameplay state
8. The former minimum crop of 24 put her center at screen Y=40. With crop 0
it is Y=64. Perfect centering there requires a different rendering policy.

## Findings and corrected assumptions

- The initial implementation modified cached capture arrays without restoring
  them. Showing the HUD again could retain room data in HUD scanlines.
- Copying scroll/window data from one line destroys per-line effects.
- Saying all effect data is missing above line 32 was too broad:
  CalculateXrayHdmaTable in src/sm_88.c builds a full-screen window table.
- The previous tests were confused by two ROM destinations: root sm.gba was
  updated while build-gba/sm.gba beside the user's states stayed old. Always
  update and hash-check BOTH release copies.
- The yellow cone in an earlier state also appeared in the SNES reference
  render from the same dump; its color alone did not prove a GBA defect.
- Save-state memory layout is tied to its exact executable. Do not use an old
  emulator state with a newly linked ROM as validation. Preserve the old ROM
  alongside the state, or reproduce from an in-game save/scenario.

## Rejected approaches

1. Crop only from SNES line 32: avoids projection, but loses camera range.
2. Apply that minimum in both HUD modes: prevents toggle jumps but worsens
   upper-room framing even with the HUD shown.
3. Negative crop with blank margins: improved centering but introduced visible
   inconsistencies. Reverted at the user's request; do not restore it.
4. Zoom or modifying room geometry: changes appearance/gameplay substantially.

## Validation so far

- Release and scenario builds pass with LLVM 22.1.8.
- `git diff --check` passes.
- Headless mGBA scenarios `xray-no-hud` and `power-bomb-no-hud` complete.
  Both toggle the HUD; captured X-ray, HUD-restored, and blast frames were
  inspected. This is limited coverage, not a general visual correctness proof.
- Earlier camera arithmetic checks covered toggle stability. They must be
  updated when changing the crop bounds; the old lower-bound assertion of
  SNES line 32 no longer describes this implementation.

## Remaining risks / next steps

- Verify the supplied ceiling/save-room case in an actual fresh run, including
  repeated HUD toggles. The current scenario rooms do not prove this case.
- Test projected rows with X-ray angled upward, power-bomb edges crossing the
  old HUD boundary, water/lava, fog, damage flashes, Ceres Mode 7 and doors.
- BG3 scrolling above line 32 is extrapolated from line 32 because its HUD
  values are not the room's. Effects varying vertically on BG3 can need a
  dedicated extension instead. Likewise, the room's line-32 register state
  does not preserve hypothetical register transitions inside those top rows.
- Check enemies/sprites culled by game logic above the original HUD area.
- If projection fails a specific effect, capture its registers/windows and
  fix that effect explicitly; do not silently reinstate the crop restriction.

## Reproduction tools and build

Use tools/mgba/smrun.c (local executable /tmp/sm-hud-smrun). It supports
STATE, SAVE, SHOT_ON, STOP_ON and memory DUMP; details are in its header.
Current scratch build: /tmp/sm-hud-fix-build22. It uses the existing
build-gba/_deps/llvm-project as SM_LLVM_SOURCE. The original build-gba CMake
cache references a different checkout, so do not build it without reconfiguring.

Configure SM_SCENARIOS=ON and
SM_SCENARIO_ONLY=xray-no-hud,power-bomb-no-hud, then run:

```
SHOT_ON='tour: shot' STOP_ON='scenario: all done' /tmp/sm-hud-smrun \
  /tmp/sm-hud-fix-build22/sm.gba 20000 '' /tmp/projection-
```

Scratch captures and logs are under /tmp/projection-* and /tmp/projection.log
and can disappear. Reconfigure SM_SCENARIOS=OFF for a playable release.
Use PATH=/usr/lib/llvm22/bin:/usr/bin:/bin for configuration and builds.
Never distribute the scenario build as the normal playable ROM.

## Latest X-ray state: yellow wash and HUD glyphs (2026-11-13)

User supplied build-gba/sm.ss2, matching release SHA256
64c5e16d2e74f26b5dc4264e39050ae0cb79bc3f3021265a1448180859087ac7.
Reproduced the yellow wash outside the cone. SNES reference from the identical
capture has no such wash. The renderer reports mixed BG3, not solid tint.

Confirmed cause experimentally: with the original ROM/state, restoring ONLY
GBA BG3 palette entries from captured SNES CGRAM removes the yellow wash.
Scratch proof: /tmp/scan-palette-proof.c and /tmp/scan-restored-1.png;
original /tmp/scan-latest-1.png, reference /tmp/scan-ref.png.

UpdatePalette now reconverts BG3 colors when its tint changes, even without
CGRAM changes. FindBlast also invalidates its eight-frame classification cache
when the sampled viewport bounds change (HUD toggle/camera movement).

The palette experiment revealed HUD lettering in the projected rows. X-ray
can reuse HUD map 0x5a as its black subscreen. ProjectRoomAboveHud now samples
BG3 below the four glyph rows when that map is not on the main screen.
Other BG3 maps retain the existing projection. This is a specific compatibility
rule, not a general reconstruction of arbitrary HDMA above the HUD.

Release build passes. The isolated palette intervention was verified visually
on the exact supplied state; the newly linked executable must be tested from
a fresh run, not by loading that state into a different binary. The tile-row
handling still needs fresh-run visual coverage, as do the previously listed
water/fog/Mode-7 cases. Both playable ROM destinations are updated together.

## Automated HUD regression suite

`tools/hud_regression.py` builds three scenario cartridges from the same source
with visible, hidden, and alternating HUD policies. It does NOT overwrite the
playable ROM copies. Use a dedicated, already configured scratch build with the
GBA toolchain, ROM and compiler-rt source configured; the runner changes its
SM_SCENARIOS, SM_SCENARIO_ONLY and SM_HUD_TEST_MODE CMake cache settings.

```
PATH=/usr/lib/llvm22/bin:/usr/bin:/bin python3 tools/hud_regression.py \
  /tmp/sm-hud-smrun /tmp/sm-hud-fix-build22 /tmp/hud-regression-new
```

The output directory must not exist. Requires Pillow and NumPy. Default coverage:
- X-ray in room 9E9F (the user's statue-room regression) and room 94FD;
- upward/downward scan sweeps, with a shot every scripted frame;
- a power-bomb explosion with 160 consecutive shots;
- save-room spawn, jump/landing and pause/resume;
- lava, rain/door travel, fog with power bombs, and Ceres Mode 7 scenes.

The toggle policy changes every 16 scripted frames. Dense scenarios capture
immediate and delayed results across those transitions. The test policy sets
renderer visibility directly, so all runs have identical game inputs. Existing
xray-no-hud and power-bomb-no-hud scenarios retain coverage of actual Select
input. Loading a station through the developer spawn exercises the load path;
it is not a complete SRAM-save/reload test. Dedicated damage-flash coverage and
more liquid/fog rooms remain useful additions.

For each matching shot the runner checks room, game state, Samus and engine
camera coordinates, plus normalized renderer camera offset. It compares RGB
pixels below row 24 when either image has a HUD, otherwise the complete frame.
There is NO tolerance/allowlist. It fails on incomplete runs, missing pictures,
camera/game differences, or any changed comparison pixel. Artifacts include
all screenshots and memory dumps, per-build symbols and ROM SHA256, configure/
build/run logs, three-panel failure images, and report.json. Large dense runs
need hundreds of MB to several GB. Nonzero exit status means failure.

Top 24 rows need independent reviewed references. Pass `--goldens DIR` to compare
ALL hidden screenshots in full against same-named reviewed PNGs. Missing golden
images fail. Do not bless output automatically: inspect the effect boundary and
compare against original captures/reference rendering first. No goldens are
committed yet, so without that option the report explicitly says
`goldens_checked: false`. Pairwise agreement alone cannot prove the new top rows
are correct.

Quick subset: add `--scenarios hud-xray,hud-power-bomb,hud-save-room`.
Initial subset run: 304 paired shots; 97 pixel-comparison failures, all X-ray
(65 hidden, 32 toggled). Camera/game checks, power-bomb and save-room comparisons
passed. These are retained as real regressions to investigate, not waived by
relaxing thresholds. Artifacts: /tmp/hud-regression-first. The comparator itself
was checked with synthetic HUD-only changes and a single changed gameplay pixel.

After testing, restore a scratch build for release with SM_SCENARIOS=OFF and
SM_HUD_TEST_MODE=-1 before copying any resulting cartridge to playable locations.

Full default suite result: 405 paired shots across eight scenarios, all runs
completed. The same 97 X-ray pixel failures remain; no additional failures in
statue-room X-ray, lava, rain/doors, fog/power bombs, or Ceres captures. This is
sampled scenario coverage, not a guarantee that every frame/effect is correct.
Artifacts: /tmp/hud-regression-full (about 483 MB), report.json for details.

## Full validation run (2026-11-13)

Scope: release build, complete HUD matrix, unrestricted gameplay scenario list,
all-room visual tour, decompressor differential tests, Python/shell syntax and
whitespace checks. The optional audio-oracle recording mode was not run (these
changes concern rendering/input). Top-row golden images are still not supplied.

- Release rebuild: success; SHA256 matches both playable ROMs:
  601ad318458d159ff5005af5ab7313d932f7fd1f3901d9f0b4c63938dd1b0d01.
- HUD matrix: 405 paired shots; exactly the previous 97 X-ray pixel mismatches,
  no new failures. Report: /tmp/hud-final-tests/report.json.
- Decompressor: 3,593 streams (3,000 random + 593 ROM), zero differences, zero
  skipped streams. Log: /tmp/decompress-final.log. Unicorn 2.1.4 installed into
  /tmp/sm-test-venv for this test.
- Room tour: reached `tour: done`, 252 captured rooms. The SNES-reference
  comparison is an accuracy report, not a regression pass/fail threshold.
  Worst room d7e4: 9.6% differing pixels by the existing >48-channel threshold.
  Artifacts: /tmp/sm-room-tour, rank.txt and log.txt.
- Full scenario list: 245 selected, 243 completed. `boss-crocomire-full` and
  `boss-golden-torizo-full` did not complete. Do not call this suite green.
  Completion audit: /tmp/sm-all-scenarios/completion-audit.json.
- Python compilation, shell syntax and git diff --check: pass.

The scenario run used JOBS=4, CHUNK=4, FRAMES=180000. Crocomire remained in a
boss-state waiting loop and generated tens of thousands of captures. Temporary
storage quota was exhausted, damaging 6,665 Crocomire captures; these were
quarantined in /tmp/sm-all-scenarios/incomplete and excluded from comparisons.
The two scenarios behind it were rerun separately with a 60,000-frame budget;
Crocomire-bombs completed, Golden-Torizo-full did not. The other completed
scenarios were not silently skipped. 31,756 validated captures remain.

To preserve the run within disk limits, completed dumps were gzip-compressed
in place, retaining their filenames; auxiliary .vram/.pal/.oam/.io dumps were
removed from the large scenario output. PNGs and EWRAM/IWRAM needed by the
reference renderer remain. tools/room_compare.py and tools/snesref.c now accept
both raw and gzip dumps. This was checked against an identical raw/compressed
capture: variable reads and output reference PNGs match byte-for-byte. Workspace
relocation was attempted but abandoned because that filesystem was also nearly
full; temporary workspace copies were removed after recovery.

Scenario report artifacts are under /tmp/sm-all-scenarios; these paths are
scratch storage and can disappear. No scenario cartridge was copied over either
playable ROM. Both ROM hashes were checked again after testing.

The recovered scenario report completed successfully: 31,756 validated captures,
31,408 compared with the SNES reference and 348 squashed-screen captures skipped
by the existing comparator. All 245 scenario names appear in summary.txt; the
two incomplete boss scripts are explicitly marked `(cut short)`. Results:
/tmp/sm-all-scenarios/summary.txt and compare.txt. Report-generation success does
not turn incomplete gameplay scripts into passes or establish a pre-change
visual baseline. The optional audio oracle and reviewed top-row goldens remain
outside this run's coverage.

## Fixed boss scenarios (2026-11-13)

The isolated longer-budget reruns reproduced script problems rather than a
storage-only failure. Golden Torizo stayed at 13,500 HP with Samus below him.
Code inspection found the wake trigger in Torizo_Func_9: x>368 AND y>320. The
old script stopped near x=330, leaving the boss dormant. It now enters the
trigger region before attacking. Crocomire's jumping volleys missed mouth
height and failed to push him into the lava.

Both scripts now use an optional `N,DY extension to the existing enemy-relative
positioning command: maintain horizontal distance N and vertical offset DY,
with signed DY. Crocomire uses -40 (mouth height); Golden Torizo uses +8 after
waking. This is a deterministic targeting fixture, not an ordinary controller-
only playthrough. It changes Samus's positioning, not enemy HP, damage, phase
variables or defeat flags. Existing horizontal-only users retain their behavior.

Crocomire fires real super missiles until his fall, then waits for the melt,
skeleton run and defeat flag. Golden Torizo first exercises super-missile
catches, then fires charged beams until HP zero, and waits for enemy removal.
Both exit through the intended room door after the actual death sequence.

Conditional-loop exhaustion now logs `scenario: failed`, aborts that scenario,
and cannot fall through into later scripted actions as if the condition passed.
The report parser records the failure; reports exit nonzero for failed or
truncated scenarios. The HUD runner rejects failed/aborted scenario runs too.
Parser regression tests: `python3 -m unittest discover -s tools -p
 'test_scenario_report.py'` (two tests, both pass).

Validation: both scripts completed together, then independently with 40,000-
frame limits and full screenshot capture. Crocomire finished at emulator frame
7,527 with defeat flag 2. Golden Torizo finished independently at frame 7,124,
with HP zero, enemy slot cleared and defeat flag 4. No timeout/abort markers.
Independent reference report: 409 Crocomire shots (worst difference 0.8%) and
86 Golden Torizo shots (worst 0.5%). These are reference accuracy metrics, not
exact-pixel pass thresholds. Artifacts: /tmp/boss-fixed-tests/summary.txt,
compare/, raw/, and shots/. Both tests now finish well inside the original
frame budgets. Playable ROMs were not replaced with scenario cartridges.
