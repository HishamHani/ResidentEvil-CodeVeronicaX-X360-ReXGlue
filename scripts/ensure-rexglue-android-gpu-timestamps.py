#!/usr/bin/env python3
"""Nonblocking GPU timing of completed Vulkan submissions.
Measures TOP_OF_PIPE to BOTTOM_OF_PIPE elapsed device time per sampled
submission, not unique game FPS, utilization, or critical-path frame time.
Never forces a fence or query wait. Unsupported drivers keep original path.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected GPU timestamp anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))
# Both functions are core Vulkan 1.0 and loaded like the existing query API.
p="include/rex/ui/vulkan/functions/device_1_0.inc"
once(p,"XE_UI_VULKAN_FUNCTION(vkCmdResetQueryPool)","""XE_UI_VULKAN_FUNCTION(vkCmdResetQueryPool)
XE_UI_VULKAN_FUNCTION(vkCmdWriteTimestamp)
XE_UI_VULKAN_FUNCTION(vkGetQueryPoolResults)""")
p="include/rex/graphics/vulkan/command_processor.h"
once(p,"  bool RecvXDrainSubmit();","""  bool RecvXDrainSubmit();
  static constexpr uint32_t kRecvXTimestampSlots = 64;
  VkQueryPool recvx_timestamp_pool_ = VK_NULL_HANDLE;
  uint32_t recvx_timestamp_bits_ = 0;
  double recvx_timestamp_period_ns_ = 0;
  std::array<uint64_t, kRecvXTimestampSlots> recvx_timestamp_submissions_{};
  void RecvXInitTimestamps();
  void RecvXCollectTimestamps(uint64_t completed);""")
p="src/graphics/vulkan/command_processor.cpp"
once(p,'REXCVAR_DEFINE_BOOL(recvx_async_submit_worker, false, "GPU/Vulkan",','''REXCVAR_DEFINE_BOOL(recvx_gpu_timestamps, false, "GPU/Vulkan",
                    "Measure completed GPU submissions with nonblocking timestamp queries")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_async_submit_worker, false, "GPU/Vulkan",''')
once(p,"  double phase_system_ms = 0;","""  double phase_system_ms = 0;
  uint64_t gpu_timestamp_samples = 0;
  double gpu_timestamp_ms = 0;
  double gpu_timestamp_max_ms = 0;""")
once(p,"    recvx_stats = {};","""    REXGPU_INFO("RECVX PERF: gpu_timestamp_samples={} gpu_submission_avg_ms={:.3f} gpu_submission_max_ms={:.3f}",
                recvx_stats.gpu_timestamp_samples,
                recvx_stats.gpu_timestamp_samples ?
                    recvx_stats.gpu_timestamp_ms / recvx_stats.gpu_timestamp_samples : 0.0,
                recvx_stats.gpu_timestamp_max_ms);
    recvx_stats = {};""")
once(p,"bool VulkanCommandProcessor::RecvXDrainSubmit() {","""void VulkanCommandProcessor::RecvXInitTimestamps() {
#if REX_PLATFORM_ANDROID
  if (!REXCVAR_GET(recvx_gpu_timestamps)) return;
  const auto* vd = GetVulkanDevice();
  const auto& ifn = vd->vulkan_instance()->functions();
  const auto& dfn = vd->functions();
  uint32_t count = 0;
  ifn.vkGetPhysicalDeviceQueueFamilyProperties(vd->physical_device(), &count, nullptr);
  std::vector<VkQueueFamilyProperties> families(count);
  ifn.vkGetPhysicalDeviceQueueFamilyProperties(vd->physical_device(), &count, families.data());
  const auto index = vd->queue_family_graphics_compute();
  if (index >= count || !families[index].timestampValidBits) {
    REXGPU_INFO("RECVX PERF: gpu_timestamps_active=false unsupported_queue");
    return;
  }
  VkPhysicalDeviceProperties props{};
  ifn.vkGetPhysicalDeviceProperties(vd->physical_device(), &props);
  if (!(props.limits.timestampPeriod > 0)) return;
  recvx_timestamp_bits_ = families[index].timestampValidBits;
  recvx_timestamp_period_ns_ = props.limits.timestampPeriod;
  VkQueryPoolCreateInfo info{};
  info.sType = VK_STRUCTURE_TYPE_QUERY_POOL_CREATE_INFO;
  info.queryType = VK_QUERY_TYPE_TIMESTAMP;
  info.queryCount = 2 * kRecvXTimestampSlots;
  if (dfn.vkCreateQueryPool(vd->device(), &info, nullptr, &recvx_timestamp_pool_) != VK_SUCCESS)
    recvx_timestamp_pool_ = VK_NULL_HANDLE;
  REXGPU_INFO("RECVX PERF: gpu_timestamps_active={} timestamp_valid_bits={} timestamp_period_ns={}",
              recvx_timestamp_pool_ != VK_NULL_HANDLE, recvx_timestamp_bits_, recvx_timestamp_period_ns_);
#endif
}
void VulkanCommandProcessor::RecvXCollectTimestamps(uint64_t completed) {
#if REX_PLATFORM_ANDROID
  if (!recvx_timestamp_pool_) return;
  const auto* vd = GetVulkanDevice();
  for (uint32_t slot = 0; slot < kRecvXTimestampSlots; ++slot) {
    auto& submission = recvx_timestamp_submissions_[slot];
    if (!submission || submission > completed) continue;
    uint64_t values[2]{};
    const VkResult result = vd->functions().vkGetQueryPoolResults(
        vd->device(), recvx_timestamp_pool_, slot * 2, 2, sizeof(values), values,
        sizeof(uint64_t), VK_QUERY_RESULT_64_BIT);
    if (result == VK_SUCCESS) {
      const uint64_t mask = recvx_timestamp_bits_ >= 64 ? UINT64_MAX :
          (UINT64_C(1) << recvx_timestamp_bits_) - 1;
      double ms = double((values[1] - values[0]) & mask) * recvx_timestamp_period_ns_ / 1000000.0;
      ++recvx_stats.gpu_timestamp_samples;
      recvx_stats.gpu_timestamp_ms += ms;
      recvx_stats.gpu_timestamp_max_ms = std::max(recvx_stats.gpu_timestamp_max_ms, ms);
    }
    // Completed fence guarantees this slot may be reset for future recording,
    // even if the driver does not return a usable timestamp.
    submission = 0;
  }
#endif
}
bool VulkanCommandProcessor::RecvXDrainSubmit() {""")
once(p,"  InvalidateAllVertexBufferResidency();\n\n  const ui::vulkan::VulkanDevice* const vulkan_device = GetVulkanDevice();","""  InvalidateAllVertexBufferResidency();

  RecvXInitTimestamps();
  const ui::vulkan::VulkanDevice* const vulkan_device = GetVulkanDevice();""")
# Only setup has the above exact anchor; shutdown has ShutdownOcclusionQueryResources.
once(p,"  ShutdownOcclusionQueryResources();\n\n  const ui::vulkan::VulkanDevice* const vulkan_device = GetVulkanDevice();","""  ShutdownOcclusionQueryResources();
  if (recvx_timestamp_pool_) {
    const auto* vd = GetVulkanDevice();
    vd->functions().vkDestroyQueryPool(vd->device(), recvx_timestamp_pool_, nullptr);
    recvx_timestamp_pool_ = VK_NULL_HANDLE;
    recvx_timestamp_submissions_.fill(0);
  }

  const ui::vulkan::VulkanDevice* const vulkan_device = GetVulkanDevice();""")
once(p,"  submission_completed_ += fences_awaited;","""  submission_completed_ += fences_awaited;
  RecvXCollectTimestamps(submission_completed_);""")
once(p,"""    {
#if REX_PLATFORM_ANDROID
      RecvXTimer recvx_replay_timer{recvx_stats.replay_ms};""","""    const uint64_t recvx_timestamp_submission = GetCurrentSubmission();
    const uint32_t recvx_timestamp_slot = uint32_t(recvx_timestamp_submission % kRecvXTimestampSlots);
    const bool recvx_timestamp_record = recvx_timestamp_pool_ &&
        !recvx_timestamp_submissions_[recvx_timestamp_slot];
    if (recvx_timestamp_record) {
      dfn.vkCmdResetQueryPool(command_buffer.buffer, recvx_timestamp_pool_,
                             recvx_timestamp_slot * 2, 2);
      dfn.vkCmdWriteTimestamp(command_buffer.buffer, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT,
                              recvx_timestamp_pool_, recvx_timestamp_slot * 2);
    }
    {
#if REX_PLATFORM_ANDROID
      RecvXTimer recvx_replay_timer{recvx_stats.replay_ms};""")
once(p,"      deferred_command_buffer_.Execute(command_buffer.buffer);\n    }","""      deferred_command_buffer_.Execute(command_buffer.buffer);
    }
    if (recvx_timestamp_record)
      dfn.vkCmdWriteTimestamp(command_buffer.buffer, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT,
                              recvx_timestamp_pool_, recvx_timestamp_slot * 2 + 1);""")
once(p,"    submissions_in_flight_fences_.push_back(fence);","""    if (recvx_timestamp_record)
      recvx_timestamp_submissions_[recvx_timestamp_slot] = recvx_timestamp_submission;
    submissions_in_flight_fences_.push_back(fence);""")
print("RECVX opt-in GPU timestamps added")
