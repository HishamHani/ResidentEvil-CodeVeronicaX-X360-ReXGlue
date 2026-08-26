#!/usr/bin/env python3
from __future__ import annotations
import argparse
import hashlib
import re
from pathlib import Path


def ascii_strings(data: bytes, minimum: int = 6):
    pat = rb"[\x20-\x7e]{%d,}" % minimum
    for m in re.finditer(pat, data):
        yield m.start(), m.group().decode("ascii", "replace")


def main() -> None:
    parser = argparse.ArgumentParser(description="Small non-decrypting RECVX XEX sanity probe")
    parser.add_argument("xex", nargs="?", default="game/Default.xex")
    args = parser.parse_args()
    path = Path(args.xex)
    data = path.read_bytes()

    print(f"file:    {path}")
    print(f"size:    {len(data)} bytes")
    print(f"magic:   {data[:4]!r}")
    print(f"md5:     {hashlib.md5(data).hexdigest()}")
    print(f"sha256:  {hashlib.sha256(data).hexdigest()}")

    needles = ("Bio_cv.exe", "xboxkrnl.exe", "xam.xex")
    print("\ninteresting strings:")
    seen = set()
    for off, value in ascii_strings(data):
        if any(n.lower() in value.lower() for n in needles) and value not in seen:
            print(f"  0x{off:08X}: {value}")
            seen.add(value)


if __name__ == "__main__":
    main()
