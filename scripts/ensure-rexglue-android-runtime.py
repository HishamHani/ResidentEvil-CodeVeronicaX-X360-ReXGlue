#!/usr/bin/env python3
"""Android target configuration and cooperative fiber support for the pinned SDK."""
from pathlib import Path
import sys
sdk = Path(sys.argv[1])
root = Path(__file__).resolve().parent.parent

def once(rel, old, new):
    p = sdk / rel
    s = p.read_text()
    if new in s:
        return
    if s.count(old) != 1:
        raise SystemExit(f"Unexpected source anchor: {rel}: {old!r}")
    p.write_text(s.replace(old, new, 1))

once("CMakeLists.txt", "elseif(UNIX AND NOT APPLE)\n    if(REX_TARGET_PROCESSOR",
    "elseif(ANDROID)\n    set(REX_PLATFORM \"android-arm64\")\n    add_compile_definitions(REX_PLATFORM_ANDROID=1)\nelseif(UNIX AND NOT APPLE)\n    if(REX_TARGET_PROCESSOR")
# Code generation is a host tool, not an Android runtime dependency.
once("CMakeLists.txt", "add_subdirectory(src/codegen)\nadd_subdirectory(src/rexglue)",
    "if(NOT ANDROID)\n    add_subdirectory(src/codegen)\n    add_subdirectory(src/rexglue)\nendif()")
once("src/core/CMakeLists.txt", "if(APPLE)\n    # Apple's libc++",
    "if(APPLE OR ANDROID)\n    # Apple's libc++")
once("src/core/CMakeLists.txt", "        filesystem_posix.cpp\n        fiber_posix.cpp\n        mapped_memory_posix.cpp", "        filesystem_posix.cpp\n        mapped_memory_posix.cpp")
once("src/core/CMakeLists.txt", "# Xenos data-format layer", 
    "if(ANDROID)\n    target_sources(rexcore PRIVATE fiber_android.cpp)\nelseif(UNIX)\n    target_sources(rexcore PRIVATE fiber_posix.cpp)\nendif()\n\n# Xenos data-format layer")
once("src/core/CMakeLists.txt", "if(APPLE)\n    target_link_libraries(rexcore PRIVATE pthread)",
    "if(ANDROID)\n    target_link_libraries(rexcore PRIVATE android log dl)\nelseif(APPLE)\n    target_link_libraries(rexcore PRIVATE pthread)")
# Android bionic does not implement robust pthread mutexes. The existing
# portable normal mutex path compiles, but termination recovery is unverified.
p = sdk / "src/core/threading_posix.cpp"
s = p.read_text()
s = s.replace("#include <rex/main_android.h>\n", "")
start = s.index("#if REX_PLATFORM_ANDROID\n// May be null")
end = s.index("\n#endif", start) + len("\n#endif")
s = s[:start] + """#if REX_PLATFORM_ANDROID
static auto android_pthread_getname_np_ = &pthread_getname_np;
void AndroidInitialize() {}
void AndroidShutdown() {}
#endif""" + s[end:]
for anchor in ["    // Use robust mutexes", "    auto native_mutex = static_cast<pthread_mutex_t*>(mutex_.native_handle());", "        auto native_mutex = static_cast<pthread_mutex_t*>(handles[i]->mutex_.native_handle());"]:
    old = "#if REX_PLATFORM_LINUX\n" + anchor
    if s.count(old) != 1:
        raise SystemExit(f"Unexpected threading anchor: {anchor}")
    s = s.replace(old, "#if REX_PLATFORM_GNU_LINUX\n" + anchor, 1)
# The callback signal is only a wakeup hint (handler ignores siginfo).
# pthread_kill targets the precise thread without relying on glibc pthread_sigqueue.
old = """    int result = sigqueue(pthread_gettid_np(thread_),
                          GetSystemSignal(SignalType::kThreadUserCallback), value);"""
if s.count(old) != 1:
    raise SystemExit("Unexpected callback signal anchor")
s = s.replace(old, "    int result = pthread_kill(thread_, GetSystemSignal(SignalType::kThreadUserCallback));")
p.write_text(s)
# Android provides ucontext_t for signal frames but not make/swapcontext.
once("include/rex/thread/fiber.h", "#include <ucontext.h>\n#include <cstdint>", "#if !REX_PLATFORM_ANDROID\n#include <ucontext.h>\n#endif\n#include <cstdint>")
once("include/rex/thread/fiber.h", "  ucontext_t context_{};",
    """#if REX_PLATFORM_ANDROID
  struct alignas(16) Context {
    uint64_t gpr[12]{};
    uint64_t sp{};
    uint64_t padding{};
    uint64_t simd[8]{};
    uint64_t fpcr{};
    uint64_t fpsr{};
  } context_{};
  static_assert(offsetof(Context, sp) == 96);
  static_assert(offsetof(Context, simd) == 112);
  static_assert(offsetof(Context, fpcr) == 176);
  static_assert(sizeof(Context) == 192);
#else
  ucontext_t context_{};
#endif""")
(sdk / "src/core/fiber_android.cpp").write_text((root / "android/runtime/fiber_android.cpp").read_text())
print("Android full runtime compatibility overlay applied")
