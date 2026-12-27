#!/usr/bin/env python3
"""Add locally built native libraries to a resource/DEX-only debug APK.
The output is unsigned and must be aligned and signed by Android SDK tools.
"""
from pathlib import Path
import sys
import zipfile

if len(sys.argv) not in (4, 5) or (len(sys.argv) == 5 and sys.argv[4] not in ("0", "1")):
    raise SystemExit("Usage: android-repack-apk.py shell stage output [runtime_only: 0 or 1]")
shell, stage, output = map(Path, sys.argv[1:4])
expected = {"librecvx.so", "librexruntime.so", "librexgpu-xenos.so",
            "libSDL3.so", "libc++_shared.so", "libadrenotools.so", "libmain_hook.so",
            "libhook_impl.so", "libfile_redirect_hook.so", "libgsl_alloc_hook.so"}
if sys.argv[4:] == ["1"]:
    expected.remove("librecvx.so")
if {p.name for p in stage.glob("*.so")} != expected:
    raise SystemExit("Unexpected native library set")
with zipfile.ZipFile(shell) as src, zipfile.ZipFile(output, "w", allowZip64=False) as dst:
    names = set(src.namelist())
    assert {"AndroidManifest.xml", "classes.dex"} <= names
    assert not any(n.startswith("lib/") for n in names)
    for info in src.infolist():
        name = info.filename.upper()
        # Remove v1 signing records; v2/v3 blocks are not ZIP members.
        if name.startswith("META-INF/") and (name.endswith((".SF", ".RSA", ".DSA", ".EC")) or name == "META-INF/MANIFEST.MF"):
            continue
        dst.writestr(info, src.read(info))
    for name in sorted(expected):
        # Extracted native libraries are intentional for SDLActivity's loader.
        dst.write(stage / name, "lib/arm64-v8a/" + name,
                  compress_type=zipfile.ZIP_DEFLATED, compresslevel=6)
print("Unsigned APK assembled; signing and alignment required.")
