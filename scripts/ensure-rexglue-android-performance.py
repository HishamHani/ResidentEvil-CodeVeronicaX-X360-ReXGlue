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
    REXGPU_INFO("RECVX PERF: queue_submits/frame={:.1f} queue_submit_wall_ms/frame={:.2f} fence_polls/frame={:.1f} blocking_fence_waits/frame={:.1f} blocking_fence_wall_ms/frame={:.2f} draw_profile={}",
                double(recvx_stats.queue_submits) / swaps, recvx_stats.queue_submit_ms / swaps,
                double(recvx_stats.fence_polls) / swaps, double(recvx_stats.blocking_waits) / swaps,
                recvx_stats.blocking_wait_ms / swaps, REXCVAR_GET(recvx_profile_draws));
    REXGPU_INFO("RECVX PERF: recorded_draws/frame={:.1f} copy_packets/frame={:.1f} placeholder_draws/frame={:.1f} replay_wall_ms/frame={:.2f} end_submit_wall_ms/frame={:.2f}",
                double(recvx_stats.recorded_draws) / swaps, double(recvx_stats.copy_packets) / swaps,
                double(recvx_stats.placeholder_draws) / swaps, recvx_stats.replay_ms / swaps,
                recvx_stats.end_submit_ms / swaps);
    REXGPU_INFO("RECVX PERF: pipeline_end_wall_ms/frame={:.2f} upload_flush_wall_ms/frame={:.2f} command_finalize_wall_ms/frame={:.2f} page_refresh_wall_ms/frame={:.2f}",
                recvx_stats.pipeline_end_ms / swaps, recvx_stats.flush_ms / swaps,
                recvx_stats.finalize_ms / swaps, recvx_stats.page_refresh_ms / swaps);
    REXGPU_INFO("RECVX PERF: constant_checks/frame={:.1f} unchanged_constant_writes/frame={:.1f} constant_reuse={}",
                double(recvx_stats.constant_checks) / swaps,
                double(recvx_stats.constant_unchanged) / swaps, REXCVAR_GET(recvx_reuse_constants));
    REXGPU_INFO("RECVX PERF: constant_copy_words_avoided/frame={:.1f} skip_same_constants={}",
                double(recvx_stats.constant_copy_words_avoided) / swaps,
                REXCVAR_GET(recvx_skip_same_constants));
    REXGPU_INFO("RECVX PERF: texture_set_checks/frame={:.1f} texture_set_hits/frame={:.1f} descriptor_updates/frame={:.1f} bindings_wall_ms/frame={:.2f} texture_reuse={} texture_rebinds_avoided/frame={:.1f}",
                double(recvx_stats.texture_set_checks) / swaps, double(recvx_stats.texture_set_hits) / swaps,
                double(recvx_stats.descriptor_update_calls) / swaps, recvx_stats.binding_ms / swaps,
                REXCVAR_GET(recvx_reuse_texture_sets), double(recvx_stats.texture_rebinds_avoided) / swaps);
    REXGPU_INFO("RECVX PERF: texture_lookup_probes/frame={:.1f} texture_fast_hits/frame={:.1f} constant_descriptor_updates/frame={:.1f} texture_descriptor_updates/frame={:.1f} descriptor_update_wall_ms/frame={:.2f}",
                double(recvx_stats.texture_lookup_probes) / swaps,
                double(recvx_stats.texture_fast_hits) / swaps,
                double(recvx_stats.constant_descriptor_updates) / swaps,
                double(recvx_stats.texture_descriptor_updates) / swaps,
                recvx_stats.descriptor_update_ms / swaps);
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
REXCVAR_DEFINE_BOOL(recvx_reuse_texture_sets, false, "GPU/Vulkan",
                    "Reuse identical texture descriptor sets within a submission")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_reuse_constants, false, "GPU/Vulkan",
                    "Preserve constant buffer validity when register data is unchanged")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_skip_same_constants, false, "GPU/Vulkan",
                    "Skip identical bulk float/bool constant copies; opt-in experiment")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_direct_fence_status, false, "GPU/Vulkan",
                    "Use nonblocking fence status query for Android submission reclamation")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_profile_draws, false, "GPU/Vulkan",
                    "Measure CPU wall time of each draw; diagnostic only")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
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
  uint64_t queue_submits = 0;
  uint64_t fence_polls = 0;
  uint64_t blocking_waits = 0;
  double queue_submit_ms = 0;
  double blocking_wait_ms = 0;
  uint64_t recorded_draws = 0;
  uint64_t copy_packets = 0;
  uint64_t placeholder_draws = 0;
  double replay_ms = 0;
  double end_submit_ms = 0;
  double pipeline_end_ms = 0;
  double flush_ms = 0;
  double finalize_ms = 0;
  double page_refresh_ms = 0;
  uint64_t constant_checks = 0;
  uint64_t constant_copy_words_avoided = 0;
  uint64_t constant_unchanged = 0;
  uint64_t texture_set_checks = 0;
  uint64_t texture_set_hits = 0;
  uint64_t texture_lookup_probes = 0;
  uint64_t texture_fast_hits = 0;
  uint64_t constant_descriptor_updates = 0;
  uint64_t texture_descriptor_updates = 0;
  double descriptor_update_ms = 0;
  uint64_t descriptor_update_calls = 0;
  uint64_t texture_rebinds_avoided = 0;
  double binding_ms = 0;
};
thread_local RecvXStats recvx_stats;
struct RecvXTimer {
  using Clock = std::chrono::steady_clock;
  double& total;
  bool active = true;
  Clock::time_point start = active ? Clock::now() : Clock::time_point{};
  ~RecvXTimer() {
    if (active)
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
  RecvXTimer recvx_draw_timer{recvx_stats.draw_ms, REXCVAR_GET(recvx_profile_draws)};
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
  ++recvx_stats.recorded_draws;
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

# Mobile 0.1.3: use Vulkan's nonblocking fence query when requested.
# Retain ordered reclamation, real blocking waits and all device-loss handling.
# Queue telemetry separates CPU driver/queue-lock cost from actual GPU time.
p="src/graphics/vulkan/command_processor.cpp"
once(p, """    VkResult fence_status =
        dfn.vkWaitForFences(device, 1, &submissions_in_flight_fences_[fences_awaited], VK_TRUE, 0);""",
    """    VkResult fence_status;
#if REX_PLATFORM_ANDROID
    ++recvx_stats.fence_polls;
    if (REXCVAR_GET(recvx_direct_fence_status)) {
      fence_status = dfn.vkGetFenceStatus(device, submissions_in_flight_fences_[fences_awaited]);
    } else
#endif
    {
      fence_status =
          dfn.vkWaitForFences(device, 1, &submissions_in_flight_fences_[fences_awaited], VK_TRUE, 0);
    }""")
once(p, """    VkResult wait_result =
        dfn.vkWaitForFences(device, uint32_t(await_submission - submission_completed_),
                            submissions_in_flight_fences_.data(), VK_TRUE, UINT64_MAX);""",
    """    VkResult wait_result;
    {
#if REX_PLATFORM_ANDROID
      ++recvx_stats.blocking_waits;
      RecvXTimer recvx_fence_timer{recvx_stats.blocking_wait_ms};
#endif
      wait_result =
          dfn.vkWaitForFences(device, uint32_t(await_submission - submission_completed_),
                              submissions_in_flight_fences_.data(), VK_TRUE, UINT64_MAX);
    }""")
once(p, """      ui::vulkan::VulkanDevice::Queue::Acquisition queue_acquisition =
          vulkan_device->AcquireQueue(vulkan_device->queue_family_graphics_compute(), 0);
      submit_result = dfn.vkQueueSubmit(queue_acquisition.queue(), 1, &submit_info, fence);""",
    """#if REX_PLATFORM_ANDROID
      ++recvx_stats.queue_submits;
      RecvXTimer recvx_submit_timer{recvx_stats.queue_submit_ms};
#endif
      ui::vulkan::VulkanDevice::Queue::Acquisition queue_acquisition =
          vulkan_device->AcquireQueue(vulkan_device->queue_family_graphics_compute(), 0);
      submit_result = dfn.vkQueueSubmit(queue_acquisition.queue(), 1, &submit_info, fence);""")
print("RECVX mobile 0.1.3 fence polling and queue timing applied")

# 0.1.4: distinguish actual recorded draws from copy packets and skipped
# placeholders; measure deferred command replay (CPU driver time, not GPU).
p="src/graphics/vulkan/command_processor.cpp"
once(p, """  if (edram_mode == xenos::EdramMode::kCopy) {
    // Special copy handling.
    return IssueCopy();
  }""",
    """  if (edram_mode == xenos::EdramMode::kCopy) {
#if REX_PLATFORM_ANDROID
    ++recvx_stats.copy_packets;
#endif
    // Special copy handling.
    return IssueCopy();
  }""")
once(p, """  if (REXCVAR_GET(async_shader_compilation) && pipeline_is_placeholder) {
    frame_used_async_placeholder_pipeline_ = true;
    return true;
  }""",
    """  if (REXCVAR_GET(async_shader_compilation) && pipeline_is_placeholder) {
#if REX_PLATFORM_ANDROID
    ++recvx_stats.placeholder_draws;
#endif
    frame_used_async_placeholder_pipeline_ = true;
    return true;
  }""")
once(p, """bool VulkanCommandProcessor::EndSubmission(bool is_swap) {""",
    """bool VulkanCommandProcessor::EndSubmission(bool is_swap) {
#if REX_PLATFORM_ANDROID
  RecvXTimer recvx_end_submit_timer{recvx_stats.end_submit_ms};
#endif""")
once(p, """    deferred_command_buffer_.Execute(command_buffer.buffer);""",
    """    {
#if REX_PLATFORM_ANDROID
      RecvXTimer recvx_replay_timer{recvx_stats.replay_ms};
#endif
      deferred_command_buffer_.Execute(command_buffer.buffer);
    }""")
# No secondary command buffers or other index binding opcodes exist in the
# pinned deferred stream. A fresh local cache on each Execute preserves
# command-buffer state boundaries. Never skip draws or memory barriers.
p="src/graphics/vulkan/deferred_command_buffer.cpp"
once(p, "#include <cstring>", "#include <cstring>\n#include <chrono>\n#include <rex/cvar.h>\n#include <rex/logging.h>")
once(p, "namespace rex::graphics::vulkan {",
    """#if REX_PLATFORM_ANDROID
REXCVAR_DEFINE_BOOL(recvx_dedup_index_bind, false, "GPU/Vulkan",
                    "Avoid identical index buffer binds within one deferred replay")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
#endif
namespace rex::graphics::vulkan {""")
once(p, """  size_t stream_remaining = command_stream_.size();
  while (stream_remaining) {""",
    """  size_t stream_remaining = command_stream_.size();
#if REX_PLATFORM_ANDROID
  const bool dedup_index = REXCVAR_GET(recvx_dedup_index_bind);
  bool index_valid = false;
  VkBuffer last_index_buffer = VK_NULL_HANDLE;
  VkDeviceSize last_index_offset = 0;
  VkIndexType last_index_type = VK_INDEX_TYPE_UINT16;
  static thread_local uint64_t index_binds = 0, index_skips = 0;
  using IndexClock = std::chrono::steady_clock;
  static thread_local auto index_sample = IndexClock::now();
#endif
  while (stream_remaining) {""")
once(p, """        dfn.vkCmdBindIndexBuffer(command_buffer, args.buffer, args.offset, args.index_type);""",
    """#if REX_PLATFORM_ANDROID
        if (dedup_index) {
          ++index_binds;
          if (index_valid && args.buffer == last_index_buffer &&
              args.offset == last_index_offset && args.index_type == last_index_type) {
            ++index_skips;
            break;
          }
          index_valid = true;
          last_index_buffer = args.buffer;
          last_index_offset = args.offset;
          last_index_type = args.index_type;
        }
#endif
        dfn.vkCmdBindIndexBuffer(command_buffer, args.buffer, args.offset, args.index_type);""")
# Log at the start of the next replay; at most once per 5 seconds.
# Insert after statics and before the stream loop, without touching stream advancement.
once(p, """  static thread_local auto index_sample = IndexClock::now();
#endif""",
    """  static thread_local auto index_sample = IndexClock::now();
  if (dedup_index) {
    const auto now = IndexClock::now();
    if (now - index_sample >= std::chrono::seconds(5)) {
      REXGPU_INFO("RECVX PERF: index_bind_requests={} index_binds_skipped={}", index_binds, index_skips);
      index_binds = index_skips = 0;
      index_sample = now;
    }
  }
#endif""")
print("RECVX 0.1.4 deferred index binding reuse and replay timing applied")

# 0.1.5: isolate the expensive EndSubmission stages without changing
# shader completion, memory visibility, or Vulkan resource lifetimes.
p="src/graphics/vulkan/command_processor.cpp"
once(p, """    pipeline_cache_->EndSubmission();

    render_target_cache_->EndSubmission();

    primitive_processor_->EndSubmission();

    shared_memory_->EndSubmission();

    uniform_buffer_pool_->FlushWrites();""",
    """    {
#if REX_PLATFORM_ANDROID
      RecvXTimer recvx_pipeline_end_timer{recvx_stats.pipeline_end_ms};
#endif
      pipeline_cache_->EndSubmission();
    }
    {
#if REX_PLATFORM_ANDROID
      RecvXTimer recvx_flush_timer{recvx_stats.flush_ms};
#endif
      render_target_cache_->EndSubmission();
      primitive_processor_->EndSubmission();
      shared_memory_->EndSubmission();
      uniform_buffer_pool_->FlushWrites();
    }""")
once(p, """    if (dfn.vkEndCommandBuffer(command_buffer.buffer) != VK_SUCCESS) {
      REXGPU_ERROR("Failed to end a Vulkan command buffer");
      return false;
    }""",
    """    {
#if REX_PLATFORM_ANDROID
      RecvXTimer recvx_finalize_timer{recvx_stats.finalize_ms};
#endif
      if (dfn.vkEndCommandBuffer(command_buffer.buffer) != VK_SUCCESS) {
        REXGPU_ERROR("Failed to end a Vulkan command buffer");
        return false;
      }
    }""")
once(p, """    if (REXCVAR_GET(clear_memory_page_state) && shared_memory_) {
      shared_memory_->SetSystemPageBlocksValidWithGpuDataWritten();
    }""",
    """    if (REXCVAR_GET(clear_memory_page_state) && shared_memory_) {
#if REX_PLATFORM_ANDROID
      RecvXTimer recvx_refresh_timer{recvx_stats.page_refresh_ms};
#endif
      shared_memory_->SetSystemPageBlocksValidWithGpuDataWritten();
    }""")
print("RECVX 0.1.5 submission phase profiling applied")

# 0.1.6: independently implement the same-value constant-buffer validity
# principle found in XenDroid. All writes still occur. Fetch-related texture
# invalidation and vertex residency invalidation remain intact (addresses
# can be unchanged while the underlying guest memory has been written).
p="src/graphics/vulkan/command_processor.cpp"
once(p, """void VulkanCommandProcessor::WriteRegister(uint32_t index, uint32_t value) {
  CommandProcessor::WriteRegister(index, value);""",
    """void VulkanCommandProcessor::WriteRegister(uint32_t index, uint32_t value) {
#if REX_PLATFORM_ANDROID
  bool unchanged = false;
  if (REXCVAR_GET(recvx_reuse_constants) &&
      ((index >= XE_GPU_REG_SHADER_CONSTANT_000_X && index <= XE_GPU_REG_SHADER_CONSTANT_511_W) ||
       (index >= XE_GPU_REG_SHADER_CONSTANT_BOOL_000_031 && index <= XE_GPU_REG_SHADER_CONSTANT_LOOP_31) ||
       (index >= XE_GPU_REG_SHADER_CONSTANT_FETCH_00_0 && index <= XE_GPU_REG_SHADER_CONSTANT_FETCH_31_5))) {
    ++recvx_stats.constant_checks;
    unchanged = register_file_->values[index] == value;
    recvx_stats.constant_unchanged += unchanged;
  }
#else
  constexpr bool unchanged = false;
#endif
  CommandProcessor::WriteRegister(index, value);""")
once(p, """  if (index >= XE_GPU_REG_SHADER_CONSTANT_000_X && index <= XE_GPU_REG_SHADER_CONSTANT_511_W) {
    if (frame_open_) {""",
    """  if (index >= XE_GPU_REG_SHADER_CONSTANT_000_X && index <= XE_GPU_REG_SHADER_CONSTANT_511_W) {
    if (frame_open_ && !unchanged) {""")
once(p, """    current_constant_buffers_up_to_date_ &=
        ~(UINT32_C(1) << SpirvShaderTranslator::kConstantBufferBoolLoop);
  } else if (index >= XE_GPU_REG_SHADER_CONSTANT_FETCH_00_0""",
    """    if (!unchanged) {
      current_constant_buffers_up_to_date_ &=
          ~(UINT32_C(1) << SpirvShaderTranslator::kConstantBufferBoolLoop);
    }
  } else if (index >= XE_GPU_REG_SHADER_CONSTANT_FETCH_00_0""")
once(p, """    current_constant_buffers_up_to_date_ &=
        ~(UINT32_C(1) << SpirvShaderTranslator::kConstantBufferFetch);
    if (texture_cache_) {
      texture_cache_->TextureFetchConstantWritten""",
    """    if (!unchanged) {
      current_constant_buffers_up_to_date_ &=
          ~(UINT32_C(1) << SpirvShaderTranslator::kConstantBufferFetch);
    }
    if (texture_cache_) {
      texture_cache_->TextureFetchConstantWritten""")
once(p, """  uint32_t end_index = start_index + num_registers - 1;

  auto range_has_any_constant_usage""",
    """  uint32_t end_index = start_index + num_registers - 1;

  // Stop at the first difference; the existing bulk endian conversion still
  // performs every guest register write. Check only supported constant ranges.
  auto range_unchanged = [&]() -> bool {
#if REX_PLATFORM_ANDROID
    if (REXCVAR_GET(recvx_reuse_constants)) {
      ++recvx_stats.constant_checks;
      for (uint32_t i = 0; i < num_registers; ++i) {
        if (register_file_->values[start_index + i] != memory::load_and_swap<uint32_t>(base + i))
          return false;
      }
      ++recvx_stats.constant_unchanged;
      return true;
    }
#endif
    return false;
  };

  auto range_has_any_constant_usage""")
once(p, """    memory::copy_and_swap(register_file_->values + start_index, base, num_registers);
    if (frame_open_) {
      uint32_t first_float_constant""",
    """    const bool unchanged_range = frame_open_ && range_unchanged();
#if REX_PLATFORM_ANDROID
    if (unchanged_range && REXCVAR_GET(recvx_skip_same_constants)) {
      recvx_stats.constant_copy_words_avoided += num_registers;
    } else
#endif
    {
      memory::copy_and_swap(register_file_->values + start_index, base, num_registers);
    }
    if (frame_open_ && !unchanged_range) {
      uint32_t first_float_constant""")
once(p, """    memory::copy_and_swap(register_file_->values + start_index, base, num_registers);
    current_constant_buffers_up_to_date_ &=
        ~(UINT32_C(1) << SpirvShaderTranslator::kConstantBufferBoolLoop);
    return;""",
    """    const bool unchanged_range = range_unchanged();
#if REX_PLATFORM_ANDROID
    if (unchanged_range && REXCVAR_GET(recvx_skip_same_constants)) {
      recvx_stats.constant_copy_words_avoided += num_registers;
    } else
#endif
    {
      memory::copy_and_swap(register_file_->values + start_index, base, num_registers);
    }
    if (!unchanged_range) {
      current_constant_buffers_up_to_date_ &=
          ~(UINT32_C(1) << SpirvShaderTranslator::kConstantBufferBoolLoop);
    }
    return;""")
once(p, """    memory::copy_and_swap(register_file_->values + start_index, base, num_registers);
    current_constant_buffers_up_to_date_ &=
        ~(UINT32_C(1) << SpirvShaderTranslator::kConstantBufferFetch);
    uint32_t first_fetch_dword""",
    """    const bool unchanged_range = range_unchanged();
    memory::copy_and_swap(register_file_->values + start_index, base, num_registers);
    if (!unchanged_range) {
      current_constant_buffers_up_to_date_ &=
          ~(UINT32_C(1) << SpirvShaderTranslator::kConstantBufferFetch);
    }
    uint32_t first_fetch_dword""")
print("RECVX 0.1.6 constant buffer reuse applied")

# 0.1.7: exact descriptor reuse within one submission. Keep immutable sets,
# compare actual resolved image views/layouts and sampler handles, not merely
# fetch register values. Preserve texture requests, lifetime tracking,
# sampler acquisition, pipeline compatibility checks and bind invalidation.
p="include/rex/graphics/vulkan/command_processor.h"
once(p, """  std::vector<VkDescriptorImageInfo> descriptor_write_image_info_;""",
    """  std::vector<VkDescriptorImageInfo> descriptor_write_image_info_;
#if REX_PLATFORM_ANDROID
  struct RecvXTextureSet {
    VkDescriptorSetLayout layout = VK_NULL_HANDLE;
    VkDescriptorSet set = VK_NULL_HANDLE;
    uint32_t texture_count = 0;
    std::vector<VkDescriptorImageInfo> infos;
  };
  // Bounded recent combinations per shader stage, never across submissions.
  std::array<std::vector<RecvXTextureSet>, 2> recvx_texture_sets_;
  std::array<size_t, 2> recvx_texture_last_hit_{};
#endif""")
p="src/graphics/vulkan/command_processor.cpp"
once(p, """    // Reset cached state of the command buffer.
    dynamic_viewport_update_needed_ = true;""",
    """    // Reset cached state of the command buffer.
#if REX_PLATFORM_ANDROID
    for (auto& sets : recvx_texture_sets_) sets.clear();
    recvx_texture_last_hit_.fill(0);
#endif
    dynamic_viewport_update_needed_ = true;""")
once(p, """bool VulkanCommandProcessor::UpdateBindings(const VulkanShader* vertex_shader,
                                            const VulkanShader* pixel_shader) {""",
    """bool VulkanCommandProcessor::UpdateBindings(const VulkanShader* vertex_shader,
                                            const VulkanShader* pixel_shader) {
#if REX_PLATFORM_ANDROID
  RecvXTimer recvx_binding_timer{recvx_stats.binding_ms, REXCVAR_GET(recvx_profile_draws)};
#endif""")
once(p, """  // Write the new descriptor sets.

  // Consecutive bindings updated via a single VkWriteDescriptorSet must have""",
    """#if REX_PLATFORM_ANDROID
  const bool reuse_texture_sets = REXCVAR_GET(recvx_reuse_texture_sets);
  auto try_texture_set = [&](size_t stage, uint32_t set_index, VkDescriptorSetLayout layout,
                             uint32_t textures, uint32_t samplers, size_t offset) -> bool {
    ++recvx_stats.texture_set_checks;
    const auto& sets = recvx_texture_sets_[stage];
    if (sets.empty()) return false;
    const size_t first = recvx_texture_last_hit_[stage] < sets.size()
                             ? recvx_texture_last_hit_[stage] : 0;
    // Most recent exact hit first; on mismatch visit all other entries once.
    // Preserve the full image view / layout / sampler comparison.
    for (size_t probe = 0; probe < sets.size(); ++probe) {
      const size_t index = probe == 0 ? first : (probe <= first ? probe - 1 : probe);
      const auto& cached = sets[index];
      ++recvx_stats.texture_lookup_probes;
      if (cached.layout != layout || cached.texture_count != textures ||
          cached.infos.size() != size_t(textures) + samplers) continue;
      bool same = true;
      for (size_t n = 0; n < cached.infos.size(); ++n) {
        const auto& old_info = cached.infos[n];
        const auto& new_info = descriptor_write_image_info_[offset + n];
        if (n < textures ? (old_info.imageView != new_info.imageView ||
                            old_info.imageLayout != new_info.imageLayout)
                         : old_info.sampler != new_info.sampler) {
          same = false;
          break;
        }
      }
      if (same) {
        const uint32_t bit = UINT32_C(1) << set_index;
        // The upstream pipeline/layout and command-buffer transitions have
        // already invalidated their bound mask. Restore only a binding that
        // was valid before this function invalidated texture values and
        // whose immutable set handle is exactly the same.
        if ((recvx_pre_texture_bound & bit) &&
            current_graphics_descriptor_sets_[set_index] == cached.set) {
          current_graphics_descriptor_sets_bound_up_to_date_ |= bit;
          ++recvx_stats.texture_rebinds_avoided;
        }
        current_graphics_descriptor_sets_[set_index] = cached.set;
        current_graphics_descriptor_set_values_up_to_date_ |= UINT32_C(1) << set_index;
        ++recvx_stats.texture_set_hits;
        recvx_stats.texture_fast_hits += probe == 0;
        recvx_texture_last_hit_[stage] = index;
        return true;
      }
    }
    return false;
  };
  auto remember_texture_set = [&](size_t stage, uint32_t set_index, VkDescriptorSetLayout layout,
                                  uint32_t textures, uint32_t samplers, size_t offset) {
    auto& sets = recvx_texture_sets_[stage];
    // Cache metadata only. Descriptor sets remain owned by the existing
    // frame-retirement queues even when the metadata is evicted.
    auto& cursor = recvx_texture_next_[stage];
    if (sets.size() < 8) sets.emplace_back();
    auto& cached = sets[cursor];
    recvx_texture_last_hit_[stage] = cursor;
    cursor = (cursor + 1) % 8;
    cached.layout = layout;
    cached.set = current_graphics_descriptor_sets_[set_index];
    cached.texture_count = textures;
    cached.infos.assign(descriptor_write_image_info_.begin() + offset,
                        descriptor_write_image_info_.begin() + offset + textures + samplers);
  };
  if (reuse_texture_sets && write_vertex_textures &&
      try_texture_set(0, SpirvShaderTranslator::kDescriptorSetTexturesVertex,
                      current_guest_graphics_pipeline_layout_->descriptor_set_layout_textures_vertex_ref(),
                      texture_count_vertex, sampler_count_vertex, vertex_texture_image_info_offset)) {
    write_vertex_textures = false;
  }
  if (reuse_texture_sets && write_pixel_textures &&
      try_texture_set(1, SpirvShaderTranslator::kDescriptorSetTexturesPixel,
                      current_guest_graphics_pipeline_layout_->descriptor_set_layout_textures_pixel_ref(),
                      texture_count_pixel, sampler_count_pixel, pixel_texture_image_info_offset)) {
    write_pixel_textures = false;
  }
#endif

  // Write the new descriptor sets.

  // Consecutive bindings updated via a single VkWriteDescriptorSet must have""")
once(p, """  if (write_descriptor_set_count) {
    dfn.vkUpdateDescriptorSets(device, write_descriptor_set_count, write_descriptor_sets.data(), 0,
                               nullptr);
  }
  // Only make valid if all descriptor sets have been allocated and written""",
    """  if (write_descriptor_set_count) {
#if REX_PLATFORM_ANDROID
    ++recvx_stats.descriptor_update_calls;
    recvx_stats.constant_descriptor_updates +=
        (write_descriptor_set_bits & (UINT32_C(1) << SpirvShaderTranslator::kDescriptorSetConstants)) != 0;
    recvx_stats.texture_descriptor_updates += uint64_t(write_vertex_textures) + uint64_t(write_pixel_textures);
    RecvXTimer recvx_descriptor_timer{recvx_stats.descriptor_update_ms, REXCVAR_GET(recvx_profile_draws)};
#endif
    dfn.vkUpdateDescriptorSets(device, write_descriptor_set_count, write_descriptor_sets.data(), 0,
                               nullptr);
  }
#if REX_PLATFORM_ANDROID
  if (reuse_texture_sets && write_vertex_textures) {
    remember_texture_set(0, SpirvShaderTranslator::kDescriptorSetTexturesVertex,
                         current_guest_graphics_pipeline_layout_->descriptor_set_layout_textures_vertex_ref(),
                         texture_count_vertex, sampler_count_vertex, vertex_texture_image_info_offset);
  }
  if (reuse_texture_sets && write_pixel_textures) {
    remember_texture_set(1, SpirvShaderTranslator::kDescriptorSetTexturesPixel,
                         current_guest_graphics_pipeline_layout_->descriptor_set_layout_textures_pixel_ref(),
                         texture_count_pixel, sampler_count_pixel, pixel_texture_image_info_offset);
  }
#endif
  // Only make valid if all descriptor sets have been allocated and written""")
print("RECVX 0.1.7 exact texture descriptor reuse applied")

# 0.1.8: independent mobile scheduler and ADPF experiment. No JIT code,
# guest timing modifications, skipped waits or GPU commands.
p="src/graphics/command_processor.cpp"
once(p, "void CommandProcessor::WorkerThreadMain() {",
    """#if REX_PLATFORM_ANDROID
namespace {
bool RecvXMobileFlag(const char* key) {
  const char* value = std::getenv(key);
  return value && std::strcmp(value, "true") == 0;
}
void RecvXPreferFastCluster() {
  const bool prime = RecvXMobileFlag("RECVX_MOBILE_PRIME");
  if (!prime && !RecvXMobileFlag("RECVX_MOBILE_AFFINITY")) return;
  cpu_set_t allowed;
  CPU_ZERO(&allowed);
  if (sched_getaffinity(0, sizeof(allowed), &allowed) != 0) return;
  long frequencies[CPU_SETSIZE] = {};
  long highest = 0, second = 0;
  unsigned highest_count = 0, second_count = 0;
  for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu) {
    if (!CPU_ISSET(cpu, &allowed)) continue;
    char path[128];
    std::snprintf(path, sizeof(path),
                  "/sys/devices/system/cpu/cpu%d/cpufreq/cpuinfo_max_freq", cpu);
    std::ifstream input(path);
    if (!(input >> frequencies[cpu]) || frequencies[cpu] <= 0) return;
    if (frequencies[cpu] > highest) highest = frequencies[cpu];
  }
  for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu) {
    if (!CPU_ISSET(cpu, &allowed)) continue;
    if (frequencies[cpu] == highest) ++highest_count;
    else if (frequencies[cpu] > second) second = frequencies[cpu];
  }
  if (!highest) return;
  for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu)
    if (CPU_ISSET(cpu, &allowed) && frequencies[cpu] == second) ++second_count;
  // Leave a unique prime core available for the guest/OS when a fast cluster
  // of at least two cores exists. Never expand the OS-provided allowed mask.
  long target = (!prime && highest_count == 1 && second_count >= 2) ? second : highest;
  if (!prime && highest_count < 2 && second_count < 2) return;
  cpu_set_t preferred;
  CPU_ZERO(&preferred);
  for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu)
    if (CPU_ISSET(cpu, &allowed) && frequencies[cpu] == target)
      CPU_SET(cpu, &preferred);
  int status = sched_setaffinity(0, sizeof(preferred), &preferred);
  REXGPU_INFO("RECVX PERF: mobile_affinity status={} target_khz={} prime={}", status, target, prime);
}
}  // namespace
#endif
void CommandProcessor::WorkerThreadMain() {
#if REX_PLATFORM_ANDROID
  RecvXPreferFastCluster();
  const bool recvx_adaptive_idle = RecvXMobileFlag("RECVX_MOBILE_IDLE");
#endif""")
path = sdk/p
source = path.read_text()
includes = """#if REX_PLATFORM_ANDROID
#include <cstdlib>
#include <cstring>
#include <cstdio>
#include <fstream>
#include <sched.h>
#endif
"""
# Insert after the first platform-aware SDK include, not before platform macros.
anchor = "namespace rex::graphics {"
if includes not in source:
    if source.count(anchor) != 1: raise SystemExit("Unexpected mobile scheduler namespace")
    path.write_text(source.replace(anchor, includes + "\n" + anchor, 1))
once(p, """        if (loop_count > 500) {
          const int wait_time_ms = 5;""",
    """#if REX_PLATFORM_ANDROID
        const unsigned spin_limit = recvx_adaptive_idle ? 64 : 500;
        const int idle_wait_ms = recvx_adaptive_idle ? 1 : 5;
#else
        const unsigned spin_limit = 500;
        const int idle_wait_ms = 5;
#endif
        if (loop_count > spin_limit) {
          const int wait_time_ms = idle_wait_ms;""")

p="src/graphics/vulkan/command_processor.cpp"
# Dynamic NDK API lookup keeps Android 26-30 compatible and does not need
# a new link dependency. Only the Vulkan command thread joins this session.
once(p, "#include <chrono>", """#include <chrono>
#if REX_PLATFORM_ANDROID
#include <cstdlib>
#include <cstring>
#include <dlfcn.h>
#include <android/performance_hint.h>
#include <time.h>
#include <unistd.h>
#endif""")
once(p, "struct RecvXStats {", """struct RecvXAdpfSession {
  // Explicit signatures avoid Clang's API-33 availability diagnostic even
  // in unevaluated decltype expressions when minSdk is 26. Symbols are
  // resolved exclusively through dlsym, so older Android remains supported.
  using Manager = APerformanceHintManager* (*)();
  using Create = APerformanceHintSession* (*)(APerformanceHintManager*, const int32_t*, size_t, int64_t);
  using Report = int (*)(APerformanceHintSession*, int64_t);
  using Close = void (*)(APerformanceHintSession*);
  void* library = nullptr;
  APerformanceHintSession* session = nullptr;
  Report report = nullptr;
  Close close = nullptr;
  int64_t previous_cpu_ns = 0;
  static int64_t ThreadCpuNs() {
    timespec now{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &now) != 0) return 0;
    return int64_t(now.tv_sec) * 1000000000LL + now.tv_nsec;
  }
  RecvXAdpfSession() {
    const char* value = std::getenv("RECVX_MOBILE_HINT");
    if (!value || std::strcmp(value, "true") != 0) return;
    library = dlopen("libandroid.so", RTLD_NOW | RTLD_LOCAL);
    if (!library) return;
    auto manager = reinterpret_cast<Manager>(dlsym(library, "APerformanceHint_getManager"));
    auto create = reinterpret_cast<Create>(dlsym(library, "APerformanceHint_createSession"));
    report = reinterpret_cast<Report>(dlsym(library, "APerformanceHint_reportActualWorkDuration"));
    close = reinterpret_cast<Close>(dlsym(library, "APerformanceHint_closeSession"));
    if (manager && create && report && close) {
      APerformanceHintManager* m = manager();
      if (m) {
        int32_t tid = int32_t(gettid());
        session = create(m, &tid, 1, 33333333LL);
      }
    }
    REXGPU_INFO("RECVX PERF: ADPF graphics command CPU session={}", session != nullptr);
  }
  ~RecvXAdpfSession() {
    if (session && close) close(session);
    if (library) dlclose(library);
  }
  void OnSwap() {
    if (!session) return;
    int64_t now = ThreadCpuNs();
    if (now > previous_cpu_ns && previous_cpu_ns > 0)
      report(session, now - previous_cpu_ns);
    previous_cpu_ns = now;
  }
};
struct RecvXStats {""")
once(p, "  ++swaps;\n  auto now = PerfClock::now();", """  ++swaps;
  static thread_local RecvXAdpfSession recvx_adpf;
  recvx_adpf.OnSwap();
  auto now = PerfClock::now();""")
print("RECVX 0.1.8 mobile scheduler and Android performance hint applied")

# Snapshot only the valid previously bound sets before the original code
# conservatively marks textures dirty. Exact handle/layout comparison follows
# in the 0.1.7 immutable cache lookup. No restore across command resets.
p="src/graphics/vulkan/command_processor.cpp"
once(p, "  // TODO(Triang3l): Reuse texture and sampler bindings if not changed.",
    """#if REX_PLATFORM_ANDROID
  const uint32_t recvx_pre_texture_bound =
      current_graphics_descriptor_sets_bound_up_to_date_ &
      current_graphics_descriptor_set_values_up_to_date_;
#endif
  // TODO(Triang3l): Reuse texture and sampler bindings if not changed.""")
print("RECVX 0.1.8 exact texture rebind avoidance applied")
