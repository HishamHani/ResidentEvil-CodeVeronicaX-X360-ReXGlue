#!/usr/bin/env python3
"""RECVX 0.3.0 phase A: bounded asynchronous midframe Vulkan recording.
Independent implementation using the SDK's existing owning deferred stream.
One job in flight; original graphics queue ordering and fence-based retirement.
No streaming chunks, secondary buffers, draw reorder or early resource release.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected parallel record anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))
p="include/rex/graphics/vulkan/deferred_command_buffer.h"
once(p,"  void Execute(VkCommandBuffer command_buffer);","""  void Execute(VkCommandBuffer command_buffer);
  // Both instances are owned by the same command processor. Transfer the
  // complete serialized commands, including inline argument arrays, without
  // copying. Caller must own both streams exclusively.
  void RecvXSwapStream(DeferredCommandBuffer& other) noexcept {
    command_stream_.swap(other.command_stream_);
  }
  size_t RecvXStreamBytes() const { return command_stream_.size() * sizeof(uintmax_t); }""")
p="include/rex/graphics/vulkan/command_processor.h"
once(p,"#include <thread>","""#include <thread>
#if defined(__ANDROID__)
#include <pthread.h>
#include <sched.h>
#include <unistd.h>
#endif""")
once(p,"    void Run() {\n      for (;;) {","""    void Run() {
#if defined(__ANDROID__)
      pthread_setname_np(pthread_self(), "RecvXRecord");
      // A worker spawned by a pinned command thread inherits its single-core
      // mask. Use the process leader's permitted set instead, when available,
      // avoiding the inherited CPU if alternatives exist. Android may further
      // restrict the mask; failure leaves normal scheduling intact.
      cpu_set_t allowed;
      CPU_ZERO(&allowed);
      if (sched_getaffinity(getpid(), sizeof(allowed), &allowed) == 0 &&
          CPU_COUNT(&allowed) > 1) {
        int inherited = sched_getcpu();
        if (inherited >= 0 && inherited < CPU_SETSIZE) CPU_CLR(inherited, &allowed);
        if (CPU_COUNT(&allowed)) sched_setaffinity(0, sizeof(allowed), &allowed);
      }
#endif
      for (;;) {""")
once(p,"  std::future<VkResult> recvx_submit_pending_;","""  std::future<VkResult> recvx_submit_pending_;
  // Access the spare stream and worker metrics only before Post or after get.
  // The worker never touches the active producer stream or producer statistics.
  std::unique_ptr<DeferredCommandBuffer> recvx_record_buffer_;
  bool recvx_record_pending_ = false;
  unsigned recvx_record_cooldown_ = 0;
  double recvx_worker_dispatch_ms_ = 0;
  double recvx_worker_acquire_ms_ = 0;
  double recvx_worker_replay_ms_ = 0;
  double recvx_worker_finalize_ms_ = 0;
  double recvx_worker_queue_ms_ = 0;""")
p="src/graphics/vulkan/command_processor.cpp"
once(p,'REXCVAR_DEFINE_BOOL(recvx_async_submit_worker, false, "GPU/Vulkan",','''REXCVAR_DEFINE_BOOL(recvx_async_record_adaptive, true, "GPU/Vulkan",
                    "Temporarily record synchronously after expensive async stalls")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_async_record, false, "GPU/Vulkan",
                    "Record and submit dependency-free midframe command buffers on a worker")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_async_submit_worker, false, "GPU/Vulkan",''')
once(p,"  uint64_t async_submit_jobs = 0;","""  uint64_t async_submit_jobs = 0;
  uint64_t async_record_jobs = 0;
  uint64_t async_record_bytes = 0;
  uint64_t async_record_fallbacks = 0;
  uint64_t async_record_adaptive_sync = 0;
  double async_record_dispatch_ms = 0;
  double async_record_acquire_ms = 0;
  double async_record_replay_ms = 0;
  double async_record_finalize_ms = 0;
  double async_record_queue_ms = 0;
  double async_record_wait_ms = 0;""")
