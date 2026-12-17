# Security and moderation review — installer v1.4

This file documents the **actual released binary**, not an unrelated rewritten
installer. The exact executable was rebuilt from the included sources and
compared byte for byte.

## Release identity

- File: `Wicked_Seed_Arabic_Setup_v1.4.exe`
- Size: 1,388,032 bytes
- SHA-256: `23f3ff28b2bfe02ee0ebb172c4fefdfc725a7c1eb3c3faa45a953d75b0830670`
- Embedded patch: `installer/delta.bin`, 1,244,148 bytes
- Patch SHA-256: `30e32d6d4661accd9df0474b1fb548ca73024d8ea2993abc09ae7ca58168424a`

The executable is **not digitally signed**. It is a small native Win32
application built with GCC/GNU binutils; the build script converts verified
PC-relative relocations from the GCC object to standard COFF relocations and
links a standard PE using GNU `ld -m i386pep`. The source includes the exact
release timestamp/checksum reproduction step. The application manifest requests
the current user's permissions (`asInvoker`), not automatic elevation.

## Inspectable runtime scope

The installer source is `installer/setup.c`. Inspect the worker function
`execute`, source verification functions, the stage/commit/rollback code, and
`entry` for the GUI. The standalone installer contains no runtime downloader,
networking code, PowerShell execution, process injection, registry
modifications, persistence mechanism, or credential collection. It does not
contact a server to apply the patch. It checks the process list solely to stop
installation or restore while the game is open.

The installer imports Windows APIs from **KERNEL32.dll, USER32.dll, GDI32.dll,
SHELL32.dll, and OLE32.dll** for file operations, process enumeration, threading,
GUI, and the folder picker. The complete explicit import list is in
`installer/build_standard.py` and declarations in `installer/win.h`.

The only game files targeted are:

| Asset | Original SHA-256 | Arabic v1.4 SHA-256 |
|---|---|---|
| resources.assets | d56e041df1f1d97006ca2ca18fbb3afaf98698d0d413c896ba3dd6c326251e6b | b9d42adbb5816f08588362464901463b8bcf94bc37e56abacf0f2f3abbe04275 |
| sharedassets0.assets | 25146ee1c787c3ee7a6a42af178e8e9aa5fe7c8a1bd04e64d8f6d38390e38bbe | 40ba34a979015266d2293afe207787431e70ab3fb65d381ab17a6e4a9d33294b |

Only matching original assets or recognized v1.1, v1.2, v1.2.1, v1.3 or v1.4 translation assets are
accepted, including verified backups. Staging and backup files use suffixes
`.arabic-stage-*.tmp`, `.arabic-previous-*.tmp`, and
`.arabic-original.bak` beside the selected files. The tool verifies available
inputs and both staged outputs before replacing game files. The error path
attempts rollback and preserves verified backups. It does not target saves.

## Data-only patch format

`delta.bin` is not executable code. All integer fields are little-endian. The
two entry streams are delimited by offset/length in `entries.h` and
`patch/release-manifest.json`.

| Opcode | Following data | Meaning |
| --- | --- | --- |
| 0 | None | End of stream |
| 1 | uint32 original_offset, uint32 length | Copy that byte range from the matching original asset |
| 2 | uint32 length, length literal bytes | Append these bytes to the reconstructed asset |

There are no other supported commands. The engine checks source bounds,
output bounds, stream termination, file size, and SHA-256. The supplied patch
contains the new localization bytes, the licensed font, metadata changes, and
small literal snippets needed for exact reconstruction. It is not a full
original game asset. Run `python3 tools/verify_release.py --data-only` to parse
the command streams without executing the installer.

`resource_input.bin` contains Windows icon, version-information and application manifest resources. Its exact input is reproducible using the included `setup_icon.ico` and generator `tools/generate_resource.py`. The original artwork is not separately distributed.

## Independent checks

1. Verify the distributed binary against the release SHA-256.
2. Inspect the C source, explicit imports, and deterministic build script.
3. Rebuild and compare the resulting executable hash (see README).
4. Optionally use a privately owned, unmodified game copy with
   `tools/regenerate_patch.py` to reproduce the delta and all output hashes.
5. If running dynamic tests, use a disposable Windows VM or test copy of the
   supported assets, not a player's live game install.

## Scope of v1.4

This release audits all six localization tables and updates 266 text records,
including 35 concise tutorial rewrites. The font asset and installer icon are
unchanged. The installer recognizes the exact v1.3 game-file hashes in addition
to v1.1 and v1.2/v1.2.1, and still requires valid original backups.

## Test record and limitations

- The released v1.4 executable was rebuilt byte-for-byte from this source on
  Linux using the documented toolchain.
- All 3,522 localization records were regenerated and checked, including
  3,520 non-empty strings.
- The patch regeneration independently reproduced the exact release delta and
  verified both output SHA-256 hashes.
- The native installer engine is exercised with mock Win32 file APIs on Linux using a fixture reconstructed from the exact prior v1.3 data patch and verified against the v1.3 asset hashes. Clean installation and restoration are also exercised. v1.2 and v1.2.1 use identical game-file hashes.
- Actual Windows GUI and in-game appearance of the new lines have not been tested in this environment. The width and height budgets are estimates; the Daybreak campaign has not been played here. These checks do not claim malware-scanner or Nexus moderator clearance.

The test-only `installer/test_pe.c` maps the built PE into a local Linux test
process and supplies mock API functions. It is **not linked into or shipped as
part of the Windows installer**. For an optional engine test, build
`test_pe.c` with GCC and use a separately copied game-data directory:

```bash
gcc -O2 installer/test_pe.c -o test_pe
# Assume ./test-fixture/Wicked Seed_Data contains ONLY copies of matching assets.
./test_pe ./Wicked_Seed_Arabic_Setup_v1.4.exe "$(pwd)/test-fixture" 0
./test_pe ./Wicked_Seed_Arabic_Setup_v1.4.exe "$(pwd)/test-fixture" 1
```

The third argument means 0 = install; 1 = restore. An optional fourth argument
injects a rename failure for rollback tests. Never point these tests at live
game files.

This repository provides evidence for an independent moderation review. It
does not assert that security software or Nexus Mods has approved the file,
and does not bypass or disable quarantine or security checks.
