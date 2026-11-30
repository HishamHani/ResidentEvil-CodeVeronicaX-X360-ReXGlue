# In-game menu — post-0.1.17 test roadmap

Implement only after the device test of 0.1.17 and review of its diagnostics. This is a plan, not implemented functionality. Preserve the working build and its performance baseline.

## Controls
- In-game menu button, also accessible with a physical controller.
- Drag individual buttons/sticks; adjust individual and global scale and opacity; show/hide touch buttons manually; reset and persist layout (normalized coordinates, safe areas).
- Optional automatic hiding on detection of a real Bluetooth/USB gamepad; restore on last physical pad disconnect according to the manual visibility preference. Exclude the SDL3 synthetic RECVX Touch Controller. Keep the menu accessible when touch controls are hidden.
- Release held input before opening the menu/editor or hiding controls. Prevent editing gestures reaching the guest. Test multitouch, hotplug, controller assignment, save/restore, and menu navigation.

## Performance and diagnostics
- FPS overlay (GAME/PRESENT), frame time, diagnostic counters and export.
- Audit genuine live-change support. Candidates: FPS visibility, diagnostic sampling and mid-frame submission threshold (only if native source confirms safe runtime update). Apply native settings on the owning thread at safe frame/submission boundaries; report effective values.
- Clearly mark restart-required driver selection, memory allocation and initialization-only options. No nonfunctional switches, unsynchronized mutation, skipped draws, guest clock manipulation or disabled thermal protections.
- Compare the same warmed scene on Poco F6 before/after, with matching settings. Verify no stuck input, visual/audio regressions or material overhead. Preserve native recompilation.
