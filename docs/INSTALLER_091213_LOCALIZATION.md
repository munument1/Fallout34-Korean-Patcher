# Fallout34 0.9.213 compatibility and localization audit

Reference: user-owned Fallout34 0.9.213 installation, 2026-12-15. No converted game assets are included in the repository.

## Verified changes

- Added 1,147 exact text-fingerprint candidates to the two updated ESM plans (FO3 789, FNV 358). Existing translations and old converter variants are retained.
- Added 5,982 localized fields across 14 optional ESP/ESL files, including fixes, creatures, traveling traders, legendary enemies, power armor, workbenches, settlements, casino games and online.
- Added 14 MCM strings. The five installed MCM configs were translated (145 field occurrences, no unmatched display strings).
- Read selected Atomic Shop and casino resources from local GNRL BA2 archives when no loose copy is present. No archive or game plugin is bundled or modified.
- Casino: 178 reviewed display literals (blackjack 12, caravan 117, roulette 36, slots 13), exact SWF SHA-256 gating and reversible ABC string-pool edits. Script identifiers and ambiguous literals are not indiscriminately replaced.

## Local static validation

The full MO2 output was successfully generated from the actual 0.9.213 source ESMs. The input and output record/group structure and LAND bytes were verified.

| Input | Edited fields | Unmatched known translation keys |
|---|---:|---:|
| Fallout34.esm | 114,185 | 1,287 |
| FalloutNV34.esm | 218,829 | 21,480 |

The unmatched counts are version/identity/hash mismatches, not a count of actual remaining English lines. The preliminary field audit found 1,389 FO3 and 3,168 FNV unreviewed English candidates after the new exact-text reuse pass (including technical names and prior untranslated text).

Final add-on-only validation: 5,982 fields applied, zero unmatched selected plugin fields; 48 other candidate fields were deliberately not translated, including technical names or unresolved proper names. Atomic Shop: 88 UI literals, 8 bundle names, 961 item names; 3,512 item names remain unmatched. All four casino SWFs passed round-trip static validation. Papyrus display messages, full casino behavior, UI rendering and general in-game stability remain unverified. The KARMA add-on was not present in this test installation.

The 70-test regression suite passed. The prior HUD fix (HP/AP/방사능 and original glyph metrics) is included. The experimental converter UTF-8 binary patch is not part of this update.

Other installations may have different generated FormIDs or master lists. Translation requires matching field hashes and record identity; mismatches are preserved and reported. Settlement names additionally retain the legacy EditorID-based path. Do not interpret the report as a complete translation or a guarantee of in-game compatibility.


## Follow-up text reuse pass

An additional 3,234 ESM fields (FO3 776; FNV 2,458) were matched against existing translations using constrained formatting variants and structurally verified New Vegas text pairs. This brings the 0.9.213 ESM delta to 4,381 fields. Another 346 Atomic Shop names reuse unambiguous existing translations. Previous catalog variants are retained with ID/category/type/text-hash matching. The remaining preliminary ESM candidates number 613 FO3 and 710 FNV; 3,166 catalog names remain outside the selected mappings. The 70-test regression suite passed again. These follow-up mappings have not undergone a fresh full output or in-game validation.

## Residual localization pass and full rebuild

The next pass added 568 ESM fields (FO3 400, FNV 168), including 295 prior verified translations, 227 direct translations and 46 static-name adaptations; and 42 direct optional-plugin translations. It also added 1,822 catalog names (15 exact variants, 27 happiness-suffix mappings, and 1,780 glossary-generated names). Glossary results are not individually context-reviewed. The current ESM delta contains 4,949 entries; the preliminary residual lists contain 213 FO3 and 542 FNV candidates (including internal labels, developer notes and passwords). Six optional-plugin names remain intentionally untranslated.

The 70-test suite passed and a fresh full build on the actual 0.9.213 installation completed with status REVIEW_REQUIRED:

| Input | Edited fields | Unmatched known translation keys |
|---|---:|---:|
| Fallout34.esm | 115,361 | 241 |
| FalloutNV34.esm | 221,455 | 18,909 |

All 6,024 selected fields across 14 optional plugins matched. Atomic Shop: 3,129 / 4,473 item names translated; 1,344 remain. The four casino SWFs retain 178 translated literals. Source ESMs were not modified; record/group structure, LAND bytes and critical record counts were verified. Unmatched translation keys do not measure the number of untranslated visible strings. Papyrus display messages and in-game behavior remain unverified. This is not a complete translation.

## Catalogue completion and Papyrus notification pass

Added 26 main ESM mappings (FO3 8, FNV 18), including 16 dialogue fields reusing prior translations, 9 remaining display fields, and one map marker with an EditorID migration allowed only for the exact reference ESM SHA-256. Existing source text and translation fingerprints remain required. The version-specific ESM delta now contains 4,975 entries; the residual audit lists 205 FO3 and 524 FNV candidates, largely internal names, developer notes, sound cues and technical labels, not a count of visible untranslated strings.

