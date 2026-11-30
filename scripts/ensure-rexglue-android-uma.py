#!/usr/bin/env python3
"""Conservative coherent UMA readback and persistent render-target pipelines."""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected UMA/RT anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))

p="include/rex/graphics/vulkan/shared_memory.h"
once(p,"  VkBuffer buffer() const { return buffer_; }","""  VkBuffer buffer() const { return buffer_; }
  // Only coherent, dense, device-local allocations are mapped.
  bool RecvXCanReadHost(uint32_t address, uint32_t length) const {
    return recvx_host_mapping_ && address <= kBufferSize &&
           length <= kBufferSize - address;
  }
  const uint8_t* RecvXHostMapping() const { return recvx_host_mapping_; }""")
once(p,"  uint32_t buffer_memory_type_;","""  uint32_t buffer_memory_type_;
  uint8_t* recvx_host_mapping_ = nullptr;""")
p="src/graphics/vulkan/shared_memory.cpp"
once(p,"namespace rex::graphics::vulkan {","""REXCVAR_DEFINE_BOOL(recvx_dense_host_memory, false, "GPU/Vulkan",
                    "Prefer coherent device-local dense shared memory on Android")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);

namespace rex::graphics::vulkan {""")
once(p,"  if (REXCVAR_GET(vulkan_sparse_shared_memory) &&","""  const bool host_mapping_requested =
#if REX_PLATFORM_ANDROID
      REXCVAR_GET(recvx_dense_host_memory);
#else
      false;
#endif
  if (!host_mapping_requested && REXCVAR_GET(vulkan_sparse_shared_memory) &&""")
once(p,"    VkMemoryAllocateInfo buffer_memory_allocate_info;","""    const uint32_t default_memory_type = buffer_memory_type_;
    if (host_mapping_requested) {
      const auto& types = vulkan_device->memory_types();
      const uint32_t coherent_bits = buffer_memory_requirements.memoryTypeBits &
          types.device_local & types.host_visible & types.host_coherent;
      uint32_t preferred;
      if (rex::bit_scan_forward(coherent_bits & types.host_cached, &preferred) ||
          rex::bit_scan_forward(coherent_bits, &preferred)) {
        buffer_memory_type_ = preferred;
      }
    }
    VkMemoryAllocateInfo buffer_memory_allocate_info;""")
once(p,"""    if (dfn.vkAllocateMemory(device, &buffer_memory_allocate_info, nullptr, &buffer_memory) !=
        VK_SUCCESS) {""","""    VkResult allocate_result =
        dfn.vkAllocateMemory(device, &buffer_memory_allocate_info, nullptr, &buffer_memory);
    if (allocate_result != VK_SUCCESS && buffer_memory_type_ != default_memory_type) {
      buffer_memory_type_ = default_memory_type;
      buffer_memory_allocate_info.memoryTypeIndex = default_memory_type;
      allocate_result = dfn.vkAllocateMemory(device, &buffer_memory_allocate_info, nullptr, &buffer_memory);
    }
    if (allocate_result != VK_SUCCESS) {""")
once(p,"""  // The first usage will likely be uploading.""","""  if (host_mapping_requested && buffer_memory_.size() == 1 &&
      (vulkan_device->memory_types().host_visible &
       vulkan_device->memory_types().host_coherent &
       (uint32_t(1) << buffer_memory_type_))) {
    void* mapping = nullptr;
    if (dfn.vkMapMemory(device, buffer_memory_.front(), 0, VK_WHOLE_SIZE, 0, &mapping) == VK_SUCCESS)
      recvx_host_mapping_ = static_cast<uint8_t*>(mapping);
  }
  if (host_mapping_requested) {
    REXGPU_INFO("RECVX PERF: dense_host_memory requested=true mapped={} size_mb={} memory_type={}",
                recvx_host_mapping_ != nullptr, kBufferSize >> 20, buffer_memory_type_);
  }

  // The first usage will likely be uploading.""")
