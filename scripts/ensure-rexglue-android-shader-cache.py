#!/usr/bin/env python3
"""Reuse native driver pipeline cache, without changing draw or fence semantics."""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected shader cache anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))
p="include/rex/ui/vulkan/functions/device_1_0.inc"
once(p,"XE_UI_VULKAN_FUNCTION(vkCreateGraphicsPipelines)","""XE_UI_VULKAN_FUNCTION(vkCreateGraphicsPipelines)
XE_UI_VULKAN_FUNCTION(vkCreatePipelineCache)
XE_UI_VULKAN_FUNCTION(vkGetPipelineCacheData)
XE_UI_VULKAN_FUNCTION(vkDestroyPipelineCache)""")
p="include/rex/graphics/vulkan/pipeline_cache.h"
once(p,"  // Currently open shader storage path.","""#if REX_PLATFORM_ANDROID
  // Created before guest launch and destroyed after all compiler workers join.
  // Flags=0: Vulkan internally synchronizes concurrent pipeline creations.
  VkPipelineCache recvx_driver_cache_ = VK_NULL_HANDLE;
  std::filesystem::path recvx_driver_cache_path_;
  void RecvXOpenDriverCache(const std::filesystem::path& path);
  void RecvXSaveDriverCache();
#endif

  // Currently open shader storage path.""")
p="src/graphics/vulkan/pipeline_cache.cpp"
once(p,"#include <cstring>","""#include <cstring>
#include <chrono>
#include <cstdio>
#include <fstream>
#include <system_error>""")
once(p,"namespace rex::graphics::vulkan {","""#if REX_PLATFORM_ANDROID
REXCVAR_DEFINE_BOOL(recvx_native_pipeline_cache, true, "GPU/Vulkan",
                    "Use a persistent Vulkan driver pipeline cache");
REXCVAR_DEFINE_INT32(recvx_precompile_workers, 4, "GPU/Vulkan",
                     "Startup pipeline precompile workers (0 = existing worker setting)")
    .range(0, 8);
#endif

namespace rex::graphics::vulkan {""")
once(p,"void VulkanPipelineCache::InitializeShaderStorage(const std::filesystem::path& cache_root,","""#if REX_PLATFORM_ANDROID
namespace {
constexpr size_t kRecvXDriverCacheMax = 64u * 1024u * 1024u;
}
void VulkanPipelineCache::RecvXOpenDriverCache(const std::filesystem::path& path) {
  if (!REXCVAR_GET(recvx_native_pipeline_cache) || recvx_driver_cache_) return;
  const auto* vd = command_processor_.GetVulkanDevice();
  const auto& dfn = vd->functions();
  VkPhysicalDeviceProperties props{};
  vd->vulkan_instance()->functions().vkGetPhysicalDeviceProperties(vd->physical_device(), &props);
  std::vector<uint8_t> blob;
  std::error_code ec;
  auto bytes = std::filesystem::file_size(path, ec);
  if (!ec && bytes >= sizeof(VkPipelineCacheHeaderVersionOne) && bytes <= kRecvXDriverCacheMax) {
    blob.resize(size_t(bytes));
    std::ifstream in(path, std::ios::binary);
    if (!in.read(reinterpret_cast<char*>(blob.data()), std::streamsize(blob.size()))) blob.clear();
    if (!blob.empty()) {
      VkPipelineCacheHeaderVersionOne h{};
      std::memcpy(&h, blob.data(), sizeof(h));
      if (h.headerSize != sizeof(h) || h.headerVersion != VK_PIPELINE_CACHE_HEADER_VERSION_ONE ||
          h.vendorID != props.vendorID || h.deviceID != props.deviceID ||
          std::memcmp(h.pipelineCacheUUID, props.pipelineCacheUUID, VK_UUID_SIZE) != 0)
        blob.clear();
    }
  }
  VkPipelineCacheCreateInfo ci{};
  ci.sType = VK_STRUCTURE_TYPE_PIPELINE_CACHE_CREATE_INFO;
  ci.initialDataSize = blob.size();
  ci.pInitialData = blob.empty() ? nullptr : blob.data();
  VkResult result = dfn.vkCreatePipelineCache(vd->device(), &ci, nullptr, &recvx_driver_cache_);
  if (result != VK_SUCCESS && !blob.empty()) {
    blob.clear();
    ci.initialDataSize = 0; ci.pInitialData = nullptr;
    recvx_driver_cache_ = VK_NULL_HANDLE;
    result = dfn.vkCreatePipelineCache(vd->device(), &ci, nullptr, &recvx_driver_cache_);
  }
  if (result != VK_SUCCESS) recvx_driver_cache_ = VK_NULL_HANDLE;
  else recvx_driver_cache_path_ = path;
  REXGPU_INFO("RECVX PERF: native_pipeline_cache={} loaded_bytes={} result={}",
              recvx_driver_cache_ != VK_NULL_HANDLE, blob.size(), int(result));
}
void VulkanPipelineCache::RecvXSaveDriverCache() {
  if (!recvx_driver_cache_ || recvx_driver_cache_path_.empty()) return;
  const auto* vd = command_processor_.GetVulkanDevice();
  const auto& dfn = vd->functions();
  size_t size = 0;
  if (dfn.vkGetPipelineCacheData(vd->device(), recvx_driver_cache_, &size, nullptr) != VK_SUCCESS ||
      size < sizeof(VkPipelineCacheHeaderVersionOne) || size > kRecvXDriverCacheMax) return;
  std::vector<uint8_t> blob(size);
  if (dfn.vkGetPipelineCacheData(vd->device(), recvx_driver_cache_, &size, blob.data()) != VK_SUCCESS ||
      size < sizeof(VkPipelineCacheHeaderVersionOne) || size > blob.size()) return;
  auto temp = recvx_driver_cache_path_;
  temp += ".tmp";
  std::ofstream out(temp, std::ios::binary | std::ios::trunc);
  out.write(reinterpret_cast<const char*>(blob.data()), std::streamsize(size));
  out.close();
  std::error_code ec;
  if (out) std::filesystem::rename(temp, recvx_driver_cache_path_, ec);
  if (!out || ec) {
    std::filesystem::remove(temp, ec);
    REXGPU_WARN("RECVX PERF: native pipeline cache save failed");
  } else {
    REXGPU_INFO("RECVX PERF: native_pipeline_cache_saved_bytes={}", size);
  }
}
#endif

void VulkanPipelineCache::InitializeShaderStorage(const std::filesystem::path& cache_root,""")
once(p,"  // Initialize the pipeline storage stream - read pipeline descriptions and","""#if REX_PLATFORM_ANDROID
  const auto recvx_preload_start = std::chrono::steady_clock::now();
  RecvXOpenDriverCache(shader_storage_root / fmt::format("{:08X}.driver.vkcache", title_id));
#endif
  // Initialize the pipeline storage stream - read pipeline descriptions and""")
