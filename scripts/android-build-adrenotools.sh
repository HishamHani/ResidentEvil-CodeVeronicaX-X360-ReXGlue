#!/usr/bin/env bash
set -Eeuo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
stage="$(realpath "$1")"
ndk="${ANDROID_NDK_HOME:?Android NDK required}"
src="$root/.deps/libadrenotools"
out="$root/out/adrenotools"
revision=8fae8ce254dfc1344527e05301e43f37dea2df80
if [[ ! -d "$src/.git" ]]; then
  git clone https://github.com/bylaws/libadrenotools.git "$src"
fi
git -C "$src" fetch origin "$revision"
git -C "$src" checkout --detach "$revision"
git -C "$src" submodule update --init --recursive
cmake -S "$src" -B "$out" -G Ninja \
  -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-28 \
  -DANDROID_STL=c++_shared -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_CXX_STANDARD=20 -DCMAKE_POSITION_INDEPENDENT_CODE=ON -DBUILD_SHARED_LIBS=ON
cmake --build "$out" --parallel 2 --target adrenotools main_hook hook_impl file_redirect_hook gsl_alloc_hook
tools="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
for lib in libadrenotools.so libmain_hook.so libhook_impl.so libfile_redirect_hook.so libgsl_alloc_hook.so; do
  path="$(find "$out" -type f -name "$lib" -print -quit)"
  test -n "$path" && test -s "$path"
  "$tools/llvm-readelf" -h "$path" | grep 'Machine:.*AArch64'
  cp "$path" "$stage/$lib"
done
"$tools/llvm-nm" -D --defined-only "$stage/libadrenotools.so" | grep 'adrenotools_open_libvulkan'
echo "Pinned AdrenoTools and hook libraries staged for custom Vulkan driver."
