#!/usr/bin/env python3
"""Bounded opt-in midframe queue worker and coherent direct upload.
The worker owns only vkQueueSubmit, not mutable command processor state.
Direct upload is only allowed before any recorded commands and with no
outstanding shared-buffer use. All other cases keep the original staging path.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected native overhaul anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))
p="include/rex/graphics/vulkan/deferred_command_buffer.h"
once(p,"  void Reset();","  bool RecvXEmpty() const { return command_stream_.empty(); }\n  void Reset();")
p="include/rex/graphics/vulkan/command_processor.h"
once(p,"#pragma once","""#pragma once
#include <chrono>
#include <condition_variable>
#include <future>
#include <mutex>
#include <thread>""")
once(p,"  bool device_lost_ = false;","""  // At most one asynchronous submission, with an immutable job and no
  // dependencies on stack-owned VkSubmitInfo or mutable producer vectors.
  class RecvXSubmitWorker {
   public:
    RecvXSubmitWorker() : thread_([this] { Run(); }) {}
    ~RecvXSubmitWorker() {
      { std::lock_guard<std::mutex> lock(mutex_); stop_ = true; }
      cv_.notify_one();
      thread_.join();
    }
    std::future<VkResult> Post(std::packaged_task<VkResult()> task) {
      auto result = task.get_future();
      { std::lock_guard<std::mutex> lock(mutex_); task_ = std::move(task); }
      cv_.notify_one();
      return result;
    }
   private:
    void Run() {
      for (;;) {
        std::packaged_task<VkResult()> task;
        {
          std::unique_lock<std::mutex> lock(mutex_);
          cv_.wait(lock, [this] { return stop_ || task_.valid(); });
          if (stop_ && !task_.valid()) return;
          task = std::move(task_);
        }
        task();
      }
    }
    std::mutex mutex_;
    std::condition_variable cv_;
    bool stop_ = false;
    std::packaged_task<VkResult()> task_;
    std::thread thread_;
  };
  std::unique_ptr<RecvXSubmitWorker> recvx_submit_worker_;
  std::future<VkResult> recvx_submit_pending_;
  bool RecvXDrainSubmit();
  bool device_lost_ = false;""")
p="src/graphics/vulkan/command_processor.cpp"
once(p,'REXCVAR_DEFINE_BOOL(recvx_dynamic_ubo, false, "GPU/Vulkan",','''REXCVAR_DEFINE_BOOL(recvx_async_submit_worker, false, "GPU/Vulkan",
                    "Offload dependency-free midframe queue submission to one worker")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_dynamic_ubo, false, "GPU/Vulkan",''')
once(p,"  uint64_t fused_register_words = 0;","""  uint64_t fused_register_words = 0;
  uint64_t async_submit_jobs = 0;
  double async_submit_drain_ms = 0;
  double phase_texture_ms = 0;
  double phase_target_ms = 0;
  double phase_pipeline_ms = 0;
  double phase_system_ms = 0;""")
once(p,"    recvx_stats = {};","""    REXGPU_INFO("RECVX PERF: async_submit_jobs/frame={:.2f} async_submit_drain_ms/frame={:.3f} texture_request_ms/frame={:.2f} target_update_ms/frame={:.2f} pipeline_config_ms/frame={:.2f} system_constants_ms/frame={:.2f}",
                double(recvx_stats.async_submit_jobs) / swaps,
                recvx_stats.async_submit_drain_ms / swaps,
                recvx_stats.phase_texture_ms / swaps, recvx_stats.phase_target_ms / swaps,
                recvx_stats.phase_pipeline_ms / swaps, recvx_stats.phase_system_ms / swaps);
    recvx_stats = {};""")
once(p,"void VulkanCommandProcessor::ShutdownContext() {\n  AwaitAllQueueOperationsCompletion();","""void VulkanCommandProcessor::ShutdownContext() {
  RecvXDrainSubmit();
  recvx_submit_worker_.reset();
  AwaitAllQueueOperationsCompletion();""")