once(p,'    REXGPU_INFO("RECVX PERF: async_submit_jobs/frame=', '''    REXGPU_INFO("RECVX PERF: async_record_jobs/frame={:.2f} async_record_bytes/frame={:.0f} async_record_fallbacks={} async_record_replay_ms/frame={:.3f} async_record_finalize_ms/frame={:.3f} async_record_queue_ms/frame={:.3f} async_record_wait_ms/frame={:.3f}",
                double(recvx_stats.async_record_jobs) / swaps,
                double(recvx_stats.async_record_bytes) / swaps,
                recvx_stats.async_record_fallbacks, recvx_stats.async_record_replay_ms / swaps,
                recvx_stats.async_record_finalize_ms / swaps, recvx_stats.async_record_queue_ms / swaps,
                recvx_stats.async_record_wait_ms / swaps);
    REXGPU_INFO("RECVX PERF: async_record_adaptive_sync/frame={:.2f} async_record_dispatch_ms/frame={:.3f} async_record_acquire_ms/frame={:.3f}",
                double(recvx_stats.async_record_adaptive_sync) / swaps,
                recvx_stats.async_record_dispatch_ms / swaps,
                recvx_stats.async_record_acquire_ms / swaps);
    REXGPU_INFO("RECVX PERF: async_submit_jobs/frame=''')
once(p,"  recvx_submit_worker_.reset();\n  AwaitAllQueueOperationsCompletion();","""  recvx_submit_worker_.reset();
  recvx_record_buffer_.reset();
  AwaitAllQueueOperationsCompletion();""")
once(p,"  VkResult result = recvx_submit_pending_.get();","""  const auto recvx_wait_start = std::chrono::steady_clock::now();
  VkResult result = VK_ERROR_UNKNOWN;
  try {
    result = recvx_submit_pending_.get();
  } catch (const std::exception& e) {
    REXGPU_ERROR("RECVX worker exception: {}", e.what());
  } catch (...) {
    REXGPU_ERROR("RECVX unknown worker exception");
  }
#if REX_PLATFORM_ANDROID
  if (recvx_record_pending_) {
    const double wait_ms = std::chrono::duration<double, std::milli>(
        std::chrono::steady_clock::now() - recvx_wait_start).count();
    recvx_stats.async_record_wait_ms += wait_ms;
    recvx_stats.async_record_dispatch_ms += recvx_worker_dispatch_ms_;
    recvx_stats.async_record_acquire_ms += recvx_worker_acquire_ms_;
    // Probe synchronous recording after an expensive producer stall.
    // Preserve all submission ordering and retirement guards.
    if (REXCVAR_GET(recvx_async_record_adaptive) &&
        wait_ms > 2.0 + recvx_worker_replay_ms_ + recvx_worker_finalize_ms_ +
                      recvx_worker_queue_ms_)
      recvx_record_cooldown_ = 8;
    recvx_stats.async_record_replay_ms += recvx_worker_replay_ms_;
    recvx_stats.async_record_finalize_ms += recvx_worker_finalize_ms_;
    recvx_stats.async_record_queue_ms += recvx_worker_queue_ms_;
  }
#endif
  recvx_record_pending_ = false;""")
# Begin and top timestamp remain on the producer. If an async job is posted,
# ownership of the still-recording command buffer is transferred to the worker.
# No other host access to that pool until future completion + fence retirement.
once(p,"""    {
#if REX_PLATFORM_ANDROID
      RecvXTimer recvx_replay_timer{recvx_stats.replay_ms};
#endif
      deferred_command_buffer_.Execute(command_buffer.buffer);
    }
    if (recvx_timestamp_record)
      dfn.vkCmdWriteTimestamp(command_buffer.buffer, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,
                              recvx_timestamp_pool_, recvx_timestamp_slot * 2 + 1);
    {
#if REX_PLATFORM_ANDROID
      RecvXTimer recvx_finalize_timer{recvx_stats.finalize_ms};
#endif
      if (dfn.vkEndCommandBuffer(command_buffer.buffer) != VK_SUCCESS) {
        REXGPU_ERROR("Failed to end a Vulkan command buffer");
        return false;
      }
    }""","""    bool recvx_record_on_worker = false;
#if REX_PLATFORM_ANDROID
    if (REXCVAR_GET(recvx_async_record) && !is_swap &&
        current_submission_wait_semaphores_.empty() &&
        deferred_command_buffer_.RecvXStreamBytes() >= 64 * 1024) {
      if (recvx_record_cooldown_) {
        --recvx_record_cooldown_;
        ++recvx_stats.async_record_adaptive_sync;
      } else try {
        if (!recvx_submit_worker_) recvx_submit_worker_ = std::make_unique<RecvXSubmitWorker>();
        if (!recvx_record_buffer_)
          recvx_record_buffer_ = std::make_unique<DeferredCommandBuffer>(*this);
        recvx_record_on_worker = true;
      } catch (const std::exception&) {
        ++recvx_stats.async_record_fallbacks;
      }
    }
#endif
    auto recvx_record_sync = [&]() {
      {
#if REX_PLATFORM_ANDROID
        RecvXTimer recvx_replay_timer{recvx_stats.replay_ms};
#endif
        deferred_command_buffer_.Execute(command_buffer.buffer);
      }
      if (recvx_timestamp_record)
        dfn.vkCmdWriteTimestamp(command_buffer.buffer, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,
                                recvx_timestamp_pool_, recvx_timestamp_slot * 2 + 1);
      {
#if REX_PLATFORM_ANDROID
        RecvXTimer recvx_finalize_timer{recvx_stats.finalize_ms};
#endif
        if (dfn.vkEndCommandBuffer(command_buffer.buffer) != VK_SUCCESS) {
          REXGPU_ERROR("Failed to end a Vulkan command buffer");
          return false;
        }
      }
      return true;
    };
    if (!recvx_record_on_worker && !recvx_record_sync()) return false;""")
