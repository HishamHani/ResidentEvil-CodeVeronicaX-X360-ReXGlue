# RECVX Turnip R1 — Adreno 735 diagnostic builds

The supplied R3 library identifies Mesa c5ef4bdfabf2e1a76d5e41ab8e5d75ddbc121275 (Vulkan 1.4.368). Rebuild using StevenMXZ/Adreno-Tools-Drivers commit 4b796491db77b896852354e5484a0ac839e63adc, the published R3 builder, retaining its original patches. The supplied binary is stripped; this is a source rebuild, not binary patching. Byte-for-byte reproduction is not claimed.

Two separate, experimental driver builds:
- **precision**: disable implicit mediump-to-FP16 lowering in Turnip's SPIR-V and NIR frontend and IR3 compiler. Explicit 16-bit types and advertised features are unchanged.
- **sysmem**: force Turnip's existing SYSMEM rendering path, without modifying shader precision. This isolates tile rendering/autotune behavior and may cost performance.

These are intentionally separate probes, not a proven lighter fix. They affect all rendering in the process using the custom library, not individual draws. Intended for RECVX on Adreno 735; no GPU ID restriction or change to system driver. Do not combine profiles until tested.

Import the inner RECVX-Turnip-R1-*.zip with RECVX's custom Vulkan driver picker. Restart the game process; keep resolution, game options and scene identical. Compare original R3, precision, sysmem, and stock Qualcomm in the same lighter scene and during movement. Use separate warmed caches and record screenshots, FPS and diagnostics. Restore original R3 or Qualcomm if a profile fails. If both probes fail, inspect the offending shader/pass and texture sampler/blend/depth state before narrowing a driver workaround. No correctness or speed guarantee; the actual device must validate.

Provenance: https://github.com/StevenMXZ/Adreno-Tools-Drivers/tree/4b796491db77b896852354e5484a0ac839e63adc and https://gitlab.freedesktop.org/mesa/mesa/-/commit/c5ef4bdfabf2e1a76d5e41ab8e5d75ddbc121275 . The artifact includes the patch script and tracked source diff. Upstream Mesa and builder licenses remain applicable.
