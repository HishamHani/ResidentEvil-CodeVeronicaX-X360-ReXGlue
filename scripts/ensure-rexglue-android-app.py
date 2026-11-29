#!/usr/bin/env python3
"""Configure SDL as a single shared Android library; use Android loader lookup."""
from pathlib import Path
import sys
sdk = Path(sys.argv[1])

def once(rel, old, new):
    p = sdk / rel
    s = p.read_text()
    if new in s:
        return
    if s.count(old) != 1:
        raise SystemExit(f"Unexpected source anchor: {rel}: {old!r}")
    p.write_text(s.replace(old, new, 1))

once("thirdparty/CMakeLists.txt",
    'set(SDL_SHARED OFF CACHE BOOL "" FORCE)\nset(SDL_STATIC ON CACHE BOOL "" FORCE)',
    '''if(ANDROID)
    set(SDL_SHARED ON CACHE BOOL "" FORCE)
    set(SDL_STATIC OFF CACHE BOOL "" FORCE)
else()
    set(SDL_SHARED OFF CACHE BOOL "" FORCE)
    set(SDL_STATIC ON CACHE BOOL "" FORCE)
endif()''')
once("src/system/gpu_plugin_loader.cpp",
    "  auto path = rex::filesystem::GetExecutableFolder() / PluginFileName(name);",
    """#if REX_PLATFORM_ANDROID
  // Android resolves packaged shared libraries through the app linker namespace.
  auto path = std::filesystem::path(PluginFileName(name));
#else
  auto path = rex::filesystem::GetExecutableFolder() / PluginFileName(name);""")
once("src/system/gpu_plugin_loader.cpp",
    "  platform::DynamicLibrary library;",
    "#endif\n\n  platform::DynamicLibrary library;")
# Android app-private writable paths rather than /proc/self/exe (app_process).
once("src/core/filesystem_posix.cpp",
    "#include <rex/string.h>",
    "#include <rex/string.h>\n#if REX_PLATFORM_ANDROID\n#include <SDL3/SDL_system.h>\n#endif")
once("src/core/filesystem_posix.cpp",
    "std::filesystem::path GetExecutablePath() {\n#if defined(__APPLE__)",
    """std::filesystem::path GetExecutablePath() {
#if REX_PLATFORM_ANDROID
  const char* files = SDL_GetAndroidInternalStoragePath();
  return files ? std::filesystem::path(files) / "recvx" : std::filesystem::path{};
#elif defined(__APPLE__)""")
once("src/core/filesystem_posix.cpp",
    "std::filesystem::path GetUserFolder() {",
    """std::filesystem::path GetUserFolder() {
#if REX_PLATFORM_ANDROID
  if (const char* files = SDL_GetAndroidInternalStoragePath()) return files;
#endif""")
print("Android app overlay: single SDL shared library, native plugin loader, writable paths.")

once("src/input/sdl/sdl_input_driver.cpp",
    "    info.synthetic = false;",
    """#if REX_PLATFORM_ANDROID
    info.synthetic = info.name == "RECVX Touch Controller" &&
        SDL_IsJoystickVirtual(SDL_GetJoystickID(SDL_GetGamepadJoystick(controller.sdl)));
#else
    info.synthetic = false;
#endif""")