once(p,"  if (fread(&pipeline_storage_file_header, sizeof(pipeline_storage_file_header), 1,","""  std::rewind(pipeline_storage_file_);
  if (fread(&pipeline_storage_file_header, sizeof(pipeline_storage_file_header), 1,""")
once(p,"  if (fread(&shader_storage_file_header, sizeof(shader_storage_file_header), 1,","""  std::rewind(shader_storage_file_);
  if (fread(&shader_storage_file_header, sizeof(shader_storage_file_header), 1,""")
once(p,"    creation_thread_count = std::min(creation_thread_count, pipeline_creations.size());","""#if REX_PLATFORM_ANDROID
    if (REXCVAR_GET(recvx_precompile_workers) > 0)
      creation_thread_count = std::min(size_t(REXCVAR_GET(recvx_precompile_workers)),
                                       size_t(logical_processor_count));
#endif
    creation_thread_count = std::min(creation_thread_count, pipeline_creations.size());""")
once(p,"  // If any pipeline descriptions were corrupted (or the whole file has excess","""#if REX_PLATFORM_ANDROID
  REXGPU_INFO("RECVX PERF: startup_precompile stored={} requested={} wall_ms={}",
              pipeline_stored_descriptions.size(), pipeline_creations.size(),
              std::chrono::duration_cast<std::chrono::milliseconds>(
                  std::chrono::steady_clock::now() - recvx_preload_start).count());
  // No game running yet: snapshot after preload, not during gameplay.
  if (!pipeline_creations.empty()) RecvXSaveDriverCache();
#endif

  // If any pipeline descriptions were corrupted (or the whole file has excess""")
once(p,"  creation_completion_event_.reset();\n\n  ShutdownShaderStorage();","""  creation_completion_event_.reset();

#if REX_PLATFORM_ANDROID
  // All compiler workers have joined, so no host access overlaps destruction.
  if (recvx_driver_cache_) {
    RecvXSaveDriverCache();
    const auto* vd = command_processor_.GetVulkanDevice();
    vd->functions().vkDestroyPipelineCache(vd->device(), recvx_driver_cache_, nullptr);
    recvx_driver_cache_ = VK_NULL_HANDLE;
    recvx_driver_cache_path_.clear();
  }
#endif
  ShutdownShaderStorage();""")
once(p,"  VkResult create_result = dfn.vkCreateGraphicsPipelines(device, VK_NULL_HANDLE, 1,","""  VkPipelineCache driver_cache = VK_NULL_HANDLE;
#if REX_PLATFORM_ANDROID
  driver_cache = recvx_driver_cache_;
#endif
  VkResult create_result = dfn.vkCreateGraphicsPipelines(device, driver_cache, 1,""")
print("RECVX startup precompile and persistent native Vulkan cache applied")
