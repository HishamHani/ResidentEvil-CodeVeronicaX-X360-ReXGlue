# Performance experiment 0.1.1
Device report: POCO F6, Snapdragon 8s Gen 3 / Adreno 735, 12 GB: original native APK renders main menu and gameplay, touch works, user estimates 10–15 FPS. No measured CPU/GPU profile yet.
Reference: https://github.com/rfandango/XenDroid and https://github.com/phforner0/Xendroid-Plus (Android Xenia JIT emulator). Xendroid+ implements bounded wait-reg polling, asynchronous submit worker, on-demand EDRAM render targets, descriptor reuse and mobile tile optimizations. Those larger GPU changes require profiling and careful porting, not merely adding flags.
This independent experiment changes guest optimization -O1 to -O2, keeps strict aliasing/FP options, disables diagnostic frame readback on Android by default, logs guest swap requests per second (not display FPS), and offers 3 selectable modes: optimized CPU only, shorter GPU register sleeps (50→100→200 us), and shorter sleeps plus existing optional deferred primary-buffer submission. Preserves vsync, guest clocks, game assets and controller behavior. Short polling can increase CPU utilization; batching may increase latency or regress performance. Test each for the same 60 seconds in the same room, with identical settings. Report frame rate, game speed, audio, glitches and share log. This variant has its own package com.recvx.android.perf to coexist with the working original app despite ephemeral debug signing keys; import game files again, do not uninstall original. APK artifact is private only. No FPS gain is guaranteed or measured before device test.

## Internal FPS overlay
Optional, enabled by default in the performance launcher. Counts successful guest image refreshes (GAME) and successful host present submissions (PRESENT), not the phone refresh rate. Neither counter proves visually distinct frames or physical display scanout. Two relaxed atomic counters sampled once per second via JNI; no screenshot readback, GPU waits, or screen capture. Pauses sampling when activity is paused. Requires on-device verification.

## 0.1.2: XenDroid-inspired scheduling and profiling
User reports all three 0.1.1 modes are slow; screenshot shows 20.0 guest refreshes/s and 29.0 host presents/s at one point in gameplay. This is not an average. Source references:
- https://github.com/rfandango/XenDroid/blob/779680ade075d2d2a4c589c6a8d57a8e26c116c0/emulator-core/src/main/cpp/xenia/src/xenia/gpu/vulkan/vulkan_command_processor.cc — mid-frame submission at the tail of actual draws, guarded by submission and scratch-buffer state.
- https://github.com/rfandango/XenDroid/blob/779680ade075d2d2a4c589c6a8d57a8e26c116c0/GAME_COMPAT.md — splitting submissions helps some Adreno titles; memory page refresh is a correctness/performance tradeoff.
- https://github.com/phforner0/Xendroid-Plus/blob/37d0c53f1cc7ceb179086403027a1e7b0635248c/emulator-core/src/main/cpp/xenia/src/xenia/gpu/command_processor.cc — frame timing breakdown.
The new opt-in 128/512 draw modes retain ordinary primary-buffer submissions and use existing ReXGlue guards. Small thresholds can regress tile rendering/bandwidth, and normal submissions may prevent the threshold from being reached. The separate page-refresh-off mode may break GPU/CPU visibility; revert on any graphical or gameplay anomalies. No changes to guest timing, JIT, readback correctness defaults, or touch overlay. Diagnostic logs every ~5 seconds report CPU wall time (including stalls), not GPU execution timestamps; draw/copy time and swap time and WAIT_REG_MEM time are not necessarily exclusive. Report from same scene, 60 seconds per mode; compare to standard. The new package coexists with prior test builds because debug signing is ephemeral; requires importing again. Actual speed gains unverified.

## 0.1.3: Adreno submission and fence experiment (2026-11-29)