once(p,"  for (VkDeviceMemory memory : buffer_memory_) {","""  if (recvx_host_mapping_ && !buffer_memory_.empty()) {
    dfn.vkUnmapMemory(device, buffer_memory_.front());
    recvx_host_mapping_ = nullptr;
  }
  for (VkDeviceMemory memory : buffer_memory_) {""")

p="src/graphics/vulkan/command_processor.cpp"
once(p,'REXCVAR_DEFINE_BOOL(vulkan_readback_resolve, false, "GPU/Vulkan",','''REXCVAR_DEFINE_BOOL(recvx_uma_resolve, false, "GPU/Vulkan",
                    "Use coherent mapped shared memory for synchronous unscaled resolve readback")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);
REXCVAR_DEFINE_BOOL(vulkan_readback_resolve, false, "GPU/Vulkan",''')
once(p,"  auto ensure_readback_slot = [&](ReadbackBuffer& readback, uint32_t index, uint32_t size) -> bool {","""  // Equivalent to full synchronous readback, but omit the redundant GPU copy.
  // No direct writes to in-flight shared memory; staged upload stays unchanged.
  // Keep the original staging path for scaled, unsupported or noncoherent memory.
  if (REXCVAR_GET(recvx_uma_resolve) && readback_mode == ReadbackResolveMode::kFull &&
      !texture_cache_->IsDrawResolutionScaled() &&
      shared_memory_->RecvXCanReadHost(written_address, written_length)) {
    PushBufferMemoryBarrier(shared_memory_->buffer(), written_address, written_length,
                            VK_PIPELINE_STAGE_ALL_COMMANDS_BIT, VK_PIPELINE_STAGE_HOST_BIT,
                            VK_ACCESS_MEMORY_WRITE_BIT, VK_ACCESS_HOST_READ_BIT);
    if (!AwaitAllQueueOperationsCompletion()) return false;
    uint8_t* destination = memory_->TranslatePhysical(written_address);
    if (destination)
      std::memcpy(destination, shared_memory_->RecvXHostMapping() + written_address, written_length);
    return true;
  }

  auto ensure_readback_slot = [&](ReadbackBuffer& readback, uint32_t index, uint32_t size) -> bool {""")

# Independently persist driver-native cache for render-target transfer and compute
# pipelines. No render contents, guest shader binaries, or XenDroid code copied.
p="include/rex/graphics/vulkan/render_target_cache.h"
once(p,"  VulkanCommandProcessor& command_processor_;\n\n  Path path_","""  VulkanCommandProcessor& command_processor_;
  VkPipelineCache recvx_rt_cache_ = VK_NULL_HANDLE;
  std::string recvx_rt_cache_file_;
  void RecvXOpenRenderCache();
  void RecvXSaveRenderCache();
  void RecvXCloseRenderCache();
  uint64_t recvx_rt_checkpoint_submission_ = 0;

  Path path_""")
