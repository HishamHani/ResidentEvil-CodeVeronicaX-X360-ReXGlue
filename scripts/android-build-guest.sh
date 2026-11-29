#!/usr/bin/env bash
set -Eeuo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$root"
ndk="${ANDROID_NDK_HOME:?Android NDK required}"
sdk="$root/.deps/rexglue-sdk"
out="$root/out/android-guest"
python3 scripts/ensure-rexglue-android-headers.py "$sdk"
cmake -S android/guest -B "$out" -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-26 \
  -DANDROID_STL=c++_shared -DCMAKE_BUILD_TYPE=Release
cmake --build "$out" --parallel 2
archive="$out/librecvx_guest.a"
test -s "$archive"
tools="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
count=$("$tools/llvm-ar" t "$archive" | wc -l)
expected=$(find generated/default -type f -name '*.cpp' | wc -l)
echo "Guest archive object members: $count / $expected"
test "$count" -eq "$expected"
"$tools/llvm-readelf" -h "$archive" > "$out/elf-headers.txt"
machines=$(grep -c 'Machine:.*AArch64' "$out/elf-headers.txt")
test "$machines" -eq "$count"
echo "All $count generated C++ objects are Android AArch64; static archive only, not executable."
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  echo "All $count generated C++ units compiled and archived for Android ARM64. No runtime linkage or APK yet." >> "$GITHUB_STEP_SUMMARY"
fi
