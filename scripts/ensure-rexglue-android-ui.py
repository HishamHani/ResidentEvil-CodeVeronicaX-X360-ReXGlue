#!/usr/bin/env python3
"""Add the missing Android native window adapter to the pinned ReXGlue SDK."""
from pathlib import Path
import sys

sdk = Path(sys.argv[1])
overlay = Path(__file__).resolve().parent.parent / "android" / "runtime" / "surface_android.h"
dest = sdk / "include/rex/ui/surface_android.h"
dest.write_text(overlay.read_text())

def replace_once(path, old, new):
    p = sdk / path
    text = p.read_text()
    if new in text:
        return
    if text.count(old) != 1:
        raise SystemExit(f"Unexpected source anchor in {p}: {old!r}")
    p.write_text(text.replace(old, new, 1))

replace_once("src/ui/window_sdl.cpp",
    "#include <rex/ui/surface_mac.h>\n#else",
    "#include <rex/ui/surface_mac.h>\n#elif REX_PLATFORM_ANDROID\n#include <rex/ui/surface_android.h>\n#else")
replace_once("src/ui/window_sdl.cpp",
    "#else\n  SDL_PropertiesID props = SDL_GetWindowProperties(sdl_window_);\n  if (allowed_types & Surface::kTypeFlag_WaylandSurface)",
    """#elif REX_PLATFORM_ANDROID
  if (allowed_types & Surface::kTypeFlag_AndroidNativeWindow) {
    auto* native_window = static_cast<ANativeWindow*>(SDL_GetPointerProperty(
        SDL_GetWindowProperties(sdl_window_), SDL_PROP_WINDOW_ANDROID_WINDOW_POINTER, nullptr));
    if (native_window) {
      return std::make_unique<AndroidNativeWindowSurface>(native_window);
    }
  }
#else
  SDL_PropertiesID props = SDL_GetWindowProperties(sdl_window_);
  if (allowed_types & Surface::kTypeFlag_WaylandSurface)""")
replace_once("src/ui/window_sdl.cpp",
    "SDL_WindowFlags flags = SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIGH_PIXEL_DENSITY | SDL_WINDOW_HIDDEN;",
    """SDL_WindowFlags flags = SDL_WINDOW_RESIZABLE | SDL_WINDOW_HIGH_PIXEL_DENSITY | SDL_WINDOW_HIDDEN;
#if REX_PLATFORM_ANDROID
  flags |= SDL_WINDOW_VULKAN;
#endif""")

# Preserve the desktop build, and exclude desktop-specific surface libraries
# when eventually configuring the complete SDK with the Android NDK.
replace_once("src/ui/CMakeLists.txt",
    "elseif(APPLE)\n    set(REXUI_PLATFORM_SOURCES",
    "elseif(ANDROID)\n    set(REXUI_PLATFORM_SOURCES)\nelseif(APPLE)\n    set(REXUI_PLATFORM_SOURCES")
replace_once("src/ui/CMakeLists.txt",
    "# Platform-specific dependencies\nif(UNIX AND NOT APPLE)",
    "# Platform-specific dependencies\nif(ANDROID)\n    target_link_libraries(rexui PUBLIC android)\nelseif(UNIX AND NOT APPLE)")
replace_once("thirdparty/CMakeLists.txt",
    "# Linux video and audio backends. Both video drivers are always built so the\n# one in use stays a runtime choice.\nif(UNIX AND NOT APPLE)",
    "# Linux video and audio backends. Both video drivers are always built so the\n# one in use stays a runtime choice.\nif(UNIX AND NOT APPLE AND NOT ANDROID)")
print("Android UI: native window adapter installed; desktop-only surface dependencies excluded.")
