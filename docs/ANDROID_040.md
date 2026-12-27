# RECVX 0.4.0 RC1 for Android ARM64

The **RECVX 0.4.0 Android runtime** workflow builds a debug-signed test APK without the game module, executable or game data. The new application ID `com.recvx.android.perf040` keeps its own settings, saves and shader caches. Keep your previous installation.

## First launch

1. Unzip the workflow artifact and install `RECVX-0.4.0-rc1-arm64.apk`.
2. On **Home** tap **Use installed 0.3.4.x**. If Android prevents reading the installed package, tap **Choose previous APK or ZIP** and pick your original test APK or its build archive. The app recognizes the four original signed builds from 0.3.4 through 0.3.4.3. Re-signed or modified copies will fail verification.
3. Choose **Import extracted game folder** and select your folder containing `Default.xex` and `BHCV`. Import uses the Android folder picker. On Android 11 and later, **Use existing game folder (no copy)** is optional and requires broad storage access.
4. The app starts with the system driver. If you previously used Turnip, install your trusted driver ZIP on the **GPU** tab and enable it to compare under the same conditions.
5. The **Speed** tab defaults to **Target 30 FPS**. Restart gameplay after a profile change.

Only the required module is extracted after a full APK digest match. It is stored read-only in the app's private storage and checked again on launch. No old saves or settings are imported.

## Compare the same scene

- Warm up the scene once under each profile. Keep the driver, game location, route and power settings the same. Leave detailed draw profiling and GPU timestamps off. Timestamps disable early recording.
- Open **MENU → Measure GAME FPS for 60s**, then play uninterrupted. Opening the menu or leaving the app cancels the measurement. Run the same test with **Balanced**.
- Compare average GAME FPS and the lowest complete block in **Logs**. An average close to 30 can hide regular drops. Compare image quality, audio and controls too. Use **Balanced** if the new profile regresses.
- **Logs → Copy performance log** includes the latest completed test per main profile, timestamps and recent engine counters. Each profile keeps one result, so check the date. Exporting the full ZIP is optional.

The test divides successful guest refreshes by elapsed monotonic time. HOST counts presentation calls separately. Block lengths are at least five seconds and include stalls. The partial tail contributes to the overall average. The Vulkan log records guest swap intervals over each reporting window, including `guest_p95_ms`, `over40ms` and `over50ms`. These measure a different point in the pipeline from GAME. A 30 FPS frame budget is about 33.33 ms. Reaching it on a phone requires a device test.

## What changed

- Target 30 can record completed command prefixes in order while the producer prepares later draws. It uses 128 KiB chunks initially, switching to 64 KiB for dense, slow frames. Repeated worker stalls trigger a cooldown. Failed work falls back to recording from the original command stream. The profile avoids forced midframe splits.
- Vulkan constant descriptors use an exact binding check on every reuse. Texture and uniform metadata rotate in fixed slots. Cache entries expire at submission boundaries. Dynamic uniform offsets are rebound on reuse and the dynamic path stays restricted to Turnip.
- The Xenos plugin uses ThinLTO. The runtime leaves guest timing and render resolution intact. Target 30 disables asynchronous shader compilation by default to avoid missing cold draws. Initial shader creation can still cause stalls.

## Rebuild

Run the branch workflow in `.github/workflows/android-040.yml`. It pins the SDK revision and Android NDK, tests the host policy, stages the runtime with `bash scripts/android-build-runtime.sh --runtime-apk`, then packages with `bash scripts/android-package-apk.sh --runtime-apk`. The workflow checks the signature, package identity and exact nine-library ARM64 set. No retail input is needed for this build.
