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
    REXGPU_INFO("RECVX PERF: guest swaps/s={:.1f} mean_interval_ms={:.1f} draw_calls/frame={:.1f} draw_wall_ms/frame={:.2f} swap_wall_ms/frame={:.2f} midframe_submits/frame={:.2f}",
                swaps / seconds, seconds * 1000.0 / swaps,
                double(recvx_stats.draw_calls) / swaps,
                recvx_stats.draw_ms / swaps, recvx_stats.swap_ms / swaps,
                double(recvx_stats.split_submits) / swaps);
    recvx_stats = {};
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

# Mobile GPU scheduling experiment, based on the same idea as XenDroid's
# vulkan_mid_frame_submission_draws. Implemented using ReXGlue's own
# submission and lifetime guards; no emulator CPU/JIT code is imported.
p="src/graphics/vulkan/command_processor.cpp"
once(p, "namespace rex::graphics::vulkan {\n\nnamespace {",
    """#if REX_PLATFORM_ANDROID
REXCVAR_DEFINE_INT32(recvx_midframe_draws, 0, "GPU/Vulkan",
                    "Experimental mid-frame submission draw threshold; 0 disables")
    .range(0, 4096)
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
#endif
namespace rex::graphics::vulkan {

namespace {
#if REX_PLATFORM_ANDROID
struct RecvXStats {
  uint64_t draw_calls = 0;
  uint64_t split_submits = 0;
  double draw_ms = 0;
  double swap_ms = 0;
};
thread_local RecvXStats recvx_stats;
struct RecvXTimer {
  using Clock = std::chrono::steady_clock;
  double& total;
  Clock::time_point start = Clock::now();
  ~RecvXTimer() {
    total += std::chrono::duration<double, std::milli>(Clock::now() - start).count();
  }
};
#endif""")
once(p, """bool VulkanCommandProcessor::IssueDraw(xenos::PrimitiveType prim_type, uint32_t index_count,
                                       IndexBufferInfo* index_buffer_info,
                                       bool major_mode_explicit) {""",
    """bool VulkanCommandProcessor::IssueDraw(xenos::PrimitiveType prim_type, uint32_t index_count,
                                       IndexBufferInfo* index_buffer_info,
                                       bool major_mode_explicit) {
#if REX_PLATFORM_ANDROID
  ++recvx_stats.draw_calls;
  RecvXTimer recvx_draw_timer{recvx_stats.draw_ms};
#endif""")
once(p, """  return true;
}

bool VulkanCommandProcessor::IssueDraw_MemexportReadbackFullPath""",
    """#if REX_PLATFORM_ANDROID
  // Count actual raster draw completions within the current submission.
  // A new submission (including ordinary primary-buffer submits) resets the count.
  static thread_local uint64_t counted_submission = UINT64_MAX;
  static thread_local uint32_t draws_in_submission = 0;
  const uint64_t current_submission = GetCurrentSubmission();
  if (counted_submission != current_submission) {
    counted_submission = current_submission;
    draws_in_submission = 0;
  }
  ++draws_in_submission;
  const int32_t threshold = REXCVAR_GET(recvx_midframe_draws);
  if (threshold > 0 && draws_in_submission >= uint32_t(threshold) &&
      submission_open_ && !scratch_buffer_used_ && CanEndSubmissionImmediately()) {
    if (!EndSubmission(false)) return false;
    ++recvx_stats.split_submits;
    draws_in_submission = 0;
  }
#endif
  return true;
}

bool VulkanCommandProcessor::IssueDraw_MemexportReadbackFullPath""")
once(p, """  vertex_buffers_in_sync_[0] = 0;
  vertex_buffers_in_sync_[1] = 0;

  if (!graphics_system_)""",
    """#if REX_PLATFORM_ANDROID
  RecvXTimer recvx_swap_timer{recvx_stats.swap_ms};
#endif
  vertex_buffers_in_sync_[0] = 0;
  vertex_buffers_in_sync_[1] = 0;

  if (!graphics_system_)""")

# Separately track CPU command processor wait wall time (not GPU timestamps).
p="src/graphics/command_processor.cpp"
once(p, "#include <cinttypes>", "#include <cinttypes>\n#include <chrono>")
once(p, "namespace {\n\nReadbackResolveMode ParseReadbackResolveMode",
    """namespace {
#if REX_PLATFORM_ANDROID
using RecvXWaitClock = std::chrono::steady_clock;
thread_local double recvx_wait_ms = 0;
thread_local uint64_t recvx_wait_packets = 0;
thread_local uint64_t recvx_wait_frames = 0;
thread_local auto recvx_wait_sample = RecvXWaitClock::now();
struct RecvXWaitTimer {
  RecvXWaitClock::time_point begin = RecvXWaitClock::now();
  ~RecvXWaitTimer() {
    recvx_wait_ms += std::chrono::duration<double, std::milli>(
        RecvXWaitClock::now() - begin).count();
    ++recvx_wait_packets;
  }
};
#endif

ReadbackResolveMode ParseReadbackResolveMode""")
once(p, """  // wait until a register or memory location is a specific value

  uint32_t wait_info""",
    """#if REX_PLATFORM_ANDROID
  RecvXWaitTimer recvx_wait_timer;
#endif
  // wait until a register or memory location is a specific value

  uint32_t wait_info""")
once(p, """  IssueSwap(frontbuffer_ptr, frontbuffer_width, frontbuffer_height);

  ++counter_;""",
    """  IssueSwap(frontbuffer_ptr, frontbuffer_width, frontbuffer_height);
#if REX_PLATFORM_ANDROID
  ++recvx_wait_frames;
  auto recvx_now = RecvXWaitClock::now();
  if (recvx_now - recvx_wait_sample >= std::chrono::seconds(5)) {
    REXGPU_INFO("RECVX PERF: wait_reg_mem_packets/frame={:.1f} wait_reg_mem_wall_ms/frame={:.2f}",
                double(recvx_wait_packets) / recvx_wait_frames,
                recvx_wait_ms / recvx_wait_frames);
    recvx_wait_sample = recvx_now;
    recvx_wait_frames = recvx_wait_packets = 0;
    recvx_wait_ms = 0;
  }
#endif

  ++counter_;""")
print("RECVX mobile scheduling and command processor timing applied")
