#!/usr/bin/env python3
"""Independent mobile staging lanes, worker ADPF, affinity audit and driver cache checkpoint."""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected mobile memory anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))

# Three independent mapped staging arenas; the underlying allocator still
# retires pages by completed submission, not merely by modulo index.
# Never rotate the emulated shared-memory buffer itself.
p="include/rex/graphics/vulkan/shared_memory.h"
once(p,"  std::unique_ptr<ui::vulkan::VulkanUploadBufferPool> upload_buffer_pool_;","""  std::unique_ptr<ui::vulkan::VulkanUploadBufferPool> upload_buffer_pool_;
  std::unique_ptr<ui::vulkan::VulkanUploadBufferPool> recvx_upload_lanes_[2];
  uint64_t recvx_upload_lane_bytes_[3] = {};
  uint64_t recvx_upload_lane_checkpoint_ = 0;""")
p="src/graphics/vulkan/shared_memory.cpp"
once(p,'REXCVAR_DEFINE_BOOL(recvx_direct_upload, false, "GPU/Vulkan",','''REXCVAR_DEFINE_BOOL(recvx_triple_staging, false, "GPU/Vulkan",
                    "Three fence-retired mapped upload arenas for guest shared-memory staging")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_direct_upload, false, "GPU/Vulkan",''')
once(p,"  upload_buffer_pool_.reset();","""  for (auto& lane : recvx_upload_lanes_) lane.reset();
  upload_buffer_pool_.reset();""")
once(p,"  upload_buffer_pool_->Reclaim(command_processor_.GetCompletedSubmission());","""  upload_buffer_pool_->Reclaim(command_processor_.GetCompletedSubmission());
  for (auto& lane : recvx_upload_lanes_)
    if (lane) lane->Reclaim(command_processor_.GetCompletedSubmission());""")
once(p,"  upload_buffer_pool_->FlushWrites();","""  upload_buffer_pool_->FlushWrites();
  for (auto& lane : recvx_upload_lanes_) if (lane) lane->FlushWrites();
#if REX_PLATFORM_ANDROID
  const uint64_t current = command_processor_.GetCurrentSubmission();
  if (REXCVAR_GET(recvx_triple_staging) && current >= recvx_upload_lane_checkpoint_ + 180) {
    recvx_upload_lane_checkpoint_ = current;
    REXGPU_INFO("RECVX PERF: triple_staging_bytes lane0={} lane1={} lane2={} allocated_extra_lanes={}",
                recvx_upload_lane_bytes_[0], recvx_upload_lane_bytes_[1],
                recvx_upload_lane_bytes_[2],
                unsigned(bool(recvx_upload_lanes_[0])) + unsigned(bool(recvx_upload_lanes_[1])));
    for (auto& bytes : recvx_upload_lane_bytes_) bytes = 0;
  }
#endif""")
once(p,"  uint64_t submission_current = command_processor_.GetCurrentSubmission();\n  bool successful = true;","""  uint64_t submission_current = command_processor_.GetCurrentSubmission();
  auto* upload_pool = upload_buffer_pool_.get();
  unsigned recvx_lane_index = 0;
#if REX_PLATFORM_ANDROID
  if (REXCVAR_GET(recvx_triple_staging)) {
    recvx_lane_index = unsigned(submission_current % 3);
    if (recvx_lane_index) {
      auto& lane = recvx_upload_lanes_[recvx_lane_index - 1];
      if (!lane) {
        try {
          lane = std::make_unique<ui::vulkan::VulkanUploadBufferPool>(
              command_processor_.GetVulkanDevice(), VK_BUFFER_USAGE_TRANSFER_SRC_BIT,
              rex::align(ui::vulkan::VulkanUploadBufferPool::kDefaultPageSize,
                         size_t(1) << page_size_log2()));
        } catch (const std::bad_alloc&) {
          recvx_lane_index = 0;
        }
      }
      if (lane) upload_pool = lane.get();
    }
  }
#endif
  bool successful = true;""")
