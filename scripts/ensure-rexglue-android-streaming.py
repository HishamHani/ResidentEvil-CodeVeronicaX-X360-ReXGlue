#!/usr/bin/env python3
"""Phase B: experimental within-submission recording and tile-aware split guard.
The full original command stream remains available until submission succeeds.
Copy only complete suffixes, one job at a time; no GPU submission at chunk boundaries.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected streaming anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))
p="include/rex/graphics/vulkan/deferred_command_buffer.h"
once(p,"  void Execute(VkCommandBuffer command_buffer);","""  void Execute(VkCommandBuffer command_buffer);
  // Offsets are in stream elements and must be complete-command boundaries.
  size_t RecvXElementCount() const { return command_stream_.size(); }
  void RecvXCopySuffixTo(size_t offset, DeferredCommandBuffer& target) const {
    target.command_stream_.assign(command_stream_.begin() + offset, command_stream_.end());
  }
  void RecvXExecuteSuffix(VkCommandBuffer command_buffer, size_t offset);""")
p="src/graphics/vulkan/deferred_command_buffer.cpp"
once(p,"void DeferredCommandBuffer::Execute(VkCommandBuffer command_buffer) {","""void DeferredCommandBuffer::Execute(VkCommandBuffer command_buffer) {
  RecvXExecuteSuffix(command_buffer, 0);
}
void DeferredCommandBuffer::RecvXExecuteSuffix(VkCommandBuffer command_buffer, size_t offset) {""")
once(p,"  const uintmax_t* stream = command_stream_.data();\n  size_t stream_remaining = command_stream_.size();","""  if (offset >= command_stream_.size()) return;
  const uintmax_t* stream = command_stream_.data() + offset;
  size_t stream_remaining = command_stream_.size() - offset;""")
p="include/rex/graphics/vulkan/command_processor.h"
once(p,"  DeferredCommandBuffer deferred_command_buffer_;","""  DeferredCommandBuffer deferred_command_buffer_;
  // A pool reserved from the writable list, never submitted until finalization.
  VkCommandPool recvx_stream_pool_ = VK_NULL_HANDLE;
  VkCommandBuffer recvx_stream_command_ = VK_NULL_HANDLE;
  size_t recvx_stream_offset_ = 0;
  bool recvx_stream_failed_ = false;
  std::future<VkResult> recvx_stream_future_;
  std::unique_ptr<DeferredCommandBuffer> recvx_stream_chunk_;
  double recvx_stream_worker_ms_ = 0;
  bool RecvXEnsureWritableCommandBuffer();
  recvx_mobile::StreamBudget recvx_budget_;
  recvx_mobile::FrameWindow recvx_intervals_;
  std::chrono::steady_clock::time_point recvx_previous_swap_{};
  double recvx_frame_worker_ms_ = 0;
  double recvx_frame_wait_ms_ = 0;
  uint64_t recvx_frame_draws_ = 0;
  bool recvx_frame_fallback_ = false;
  void RecvXMaybeStream(uint32_t draws);
  void RecvXDrainStream();
  void RecvXResetStream();""")
p="src/graphics/vulkan/command_processor.cpp"
once(p,'REXCVAR_DEFINE_BOOL(recvx_async_record, false, "GPU/Vulkan",','''REXCVAR_DEFINE_BOOL(recvx_frame30, false, "GPU/Vulkan",
                    "Adapt Vulkan recording to the guest frame budget without changing guest timing")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_stream_record, false, "GPU/Vulkan",
                    "Experimental early recording of complete command chunks within one submission")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_tile_split_guard, false, "GPU/Vulkan",
                    "Defer optional midframe splits while a render pass is active, bounded")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_async_record, false, "GPU/Vulkan",''')
once(p,"  uint64_t async_record_jobs = 0;","""  uint64_t stream_chunks = 0;
  uint64_t stream_bytes = 0;
  uint64_t stream_fallbacks = 0;
  uint64_t stream_finalized = 0;
  uint64_t tile_splits_deferred = 0;
  double stream_worker_ms = 0;
  double stream_wait_ms = 0;
  uint64_t async_record_jobs = 0;""")
once(p,'    REXGPU_INFO("RECVX PERF: async_record_jobs/frame=', '''    REXGPU_INFO("RECVX PERF: stream_chunks/frame={:.2f} stream_bytes/frame={:.0f} stream_fallbacks={} stream_finalized={} stream_worker_ms/frame={:.3f} stream_wait_ms/frame={:.3f} tile_splits_deferred={}",
                double(recvx_stats.stream_chunks) / swaps, double(recvx_stats.stream_bytes) / swaps,
                recvx_stats.stream_fallbacks, recvx_stats.stream_finalized,
                recvx_stats.stream_worker_ms / swaps, recvx_stats.stream_wait_ms / swaps,
                recvx_stats.tile_splits_deferred);
    REXGPU_INFO("RECVX PERF: async_record_jobs/frame=''')
# Share original pool allocation logic, preserving its failure handling.
f=sdk/p
s=f.read_text()
if "bool VulkanCommandProcessor::RecvXEnsureWritableCommandBuffer()" not in s:
    start=s.index("    if (command_buffers_writable_.empty()) {",s.index("bool VulkanCommandProcessor::EndSubmission(bool is_swap)"))
    end=s.index("\n  }\n\n  bool is_closing_frame",start)
    old=s[start:end]
    if "vkAllocateCommandBuffers" not in old or "command_buffers_writable_.push_back(command_buffer);" not in old:
        raise SystemExit("Unexpected writable pool block")
    s=s[:start]+"    if (!RecvXEnsureWritableCommandBuffer()) return false;"+s[end:]
    fn="""bool VulkanCommandProcessor::RecvXEnsureWritableCommandBuffer() {
      const auto* vulkan_device = GetVulkanDevice();
      const auto& dfn = vulkan_device->functions();
      const VkDevice device = vulkan_device->device();
    """+old+"""
      return true;
    }
    
    """
    s=s.replace("bool VulkanCommandProcessor::EndSubmission(bool is_swap) {",fn+"bool VulkanCommandProcessor::EndSubmission(bool is_swap) {",1)
    f.write_text(s)
once(p,"bool VulkanCommandProcessor::EndSubmission(bool is_swap) {","""void VulkanCommandProcessor::RecvXDrainStream() {
  if (!recvx_stream_future_.valid()) return;
  const auto start = std::chrono::steady_clock::now();
  VkResult result = VK_ERROR_UNKNOWN;
  try { result = recvx_stream_future_.get(); } catch (...) {}
#if REX_PLATFORM_ANDROID
  const double wait_ms = std::chrono::duration<double, std::milli>(
      std::chrono::steady_clock::now() - start).count();
  recvx_stats.stream_wait_ms += wait_ms;
  recvx_stats.stream_worker_ms += recvx_stream_worker_ms_;
  recvx_frame_wait_ms_ += wait_ms;
  recvx_frame_worker_ms_ += recvx_stream_worker_ms_;
#endif
  if (result != VK_SUCCESS) {
    recvx_frame_fallback_ = recvx_stream_failed_ = true;
#if REX_PLATFORM_ANDROID
    ++recvx_stats.stream_fallbacks;
#endif
  }
}
void VulkanCommandProcessor::RecvXResetStream() {
  RecvXDrainStream();
  recvx_stream_pool_ = VK_NULL_HANDLE;
  recvx_stream_command_ = VK_NULL_HANDLE;
  recvx_stream_offset_ = 0;
  recvx_stream_failed_ = false;
}
void VulkanCommandProcessor::RecvXMaybeStream(uint32_t draws) {
#if REX_PLATFORM_ANDROID
  // Explicit experimental opt-in. Timestamp-enabled runs use the original
  // path. Never share the worker with a previous pending submission.
  if (!REXCVAR_GET(recvx_stream_record) || recvx_timestamp_pool_ ||
      !submission_open_ || recvx_stream_failed_ ||
      recvx_submit_pending_.valid()) return;
  const size_t total = deferred_command_buffer_.RecvXElementCount();
  if (REXCVAR_GET(recvx_frame30)) {
    if (!recvx_budget_.Ready(draws, total, recvx_stream_offset_)) return;
  } else if (total < recvx_stream_offset_ ||
             (total - recvx_stream_offset_) * sizeof(uintmax_t) < 256 * 1024) return;
  if (recvx_stream_future_.valid()) {
    if (recvx_stream_future_.wait_for(std::chrono::seconds(0)) != std::future_status::ready)
      return;  // no producer stall to make space; leave suffix for next draw
    RecvXDrainStream();
    if (recvx_stream_failed_) return;
  }
  // IsCreatingPipelines takes a mutex. Only check it when a chunk can go out.
  if (pipeline_cache_->IsCreatingPipelines()) return;
  try {
    if (!recvx_submit_worker_) recvx_submit_worker_ = std::make_unique<RecvXSubmitWorker>();
    if (!recvx_stream_chunk_) recvx_stream_chunk_ = std::make_unique<DeferredCommandBuffer>(*this);
    if (!recvx_stream_pool_) {
      if (!RecvXEnsureWritableCommandBuffer()) { recvx_frame_fallback_ = recvx_stream_failed_ = true; ++recvx_stats.stream_fallbacks; return; }
      const auto buffer = command_buffers_writable_.back();
      const auto* vd = GetVulkanDevice();
      const auto& dfn = vd->functions();
      VkCommandBufferBeginInfo info{};
      info.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO;
      info.flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT;
      if (dfn.vkResetCommandPool(vd->device(), buffer.pool, 0) != VK_SUCCESS ||
          dfn.vkBeginCommandBuffer(buffer.buffer, &info) != VK_SUCCESS) {
        recvx_frame_fallback_ = recvx_stream_failed_ = true;
        ++recvx_stats.stream_fallbacks;
        return;
      }
      recvx_stream_pool_ = buffer.pool;
      recvx_stream_command_ = buffer.buffer;
    }
    auto* chunk = recvx_stream_chunk_.get();
    deferred_command_buffer_.RecvXCopySuffixTo(recvx_stream_offset_, *chunk);
    auto task = std::packaged_task<VkResult()>([this, chunk, buffer = recvx_stream_command_] {
      const auto start = std::chrono::steady_clock::now();
      chunk->Execute(buffer);
      recvx_stream_worker_ms_ = std::chrono::duration<double, std::milli>(
          std::chrono::steady_clock::now() - start).count();
      return VK_SUCCESS;
    });
    recvx_stream_worker_ms_ = 0;
    recvx_stream_future_ = recvx_submit_worker_->Post(std::move(task));
    ++recvx_stats.stream_chunks;
    recvx_stats.stream_bytes += (total - recvx_stream_offset_) * sizeof(uintmax_t);
    recvx_stream_offset_ = total;
  } catch (...) {
    recvx_frame_fallback_ = recvx_stream_failed_ = true;
    ++recvx_stats.stream_fallbacks;
  }
#endif
}
bool VulkanCommandProcessor::EndSubmission(bool is_swap) {
  // Complete host recording before final cache flushes or pool access.
  RecvXDrainStream();""")
# Prevent shutting down the shared worker while a streaming task can access it.
once(p,"  recvx_submit_worker_.reset();\n  recvx_record_buffer_.reset();\n  AwaitAllQueueOperationsCompletion();","""  RecvXDrainStream();
  AwaitAllQueueOperationsCompletion();
  RecvXDrainSubmit();
  RecvXResetStream();
  recvx_submit_worker_.reset();
  recvx_record_buffer_.reset();
  recvx_stream_chunk_.reset();""")
once(p,"    deferred_command_buffer_.Reset();\n\n    // Reset cached state","""    RecvXResetStream();
    deferred_command_buffer_.Reset();

    // Reset cached state""")
once(p,"    assert_false(command_buffers_writable_.empty());\n    CommandBuffer command_buffer = command_buffers_writable_.back();\n    if (dfn.vkResetCommandPool(device, command_buffer.pool, 0) != VK_SUCCESS) {","""    assert_false(command_buffers_writable_.empty());
    // Fence reclamation may have appended other pools. Select the reserved one
    // by handle, never by a stale vector index.
    bool recvx_streamed = false;
    size_t recvx_replay_offset = 0;
    if (recvx_stream_pool_) {
      auto found = std::find_if(command_buffers_writable_.begin(), command_buffers_writable_.end(),
          [&](const CommandBuffer& buffer) { return buffer.pool == recvx_stream_pool_; });
      if (found != command_buffers_writable_.end()) {
        std::iter_swap(found, command_buffers_writable_.end() - 1);
        recvx_streamed = !recvx_stream_failed_;
        if (recvx_streamed) recvx_replay_offset = recvx_stream_offset_;
      }
    }
    // Original stream remains intact for any subsequent retry.
    RecvXResetStream();
    CommandBuffer command_buffer = command_buffers_writable_.back();
    if (!recvx_streamed && dfn.vkResetCommandPool(device, command_buffer.pool, 0) != VK_SUCCESS) {""")
once(p,"    if (dfn.vkBeginCommandBuffer(command_buffer.buffer, &command_buffer_begin_info) != VK_SUCCESS) {","""    if (!recvx_streamed &&
        dfn.vkBeginCommandBuffer(command_buffer.buffer, &command_buffer_begin_info) != VK_SUCCESS) {""")
once(p,"    if (REXCVAR_GET(recvx_async_record) && !is_swap &&","""    if (!recvx_streamed && !REXCVAR_GET(recvx_stream_record) &&
        REXCVAR_GET(recvx_async_record) && !is_swap &&""")
once(p,"        deferred_command_buffer_.Execute(command_buffer.buffer);","""        deferred_command_buffer_.RecvXExecuteSuffix(command_buffer.buffer, recvx_replay_offset);""")
once(p,"    if (!recvx_record_on_worker && !recvx_record_sync()) return false;","""    if (!recvx_record_on_worker && !recvx_record_sync()) return false;
#if REX_PLATFORM_ANDROID
    if (recvx_streamed) ++recvx_stats.stream_finalized;
#endif""")
# Disable the old queue-only worker when streaming is selected.
once(p,"        REXCVAR_GET(recvx_async_submit_worker) && !REXCVAR_GET(recvx_async_record)) {","""        REXCVAR_GET(recvx_async_submit_worker) && !REXCVAR_GET(recvx_async_record) &&
        !REXCVAR_GET(recvx_stream_record)) {""")
# Only hand off at a completed IssueDraw boundary. The guard does not change
# explicit readbacks, guest synchronization, primary ends or final swaps.
once(p,"""  const int32_t threshold = REXCVAR_GET(recvx_midframe_draws);
  if (threshold > 0 && draws_in_submission >= uint32_t(threshold) &&
      submission_open_ && !scratch_buffer_used_ && CanEndSubmissionImmediately()) {
    if (!EndSubmission(false)) return false;
    ++recvx_stats.split_submits;
    draws_in_submission = 0;
  }""","""  ++recvx_frame_draws_;
  RecvXMaybeStream(draws_in_submission);
  const int32_t threshold = REXCVAR_GET(recvx_midframe_draws);
  if (threshold > 0 && draws_in_submission >= uint32_t(threshold) &&
      submission_open_ && !scratch_buffer_used_ && CanEndSubmissionImmediately()) {
    const bool keep_pass = REXCVAR_GET(recvx_tile_split_guard) && in_render_pass_ &&
        draws_in_submission < uint32_t(threshold) * 2;
    if (keep_pass) {
      ++recvx_stats.tile_splits_deferred;
    } else {
      if (!EndSubmission(false)) return false;
      ++recvx_stats.split_submits;
      draws_in_submission = 0;
    }
  }""")
once(p, "  double seconds = std::chrono::duration<double>(now - sample_start).count();", """  double seconds = std::chrono::duration<double>(now - sample_start).count();
  if (recvx_previous_swap_ != PerfClock::time_point{}) {
    const double interval = std::chrono::duration<double, std::milli>(now - recvx_previous_swap_).count();
    recvx_intervals_.Add(interval);
    if (REXCVAR_GET(recvx_frame30))
      recvx_budget_.Finish(recvx_frame_draws_, interval, recvx_frame_worker_ms_,
                           recvx_frame_wait_ms_, recvx_frame_fallback_);
  }
  recvx_previous_swap_ = now;
  recvx_frame_worker_ms_ = recvx_frame_wait_ms_ = 0;
  recvx_frame_draws_ = 0;
  recvx_frame_fallback_ = false;""")
once(p, "    recvx_stats = {};", """    REXGPU_INFO("RECVX PERF: target30={} chunk_kib={} guest_intervals={} guest_p95_ms={:.2f} over40ms={} over50ms={} excess_samples={}",
                REXCVAR_GET(recvx_frame30),
                REXCVAR_GET(recvx_stream_record) && !recvx_timestamp_pool_ ?
                    (REXCVAR_GET(recvx_frame30) ? recvx_budget_.ChunkKiB() : 256u) : 0u,
                recvx_intervals_.used, recvx_intervals_.P95(), recvx_intervals_.over_40,
                recvx_intervals_.over_50, recvx_intervals_.excess);
    recvx_intervals_.Reset();
    recvx_stats = {};""")
print("RECVX adaptive recording, guest interval percentiles and tile-aware split guard applied")
