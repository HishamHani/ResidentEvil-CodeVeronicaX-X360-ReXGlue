# In-game menu — post-0.1.17 test roadmap

Implement only after the device test of 0.1.17 and review of its diagnostics. This is a plan, not implemented functionality. Preserve the working build and its performance baseline.

## Controls
- In-game menu button, also accessible with a physical controller.
- Drag individual buttons/sticks; adjust individual and global scale and opacity; show/hide touch buttons manually; reset and persist layout (normalized coordinates, safe areas).
- Optional automatic hiding on detection of a real Bluetooth/USB gamepad; restore on last physical pad disconnect according to the manual visibility preference. Exclude the SDL3 synthetic RECVX Touch Controller. Keep the menu accessible when touch controls are hidden.
- Release held input before opening the menu/editor or hiding controls. Prevent editing gestures reaching the guest. Test multitouch, hotplug, controller assignment, save/restore, and menu navigation.

## Performance and diagnostics
- FPS overlay (GAME/PRESENT), frame time, diagnostic counters and export.
- Audit genuine live-change support. Candidates: FPS visibility, diagnostic sampling and mid-frame submission threshold (only if native source confirms safe runtime update). Apply native settings on the owning thread at safe frame/submission boundaries; report effective values.
- Clearly mark restart-required driver selection, memory allocation and initialization-only options. No nonfunctional switches, unsynchronized mutation, skipped draws, guest clock manipulation or disabled thermal protections.
- Compare the same warmed scene on Poco F6 before/after, with matching settings. Verify no stuck input, visual/audio regressions or material overhead. Preserve native recompilation.

## Optional native frame generation — after real-speed optimization
- User provided a personal Lossless.dll for inspection: PE32+ x86-64 Windows DLL with DXGI/DWM imports and LSFG3 references. Do not load the Windows executable on Android, bundle it, publish it or commit it to GitHub. Exact shader version, compatibility and usage rights still need verification.
- Evaluate Android ARM64 Vulkan implementations https://github.com/FrankBarretta/lsfg-vk-android and https://github.com/AlkaidLab/lsfg-vk-android-legacy, and https://lsfg-vk.dev/; audit pinned revision/license and device requirements before integration. Prefer a compatible permissively licensed implementation or independent implementation; no assumption that newer upstream permits modification or redistribution. User-supplied licensed file only via local import if supported and permitted; no embedded proprietary shader assets distributed in APK.
- Prefer integration at ReXGlue's host presentation path before Android touch UI composition, not external screen capture. Validate swapchain format, image usages, compute capability, synchronization, ownership and frame pacing on Qualcomm/Turnip Adreno 735. Avoid CPU readback. Start with opt-in x2 interpolation, default OFF, bypass when source FPS is too low or GPU cost/thermal headroom is insufficient. Reset history on scene cuts, pause, resize, loading or invalid frames. Keep menu/touch overlay crisp; in-game HUD is not necessarily separable.
- Show GAME FPS, generated/displayed frame rate, interpolation GPU cost, latency and frame pacing separately. x2 at stable 30 source FPS targets 60 presented FPS, not 60 simulation updates. Do not use generated frames to conceal slow motion or count them as native performance. Benchmark OFF/ON with equal settings and controller input; fall back safely on unsupported devices or artifacts. No implementation, compatibility or performance claim yet.

## 0.1.18 implementation status
First Java-only UI implementation: normalized per-button drag positions, per-control/global size, opacity (0–80), persisted visibility and layout, reset, Android physical input device hotplug detection (excludes virtual devices), always available touch MENU outside edit mode, gamepad MODE key shortcut where Android delivers it, FPS visibility and guest swap interval, existing thermal-guarded GPU turbo request and diagnostics ZIP export. Driver, memory and shader workers remain launch-only. The game is not explicitly paused by the menu; focus behavior depends on SDL. No frame generation, native mid-frame threshold live mutation or GPU timestamp integration. No proprietary DLL included. Build/device tests not yet verified. Separate package perf18; direct game folder can be reused, driver/caches may need import and warmup. Compare with perf17 baseline. 
