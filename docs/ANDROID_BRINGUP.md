# Android ARM64 bring-up

Target: RECVX PAL, Title ID 43430822, Media ID 58A6EFFB. The exact input hash is c552c6995462a5cefdd52c07bebd28fff4481164b19a445c636d7b54736f3c70.

## Build gates
1. Build pinned host ReXGlue SDK without proprietary input (public CI).
2. Run code generation against the user's exact XEX on a private machine or private build repository. Never commit or publish the retail XEX or generated game code in this public fork.
3. Resolve PPC function boundaries, indirect targets and imports from actual codegen/runtime logs. Verify a desktop guest frame and gameplay.
4. Implement Android-native platform integration (ARM64 Android NDK / Bionic, memory reservations and aliases, threads, timing, Vulkan Android surface, audio, input and lifecycle). The pinned ReXGlue revision's supported targets are Windows, Linux, macOS; Linux ARM64 binaries are not Android libraries.
5. Build an Android package only after native linkage is verified; run on a real Vulkan-capable phone. Validate rendering, sound, saves and controls, then measure sustained frame times on POCO F6.

The PES 2017 Android project is a runtime design reference, not a drop-in game library. No game-specific PES addresses or hooks should be reused without verification.

## New build phases
`./build.sh --sdk-only --release --jobs 2` compiles the pinned host SDK and exits before code generation.
`./build.sh --codegen-only --release` requires the user's matching game/Default.xex, verifies SHA-256, and runs local code generation. The result stays ignored by Git. Neither mode creates an Android APK.

Public CI intentionally does not use the XEX or publish recompiled code. Use a separate private build environment for title-specific testing. This branch is experimental; no gameplay or performance result is claimed.
