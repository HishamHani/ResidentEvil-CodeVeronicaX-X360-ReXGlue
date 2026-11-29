# Android runtime status — 2026-11-29
- 208/208 generated C++ translation units compiled and archived for Android arm64-v8a (run 46210736081). The archive was not published.
- Memory and clock source compilation passed in the same run. No on-device execution or linking of the complete runtime has occurred.
- The next workflow builds the SDK without the retail XEX, installs the missing ANativeWindow adapter, wires SDL's Android window property into the existing Vulkan Android surface path, links the adapter to libandroid, and compiles six SDK UI/Vulkan units.
- This is not a runnable game, graphics benchmark, or APK. Remaining work includes Android thread/fiber support, full guest runtime and GPU linkage, SDL activity integration, lifecycle and input, and testing with the complete game data.
