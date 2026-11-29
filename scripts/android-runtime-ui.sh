#!/usr/bin/env bash
set -Eeuo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$root"
ndk="${ANDROID_NDK_HOME:?Android NDK required}"
sdk="$root/.deps/rexglue-sdk"
out="$root/out/android-ui"
mkdir -p "$out"
python3 scripts/ensure-rexglue-android-headers.py "$sdk"
python3 scripts/ensure-rexglue-android-ui.py "$sdk"
tools="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
cxx="$tools/aarch64-linux-android26-clang++"
flags=(-std=c++23 -O1 -fPIC -fno-char8_t -fno-strict-aliasing -ffp-contract=off
  -DREX_HAS_VULKAN=1
  -I"$sdk" -I"$sdk/src" -I"$sdk/include" -I"$sdk/out/build/linux-amd64/include"
  -I"$sdk/thirdparty" -I"$sdk/thirdparty/simde" -I"$sdk/thirdparty/simde/simde"
  -I"$sdk/thirdparty/fmt/include" -I"$sdk/thirdparty/spdlog/include"
  -I"$sdk/thirdparty/xxHash" -I"$sdk/thirdparty/tomlplusplus/include"
  -I"$sdk/thirdparty/sdl3/include" -I"$sdk/thirdparty/utfcpp/source"
  -I"$sdk/thirdparty/vulkan-headers/include" -I"$sdk/thirdparty/vulkan-memory-allocator/include"
  -I"$sdk/thirdparty/spirv-tools/include" -I"$sdk/thirdparty/imgui"
  -I"$sdk/thirdparty/renderdoc")
cat > "$out/surface-link.cpp" <<'CPP'
#include <rex/ui/surface_android.h>
// Link the actual window lifetime and size adapter to the public Android API.
// This does not create or present a Vulkan surface on the CI runner.
extern "C" bool recvx_query_window(ANativeWindow* window, uint32_t* w, uint32_t* h) {
    if (!window || !w || !h) return false;
    rex::ui::AndroidNativeWindowSurface surface(window);
    return surface.GetSize(*w, *h);
}
CPP
"$cxx" "${flags[@]}" -shared -Wl,--no-undefined "$out/surface-link.cpp" -landroid -o "$out/librecvx_surface.so"
"$tools/llvm-readelf" -h "$out/librecvx_surface.so" | grep 'Machine:.*AArch64'
units=(window_sdl windowed_app_context_sdl vulkan/vulkan_instance vulkan/vulkan_device vulkan/vulkan_presenter vulkan/vulkan_provider)
failed=0
for unit in "${units[@]}"; do
  echo "Compiling native Android UI: $unit"
  if "$cxx" "${flags[@]}" -include rex/math.h -c "$sdk/src/ui/$unit.cpp" -o "$out/${unit##*/}.o"; then
    "$tools/llvm-readelf" -h "$out/${unit##*/}.o" | grep 'Machine:.*AArch64'
  else
    failed=1
  fi
done
test "$failed" -eq 0
echo "Android surface adapter linked; six actual SDL/Vulkan translation units compiled. No complete runtime or on-device rendering test yet."
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  echo "Android ANativeWindow surface adapter linked against libandroid; SDL/Vulkan presentation units compiled. Actual rendering remains untested." >> "$GITHUB_STEP_SUMMARY"
fi