once(p,"#pragma once","#pragma once\n#include <string>")
p="src/graphics/vulkan/render_target_cache.cpp"
once(p,"#include <cstring>","""#include <cstring>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <system_error>""")
once(p,"namespace rex::graphics::vulkan {","""REXCVAR_DEFINE_BOOL(recvx_render_pipeline_cache, true, "GPU/Vulkan",
                    "Persist render-target Vulkan pipeline cache")
    .lifecycle(rex::cvar::Lifecycle::kRequiresRestart);

namespace rex::graphics::vulkan {""")
once(p,"bool VulkanRenderTargetCache::Initialize(uint32_t shared_memory_binding_count) {","""void VulkanRenderTargetCache::RecvXOpenRenderCache() {
#if REX_PLATFORM_ANDROID
  if (!REXCVAR_GET(recvx_render_pipeline_cache) || recvx_rt_cache_) return;
  const char* root = std::getenv("RECVX_RT_CACHE_ROOT");
  if (!root || !*root) return;
  auto directory = std::filesystem::path(root) / "shaders";
  std::error_code ec;
  std::filesystem::create_directories(directory, ec);
  if (ec) return;
  const auto* vd = command_processor_.GetVulkanDevice();
  const auto& dfn = vd->functions();
  VkPhysicalDeviceProperties props{};
  vd->vulkan_instance()->functions().vkGetPhysicalDeviceProperties(vd->physical_device(), &props);
  auto path = directory / "render_targets.driver.vkcache";
  constexpr size_t max_bytes = 32u * 1024u * 1024u;
  std::vector<uint8_t> blob;
  auto size = std::filesystem::file_size(path, ec);
  if (!ec && size >= sizeof(VkPipelineCacheHeaderVersionOne) && size <= max_bytes) {
    blob.resize(size_t(size));
    std::ifstream in(path, std::ios::binary);
    if (!in.read(reinterpret_cast<char*>(blob.data()), std::streamsize(blob.size()))) blob.clear();
    if (!blob.empty()) {
      VkPipelineCacheHeaderVersionOne header{};
      std::memcpy(&header, blob.data(), sizeof(header));
      if (header.headerSize != sizeof(header) ||
          header.headerVersion != VK_PIPELINE_CACHE_HEADER_VERSION_ONE ||
          header.vendorID != props.vendorID || header.deviceID != props.deviceID ||
          std::memcmp(header.pipelineCacheUUID, props.pipelineCacheUUID, VK_UUID_SIZE))
        blob.clear();
    }
  }
  VkPipelineCacheCreateInfo ci{};
  ci.sType = VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO;
  ci.initialDataSize = blob.size();
  ci.pInitialData = blob.empty() ? nullptr : blob.data();
  VkResult result = dfn.vkCreatePipelineCache(vd->device(), &ci, nullptr, &recvx_rt_cache_);
  if (result != VK_SUCCESS && !blob.empty()) {
    blob.clear(); ci.initialDataSize = 0; ci.pInitialData = nullptr;
    recvx_rt_cache_ = VK_NULL_HANDLE;
    result = dfn.vkCreatePipelineCache(vd->device(), &ci, nullptr, &recvx_rt_cache_);
  }
  if (result != VK_SUCCESS) recvx_rt_cache_ = VK_NULL_HANDLE;
  else recvx_rt_cache_file_ = path.string();
  REXGPU_INFO("RECVX PERF: render_pipeline_cache={} loaded_bytes={}",
              recvx_rt_cache_ != VK_NULL_HANDLE, blob.size());
#endif
}
void VulkanRenderTargetCache::RecvXSaveRenderCache() {
  if (!recvx_rt_cache_) return;
  const auto* vd = command_processor_.GetVulkanDevice();
  const auto& dfn = vd->functions();
  size_t size = 0;
  if (!recvx_rt_cache_file_.empty() &&
      dfn.vkGetPipelineCacheData(vd->device(), recvx_rt_cache_, &size, nullptr) == VK_SUCCESS &&
      size >= sizeof(VkPipelineCacheHeaderVersionOne) && size <= 32u * 1024u * 1024u) {
    std::vector<uint8_t> blob(size);
    if (dfn.vkGetPipelineCacheData(vd->device(), recvx_rt_cache_, &size, blob.data()) == VK_SUCCESS &&
        size <= blob.size() && size >= sizeof(VkPipelineCacheHeaderVersionOne)) {
      auto temp = recvx_rt_cache_file_ + ".tmp";
      std::ofstream out(temp, std::ios::binary | std::ios::trunc);
      out.write(reinterpret_cast<const char*>(blob.data()), std::streamsize(size));
      out.close();
      std::error_code ec;
      if (out) std::filesystem::rename(temp, recvx_rt_cache_file_, ec);
      if (!out || ec) std::filesystem::remove(temp, ec);
      else REXGPU_INFO("RECVX PERF: render_pipeline_cache_saved_bytes={}", size);
    }
  }
}

void VulkanRenderTargetCache::RecvXCloseRenderCache() {
  if (!recvx_rt_cache_) return;
  RecvXSaveRenderCache();
  const auto* vd = command_processor_.GetVulkanDevice();
  vd->functions().vkDestroyPipelineCache(vd->device(), recvx_rt_cache_, nullptr);
  recvx_rt_cache_ = VK_NULL_HANDLE;
  recvx_rt_cache_file_.clear();
}

bool VulkanRenderTargetCache::Initialize(uint32_t shared_memory_binding_count) {
  RecvXOpenRenderCache();""")
