# Resident Evil Code: Veronica X HD XEX analysis

Initial target binary supplied for this project:

- Xbox 360 XEX2 executable
- Title: **Resident Evil Code: Veronica X HD**
- Title ID: `43430822`
- Media ID: `58A6EFFB`
- Region reported by the local XEX parser: PAL
- Internal module string: `Bio_cv.exe`
- Imported module strings observed: `xboxkrnl.exe`, `xam.xex`
- Size: `13,774,848` bytes
- MD5: `b8393d34b4cfe665a01fc28b8c685c2e`
- SHA-1: `34a762cf9f2cae11cb0063580fc58833d2f76548`
- SHA-256: `c552c6995462a5cefdd52c07bebd28fff4481164b19a445c636d7b54736f3c70`

ReXGlue should perform the actual XEX load, PPC analysis, import resolution,
function graph validation and C++ generation. The project intentionally avoids
inventing image ranges, guest entrypoints, CRT addresses, or function hints
before ReXGlue/disassembly evidence proves them.

## First bring-up goal

1. Run stamp-aware codegen against this exact `Default.xex`.
2. Save validation failures and generated analysis reports.
3. Add only narrowly bounded missed functions proven from this XEX.
4. Rebuild and run until the first dynamically reached invalid target.
5. Use `gdb.sh` to capture the target/LR/CTR and iterate.
