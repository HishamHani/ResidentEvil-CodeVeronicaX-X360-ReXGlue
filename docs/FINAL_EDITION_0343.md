# RECVX 0.3.4.3 Final Edition candidate

Based on 0.3.4.2. Heavy diagnostic: 20.7–25.3 guest swaps/s, 37.75–40.40 ms command-thread CPU time, ~3572–3686 draws/frame, 99.8% native pipeline hit rate, zero midframe recording jobs in the final samples. GPU timestamps disabled; no GPU utilization conclusion. The 4096 draw threshold exceeded the observed mean; legal submission boundaries can also prevent splits.

Changes: reorganized launcher, accessible bottom navigation, collapsible engine settings, Balanced and opt-in CPU-heavy preview (1024 draw split, static immutable uniform cache, existing adaptive recorder, redundant store elimination). On ARM64 the fused constant compare/copy can now skip identical stores when the existing skip flag is set; all actual changed values and state invalidations remain intact. No guest clock, resolution or game asset changes. Keep driver selection and turbo settings. No forced CPU affinity claim. Dynamic UBO remains Turnip-only.

Verification required: build via CI; compare the same warmed-up scene on Balanced and CPU-heavy profiles, check image correctness, audio, saves, guest frame times, worker jobs and avoided words. Restore Balanced if regressions. No device verification or promise of 30 FPS. Do not treat as final release until CI passes.
