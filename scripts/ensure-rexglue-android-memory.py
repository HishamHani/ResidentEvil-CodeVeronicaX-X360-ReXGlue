#!/usr/bin/env python3
"""Adapt the SDK's existing Android shared-memory branch to minSdk 26."""
from pathlib import Path
import sys
p = Path(sys.argv[1]) / "src/core/memory_posix.cpp"
s = p.read_text()
start = s.index("#if REX_PLATFORM_ANDROID\n#include <string.h>")
end = s.index("\n#endif", start) + len("\n#endif")
s = s[:start] + "#if REX_PLATFORM_ANDROID\n#include <android/sharedmem.h>\n#endif" + s[end:]
start = s.index("#if REX_PLATFORM_ANDROID\n// May be null")
end = s.index("\n#endif", start) + len("\n#endif")
s = s[:start] + "#if REX_PLATFORM_ANDROID\n// API 26 is our minimum; no dynamic loader or legacy ashmem required.\nvoid AndroidInitialize() {}\nvoid AndroidShutdown() {}\n#endif" + s[end:]
start = s.index("#if REX_PLATFORM_ANDROID\n  // TODO(Triang3l):")
end = s.index("\n#else", start)
s = s[:start] + """#if REX_PLATFORM_ANDROID
  // ASharedMemory uses an anonymous, process-owned file descriptor.
  int fd = ASharedMemory_create(path.c_str(), length);
  return fd >= 0 ? static_cast<FileMappingHandle>(fd) : kFileMappingHandleInvalid;""" + s[end:]
p.write_text(s)
print("Android memory: use public API 26 ASharedMemory_create")
