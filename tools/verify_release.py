#!/usr/bin/env python3
"""Verify the public release's exact SHA-256 and the embedded patch input."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "patch/release-manifest.json").read_text())

def digest(data):
    return hashlib.sha256(data).hexdigest()

def sha_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def delta_stats(data):
    """Only three commands exist. Reject malformed streams and out-of-range copies."""
    for item in MANIFEST["files"]:
        pos = item["deltaOffset"]
        end = pos + item["deltaLength"]
        assert 0 <= pos < end <= len(data)
        commands = copied = literal = 0
        while pos < end:
            opcode = data[pos]
            pos += 1
            if opcode == 0:
                assert pos == end, "trailing bytes in delta stream"
                break
            if opcode == 1:
                assert pos + 8 <= end
                offset, size = struct.unpack_from("<II", data, pos)
                pos += 8
                assert offset + size <= item["originalSize"]
                copied += size
            elif opcode == 2:
                assert pos + 4 <= end
                size, = struct.unpack_from("<I", data, pos)
                pos += 4
                assert pos + size <= end
                pos += size
                literal += size
            else:
                raise ValueError(f"unknown patch opcode {opcode}")
            commands += 1
        else:
            raise ValueError("missing terminator")
        assert copied + literal == item["patchedSize"]
        print(f'{item["file"]}: {commands} commands, {copied} copied bytes, {literal} literal bytes')

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exe", nargs="?", type=Path, default=ROOT / MANIFEST["installerFilename"],
                        help="published or rebuilt v1.4 executable (optional)")
    parser.add_argument("--data-only", action="store_true", help="check patch data without an executable")
    args = parser.parse_args()
    data = (ROOT / "installer/delta.bin").read_bytes()
    assert len(data) == MANIFEST["deltaSize"] and digest(data) == MANIFEST["deltaSha256"], "delta SHA-256 mismatch"
    assert sha_file(ROOT / "third_party/DejaVuSans.ttf") == MANIFEST["fontSha256"], "font SHA-256 mismatch"
    assert sha_file(ROOT / "installer/setup_icon.ico") == MANIFEST["iconSha256"], "icon SHA-256 mismatch"
    delta_stats(data)
    if not args.data_only:
        exe = args.exe.read_bytes()
        assert len(exe) == MANIFEST["installerSize"], "installer size mismatch"
        actual = digest(exe)
        print("Installer SHA-256:", actual)
        assert actual == MANIFEST["installerSha256"], "installer SHA-256 mismatch"
        # The exact differential patch must be present as contiguous read-only data.
        assert exe.count(data) == 1, "embedded patch mismatch"
        print("Exact released v1.4 installer verified.")
    else:
        print("Patch data and font SHA-256 verified.")