Reference: [Xendroid+ 0.4.0, 37d0c53f](https://github.com/phforner0/Xendroid-Plus/releases/tag/XenDroid-v183-37d0c53f). Its async queue worker, zero-copy uploads and on-demand EDRAM are promising, but are not implemented in this patch. No AGPL source copied; the ReXGlue SDK already supports deferred primary-buffer submits and configurable async shader worker count. Preserve native ARM64 guest code, original clocks, vsync, normal page refresh, original resolution, blocking fence semantics and existing input.

- Adreno balanced (default test): defer primary-buffer-end submissions, cap mid-frame batch at 1024 completed draws (subject to existing safe submission guards), use two shader pipeline workers and poll completed fences directly using Vulkan 1.0 vkGetFenceStatus. Actual batches can be smaller/larger depending on synchronization and draw guards.
- Two shader workers only, Direct fence polling only, Deferred submission + 1024 draws: isolate changes against Standard.
- Both fence-query paths retain in-order resource reclamation and device-loss checks; no fence is skipped or assumed signaled. Deferred submission may raise latency or regress speed. Two workers may slow initial shader compilation. All gains are unverified.
- Add queue submits/frame, queue submit CPU wall ms/frame (including queue lock), fence polls/frame, blocking fence waits/frame and blocking fence CPU wall ms/frame. These are CPU wall-clock diagnostics, not GPU timestamps and may overlap other counters. Detailed per-draw clock calls are now opt-in; draw_wall_ms/frame is zero when draw_profile=false.
- Private APK has application ID com.recvx.android.perf3; previous apps are not replaced. Reimport exact game files. Build with a fresh pinned SDK checkout rather than reapplying changed patch scripts to already-patched SDK sources. Test Standard and Adreno balanced for 60 seconds each in the same room after shader warmup; note GAME/PRESENT, sound, speed, rendering and log. If regression, try isolated modes or return to Standard. Do not infer 30 FPS from present count alone.

Follow-up requires the device log to decide whether to prioritize asynchronous queue submission or shared-memory/EDRAM optimization. No benchmark or device result claimed.

## 0.1.4: heavy-scene draw replay experiment

Device log from 0.1.3: 30 guest swaps/s in several 5-second windows at ~62–81 IssueDraw calls/frame; later 9.3–21 swaps/s with ~6175–7847 calls/frame. Heavy interval 21 swaps/s: 8 submits/frame, 0.64 ms CPU queue submit, 9.03 ms blocking fence waits and 0.03 ms WAIT_REG_MEM. These are not mutually exclusive; scene transitions and selected mode not confirmed. IssueDraw includes copies and early returns, and guest swaps are not unique displayed frames. No measured GPU timestamps.

This patch uses Vulkan state semantics to skip identical index buffer binds (same buffer, offset and index type) within a single deferred command replay. Cache starts invalid on each replay; pinned command stream has no secondary command execution or other index binding opcode. No draw, barrier, memory export, or actual synchronization is removed. New modes retain 0.1.3 balanced settings and compare 1024, 256 and 4096 draw thresholds with index reuse enabled. Keep 0.1.3 balanced mode for comparison. 4096 can increase memory/latency; 256 can increase render-pass breaks and driver overhead. Measure rather than assume. New counters: recorded draws at draw tail, copy packets, placeholder returns, deferred replay CPU wall time, total EndSubmission CPU wall time (overlaps replay/queue/waits), index bind requests/skips per ~5 seconds. Existing detailed draw clock remains opt-in. Use a fresh pinned SDK checkout. Separate private APK ID com.recvx.android.perf4. No performance gain or compilation success claimed before tests.

## 0.1.5: reduce forced submission splits and isolate submission costs

0.1.4 device log: zero redundant index binds skipped in every window; 11.5 guest swaps/s with 8976.9 recorded draws/frame, 9.2 queue submissions/frame, 35.58 ms EndSubmission, 7.33 ms replay and 0.55 ms queue-submit CPU wall time. Pipeline creation and driver command finalization remain possible costs, not proven causes. Counters overlap and are not GPU timestamps.

New default Adreno large batches keeps 0.1.3 settings except 4096-draw split threshold and no index-bind deduplication. Compare to Adreno balanced (1024 draws). Deferred frame removes only our optional forced splits; mandatory synchronization and submissions still occur. Other modes isolate 4 rather than 2 shader workers or the existing legacy render pass path. Do not assume larger batches improve speed: delayed GPU start, memory overhead or stutter may worsen. No change to page coherence, guest clocks, vsync, resolution or input. No draw is dropped by this patch.

New logs measure pipeline EndSubmission, combined upload buffer flushes, vkEndCommandBuffer and page refresh CPU wall time separately. These are components of existing EndSubmission, not extra time. Detailed draw timing is still optional; enable for a separate run if needed. Private package com.recvx.android.perf5 coexists with previous versions. Reimport game files and test the same Claire room after shaders warm up. No compile/device success or FPS gain yet verified.

## 0.1.6: same-value shader constant writes

XenDroid+ reference at 37d0c53f: vulkan_command_processor.cc, WriteRegister and WriteShaderConstantsFromMem / WriteBoolLoopFromMem / WriteFetchFromMem. Independent conservative implementation for pinned ReXGlue: compare shader float/bool/loop/fetch constants before writing; retain all guest writes, avoid invalidating constant UBO content only on identical values. Bulk range comparisons stop at first mismatch and preserve existing copy_and_swap. Keep fetch texture-cache notifications and vertex-buffer residency invalidations even for equal values, to avoid changing guest memory visibility. No draw, barrier, sync, guest clock or resolution change. No XenDroid JIT or GPU code copied verbatim. Comparison overhead may outweigh benefits. New per-frame counters count checked single writes or whole range operations, not individual words and not guaranteed avoided uploads. Modes 17 and 18 enable the optimization with 4096/1024 draw thresholds; compare to 13 and 6 respectively. Existing phases still logged. Private separate APK com.recvx.android.perf6. Device test and compilation pending. No 0.1.5 device measurements supplied yet.

## 0.1.7: immutable texture descriptor reuse

0.1.6 log: warmed prison scene ~20–21 guest swaps/s with ~7103 recorded draws/frame, ~6.3–6.7 ms CPU replay and 0 ms pipeline end after warming. 14,386 of 18,349 constant write operations are identical in one sample; this is not proof of that many saved GPU uploads. Cold transition pipeline end reaches 35.19 ms. New independent implementation inspired by XenDroid descriptor reuse: compare exact resolved image views, image layouts, sampler handles, descriptor layout and counts against up to eight recent immutable sets per stage within a submission. Keep existing allocation/retirement ownership, texture requests, sampler use and descriptor binding invalidation. No reuse across submissions; no hash collisions, no guest command changes. Rebind as needed using existing conservative binding logic. Metadata comparison overhead or low hit rates may negate gains. Counters: cache lookups/hits, guest binding vkUpdateDescriptorSets call count, optional UpdateBindings CPU timing (enable detailed draw timing only on separate diagnostic runs). Compare mode 19 with mode 17, and mode 20 with mode 18, in the same warmed room. New package com.recvx.android.perf7; separate installation. No async replay worker or zero-copy import yet. Compile/device testing pending.


## 0.1.8: Mobile Native Optimization (POCO F6)
### Source audit and compatibility map
Audited XenDroid+ 37d0c53f: [app SettingsSchema.kt](https://github.com/phforner0/Xendroid-Plus/blob/37d0c53f1cc7ceb179086403027a1e7b0635248c/app/src/main/java/xendroid/compose/settings/SettingsSchema.kt), [SettingCatalog.kt](https://github.com/phforner0/Xendroid-Plus/blob/37d0c53f1cc7ceb179086403027a1e7b0635248c/app/src/main/java/xendroid/compose/settings/SettingCatalog.kt), [GPU worker](https://github.com/phforner0/Xendroid-Plus/blob/37d0c53f1cc7ceb179086403027a1e7b0635248c/emulator-core/src/main/cpp/xenia/src/xenia/gpu/vulkan/vulkan_submit_worker.h), GAME_COMPAT.md. Original XenDroid UI: https://github.com/rfandango/XenDroid/blob/779680ade075d2d2a4c589c6a8d57a8e26c116c0/app/src/main/java/xendroid/compose/ui/settings/SettingsScreen.kt. PES reference: [performance](https://github.com/dzakyraf/pes2017-recomp/blob/main/docs/performance.md), [recompiler research](https://github.com/dzakyraf/pes2017-recomp/blob/main/docs/RECOMP_RESEARCH.md), [adaptive yield](https://github.com/dzakyraf/pes2017-recomp/blob/main/runtime/kernel/yield_backoff.h). No third-party source copied. Check against pinned ReXGlue revision 398e2ba7802d0c4ca1f68d7ad4fa2cd73e8123eb, not current SDK HEAD.

| Reference option | 0.1.8 status |
|---|---|
| Mid-frame submission (1300 default, range 0–4096) | Four combined presets 1300/0/1024/4096; existing legacy presets retained. |
| Texture descriptors, identical shader constants | Retain 0.1.7 cache + exact same-set bind avoidance; prior binding must still be valid; log rebinds avoided. |
| Async shader compile, shader storage, workers | Existing SDK switches exposed; cold placeholder frames can occur, disable async to compare. |
| Sparse shared memory, cache limits | Existing SDK capability-gated sparse memory and three soft/hard budget pairs. |
| Present mode, native dynamic rendering | FIFO-only option, old legacy renderpass mode retained. |
| Avoid geometry shaders | Existing SDK expansion/conversion switches exposed, not identical to upstream all-stage optimization. Off by default. |
| Fast memexport, depth conversion, anisotropy | Existing SDK switches exposed; memexport remains coherent, conversion optional, lower quality filtering opt-in. |
| ADPF (PES, XenDroid+) | New independent graphics command thread session using Android NDK API dynamically (API 33+); reports CPU busy duration between guest swaps with 33.3 ms target. Not GPU duration or a full multi-thread session. No-op if unavailable. |
| Big-core affinity | Optional GPU command worker preference using current allowed CPU mask and readable cpufreq topology. Leaves a unique prime core free if suitable cluster found; does not pin game thread; can fail/no-op. |
| Adaptive GPU idle | After 64 spins wait on existing event for 1 ms rather than after 500 spins for 5 ms. Does not skip waits or change guest clock. |
| ARMv8.2-A FP16/dotprod (PES) | Guest target only, default ON in Android build script for POCO F6; RECVX_GUEST_ARMV82=OFF restores baseline. Older devices may not support these instructions. Retain O2, no strict aliasing, no FP contraction. |
| Async queue worker, zero-copy external host memory, lazy EDRAM, tight render area, deferred resolve clears, GPU memexport dispatch batching, pipeline library, advanced SPIR-V SSA | Not ported: need separate synchronization/lifetime, memory coherency and shader correctness validation. No fake UI toggles. |
| JIT-specific A64 context, early translation, delay collapse | Not applicable to static recompilation without separate guest-code analysis. |
| Custom Turnip driver / forced clocks | Not included: requires Android driver loader integration, driver packaging and device validation. No root or forced thermal changes. |
| PES register locals, game-specific patches, game-thread affinity | Not blindly copied: require PPC function-boundary/codegen or scheduler analysis against exact RECVX. |
| Frame generation, removing draws, disabling memexport or guest clock scaling | Not used to meet true game speed. Existing legacy experimental page-refresh mode remains selectable, not default. |

Private APK package com.recvx.android.perf8. No raw XEX shipped; existing private CI builds user-provided exact XEX. Build pipeline checks Python syntax, ARM64 linking, APK signature and libraries. No full build or on-device FPS improvement asserted until Actions and device testing finish.

### Validation protocol
1. Keep 0.1.7 installed; import own game into 0.1.8 and warm shaders.
2. Compare modes 21 (1300), 22 (0), 23 (1024), 24 (4096), same scenes and settings for at least 60 s each; first compare with ADPF and adaptive idle off, then on independently.
3. Compare geometry expansion and fast-core preference separately, stop on incorrect visuals, speed/audio or crash. Keep coherence and original resolution.
4. Log guest swap rate, GAME and PRESENT counters (not physical scanout), replay, submission, descriptor rebind avoidance, shader placeholder draws, CPU waits, and temperature. True GPU timestamp timings and multi-thread ADPF remain follow-up work.
5. Do not interpret transient 30 FPS or cold pipeline results as stable performance. Target sustained 30 FPS without audio/game speed regressions.


## 0.1.9: App-private custom Vulkan driver experiment

0.1.8 device report: ADPF active, CPU worker affinity succeeded (2803200 kHz). Warm light intervals 29.7–30 guest swaps/s; heavy 9.8–20.3 swaps/s. Example heavy 13 swaps/s: 9024 recorded draws, ~8978 descriptor update calls/frame, 2722 texture cache hits / 2821 checks, 2697 rebinds avoided, 16.54 ms pipeline end, 8.26 ms replay, 0.65 ms queue submit. These overlapping CPU wall measurements are not GPU execution time. Turnip is an A/B experiment, not a proven fix.

Uses pinned BSD-2-Clause libadrenotools (8fae8ce254dfc1344527e05301e43f37dea2df80), its pinned submodules and independent ReXGlue integration. Reference: https://github.com/bylaws/libadrenotools/blob/8fae8ce254dfc1344527e05301e43f37dea2df80/include/adrenotools/driver.h. Architecture reference: XenDroid+ 37d0c53f Vulkan instance loader. No XenDroid code copied.

Launcher imports a user-supplied ZIP containing root meta.json and ARM64 ELF shared objects into a unique app-private directory. Explicit consent, bounded extraction, safe names, minApi validation, no automatic activation. Native code from untrusted ZIPs can compromise the app; structural checks do not authenticate it. Use only trusted driver packages. Custom driver is opt-in; no root, no system replacement, no forced clocks, no bundled Turnip binary. Installed directories retained so an old game process cannot lose its driver. Fresh app/game process required when switching. Driver-specific shader cache directory. Native loader tries libadrenotools before system Vulkan; symbol lookup failure falls back to system. A valid loader can still use the system driver or fail later; check actual device/driver name in log. If boot fails, uncheck custom driver and relaunch (force stop if necessary). API >=29 required for custom import.

APK id com.recvx.android.perf9 coexists with 0.1.8; import game files again. CI checks and packages the five game/runtime libraries plus libadrenotools and four hooks. No runtime validation or speed gain asserted before CI and device testing. Compare identical warmed scene with system driver and a Turnip release explicitly supporting Adreno 735; hold mode, affinity, shader workers, resolution and temperature constant.


## 0.1.10 Shader Warmup Edition

Device log from 0.1.9: camera transition at 08:03:12 shows 7.9 guest swaps/s, 49.88 ms pipeline end, 134.1 placeholder draws/frame. Warm interval at 08:03:22: 23.9 swaps/s, zero pipeline end and placeholder draws. At 08:06:19: 19.4 swaps/s despite zero pipeline end, with 20.27 ms blocking fence waits/frame. These are CPU wall times, not additive GPU execution times. Driver attribution remains unverified because exported tail omitted driverName.

Pinned SDK already preloads previously encountered Xenos shader and pipeline descriptions before guest thread resume (ReXApp::LaunchModule and VulkanPipelineCache::InitializeShaderStorage). Runtime asynchronous compilation already exists; EndSubmission helps and waits for workers, so async does not eliminate cold pipeline stalls. No promise to precompile shaders not yet observed. New changes: explicitly rewind storage reads; independent startup worker selector (default 4, runtime remains separately adjustable); optional real VkPipelineCache used by vkCreateGraphicsPipelines (previously VK_NULL_HANDLE), with cache header validation against driver pipelineCacheUUID and vendor/device IDs, 64 MiB disk size cap, zero flags for internal synchronization, empty-cache retry on failure. Persist binary after startup precompile and clean shutdown only, not in the middle of gameplay. Force-stop can lose unsaved binary data; existing shader descriptions are flushed separately. Driver-specific cache roots preserved. Log loaded/saved bytes, startup precompile duration and counts; export boot driver info as well as tail. No new drawing shortcuts or removed waits. Reference: https://docs.vulkan.org/samples/latest/samples/performance/pipeline_cache/README.html.

Package perf10 is separate to preserve working perf9 build; users must reimport game and trusted Turnip ZIP, and first run starts with a cold cache. Compare repeated identical camera route after exiting normally and reopening same driver. Suggested startup 4 workers, runtime 2 or 4, async on, shader storage and native cache on. For cold vs warm A/B, record startup_precompile and native_pipeline_cache lines and compare fences and pipeline end. Native cache can be disabled if a driver regresses. No APK or device improvement asserted until CI and test.


## 0.1.11: Optional Adreno max-clock request

Exposes Force Max GPU Clocks in the launcher, default OFF, Android 10+.
Uses the pinned libadrenotools adrenotools_set_turbo(bool) via JNI and dlsym,
for either stock Vulkan or Turnip. This API returns void: a dispatched request
does NOT prove actual frequency or kernel acceptance. No root, no sysfs writes,
no overclock beyond vendor limits, no disabling thermal protection. No periodic
reassertion. The option is active only for a live foreground game with window
focus. Release on focus loss, pause, normal native shutdown or Android
THERMAL_STATUS_MODERATE and above; thermal trip is latched until next launch.
Disable if thermal status is unavailable. Abrupt process termination may bypass
cleanup; the kernel's behavior is device-specific. If abnormal persistent power
behavior is suspected, turn off the option and restart the device.
Exports request/release and thermal status in gpu-clocks.log alongside the
game performance log. Compare the same warmed route with the same driver and
settings, turbo OFF vs ON, cooler in the same state, and check sustained FPS
rather than peak FPS. Max-clock request may have no effect or worsen sustained
performance. Separate perf11 package preserves perf10 installation.


## 0.1.12 — XenDroid reference profile / Vulkan Performance

Evidence from the user's 2026-11-30 logs: xe.log lines 245-255: 5 pipeline workers, ADPF, max clocks, 6 s turbo reassert, no AA, bilinear; lines 486-503: Qualcomm driver, coherent host-visible 512 MiB dense buffer, no external memory host support, render-target cache restored (513968 bytes); line 1603: 416 stored pipelines. logcat.txt lines 973-976: custom library vulkan.adr891.so failed to load due to missing libmapperutils.so, fallback to vendor driver. This is not proof Turnip was selected or that any single optimization yields 30 FPS.

Source architecture studied: https://github.com/phforner0/Xendroid-Plus/blob/37d0c53f1cc7ceb179086403027a1e7b0635248c/emulator-core/src/main/cpp/xenia/src/xenia/gpu/vulkan/vulkan_shared_memory.cc and .h; upstream uses per-page last GPU submission tracking to avoid WAR/WAW races. Independent conservative ReXGlue implementation: optionally select dense device-local HOST_VISIBLE|HOST_COHERENT memory, prefer cached type if available; stage uploads unchanged. For unscaled full resolve readback only, issue memory-write to host-read barrier and wait for all queue operations, then copy directly to guest memory; no extra staging GPU copy. Fallback to full staging for unsupported/noncoherent/scaled memory. This is NOT XenDroid's full deferred UMA/readback or zero-copy upload path; full synchronous waits may reduce FPS. Default opt-in. If dense allocation fails entirely, disable dense option. No direct unsynchronized CPU writes.

Render-target native VkPipelineCache added independently for five compute pipeline call sites and two graphics transfer call sites, validated driver/device/UUID, bounded 32 MiB file and atomic replacement at normal shutdown. No guest image data persisted. Existing game shader cache kept separate. 5 workers supported at startup and gameplay. Reference profile uses FBO, no AA, FIFO, 1300 draws, geometry expansion, 384/768 MB cache, ADPF, UMA, 5 workers; preserves page refresh and memexport readback for correctness by default. Explicit independent opt-outs available. No periodic GPU clock reassert, no unsupported shader object or JIT-only early precompilation, no guest scheduler replacement. No frame generation, no guest clock changes. Source attribution, no game code or private paths copied from logs. Native recompilation preserved.

Test one driver and identical warmed route, compare default settings and reference profile. If UMA lowers performance, compare dense memory with resolve none and staging; if visual corruption revert. Normal shutdown saves both caches; force stop can lose newly compiled binary cache. APK id perf12 coexists with older builds and starts with cold caches. Verify CI and device tests before any performance claim.

## 0.1.13 — Descriptor reuse experiment

Research references: Khronos Vulkan descriptor and buffer management (https://docs.vulkan.org/samples/latest/samples/performance/descriptor_management/README.html), tile rendering best practices (https://docs.vulkan.org/guide/latest/tile_based_rendering_best_practices.html), pipeline barriers (https://docs.vulkan.org/samples/latest/samples/performance/pipeline_barriers/README.html), Mesa Freedreno (https://docs.mesa3d.org/drivers/freedreno.html). Prior RECVX logs show up to ~9000 vkUpdateDescriptorSets calls/frame and 20 ms fence wait in a warm scene. Native pipeline and render-target caches already added. New opt-in bounded immutable byte-exact reuse for system, bool/loop and fetch uniforms, and complete constants descriptor sets (exact buffer/offset/range tuple). Cache metadata clears on submission boundaries; original frame-retirement ownership unchanged. Float uniform packing unchanged; no dynamic UBO offsets or descriptor buffer extension enabled. Logs count cache hits and avoided upload bytes. No speed guarantee; compare same warm route with option OFF vs ON, identical driver and settings. Disable if artifacts or regression. Investigate actual GPU timestamp timings and safe render-pass boundaries next; no blanket barrier removal or forced GMEM. Separate perf13 app package. 0.1.12 reference profile now selects Fast Readbacks rather than synchronous UMA; earlier description of reference UMA superseded. No claim of full zero-copy or scheduler port.

## 0.1.14 — Full diagnostics sharing

Retains the compact performance log text share. New explicit full diagnostic ZIP export includes entire available recvx.log, gpu-clocks.log if present, session-settings.txt with actual native command arguments (excluding private driver directories), and export-info.txt. Streams a snapshot to app cache rather than loading the full log into an Intent; the non-exported provider grants read-only access to exactly the selected archive via Android share chooser. Warns that log contains device details and paths. Does not collect game assets, saves, system-wide logcat or native tombstones; crash logs not flushed before termination may be missing. Files are local and not transmitted unless the user selects a destination. Separate perf14 app to preserve existing installations. No performance changes in this release. Verify APK and Android share flow before claiming it works on device.
