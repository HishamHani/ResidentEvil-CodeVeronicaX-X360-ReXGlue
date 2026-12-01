#!/usr/bin/env python3
"""Optional dynamic UBO descriptor reuse, independent implementation.
Preserves uniform uploads, ranges, alignment, deferred command ordering and
frame-retirement ownership; changes only the constant descriptor binding path.
Run after the existing performance and immutable-descriptor patches.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected dynamic UBO anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))
p="include/rex/graphics/vulkan/command_processor.h"
once(p,"  static const VkDescriptorPoolSize kDescriptorPoolSizeUniformBuffer;","""  static const VkDescriptorPoolSize kDescriptorPoolSizeUniformBuffer;
  static const VkDescriptorPoolSize kRecvXDynamicUniformPoolSize;
  ui::vulkan::LinkedTypeDescriptorSetAllocator recvx_dynamic_uniform_allocator_;
  bool recvx_dynamic_ubo_ = false;
  struct RecvXDynamicSet {
    std::array<VkDescriptorBufferInfo, SpirvShaderTranslator::kConstantBufferCount> infos;
    VkDescriptorSet set = VK_NULL_HANDLE;
  };
  std::vector<RecvXDynamicSet> recvx_dynamic_sets_;""")
p="src/graphics/vulkan/command_processor.cpp"
once(p,"#include <chrono>","#include <chrono>\n#include <cstring>\n#if defined(__ANDROID__)\n#include <sched.h>\n#include <time.h>\n#endif")
once(p,"  static thread_local unsigned swaps = 0;","""  static thread_local unsigned swaps = 0;
  auto recvx_thread_cpu_ns = []() -> uint64_t {
    timespec ts{};
    if (clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts) != 0) return 0;
    return uint64_t(ts.tv_sec) * UINT64_C(1000000000) + uint64_t(ts.tv_nsec);
  };
  static thread_local uint64_t recvx_cpu_start = recvx_thread_cpu_ns();""")
once(p,"  if (seconds >= 5.0) {","""  if (seconds >= 5.0) {
    const uint64_t cpu_now = recvx_thread_cpu_ns();
    if (recvx_cpu_start && cpu_now >= recvx_cpu_start) {
      REXGPU_INFO("RECVX PERF: command_thread_cpu_ms/frame={:.2f} command_thread_cpu_util_pct={:.1f} cpu={}",
                  double(cpu_now - recvx_cpu_start) / (1000000.0 * swaps),
                  double(cpu_now - recvx_cpu_start) / (10000000.0 * seconds), sched_getcpu());
    }
    recvx_cpu_start = cpu_now;""")
once(p,'REXCVAR_DEFINE_BOOL(recvx_skip_same_constants, false, "GPU/Vulkan",','''REXCVAR_DEFINE_BOOL(recvx_dynamic_ubo, false, "GPU/Vulkan",
                    "Reuse constant descriptors with dynamic uniform buffer offsets")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_skip_same_constants, false, "GPU/Vulkan",''')
once(p,"  uint64_t constant_copy_words_avoided = 0;","""  uint64_t constant_copy_words_avoided = 0;
  uint64_t dynamic_ubo_hits = 0;
  uint64_t dynamic_ubo_misses = 0;""")
once(p,"    recvx_stats = {};","""    REXGPU_INFO("RECVX PERF: dynamic_ubo_hits/frame={:.1f} dynamic_ubo_misses/frame={:.1f} dynamic_ubo_requested={}",
                double(recvx_stats.dynamic_ubo_hits) / swaps,
                double(recvx_stats.dynamic_ubo_misses) / swaps,
                REXCVAR_GET(recvx_dynamic_ubo));
    recvx_stats = {};""")
once(p,"const VkDescriptorPoolSize VulkanCommandProcessor::kDescriptorPoolSizeUniformBuffer = {","""const VkDescriptorPoolSize VulkanCommandProcessor::kRecvXDynamicUniformPoolSize = {
    VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC,
    SpirvShaderTranslator::kConstantBufferCount * 512};
const VkDescriptorPoolSize VulkanCommandProcessor::kDescriptorPoolSizeUniformBuffer = {""")
once(p,"       transient_descriptor_allocator_uniform_buffer_(".lstrip(),"recvx_dynamic_uniform_allocator_(\n           static_cast<const ui::vulkan::VulkanProvider*>(graphics_system->provider())->vulkan_device(),\n           &kRecvXDynamicUniformPoolSize, 1, 512),\n       transient_descriptor_allocator_uniform_buffer_(")
once(p,"  // Guest draw constants.\n  VkDescriptorSetLayoutBinding","""  // Guest draw constants.
#if REX_PLATFORM_ANDROID
  VkPhysicalDeviceProperties recvx_physical_properties{};
  vulkan_device->vulkan_instance()->functions().vkGetPhysicalDeviceProperties(
      vulkan_device->physical_device(), &recvx_physical_properties);
  // XenDroid reports broken dynamic-offset reads on proprietary Qualcomm.
  // Restrict this first Android experiment to devices explicitly named Turnip.
  const bool recvx_is_turnip = std::strstr(recvx_physical_properties.deviceName, "Turnip") ||
      std::strstr(recvx_physical_properties.deviceName, "turnip");
  recvx_dynamic_ubo_ = REXCVAR_GET(recvx_dynamic_ubo) && recvx_is_turnip &&
      recvx_physical_properties.limits.maxDescriptorSetUniformBuffersDynamic >=
          SpirvShaderTranslator::kConstantBufferCount;
  REXGPU_INFO("RECVX PERF: dynamic_ubo_active={} turnip={} max_dynamic_uniforms={}",
              recvx_dynamic_ubo_, recvx_is_turnip,
              recvx_physical_properties.limits.maxDescriptorSetUniformBuffersDynamic);
#endif
  VkDescriptorSetLayoutBinding""")
once(p,"    constants_binding.descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;","""    constants_binding.descriptorType = recvx_dynamic_ubo_
        ? VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC : VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;""")
once(p,"    recvx_texture_last_hit_.fill(0);","""    recvx_texture_last_hit_.fill(0);
    recvx_dynamic_sets_.clear();""")
once(p,"  transient_descriptor_allocator_uniform_buffer_.Reset();","""  recvx_dynamic_sets_.clear();
  recvx_dynamic_uniform_allocator_.Reset();
  transient_descriptor_allocator_uniform_buffer_.Reset();""")
once(p,"  const bool recvx_uniform_reuse = REXCVAR_GET(recvx_immutable_uniform_cache);","""  const bool recvx_uniform_reuse = !recvx_dynamic_ubo_ && REXCVAR_GET(recvx_immutable_uniform_cache);""")
once(p,"  // Constant buffers.\n#if REX_PLATFORM_ANDROID\n  const uint32_t recvx_constants_bit", """  // Constant buffers.
  std::array<VkDescriptorBufferInfo, SpirvShaderTranslator::kConstantBufferCount> recvx_base_infos{};
  std::array<uint32_t, SpirvShaderTranslator::kConstantBufferCount> recvx_dynamic_offsets{};
  if (recvx_dynamic_ubo_) {
    for (uint32_t i = 0; i < SpirvShaderTranslator::kConstantBufferCount; ++i) {
      recvx_base_infos[i] = current_constant_buffer_infos_[i];
      // Pool pages are small, but split into a 64-bit aligned base and 32-bit
      // dynamic offset even if a future allocator supplies larger buffers.
      const VkDeviceSize offset = recvx_base_infos[i].offset;
      recvx_dynamic_offsets[i] = uint32_t(offset & UINT64_C(0xffffffff));
      recvx_base_infos[i].offset = offset - recvx_dynamic_offsets[i];
    }
#if REX_PLATFORM_ANDROID
    const uint32_t bit = UINT32_C(1) << SpirvShaderTranslator::kDescriptorSetConstants;
    if (!(current_graphics_descriptor_set_values_up_to_date_ & bit)) {
      for (auto it = recvx_dynamic_sets_.rbegin(); it != recvx_dynamic_sets_.rend(); ++it) {
        bool same = true;
        for (uint32_t i = 0; i < SpirvShaderTranslator::kConstantBufferCount; ++i) {
          const auto& a = it->infos[i];
          const auto& b = recvx_base_infos[i];
          if (a.buffer != b.buffer || a.offset != b.offset || a.range != b.range) {
            same = false; break;
          }
        }
        if (same) {
          current_graphics_descriptor_sets_[SpirvShaderTranslator::kDescriptorSetConstants] = it->set;
          current_graphics_descriptor_set_values_up_to_date_ |= bit;
          // Dynamic offsets may change even when the descriptor set is identical.
          current_graphics_descriptor_sets_bound_up_to_date_ &= ~bit;
          ++recvx_stats.dynamic_ubo_hits;
          break;
        }
      }
      if (!(current_graphics_descriptor_set_values_up_to_date_ & bit))
        ++recvx_stats.dynamic_ubo_misses;
    }
#endif
  }
#if REX_PLATFORM_ANDROID
  const uint32_t recvx_constants_bit""")
once(p,"      constants_descriptor_count.type = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;","""      constants_descriptor_count.type = recvx_dynamic_ubo_
          ? VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC : VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;""")
once(p,"      constants_descriptor_set = transient_descriptor_allocator_uniform_buffer_.Allocate(","""      auto& recvx_allocator = recvx_dynamic_ubo_ ? recvx_dynamic_uniform_allocator_
                                                 : transient_descriptor_allocator_uniform_buffer_;
      constants_descriptor_set = recvx_allocator.Allocate(""")
once(p,"      write_constants.descriptorType = VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;","""      write_constants.descriptorType = recvx_dynamic_ubo_
          ? VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER_DYNAMIC : VK_DESCRIPTOR_TYPE_UNIFORM_BUFFER;""")
once(p,"      write_constants.pBufferInfo = &current_constant_buffer_infos_[i];","""      write_constants.pBufferInfo = recvx_dynamic_ubo_
          ? &recvx_base_infos[i] : &current_constant_buffer_infos_[i];""")
once(p,"  // Only make valid if all descriptor sets have been allocated and written","""  if (recvx_dynamic_ubo_ &&
      (write_descriptor_set_bits & (UINT32_C(1) << SpirvShaderTranslator::kDescriptorSetConstants))) {
    if (recvx_dynamic_sets_.size() >= 16) recvx_dynamic_sets_.erase(recvx_dynamic_sets_.begin());
    auto& entry = recvx_dynamic_sets_.emplace_back();
    entry.infos = recvx_base_infos;
    entry.set = current_graphics_descriptor_sets_[SpirvShaderTranslator::kDescriptorSetConstants];
  }
  // Only make valid if all descriptor sets have been allocated and written""")
once(p,"    deferred_command_buffer_.CmdVkBindDescriptorSets(\n        VK_PIPELINE_BIND_POINT_GRAPHICS,\n        current_guest_graphics_pipeline_layout_->GetPipelineLayout(), descriptor_set_index,\n        descriptor_set_mask_tzcnt - descriptor_set_index,\n        current_graphics_descriptor_sets_ + descriptor_set_index, 0, nullptr);","""    const bool recvx_bind_dynamic = recvx_dynamic_ubo_ &&
        descriptor_set_index <= SpirvShaderTranslator::kDescriptorSetConstants &&
        descriptor_set_mask_tzcnt > SpirvShaderTranslator::kDescriptorSetConstants;
    deferred_command_buffer_.CmdVkBindDescriptorSets(
        VK_PIPELINE_BIND_POINT_GRAPHICS,
        current_guest_graphics_pipeline_layout_->GetPipelineLayout(), descriptor_set_index,
        descriptor_set_mask_tzcnt - descriptor_set_index,
        current_graphics_descriptor_sets_ + descriptor_set_index,
        recvx_bind_dynamic ? SpirvShaderTranslator::kConstantBufferCount : 0,
        recvx_bind_dynamic ? recvx_dynamic_offsets.data() : nullptr);""")
print("RECVX dynamic constant UBO path applied")

# The Android activity already owns its menu, touch overlay and FPS display.
# Disable only the SDK's desktop achievement notification drawer, not actual
# achievement unlock tracking or guest/system dialogs.
p="src/ui/rex_app.cpp"
once(p,'REXCVAR_DEFINE_STRING(gpu_plugin, "", "GPU",','''#if REX_PLATFORM_ANDROID
REXCVAR_DEFINE_BOOL(recvx_disable_desktop_toasts, false, "UI/Presenter",
                    "Disable the SDK desktop achievement notification drawer")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
#endif
REXCVAR_DEFINE_STRING(gpu_plugin, "", "GPU",''')
once(p,"    if (!achievement_notification_) {","""    if (!achievement_notification_
#if REX_PLATFORM_ANDROID
        && !REXCVAR_GET(recvx_disable_desktop_toasts)
#endif
    ) {""")
print("RECVX optional desktop toast suppression applied")
