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
  -DANDROID_STL=c++_shared -DCMAKE_BUILD_TYPE=Release
cmake --build "$out/build" --target rexruntime rexgpu-xenos --parallel 2 -- -k 15
for lib in librexruntime.so librexgpu-xenos.so; do
  path="$sdk/out/android-arm64/$lib"
  test -s "$path"
  "$tools/llvm-readelf" -h "$path" | grep 'Machine:.*AArch64'
  "$tools/llvm-readelf" -d "$path" | grep NEEDED
done
echo "Android runtime and GPU shared libraries linked. Guest library linkage and app integration remain untested."
