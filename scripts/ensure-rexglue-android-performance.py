#!/usr/bin/env python3
"""Independent, opt-in mobile wait polling experiment plus guest swap telemetry.
Architecture reference: XenDroid+ (github.com/phforner0/Xendroid-Plus).
No upstream implementation is copied; all changes retain ReXGlue wait semantics.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected source anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))
p="src/graphics/command_processor.cpp"
once(p,'REXCVAR_DEFINE_BOOL(vsync, true, "GPU", "Enable vertical sync");',
'''REXCVAR_DEFINE_BOOL(vsync, true, "GPU", "Enable vertical sync");
#if REX_PLATFORM_ANDROID
REXCVAR_DEFINE_BOOL(recvx_short_gpu_poll, false, "GPU", "Experimental bounded GPU register polling")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
#endif''')
once(p,'''  bool matched = false;
  do {
    uint32_t value = 0;''','''  bool matched = false;
#if REX_PLATFORM_ANDROID
  uint32_t poll_delay_us = 50;
#endif
  do {
    uint32_t value = 0;''')
once(p,'''          rex::thread::Sleep(std::chrono::milliseconds(wait / 0x100));''','''#if REX_PLATFORM_ANDROID
          if (REXCVAR_GET(recvx_short_gpu_poll)) {
            // Only shorten individual sleeps: still require the exact guest
            // register condition, preserve Prepare/Return and memory sync.
            uint64_t requested_us = uint64_t(wait / 0x100) * 1000;
            rex::thread::Sleep(std::chrono::microseconds(
                std::min<uint64_t>(requested_us, poll_delay_us)));
            poll_delay_us = std::min<uint32_t>(poll_delay_us * 2, 200);
          } else
#endif
          {
            rex::thread::Sleep(std::chrono::milliseconds(wait / 0x100));
          }''')
p="src/graphics/vulkan/command_processor.cpp"
once(p,"#include <algorithm>","#include <algorithm>\n#include <chrono>")
once(p,'''  SCOPE_profile_cpu_f("gpu");
  vertex_buffers_in_sync_[0] = 0;
  vertex_buffers_in_sync_[1] = 0;

  if (!graphics_system_)''','''  SCOPE_profile_cpu_f("gpu");
#if REX_PLATFORM_ANDROID
  // Guest swap requests, not actual displayed FPS. No GPU readback or stall.
  using PerfClock = std::chrono::steady_clock;
  static thread_local auto sample_start = PerfClock::now();
  static thread_local unsigned swaps = 0;
  ++swaps;
  auto now = PerfClock::now();
  double seconds = std::chrono::duration<double>(now - sample_start).count();
  if (seconds >= 5.0) {
    REXGPU_INFO("RECVX PERF: guest swaps/s={:.1f} mean_interval_ms={:.1f}",
                swaps / seconds, seconds * 1000.0 / swaps);
    swaps = 0;
    sample_start = now;
  }
#endif
  vertex_buffers_in_sync_[0] = 0;
  vertex_buffers_in_sync_[1] = 0;

  if (!graphics_system_)''')
print("Android performance overlay: optional short register polling and low-overhead swap telemetry")

# Count successfully refreshed guest output and successful host present calls
# in the already-loaded runtime, not display refresh / Java UI callbacks.
p="src/ui/presenter.cpp"
once(p, "#include <rex/platform.h>", """#include <rex/platform.h>
#if REX_PLATFORM_ANDROID
#include <jni.h>
namespace {
std::atomic<uint64_t> recvx_guest_frames{0};
std::atomic<uint64_t> recvx_host_presents{0};
}
extern "C" JNIEXPORT jlong JNICALL
Java_com_recvx_android_GameActivity_nativeFrameCount(JNIEnv*, jclass, jboolean host) {
  return static_cast<jlong>((host ? recvx_host_presents : recvx_guest_frames)
                              .load(std::memory_order_relaxed));
}
#endif""")
once(p, "    guest_output_active_last_refresh_ = true;",
    """    guest_output_active_last_refresh_ = true;
#if REX_PLATFORM_ANDROID
    recvx_guest_frames.fetch_add(1, std::memory_order_relaxed);
#endif""")
once(p, "  PaintResult result = PaintAndPresentImpl(execute_ui_drawers);",
    """  PaintResult result = PaintAndPresentImpl(execute_ui_drawers);
#if REX_PLATFORM_ANDROID
  if (result == PaintResult::kPresented || result == PaintResult::kPresentedSuboptimal)
    recvx_host_presents.fetch_add(1, std::memory_order_relaxed);
#endif""")
print("Android FPS counters: successful guest refreshes and host presents")
