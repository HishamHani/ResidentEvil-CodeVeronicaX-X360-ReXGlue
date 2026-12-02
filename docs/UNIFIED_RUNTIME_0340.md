# RECVX 0.3.4 — Unified Runtime Preview

Base: native-runtime-0330, preserving 0.3.3 and all 0.3.2 GPU, shader cache,
recording, ADPF and title I/O changes. This is an integration preview, not a
replacement of the entire ReXGlue runtime or a proven fastest build.

## Reference comparison

- PES 2017 Recomp 0.2.4, runtime/kernel/files.cpp (NtReadFile): defers APC
  transfers, uses a temporary host buffer, then copies into guest memory.
  Our failing 0.3.3 TVMask_LIN.tex request is synchronous and was rejected
  before host I/O by one of ReXGlue's address/protection checks. Deferred APC
  alone is not a demonstrated fix. Original guest I/O semantics retained.
- RE6 Recomp 0.1.16, runtime/src/nnsdk/fs.cpp: loops pread for short reads and
  EINTR, accounts bytes read; uses its own GPU write-watch mechanism.
  Our independent POSIX read loop retains EOF and partial result semantics,
  validates offsets, and invalidates actual transferred bytes, not the full
  requested length.
- PES runtime/android/perf.cpp: capacity-based core detection and clock
  fallback. RE6 docs/settings.md and log.txt: hot roles on fast cores,
  performance hints, background pipeline cache. Our policy uses capacity
  when complete, otherwise 80% of max clock, and keeps auxiliary hot roles
  away from a unique prime core when at least two alternatives are available.
  Actual sched_getaffinity is authoritative; a successful request does not
  prove persistence. Linux/Android cpuset constraints remain in effect.
- XenDroid supplied default_config.toml and xe.log: independent driver
  max-clock and pipeline worker settings; existing 5s turbo reassert remains
  unchanged, conditional on user enabling Turbo, foreground and thermal checks.
  No XenDroid source archive supplied; no claim of full source comparison.

## Implemented in this preview
- Shared mobile_roles.h; PM4 audit checks the requested mask every five
  seconds even if the actual mask contains only one core. Logs verified mask
  state, errno, and sampled CPU separately, throttling unchanged logs.
- Role-specific placement for guest main, SDL presenter, recording worker,
  and background cache writer. Kernel is free to reject/change the request.
  User option role_sched defaults ON; reference profile disables it.
- Real background disk serialization for VkPipelineCache: snapshot extraction
  remains on existing owner path, one copied blob at most in flight, no
  Vulkan calls from writer, atomic rename; final shutdown waits for the
  writer and saves synchronously. UUID/header checks retained.
- Resilient Android pread loop handles EINTR and short reads, preserves
  true EOF and reports actual transferred bytes. Physical cache invalidation
  is limited to the actual completed range.
- Physical alias diagnosis on rejected I/O records first rejected page,
  alias allocation state/current permissions, corresponding physical address,
  canonical permissions, full-range writable status and recovery decision.
- Optional alias recovery: OFF by default. Only when every canonical page is
  committed writable and every alias page is either committed writable or
  free, with at least one free alias page. Explicit read-only, reserved and
  uncommitted pages remain rejected. This is a hypothesis-specific experiment,
  not a demonstrated fix; never enable blindly. Keep diagnostic history.
- Isolated package com.recvx.android.unified0340, version code 36.
  Existing 0.3.3 installation, its private saves, cache, preferences and
  imported driver remain separate.

## Actual validation
- 22 unified replacement operations matched pinned SDK sources after
  relevant earlier patch simulation; additional cache-writer include
  insertion and standalone header extraction followed.
- Exact mobile_roles.h Git blob 3b88fb39530084f5a9529800b59438699bc4f287
  and tests/mobile_roles_test.cpp Git blob 00839a8359fb942e2ee0e8339b624d2822db9286
  verified against local copies. Linux g++ C++17 -Wall -Wextra -Werror host
  topology test passed. Covers tri-cluster, clock fallback, restricted,
  uniform, unavailable and empty CPU masks. No real Android affinity test.
- Full NDK build and hardware performance/graphics/audio correctness
  remain unverified.

## Still not implemented
Native direct AAudio output and robust route switching; Android 16 grouped
graphics pipeline ADPF; true direct EDRAM resolve; general tile store/area
tracking; multi-draw batching; ARM64 recompiler register/FP/codegen
restructuring with lockstep tests; full asynchronous guest I/O/APC;
recent-pipeline prioritization; SPIR-V async writer; frame generation.
Existing SDL audio and two independent ADPF sessions remain. These are not
marked complete. No resolution, shadow, clock or frame-rate shortcuts.

## Device test
1. Keep 0.3.3 and back up saves. Select the same user-owned game folder and
   reimport the same driver. Use the recommended profile, alias recovery OFF.
2. On Turnip, warm cache and repeat the ground-floor exit. If Disc Read Error
   occurs, export ZIP immediately. Inspect RECVX IO alias_check before
   considering the opt-in recovery. A real no-access/reserved page needs
   separate investigation, not protection bypass.
3. Measure matching 3,500–3,800 and 6,000+ draw-call scenes with diagnostics
   off, compare role_sched ON/OFF, and check verified prime mask and audio.
   Record cache save events and timings. No FPS prediction.