once(p,"void VulkanCommandProcessor::CheckSubmissionFenceAndDeviceLoss(uint64_t await_submission) {","""bool VulkanCommandProcessor::RecvXDrainSubmit() {
  if (!recvx_submit_pending_.valid()) return !device_lost_;
#if REX_PLATFORM_ANDROID
  RecvXTimer timer{recvx_stats.async_submit_drain_ms};
#endif
  VkResult result = recvx_submit_pending_.get();
  if (result == VK_SUCCESS) return true;
  REXGPU_ERROR("RECVX asynchronous queue submission failed: {}", int(result));
  // The last fence belongs to the failed job and must not be awaited.
  // Complete older successful submissions before invoking the existing fatal
  // GPU-loss path. No resource reclamation is attempted for the failed job.
  if (result != VK_ERROR_DEVICE_LOST && submissions_in_flight_fences_.size() > 1) {
    const auto* vd = GetVulkanDevice();
    vd->functions().vkWaitForFences(vd->device(),
        uint32_t(submissions_in_flight_fences_.size() - 1),
        submissions_in_flight_fences_.data(), VK_TRUE, UINT64_MAX);
  }
  device_lost_ = true;
  if (graphics_system_) graphics_system_->OnHostGpuLossFromAnyThread(true);
  return false;
}
void VulkanCommandProcessor::CheckSubmissionFenceAndDeviceLoss(uint64_t await_submission) {
  // Nonblocking polls can defer reclamation until the worker has submitted.
  // Never wait on a fence that has not been passed to Vulkan yet.
  if (recvx_submit_pending_.valid()) {
    if (await_submission <= submission_completed_ &&
        recvx_submit_pending_.wait_for(std::chrono::seconds(0)) != std::future_status::ready)
      return;
    if (!RecvXDrainSubmit()) return;
  }""")
once(p,"    await_submission = GetCurrentSubmission() - 1;\n  }","""    await_submission = GetCurrentSubmission() - 1;
    if (!RecvXDrainSubmit()) return;
  }""")
once(p,"bool VulkanCommandProcessor::EndSubmission(bool is_swap) {","""bool VulkanCommandProcessor::EndSubmission(bool is_swap) {
  // Drain before any subsequent sparse bind, swap/presenter or queue submit.
  if (!RecvXDrainSubmit()) return false;""")
once(p,"""    VkResult submit_result;
    {
#if REX_PLATFORM_ANDROID
      ++recvx_stats.queue_submits;
      RecvXTimer recvx_submit_timer{recvx_stats.queue_submit_ms};
#endif""","""    VkResult submit_result = VK_SUCCESS;
    bool recvx_async_posted = false;
#if REX_PLATFORM_ANDROID
    if (!is_swap && current_submission_wait_semaphores_.empty() &&
        REXCVAR_GET(recvx_async_submit_worker)) {
      try {
        if (!recvx_submit_worker_) recvx_submit_worker_ = std::make_unique<RecvXSubmitWorker>();
        auto task = std::packaged_task<VkResult()>([vulkan_device, fence, buffer = command_buffer.buffer] {
          VkSubmitInfo info{};
          info.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO;
          info.commandBufferCount = 1;
          info.pCommandBuffers = &buffer;
          auto queue = vulkan_device->AcquireQueue(vulkan_device->queue_family_graphics_compute(), 0);
          return vulkan_device->functions().vkQueueSubmit(queue.queue(), 1, &info, fence);
        });
        recvx_submit_pending_ = recvx_submit_worker_->Post(std::move(task));
        recvx_async_posted = true;
        ++recvx_stats.queue_submits;
        ++recvx_stats.async_submit_jobs;
      } catch (const std::exception&) {
        // Worker construction/packaging failed before enqueue; use original path.
      }
    }
#endif
    if (!recvx_async_posted) {
#if REX_PLATFORM_ANDROID
      ++recvx_stats.queue_submits;
      RecvXTimer recvx_submit_timer{recvx_stats.queue_submit_ms};
#endif""")
# Sample explicit draw stages only when detailed profiling is enabled.
for old,field in [
("  texture_cache_->RequestTextures(used_texture_mask);","phase_texture_ms"),
]:
    once(p,old,"  {\n#if REX_PLATFORM_ANDROID\n    RecvXTimer timer{recvx_stats."+field+", REXCVAR_GET(recvx_profile_draws)};\n#endif\n"+old+"\n  }")