once(p,"""    bool recvx_async_posted = false;
#if REX_PLATFORM_ANDROID
    if (!is_swap && current_submission_wait_semaphores_.empty() &&
        REXCVAR_GET(recvx_async_submit_worker)) {""","""    bool recvx_async_posted = false;
#if REX_PLATFORM_ANDROID
    if (recvx_record_on_worker) {
      bool swapped = false;
      try {
        auto* stream = recvx_record_buffer_.get();
        const auto posted = std::chrono::steady_clock::now();
        auto task = std::packaged_task<VkResult()>(
            [this, stream, vulkan_device, fence, buffer = command_buffer.buffer,
             timestamp = recvx_timestamp_record, pool = recvx_timestamp_pool_,
             slot = recvx_timestamp_slot, posted] {
          const auto& functions = vulkan_device->functions();
          const auto begin = std::chrono::steady_clock::now();
          recvx_worker_dispatch_ms_ = std::chrono::duration<double, std::milli>(begin - posted).count();
          stream->Execute(buffer);
          const auto replayed = std::chrono::steady_clock::now();
          recvx_worker_replay_ms_ = std::chrono::duration<double, std::milli>(replayed - begin).count();
          if (timestamp)
            functions.vkCmdWriteTimestamp(buffer, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, pool, slot * 2 + 1);
          VkResult result = functions.vkEndCommandBuffer(buffer);
          const auto finalized = std::chrono::steady_clock::now();
          recvx_worker_finalize_ms_ = std::chrono::duration<double, std::milli>(finalized - replayed).count();
          stream->Reset();
          if (result != VK_SUCCESS) return result;
          VkSubmitInfo info{};
          info.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO;
          info.commandBufferCount = 1;
          info.pCommandBuffers = &buffer;
          const auto acquire_start = std::chrono::steady_clock::now();
          auto queue = vulkan_device->AcquireQueue(vulkan_device->queue_family_graphics_compute(), 0);
          const auto submit_start = std::chrono::steady_clock::now();
          recvx_worker_acquire_ms_ = std::chrono::duration<double, std::milli>(submit_start - acquire_start).count();
          result = functions.vkQueueSubmit(queue.queue(), 1, &info, fence);
          recvx_worker_queue_ms_ = std::chrono::duration<double, std::milli>(
              std::chrono::steady_clock::now() - submit_start).count();
          return result;
        });
        const size_t bytes = deferred_command_buffer_.RecvXStreamBytes();
        stream->Reset();
        deferred_command_buffer_.RecvXSwapStream(*stream);
        swapped = true;
        recvx_worker_replay_ms_ = recvx_worker_finalize_ms_ = recvx_worker_queue_ms_ = 0;
        recvx_worker_dispatch_ms_ = recvx_worker_acquire_ms_ = 0;
        recvx_submit_pending_ = recvx_submit_worker_->Post(std::move(task));
        // Post performs no throwing work after publishing the task.
        recvx_record_pending_ = true;
        recvx_async_posted = true;
        ++recvx_stats.queue_submits;
        ++recvx_stats.async_record_jobs;
        recvx_stats.async_record_bytes += bytes;
      } catch (const std::exception&) {
        // The task wasn't published. Restore the stream and finish recording
        // on the producer, on the same still-recording command buffer.
        if (swapped) deferred_command_buffer_.RecvXSwapStream(*recvx_record_buffer_);
        ++recvx_stats.async_record_fallbacks;
        if (!recvx_record_sync()) return false;
      }
    }
    if (!recvx_async_posted && !is_swap && current_submission_wait_semaphores_.empty() &&
        REXCVAR_GET(recvx_async_submit_worker) && !REXCVAR_GET(recvx_async_record)) {""")
print("RECVX bounded parallel recording applied")
