# Verified bring-up progress — 2026-11-28

- Run 46176962481: code generation passed, 419 files written; manual jump table warnings remain.
- Run 46178181305: Linux x86-64 native executable and dynamic dependency checks passed.
- Run 46180160389: 45-second XEX-only test passed; XEX load, guest entrypoint preparation, software Vulkan and SDL initialization, and present diagnostic observed. No visible guest frame or guest draw diagnostic observed. Missing path: BHCV/nativeXenon/UserShader. No game assets beyond XEX were present, and scheduling warnings were reported. No gameplay claim.

Next gate: compile representative generated guest C++ translation units using Android NDK r28 (ARM64, API 26). The pinned SDK already defines Android platform macros but its CMake build, SDL window/surface implementation and runtime integration are not Android-ready. This probe isolates generated code portability before attempting a full Android runtime port. A green check here does not prove full generated code compiles, links or runs. No APK is generated or uploaded.

Full game asset folder is needed locally for future rendering/gameplay tests; do not upload retail assets publicly.
