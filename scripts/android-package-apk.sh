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
gradle -p android --no-daemon assembleDebug
apk=android/app/build/outputs/apk/debug/app-debug.apk
test -s "$apk"
"$ANDROID_HOME/build-tools/35.0.0/apksigner" verify --verbose "$apk"
"$ANDROID_HOME/build-tools/35.0.0/aapt" dump badging "$apk" | head -n 15
python3 - "$apk" <<'PY'
import sys,zipfile
with zipfile.ZipFile(sys.argv[1]) as z:
    names=set(z.namelist())
    expected={"librecvx.so","librexruntime.so","librexgpu-xenos.so","libSDL3.so","libc++_shared.so"}
    assert {"lib/arm64-v8a/"+name for name in expected} <= names
    assert not any(name.lower().endswith(".xex") for name in names)
    assert not any(name.startswith("lib/") and not name.startswith("lib/arm64-v8a/") for name in names)
    print("All five native libraries packaged; no raw XEX inside APK.")
PY
sha256sum "$apk"
if [[ -n "${GITHUB_STEP_SUMMARY:-}" ]]; then
  echo "Experimental APK built, signature and five ARM64 libraries verified. No device test. Upload restricted to private repositories because recompiled game code is included." >> "$GITHUB_STEP_SUMMARY"
fi