once(p,"void VulkanRenderTargetCache::Shutdown(bool from_destructor) {","""void VulkanRenderTargetCache::Shutdown(bool from_destructor) {
  RecvXCloseRenderCache();""")
# These five compute calls all use the four-argument code overload. Keep other
# SDK users unaffected by implementing a local helper.
once(p,"void VulkanRenderTargetCache::RecvXOpenRenderCache() {","""static VkPipeline RecvXCreateRenderComputePipeline(
    const ui::vulkan::VulkanDevice* vd, VkPipelineCache cache,
    VkPipelineLayout layout, const uint32_t* code, size_t bytes) {
  if (!cache) return ui::vulkan::util::CreateComputePipeline(vd, layout, code, bytes);
  VkShaderModule shader = ui::vulkan::util::CreateShaderModule(vd, code, bytes);
  if (!shader) return VK_NULL_HANDLE;
  VkComputePipelineCreateInfo ci{};
  ci.sType = VK_STRUCTURE_TYPE_COMPUTE_PIPELINE_CREATE_INFO;
  ci.stage.sType = VK_STRUCTURE_TYPE_PIPELINE_SHADER_STAGE_CREATE_INFO;
  ci.stage.stage = VK_SHADER_STAGE_COMPUTE_BIT;
  ci.stage.module = shader;
  ci.stage.pName = "main";
  ci.layout = layout;
  ci.basePipelineIndex = -1;
  VkPipeline pipeline = VK_NULL_HANDLE;
  const auto& dfn = vd->functions();
  VkResult result = dfn.vkCreateComputePipelines(vd->device(), cache, 1, &ci, nullptr, &pipeline);
  dfn.vkDestroyShaderModule(vd->device(), shader, nullptr);
  return result == VK_SUCCESS ? pipeline : VK_NULL_HANDLE;
}

void VulkanRenderTargetCache::RecvXOpenRenderCache() {""")
for old,new in [
("ui::vulkan::util::CreateComputePipeline(\n        vulkan_device, resolve_copy_pipeline_layout_,",
 "RecvXCreateRenderComputePipeline(\n        vulkan_device, recvx_rt_cache_, resolve_copy_pipeline_layout_,"),
("ui::vulkan::util::CreateComputePipeline(\n          vulkan_device, host_depth_store_pipeline_layout_,",
 "RecvXCreateRenderComputePipeline(\n          vulkan_device, recvx_rt_cache_, host_depth_store_pipeline_layout_,"),
("resolve_fsi_clear_32bpp_pipeline_ = ui::vulkan::util::CreateComputePipeline(\n        vulkan_device, resolve_fsi_clear_pipeline_layout_,",
 "resolve_fsi_clear_32bpp_pipeline_ = RecvXCreateRenderComputePipeline(\n        vulkan_device, recvx_rt_cache_, resolve_fsi_clear_pipeline_layout_,"),
("resolve_fsi_clear_64bpp_pipeline_ = ui::vulkan::util::CreateComputePipeline(\n        vulkan_device, resolve_fsi_clear_pipeline_layout_,",
 "resolve_fsi_clear_64bpp_pipeline_ = RecvXCreateRenderComputePipeline(\n        vulkan_device, recvx_rt_cache_, resolve_fsi_clear_pipeline_layout_,"),
("ui::vulkan::util::CreateComputePipeline(\n      command_processor_.GetVulkanDevice(),",
 "RecvXCreateRenderComputePipeline(\n      command_processor_.GetVulkanDevice(), recvx_rt_cache_,"),
("vkCreateGraphicsPipelines(device, VK_NULL_HANDLE, 1, &pipeline_create_info, nullptr,\n                                    &pipelines[0])",
 "vkCreateGraphicsPipelines(device, recvx_rt_cache_, 1, &pipeline_create_info, nullptr,\n                                    &pipelines[0])"),
("vkCreateGraphicsPipelines(device, VK_NULL_HANDLE, 1, &pipeline_create_info, nullptr,\n                                        &pipelines[i])",
 "vkCreateGraphicsPipelines(device, recvx_rt_cache_, 1, &pipeline_create_info, nullptr,\n                                        &pipelines[i])")]:
    once(p,old,new)

