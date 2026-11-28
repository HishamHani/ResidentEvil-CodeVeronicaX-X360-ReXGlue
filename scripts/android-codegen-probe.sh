#!/usr/bin/env bash
# Cross-compile representative actual generated guest functions; do not link a runtime.
set -Eeuo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$root"
ndk="${ANDROID_NDK_HOME:?Set ANDROID_NDK_HOME to Android NDK r28}"
toolchain="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
cxx="$toolchain/aarch64-linux-android26-clang++"
readelf="$toolchain/llvm-readelf"
sdk="$root/.deps/rexglue-sdk"
generated="$root/generated/default"
out="$root/out/android-probe"
mkdir -p "$out"
test -x "$cxx"
test -d "$generated"
python3 "$root/scripts/ensure-rexglue-android-headers.py" "$sdk"
"$cxx" --version
cat > "$out/platform.cpp" <<'CPP'
#include <rex/platform.h>
#include <expected>
static_assert(REX_PLATFORM_ANDROID && REX_ARCH_ARM64);
static_assert(sizeof(void*) == 8);
#include <rex/chrono/chrono.h>
#include <rex/string/numeric.h>
extern "C" int recvx_platform_probe() {
    std::expected<int, int> result{42};
    auto parsed = rex::string::from_string<float>("1.25");
    return *result + static_cast<int>(parsed);
}
CPP
flags=(-std=c++23 -O1 -fPIC -fno-strict-aliasing -ffp-contract=off -DREX_PLATFORM_ANDROID=1
  -I"$sdk/include" -I"$sdk/out/build/linux-amd64/include"
  -I"$sdk/thirdparty" -I"$sdk/thirdparty/simde" -I"$sdk/thirdparty/simde/simde"
  -I"$sdk/thirdparty/fmt/include" -I"$sdk/thirdparty/spdlog/include"
  -I"$sdk/thirdparty/xxHash" -I"$sdk/thirdparty/tomlplusplus/include"
  -I"$generated")
"$cxx" "${flags[@]}" -c "$out/platform.cpp" -o "$out/platform.o"
# Select the three largest generated source units containing actual function definitions.
mapfile -t samples < <(python3 - "$generated" <<'PY'
from pathlib import Path
import sys
files = [p for p in Path(sys.argv[1]).rglob("*.cpp")
         if "DEFINE_REX_FUNC(" in p.read_text(errors="replace")]
files.sort(key=lambda p: (-p.stat().st_size, str(p)))
for p in files[:3]:
    print(p)
PY
)
test "${#samples[@]}" -eq 3
for i in "${!samples[@]}"; do
  echo "Compiling generated guest translation unit $((i+1))/3: $(basename "${samples[i]}")"
  "$cxx" "${flags[@]}" -I"$(dirname "${samples[i]}")" -c "${samples[i]}" -o "$out/guest-$i.o"
  "$readelf" -h "$out/guest-$i.o" | grep -E 'Class:|Machine:|Type:'
  "$readelf" -h "$out/guest-$i.o" | grep -q 'AArch64'
done
echo "Three recompiled guest translation units compiled for Android ARM64. Runtime linkage and gameplay remain untested."
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  echo "Android ARM64: three actual generated guest C++ units compiled with NDK r28. No Android runtime linked or APK generated." >> "$GITHUB_STEP_SUMMARY"
fi