once(p,"      uint8_t* upload_buffer_mapping = upload_buffer_pool_->RequestPartial(","      uint8_t* upload_buffer_mapping = upload_pool->RequestPartial(")
once(p,'      if (upload_buffer_mapping == nullptr) {\n        REXGPU_ERROR("Shared memory: Failed to get a Vulkan upload buffer");','''      if (!upload_buffer_mapping && upload_pool != upload_buffer_pool_.get()) {
        // Extra arena allocation pressure must not make a valid guest upload fail.
        upload_pool = upload_buffer_pool_.get();
        recvx_lane_index = 0;
        upload_buffer_mapping = upload_pool->RequestPartial(
            submission_current, upload_range_length << page_size_log2(),
            size_t(1) << page_size_log2(), upload_buffer, upload_buffer_offset, upload_buffer_size);
      }
      if (upload_buffer_mapping == nullptr) {
        REXGPU_ERROR("Shared memory: Failed to get a Vulkan upload buffer");''')
# Count only successful allocation, not attempted or bypassed uploads.
once(p,"      MakeRangeValid(upload_range_start << page_size_log2(), uint32_t(upload_buffer_size), false);","""      recvx_upload_lane_bytes_[recvx_lane_index] += upload_buffer_size;
      MakeRangeValid(upload_range_start << page_size_log2(), uint32_t(upload_buffer_size), false);""")

# A separate performance hint session for the real Vulkan recording worker.
# Report task wall duration, not cumulative process CPU or time asleep in cv.
p="include/rex/graphics/vulkan/command_processor.h"
once(p,"#include <pthread.h>","""#include <pthread.h>
#include <android/performance_hint.h>
#include <rex/logging.h>
#include <dlfcn.h>
#include <cstdlib>
#include <cstring>
#include <chrono>""")
once(p,"    void Run() {\n#if defined(__ANDROID__)","""#if defined(__ANDROID__)
    struct RecvXWorkerHint {
      using Manager = APerformanceHintManager* (*)();
      using Create = APerformanceHintSession* (*)(APerformanceHintManager*, const int32_t*, size_t, int64_t);
      using Report = int (*)(APerformanceHintSession*, int64_t);
      using Close = void (*)(APerformanceHintSession*);
      void* library = nullptr;
      APerformanceHintSession* session = nullptr;
      Report report = nullptr;
      Close close = nullptr;
      RecvXWorkerHint() {
        const char* enabled = std::getenv("RECVX_MOBILE_MULTI_HINT");
        const char* main_hint = std::getenv("RECVX_MOBILE_HINT");
        if (!enabled || std::strcmp(enabled, "true") ||
            !main_hint || std::strcmp(main_hint, "true")) return;
        library = dlopen("libandroid.so", RTLD_NOW | RTLD_LOCAL);
        if (!library) return;
        auto manager = reinterpret_cast<Manager>(dlsym(library, "APerformanceHint_getManager"));
        auto create = reinterpret_cast<Create>(dlsym(library, "APerformanceHint_createSession"));
        report = reinterpret_cast<Report>(dlsym(library, "APerformanceHint_reportActualWorkDuration"));
        close = reinterpret_cast<Close>(dlsym(library, "APerformanceHint_closeSession"));
        if (manager && create && report && close) {
          auto* m = manager();
          const int32_t tid = int32_t(gettid());
          if (m) session = create(m, &tid, 1, 4000000LL);
        }
        REXGPU_INFO("RECVX PERF: ADPF recording worker session={} tid={} target_ns=4000000",
                    session != nullptr, int32_t(gettid()));
      }
      ~RecvXWorkerHint() {
        if (session && close) close(session);
        if (library) dlclose(library);
      }
      void ReportTask(int64_t ns) {
        if (!session || ns <= 0) return;
        const int status = report(session, ns);
        if (status) {
          REXGPU_INFO("RECVX PERF: ADPF recording worker report_failed={} disabling session", status);
          close(session);
          session = nullptr;
        }
      }
    };
#endif
    void Run() {
#if defined(__ANDROID__)""")
once(p,"#endif\n      for (;;) {\n        std::packaged_task<VkResult()> task;","""      RecvXWorkerHint worker_hint;
#endif
      for (;;) {
        std::packaged_task<VkResult()> task;""")
