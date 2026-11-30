# Runtime overhaul 0.1.20 — performance candidate, not a validated release

## Evidence and design
User's perf19 screenshot: GAME 20.0, host PRESENT 131.0, 50.0 ms. Host count is successful presentation calls, not distinct game frames or necessarily displayed refreshes. Earlier warm heavy intervals have ~6–8k draw calls and constant descriptor update batches per frame; queue call time is low, detailed draw profiling disabled. GPU execution vs CPU bottleneck is not proven. 30 FPS requires 33.3 ms per game frame versus 50 ms at 20 FPS.

PES2017: https://github.com/dzakyraf/pes2017-recomp/blob/main/docs/RECOMP_RESEARCH.md — register-local options, ARMv8.2, linker and profiling evidence. Our manifest already enables CR/CTR/XER locals and guest build already uses ARMv8.2 and safe FP/aliasing flags. Switching to its runtime is not a drop-in fix.
Pinyon Shift: https://github.com/arcanite24/pinyon-shift/blob/main/docs/PERFORMANCE.md — old ReXGlue Xenos renderer vs title-specific native renderer; large measured difference on different hardware. Title-specific GPU API hooks, shader conversion, resource lifetime and render-pass mapping are the longer-term architecture to investigate if the generic renderer cannot meet the gate.
XenDroid: https://github.com/phforner0/Xendroid-Plus/blob/main/GAME_COMPAT.md — dynamic uniform descriptors are suitable for Turnip but reported broken on proprietary Qualcomm; separate async submission, deferred UMA and on-demand EDRAM are not yet adapted here.
Khronos: https://docs.vulkan.org/samples/latest/samples/performance/descriptor_management/README.html — dynamic offsets and descriptor caching.
No external implementation copied. Keep the AOT ARM64 game and its clock/sync behavior.

## Implemented source changes
- Optional dynamic UBO path, requested ON by default; activated only if physical device name identifies Turnip and maxDescriptorSetUniformBuffersDynamic >= constant binding count. Qualcomm stays on original fixed descriptor path. Toggle OFF to compare or recover.
- Change constant layout, pool allocator, write types and deferred graphics bind offsets together. Cache exact buffer, normalized aligned base offset and range tuples, bounded 16 entries per submission. Offset changes cause a bind even on cache hit. Preserve real upload bytes, original frame-retirement ownership and all original draws; no in-flight updates or skipped rendering. Disable conflicting immutable uniform cache when requested.
- Track hits and misses, effective activation and existing update count. CPU command thread time sampled via CLOCK_THREAD_CPUTIME_ID once per five-second interval, not GPU execution time.
- Independently suppress SDK desktop achievement notification drawer by default (not guest dialogs or unlock tracking); possible reduction in redundant present calls. Keep Android MENU/touch/FPS. Toggle OFF for comparison. No assertion that the toast drawer is the proven cause.
- Existing GUI retained; GAME and HOST counter labels distinguished. No new FPS cap, resolution reduction, frame generation, GPU timestamp measurement, async submit, true zero-copy, renderer replacement, or guest timing manipulation.

## Gate
1. Build and verify signed private APK. Source-anchor simulation checks only, not C++ compile or device validation.
2. Import the same Turnip driver; separate perf20 package has cold caches. Warm identical gameplay route, no recording. Use mode 25, same render settings, thermal/cooling and GPU clock requests. Test both new switches OFF, then dynamic UBO ON alone, then toast suppression independently; restart for each. Compare 60+ seconds of actual gameplay and repeat. Export full ZIP. Check for correct images, audio, input and game speed.
3. Compare GAME rate / intervals, dynamic_ubo_active/hits/misses, constant_descriptor_updates/frame, command_thread_cpu_ms/frame, host present rate, and visual correctness. A successful build is not a performance pass. Require reproducible improvement over baseline, with eventual target ~30 real FPS and ~33.3 ms during sustained gameplay. If no meaningful gain, don't market as performance release; investigate title-specific renderer and runtime profiling instead.
