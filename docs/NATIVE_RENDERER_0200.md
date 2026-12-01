# RECVX 0.2.0 — Native Renderer Preview
Phase 1, exact-state pipeline dispatch, based on native-performance-0122. A separate Android package keeps previous installations intact. This is a specialized fast path within the existing Xenos Vulkan renderer, NOT a completed replacement backend.

## Reference research
- Pinyon Shift Android: https://github.com/deivid22srk/pinyon-shift-android/blob/android-port/ANDROID.md — uses a Forza-specific Vulkan renderer (rexgpu-fh1). Its game-specific code cannot simply be reused for RECVX.
- https://github.com/triadwoozie/pinyon-shift-android/blob/main/docs/NATIVE_PORT_BACKLOG.md — documents render-target and shader translation replacement and remaining per-draw state derivation costs.
- https://github.com/phforner0/Xendroid-Plus/releases — describes upstream Android Vulkan work; no external implementation copied.

## Implemented
A bounded 256-entry exact-key pipeline cache in ConfigurePipeline. It includes the 23 mutable input values of GetCurrentStateDescription and its draw utility dependencies (shader identities and modifications, primitive and raster state, render pass, normalized depth/color and blend controls, renderer path and wireframe flag). Device features are invariant for the cache lifetime. Hash is only an index; all key fields must match. Cache only successful non-placeholder pipeline entries and reload atomic Vulkan handles/layouts on each hit. Invalidate before pipeline erasure and shutdown. Misses always use original generic description derivation and pipeline creation. Existing shader validation and storage side effects remain; no skipped or reordered draws. No change to guest timing, rendering resolution, input or saves format.
Optional verification mode recomputes reference state on every hit; a mismatch disables the fast path for the session. Five-second log reports native_renderer_active, native_pipeline_hits, native_pipeline_misses, native_pipeline_hit_pct, native_verified and native_mismatches.
Default renderer preview ON, verification OFF. Dynamic UBO remains available. The previous CPU affinity, Prime, Async Submission, Direct Upload and CPU fastpath experiments remain off by default. Disable specialized renderer to use old path in the same APK.

## Validation
Source-anchor simulation against pinned SDK and existing shader cache changes: 10 literal replacements plus two erase sites checked, 23 initializer fields counted. Not a complete script run, compilation, Vulkan validation or device test.
First verify with native_renderer_verify ON briefly in gameplay; native_verified must be positive and native_mismatches zero. A mismatch disables fast path and must be investigated. Then disable verification (it deliberately repeats original work), warm caches and compare identical scenes, driver, settings, thermals, 60 s native_renderer OFF vs ON. Leave expensive profiling off for FPS test. Capture detailed draw timing separately to identify the remaining dominant costs.
A high hit rate alone does not prove a speedup; compare CPU thread time and real game FPS. Existing separate package means caches and saves are not automatically shared.
Further phases, not implemented: title-specific shader pack, direct native material/render-pass handling, texture and render target specialization, full renderer replacement. No guarantee of 30 FPS until tested.
