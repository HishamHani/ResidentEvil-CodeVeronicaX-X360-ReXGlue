# Android runtime progress
- Run 46210736081: 208/208 game translation units compiled for ARM64.
- Run 46212984135: six SDL/Vulkan source files compiled and native window adapter linked; memory and clock also compiled.
- This change attempts the full SDK runtime and GPU plugin build via Android CMake, without fetching or embedding the retail XEX. It adds Android cooperative fiber context switching using AAPCS64 callee-saved registers, SP, FPCR/FPSR; it is a compile/link test only, not a device test.
- Android lacks robust pthread mutex support, so the existing ordinary mutex branch is used; forced thread termination recovery is not yet validated and must be addressed before claiming stability. Fiber switching, Android lifecycle, audio, guest linkage and full rendering need on-device tests. No playable APK is produced by this workflow.
