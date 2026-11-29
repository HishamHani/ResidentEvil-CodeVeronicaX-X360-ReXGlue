#!/usr/bin/env bash
set -Eeuo pipefail
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$root"
ndk="${ANDROID_NDK_HOME:?Android NDK required}"
sdkmanager="$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager"
if [[ ! -x "$sdkmanager" ]]; then sdkmanager="$(command -v sdkmanager)"; fi
"$sdkmanager" --sdk_root="$ANDROID_HOME" "platforms;android-35" "build-tools;35.0.0"
stage=out/android-runtime/build/jniLibs/arm64-v8a
cp "$ndk/toolchains/llvm/prebuilt/linux-x86_64/sysroot/usr/lib/aarch64-linux-android/libc++_shared.so" "$stage/"
tools="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
buildtools="$ANDROID_HOME/build-tools/35.0.0"
apk=android/app/build/outputs/apk/debug/app-debug.apk
# Strip staging copies only. The runtime binaries and link checks are unchanged.
for lib in "$stage"/*.so; do
  ls -lh "$lib"
  "$tools/llvm-strip" --strip-debug "$lib"
  "$tools/llvm-readelf" -h "$lib" | grep 'Machine:.*AArch64'
done
du -sh "$stage"
df -h "$root" /tmp
if ! gradle -p android --no-daemon --stacktrace assembleDebug; then
  echo "::warning::AGP native APK packaging failed; attempting standard Android SDK packaging from the Java/resources-only APK."
  rm -rf android/app/build
  gradle -p android --no-daemon --stacktrace -PrecvxShellOnly assembleDebug
  test -s "$apk"
  # Repack the compiled manifest, DEX and resources with the ten verified
  # native libraries, then zipalign and sign using Android SDK tools.
  unsigned="$root/out/android-runtime/unsigned.apk"
  aligned="$root/out/android-runtime/aligned.apk"
  python3 scripts/android-repack-apk.py "$apk" "$stage" "$unsigned"
  "$buildtools/zipalign" -f -P 16 4 "$unsigned" "$aligned"
  key="$HOME/.android/debug.keystore"
  test -f "$key"
  "$buildtools/apksigner" sign --ks "$key" --ks-key-alias androiddebugkey \
    --ks-pass pass:android --key-pass pass:android --out "$apk" "$aligned"
fi
"$buildtools/zipalign" -c -P 16 4 "$apk"
test -s "$apk"
"$ANDROID_HOME/build-tools/35.0.0/apksigner" verify --verbose "$apk"
"$ANDROID_HOME/build-tools/35.0.0/aapt" dump badging "$apk" | sed -n '1,15p'
python3 - "$apk" <<'PY'
import sys,zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    names=set(z.namelist())
    expected={"librecvx.so","librexruntime.so","librexgpu-xenos.so","libSDL3.so","libc++_shared.so",
              "libadrenotools.so","libmain_hook.so","libhook_impl.so","libfile_redirect_hook.so","libgsl_alloc_hook.so"}
    assert {"lib/arm64-v8a/"+name for name in expected} <= names
    assert not any(name.lower().endswith(".xex") for name in names)
    assert not any(name.startswith("lib/") and not name.startswith("lib/arm64-v8a/") for name in names)
    print("All ten native libraries packaged; no raw XEX inside APK.")
PY
sha256sum "$apk"
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  echo "Experimental APK built, signature and ten ARM64 libraries verified. No device test. Upload restricted to private repositories because recompiled game code is included." >> "$GITHUB_STEP_SUMMARY"
fi
