#!/usr/bin/env bash
set -Eeuo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$root"
ndk="${ANDROID_NDK_HOME:?Android NDK required}"
sdk="$root/.deps/rexglue-sdk"
out="$root/out/android-core"
mkdir -p "$out"
python3 scripts/ensure-rexglue-android-memory.py "$sdk"
tools="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
cxx="$tools/aarch64-linux-android26-clang++"
flags=(-std=c++23 -O1 -fPIC -fno-strict-aliasing -ffp-contract=off
  -I"$sdk" -I"$sdk/include" -I"$sdk/out/build/linux-amd64/include"
  -I"$sdk/thirdparty" -I"$sdk/thirdparty/simde" -I"$sdk/thirdparty/simde/simde"
  -I"$sdk/thirdparty/fmt/include" -I"$sdk/thirdparty/spdlog/include"
  -I"$sdk/thirdparty/xxHash" -I"$sdk/thirdparty/tomlplusplus/include")
for unit in clock_posix memory_posix; do
  "$cxx" "${flags[@]}" -c "$sdk/src/core/$unit.cpp" -o "$out/$unit.o"
  "$tools/llvm-readelf" -h "$out/$unit.o" | grep 'Machine:.*AArch64'
done
echo "Android memory and clock compilation passed; linking, page mappings and runtime behavior still untested."