# Wrap the exact multi-line call through its closing failure block or semicolon.
def scope_call(start,field):
    f=sdk/p
    s=f.read_text()
    tag="RecvXTimer timer{recvx_stats."+field+", REXCVAR_GET(recvx_profile_draws)};"
    if tag in s: return
    if s.count(start)!=1: raise SystemExit("Unexpected profiling call: "+start)
    i=s.index(start)
    # For if (!call...) blocks the failure block has a two-space closing brace.
    j=s.index("\n  }",i)+len("\n  }") if start.startswith("  if ") else s.index(";",i)+1
    old=s[i:j]
    new="  {\n#if REX_PLATFORM_ANDROID\n    "+tag+"\n#endif\n"+old+"\n  }"
    f.write_text(s[:i]+new+s[j:])
scope_call("  if (!render_target_cache_->Update(is_rasterization_done, normalized_depth_control,","phase_target_ms")
scope_call("  if (!pipeline_cache_->ConfigurePipeline(vertex_shader_translation, pixel_shader_translation,","phase_pipeline_ms")
scope_call("  UpdateSystemConstantValues(primitive_polygonal, primitive_processing_result,","phase_system_ms")
# Direct upload eliminates the Vulkan staging-buffer copy, not the CPU memcpy.
p="src/graphics/vulkan/shared_memory.cpp"
once(p,"REXCVAR_DEFINE_BOOL(recvx_dense_host_memory, false,","""REXCVAR_DEFINE_BOOL(recvx_direct_upload, false, "GPU/Vulkan",
                    "Direct coherent upload only at an idle, empty submission")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_dense_host_memory, false,""")
once(p,"      REXCVAR_GET(recvx_dense_host_memory);","      (REXCVAR_GET(recvx_dense_host_memory) || REXCVAR_GET(recvx_direct_upload));")
once(p,"  // upload_page_ranges are sorted, use them to determine the range for the","""#if REX_PLATFORM_ANDROID
  if (REXCVAR_GET(recvx_direct_upload)) {
    // No previously submitted GPU access or earlier recorded command may
    // observe a prematurely overwritten page. Coherent mapping only.
    const bool eligible = recvx_host_mapping_ &&
        command_processor_.GetCurrentSubmission() == command_processor_.GetCompletedSubmission() + 1 &&
        command_processor_.deferred_command_buffer().RecvXEmpty();
    if (eligible) {
      uint64_t total = 0;
      for (auto range : upload_page_ranges) {
        uint32_t offset = range.first << page_size_log2();
        uint32_t length = range.second << page_size_log2();
        MakeRangeValid(offset, length, false);
        std::memcpy(recvx_host_mapping_ + offset, memory().TranslatePhysical(offset), length);
        total += length;
      }
      // Queue submission performs host-to-device domain operation for coherent
      // writes. No GPU copy or fake transfer write is added. Original Use()
      // transitions remain responsible for subsequent device accesses.
      static thread_local uint64_t direct_bytes = 0;
      static thread_local uint64_t direct_batches = 0;
      direct_bytes += total;
      if (++direct_batches == 1 || direct_batches % 128 == 0)
        REXGPU_INFO("RECVX PERF: direct_upload_batches={} direct_upload_bytes={}",
                    direct_batches, direct_bytes);
      return true;
    }
    static thread_local uint64_t fallback_batches = 0;
    if (++fallback_batches == 1 || fallback_batches % 4096 == 0)
      REXGPU_INFO("RECVX PERF: direct_upload_fallback_batches={}", fallback_batches);
  }
#endif
  // upload_page_ranges are sorted, use them to determine the range for the""")
print("RECVX optional midframe queue worker, guarded direct uploads and phase profiling applied")