# Fence-aware delayed readback: the SDK's resolve path used the alternate slot
# without proving its transfer had finished. Reuse the existing per-slot
# submission metadata already used by memexport.
p="src/graphics/vulkan/command_processor.cpp"
once(p,"""    readback.sizes[index] = size;
    return true;
  };

  bool is_scaled = texture_cache_->IsDrawResolutionScaled();""","""    readback.sizes[index] = size;
    readback.submission_written[index] = 0;
    readback.written_size[index] = 0;
    return true;
  };

  bool is_scaled = texture_cache_->IsDrawResolutionScaled();""")
once(p,"""  if (is_scaled) {
    if (!resolve_downscale_pipeline_ || !resolve_downscale_pipeline_layout_) {""","""  if (readback.submission_written[write_index]) {
    PushBufferMemoryBarrier(readback.buffers[write_index], 0, VK_WHOLE_SIZE,
                            VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT,
                            VK_ACCESS_TRANSFER_WRITE_BIT, VK_ACCESS_TRANSFER_WRITE_BIT);
    SubmitBarriers(true);
  }

  if (is_scaled) {
    if (!resolve_downscale_pipeline_ || !resolve_downscale_pipeline_layout_) {""")
once(p,"""  bool use_delayed_sync =
      readback_mode == ReadbackResolveMode::kFast || readback_mode == ReadbackResolveMode::kSome;""","""  readback.submission_written[write_index] = GetCurrentSubmission();
  readback.written_size[write_index] = written_length;
  bool use_delayed_sync =
      readback_mode == ReadbackResolveMode::kFast || readback_mode == ReadbackResolveMode::kSome;""")
once(p,"""  if (use_delayed_sync && (readback.buffers[read_index] == VK_NULL_HANDLE ||
                           written_length > readback.sizes[read_index] ||
                           readback.mapped_data[read_index] == nullptr)) {""","""  if (use_delayed_sync) CheckSubmissionFenceAndDeviceLoss(0);
  if (use_delayed_sync && (readback.buffers[read_index] == VK_NULL_HANDLE ||
                           written_length > readback.sizes[read_index] ||
                           readback.mapped_data[read_index] == nullptr ||
                           readback.written_size[read_index] != written_length ||
                           !readback.submission_written[read_index] ||
                           readback.submission_written[read_index] > submission_completed_)) {""")
once(p,"""    dfn.vkInvalidateMappedMemoryRanges(device, 1, &readback_memory_range);

    uint8_t* destination = memory_->TranslatePhysical(written_address);""","""    if (dfn.vkInvalidateMappedMemoryRanges(device, 1, &readback_memory_range) != VK_SUCCESS)
      return false;

    uint8_t* destination = memory_->TranslatePhysical(written_address);""")
print("RECVX coherent UMA, fence-aware fast readback and render-target pipeline cache applied")

# Save an initial cache after startup and a sparse checkpoint on the same
# GPU command thread. Do not block on a GPU fence or touch in-flight resources.
p="src/graphics/vulkan/render_target_cache.cpp"
once(p,"  InitializeCommon();\\n  return true;\\n}", """  InitializeCommon();
  RecvXSaveRenderCache();
  return true;
}""")
once(p,"void VulkanRenderTargetCache::EndSubmission() {", """void VulkanRenderTargetCache::EndSubmission() {
  if (recvx_rt_cache_ && command_processor_.GetCurrentSubmission() >=
      recvx_rt_checkpoint_submission_ + 1800) {
    recvx_rt_checkpoint_submission_ = command_processor_.GetCurrentSubmission();
    RecvXSaveRenderCache();
  }""")
