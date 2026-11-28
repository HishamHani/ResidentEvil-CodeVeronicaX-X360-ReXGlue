#!/usr/bin/env python3
"""Apply Android-only extensions of existing libc++ compatibility paths."""
from pathlib import Path
import sys

sdk = Path(sys.argv[1])

def edit(relpath, changes):
    path = sdk / relpath
    text = path.read_text()
    for old, new, count in changes:
        if text.count(new) == count and old not in text.replace(new, ""):
            continue
        if text.count(old) != count:
            raise SystemExit(f"Unexpected source in {path}: {old!r}")
        text = text.replace(old, new)
    path.write_text(text)
    print(f"Android compatibility: {relpath}")

# NDK r28 uses libc++, like the existing Apple fallback. Preserve the
# original time scaling math and specialize only the missing library API.
edit("include/rex/chrono/chrono.h", [
    ("#ifdef __APPLE__\n// Apple libc++", "#if defined(__APPLE__) || defined(__ANDROID__)\n// Apple libc++", 1),
])
# Reuse the existing bounded, C-locale float parser instead of changing
# guest numeric behavior or adding overloads to std.
edit("include/rex/string/numeric.h", [
    ("#if REX_PLATFORM_MAC\n", "#if REX_PLATFORM_MAC || REX_PLATFORM_ANDROID\n", 4),
])
# AArch64 MSR FPCR requires an X register; zero-extend the 32-bit value.
edit("include/rex/platform/fpscr.h", [
    ('"msr fpcr, %0" : : "r"(csr)', '"msr fpcr, %0" : : "r"(static_cast<u64>(csr))', 1),
])
