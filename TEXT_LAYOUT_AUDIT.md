# Text-layout audit — v1.4

The supplied original resources.assets and sharedassets0.assets matched
the known original SHA-256 and sizes. Inspection of class-49 TextAssets in
their serialized-object layouts found six localization tables with
string_key_id headers, plus non-localization TextAssets. All six tables
were checked against the original key sequence and the v1.3 Arabic source.

| Table | Records | Updated | Logical rewrites |
|---|---:|---:|---:|
| bestiary | 237 | 106 | 0 |
| challenges | 445 | 13 | 0 |
| combat | 241 | 95 | 31 |
| dialogue | 1006 | 2 | 0 |
| items | 723 | 20 | 0 |
| ui | 870 | 30 | 4 |
| **Total** | **3522** | **266** | **35** |

The only empty Arabic entries (ui_reset_desc and ui_green_label) were also empty
in the original localization. Numeric values and format placeholders are
unchanged relative to v1.3, verified for every entry. The release's shaping
script verifies the exact visual output and glyph coverage.

Combat tutorials: 33 pages, 95 body entries. 18-em estimated line width;
ordinary body entries capped at 2 lines, except the time tutorial's first
body entry (3 lines). The reported Combat 4 screen has four separately
shaped paragraphs, each with two lines. Introductory combat/dream tutorials
in the UI table were reviewed and four were shortened. Line width is an
estimate using an existing font file, not a measurement of live Unity UI.

Daybreak: 45 keys explicitly containing daybreak (23 dialogue, 13 UI,
5 challenges, 2 combat, 2 items). Reviewed all of these plus other keys
across the six tables, including the time and town tutorials. The presence
of translated Daybreak strings is verified. This is not a claim of playing
or testing the entire epilogue in the game. Text baked into imagery or in
other game files is outside this asset audit.

No original game data is distributed. A gameplay visual check at the
player's resolution is still necessary, especially for tutorial height,
subtitle sizing, bestiary entries, lengthy notes and the Daybreak campaign.
