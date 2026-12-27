#!/usr/bin/env bash
set -Eeuo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$root"
ndk="${ANDROID_NDK_HOME:?Android NDK required}"
sdk="$root/.deps/rexglue-sdk"
out="$root/out/android-runtime"
python3 scripts/ensure-rexglue-android-headers.py "$sdk"
python3 scripts/ensure-rexglue-android-memory.py "$sdk"
python3 scripts/ensure-rexglue-android-ui.py "$sdk"
python3 scripts/ensure-rexglue-android-runtime.py "$sdk"
with_game=OFF
if [[ "${1:-}" == "--with-game" ]]; then
  with_game=ON
fi
if [[ "$with_game" == ON || "${1:-}" == "--runtime-apk" ]]; then
  python3 scripts/ensure-rexglue-android-app.py "$sdk"
  python3 scripts/ensure-rexglue-android-performance.py "$sdk"
  python3 scripts/ensure-rexglue-android-driver.py "$sdk"
  python3 scripts/ensure-rexglue-android-shader-cache.py "$sdk"
  python3 scripts/ensure-rexglue-android-uma.py "$sdk"
  python3 scripts/ensure-rexglue-android-descriptors.py "$sdk"
  python3 scripts/ensure-rexglue-android-dynamic-ubo.py "$sdk"
  python3 scripts/ensure-rexglue-android-cpu-fastpath.py "$sdk"
  python3 scripts/ensure-rexglue-android-native-overhaul.py "$sdk"
  python3 scripts/ensure-rexglue-android-gpu-timestamps.py "$sdk"
  python3 scripts/ensure-rexglue-android-native-renderer.py "$sdk"
  python3 scripts/ensure-rexglue-android-native-material.py "$sdk"
  python3 scripts/ensure-rexglue-android-native-gpu.py "$sdk"
  python3 scripts/ensure-rexglue-android-parallel-record.py "$sdk"
  python3 scripts/ensure-rexglue-android-streaming.py "$sdk"
  python3 scripts/ensure-rexglue-android-memory-scheduling.py "$sdk"
  python3 scripts/ensure-rexglue-android-title-runtime.py "$sdk"
  python3 scripts/ensure-rexglue-android-unified-runtime.py "$sdk"
fi
tools="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
mkdir -p "$out"
# Check fiber implementation linkage before larger SDK compilation.
"$tools/aarch64-linux-android26-clang++" -std=c++23 -O2 -fPIC -shared -Wl,--no-undefined \
  -I"$sdk/include" "$sdk/src/core/fiber_android.cpp" android/runtime/fiber_switch.S \
  -o "$out/libfiber_probe.so"
"$tools/llvm-readelf" -h "$out/libfiber_probe.so" | grep 'Machine:.*AArch64'
cmake -S android/runtime -B "$out/build" -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-26 \
  -DANDROID_STL=c++_shared -DCMAKE_BUILD_TYPE=Release -DRECVX_BUILD_GAME="$with_game" \
  -DRECVX_GUEST_ARMV82="${RECVX_GUEST_ARMV82:-ON}"
targets=(rexruntime rexgpu-xenos)
if [[ "$with_game" == ON ]]; then targets+=(recvx); fi
if [[ "${1:-}" == "--runtime-apk" ]]; then targets=(recvx_mobile_runtime); fi
cmake --build "$out/build" --target "${targets[@]}" --parallel "${RECVX_NDK_JOBS:-2}" -- -k 15
for lib in librexruntime.so librexgpu-xenos.so; do
  path="$sdk/out/android-arm64/$lib"
  test -s "$path"
  "$tools/llvm-readelf" -h "$path" | grep 'Machine:.*AArch64'
  "$tools/llvm-readelf" -d "$path" | grep NEEDED
done
echo "Android runtime and GPU shared libraries linked. Guest library linkage and app integration remain untested."

if [[ "${1:-}" == "--runtime-apk" ]]; then
  stage="$out/build/jniLibs/arm64-v8a"
  test ! -e "$stage/librecvx.so"
  bash scripts/android-build-adrenotools.sh "$stage"
  for lib in librexruntime.so librexgpu-xenos.so libSDL3.so; do
    test -s "$stage/$lib"
    "$tools/llvm-readelf" -h "$stage/$lib" | grep 'Machine:.*AArch64'
  done
  echo "Runtime-only Android libraries staged."
fi

if [[ "$with_game" == ON ]]; then
  stage="$out/build/jniLibs/arm64-v8a"
  bash scripts/android-build-adrenotools.sh "$stage"
  for lib in librecvx.so librexruntime.so librexgpu-xenos.so libSDL3.so; do
    test -s "$stage/$lib"
    "$tools/llvm-readelf" -h "$stage/$lib" | grep 'Machine:.*AArch64'
    "$tools/llvm-readelf" -d "$stage/$lib" | grep NEEDED
  done
  "$tools/llvm-nm" -D --defined-only "$stage/librecvx.so" > "$out/game-symbols.txt"
  grep -E ' [TW] SDL_main$' "$out/game-symbols.txt"
  "$tools/llvm-readelf" -d "$stage/librecvx.so" | grep 'NEEDED.*librexruntime.so'
  "$tools/llvm-readelf" -d "$stage/librexruntime.so" | grep 'NEEDED.*libSDL3.so'
  echo "Game library linked with SDL_main and complete native runtime. No APK or on-device test yet."
  if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
    echo "Android ARM64 game + runtime + GPU + shared SDL linked; SDL_main exported. No APK published or device boot claimed." >> "$GITHUB_STEP_SUMMARY"
  fi
fi