Added 1,328 Atomic Shop name mappings and corrected 11 earlier names. Of 4,473 catalogue rows, 4,457 match (99.64%); 16 opaque model codes were left unchanged. The names use reviewed families and controlled variant descriptors; opaque abbreviations were retained when only the object kind was clear. Individual in-game context review is not complete.

Added hash-gated local translation of 12 PEX string table entries in four casino quest scripts, based on matching original PSC notification calls in the local archive. The file header, table indices, all nonselected entries and bytecode are preserved. Only translation deltas and the patcher are distributed, not original or modified game scripts. Other PEX files and in-game notification rendering remain unverified.

The 74-test suite passed. Full rebuild of the reference 0.9.213 install completed with status REVIEW_REQUIRED.

| Input | Edited fields | Unmatched known translation keys |
|---|---:|---:|
| Fallout34.esm | 115,369 | 233 |
| FalloutNV34.esm | 221,473 | 18,902 |

All 6,024 selected optional-plugin fields matched. Atomic Shop: 4,457 / 4,473 names. Casino SWFs: 178 strings. Casino PEX: 12 entries in four scripts, verified against original script bytecode. Source ESMs were not modified, and LAND bytes and record/group structure were preserved. Runtime testing remains necessary.

## Direct display-call audit

Re-audited the generated Pass6 ESMs rather than relying on source-only candidate lists. The actual remaining English candidate totals matched the previous inventory (205 FO3, 524 FNV). Added five exact existing dictionary mappings for M.A.R.Go.T. and two duplicated creature-effect names, leaving 204 and 520 candidates respectively. These remaining lists include non-display names, quest developer notes, sound directions, identifiers, passwords and intentionally retained acronyms; they are not a count of visible untranslated text.

The local-only audit tool `tools/audit_papyrus_display.py` walks PEX string references and typed instructions using the FO4 format cross-checked with [Champollion's reader](https://github.com/Orvid/Champollion/blob/main/Pex/FileReader.cpp) and [opcode definitions](https://github.com/Orvid/Champollion/blob/main/Pex/Instruction.cpp). Reproduce with `python tools/audit_papyrus_display.py <converted-install-folder> <local-report.json>`. The 0.9.213 audit inspected 20,071 archive/loose PEX occurrences (19,976 distinct paths); 28 unique candidate binaries were instruction-parsed, with no parse failures. Direct literal arguments to Debug.Notification / Debug.MessageBox were checked for exclusive string-table references. Added 34 new entries across 14 more scripts, including NVSS, workshops, the Atomic Shop, patrols and core alerts. The earlier casino source-verified 12 entries remain. No broad string replacement, recompilation, or translation of arbitrary code/identifier strings was used.

The schema-2 PEX manifest uses an explicit script/archive allowlist, exact binary and string hashes, loose-file precedence, and rejects conflicting copies of a shared script. Matching shared FO3/FNV copies generate only one loose override. Dynamic expressions not independently verified, non-PEX hardcoded DLL text, and actual runtime display remain outside this pass.

Full reference-install rebuild completed with REVIEW_REQUIRED. All 75 tests passed; all 18 selected scripts and 46 entries were generated, with their complete post-string-table bytecode and every nonselected string independently verified unchanged. Source ESMs and LAND/record/group structure were preserved.

| Input | Edited fields | Unmatched known translation keys |
|---|---:|---:|
| Fallout34.esm | 115,370 | 233 |
| FalloutNV34.esm | 221,477 | 18,902 |

All 6,024 selected optional-plugin fields still match; 4,457 / 4,473 Atomic Shop names and 178 casino SWF strings remain applied. Main 0.9.213 delta: 4,980 mappings. A successful structural build does not establish in-game compatibility.

## In-game HUD follow-up (2026-12-15)

HeadlessHarness 0.3.0 on Fallout 4 1.11.240.0, 2560x1440, separate MO2 profile: launch, FO3 Megaton and FNV Atomic Wrangler cell loading, Korean object/NPC names, Pip-Boy, HP/AP, quest notifications and a localized Papyrus startup notification were verified. The initial Korean radiation label was visibly clipped. The sole translation key `$RADS` in the bundled UTF-16LE `Interface/Translate_en.txt` was shortened to the Korean radiation unit (rad). Both font faces fit inside the original RADS advance. Captured real HUD frames show +7 and +25 with the complete Korean label and radiation icon. No HUDMenu.swf, fonts or game plugins were changed by this follow-up. All 76 automated tests passed. Full casino UI, terminal body, dialogue, Atomic Shop, workbench, other resolutions and alternative HUDs remain unverified. Classic New Vegas Skill System's own English level-up UI is outside this fix.

Final label decision: restore the original English RADS label to match HP/AP. Real HUD captures confirmed +7 RADS and +25 RADS fully visible; the Korean rad label above was an intermediate candidate. All 76 tests passed again.