once(p,"        task();\n      }\n    }\n    std::mutex mutex_;","""#if defined(__ANDROID__)
        const auto start = std::chrono::steady_clock::now();
#endif
        task();
#if defined(__ANDROID__)
        worker_hint.ReportTask(std::chrono::duration_cast<std::chrono::nanoseconds>(
            std::chrono::steady_clock::now() - start).count());
#endif
      }
    }
    std::mutex mutex_;""")

# Recheck actual affinity every five seconds, but respect the current OS mask
# and never force cores that were not allowed in the first place.
p="src/graphics/command_processor.cpp"
once(p,"  int status = sched_setaffinity(0, sizeof(preferred), &preferred);\n  REXGPU_INFO","""  int status = sched_setaffinity(0, sizeof(preferred), &preferred);
  cpu_set_t actual;
  CPU_ZERO(&actual);
  if (sched_getaffinity(0, sizeof(actual), &actual) == 0)
    REXGPU_INFO("RECVX PERF: mobile_affinity_verified={} allowed_count={} running_cpu={}",
                CPU_EQUAL(&preferred, &actual), CPU_COUNT(&actual), sched_getcpu());
  REXGPU_INFO""")
once(p,'  const bool recvx_adaptive_idle = RecvXMobileFlag("RECVX_MOBILE_IDLE");','''  const bool recvx_adaptive_idle = RecvXMobileFlag("RECVX_MOBILE_IDLE");
  const bool recvx_affinity_audit = RecvXMobileFlag("RECVX_MOBILE_AFFINITY_AUDIT");
  auto recvx_next_affinity_audit = std::chrono::steady_clock::now() + std::chrono::seconds(5);''')
once(p,"    // Execute. Note that we handle wraparound transparently.","""#if REX_PLATFORM_ANDROID
    if (recvx_affinity_audit && std::chrono::steady_clock::now() >= recvx_next_affinity_audit) {
      recvx_next_affinity_audit = std::chrono::steady_clock::now() + std::chrono::seconds(5);
      cpu_set_t actual;
      CPU_ZERO(&actual);
      if (sched_getaffinity(0, sizeof(actual), &actual) == 0 &&
          RecvXMobileFlag("RECVX_MOBILE_PRIME") && CPU_COUNT(&actual) > 1)
        RecvXPreferFastCluster();
    }
#endif
    // Execute. Note that we handle wraparound transparently.""")

# Snapshot driver-native pipeline cache occasionally after creation work is
# quiescent. Existing UUID checks and atomic rename remain.
p="include/rex/graphics/vulkan/pipeline_cache.h"
once(p,"  std::filesystem::path recvx_driver_cache_path_;","""  std::filesystem::path recvx_driver_cache_path_;
  uint64_t recvx_driver_cache_checkpoint_ = 0;""")
p="src/graphics/vulkan/pipeline_cache.cpp"
once(p,"  ProcessDeferredPipelineDestructions(false);\n}\n\nvoid VulkanPipelineCache::Shutdown()","""#if REX_PLATFORM_ANDROID
  const uint64_t current = command_processor_.GetCurrentSubmission();
  if (recvx_driver_cache_ && current >= recvx_driver_cache_checkpoint_ + 900 &&
      !IsCreatingPipelines()) {
    recvx_driver_cache_checkpoint_ = current;
    RecvXSaveDriverCache();
  }
#endif
  ProcessDeferredPipelineDestructions(false);
}

void VulkanPipelineCache::Shutdown()""")
print("RECVX triple staging, worker ADPF, affinity audit and cache checkpoint applied")
