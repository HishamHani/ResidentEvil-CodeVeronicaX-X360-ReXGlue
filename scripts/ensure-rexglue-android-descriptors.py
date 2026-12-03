#!/usr/bin/env python3
"""Bounded immutable uniform/descriptor reuse in one command submission.

Inspired by Khronos descriptor/buffer management sample. No external code copied.
No dynamic offsets, new extensions, descriptor updates in flight or draw skipping.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected descriptor anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))

p="include/rex/graphics/vulkan/command_processor.h"
once(p,"  std::array<std::vector<RecvXTextureSet>, 2> recvx_texture_sets_;","""  std::array<std::vector<RecvXTextureSet>, 2> recvx_texture_sets_;
  struct RecvXUniformEntry {
    VkDescriptorBufferInfo info{};
    std::vector<uint8_t> bytes;
  };
  std::array<std::vector<RecvXUniformEntry>, SpirvShaderTranslator::kConstantBufferCount>
      recvx_uniform_cache_;
  struct RecvXConstantsSet {
    std::array<VkDescriptorBufferInfo, SpirvShaderTranslator::kConstantBufferCount> infos;
    VkDescriptorSet set = VK_NULL_HANDLE;
  };
  std::vector<RecvXConstantsSet> recvx_constants_sets_;""")
p="src/graphics/vulkan/command_processor.cpp"
once(p,'REXCVAR_DEFINE_BOOL(recvx_reuse_constants, false, "GPU/Vulkan",','''REXCVAR_DEFINE_BOOL(recvx_immutable_uniform_cache, false, "GPU/Vulkan",
                    "Reuse byte-identical immutable uniform blocks and descriptor sets within a submission");
REXCVAR_DEFINE_BOOL(recvx_reuse_constants, false, "GPU/Vulkan",''')
once(p,"  uint64_t texture_set_hits = 0;","""  uint64_t texture_set_hits = 0;
  uint64_t uniform_checks = 0;
  uint64_t uniform_hits = 0;
  uint64_t uniform_bytes_avoided = 0;
  uint64_t constant_set_checks = 0;
  uint64_t constant_set_hits = 0;""")
once(p,"    for (auto& sets : recvx_texture_sets_) sets.clear();","""    for (auto& sets : recvx_texture_sets_) sets.clear();
    for (auto& blocks : recvx_uniform_cache_) blocks.clear();
    recvx_constants_sets_.clear();""")
once(p,"    recvx_stats = {};","""    REXGPU_INFO("RECVX PERF: uniform_checks/frame={:.1f} uniform_hits/frame={:.1f} uniform_bytes_avoided/frame={:.1f} constant_set_checks/frame={:.1f} constant_set_hits/frame={:.1f}",
                double(recvx_stats.uniform_checks) / swaps,
                double(recvx_stats.uniform_hits) / swaps,
                double(recvx_stats.uniform_bytes_avoided) / swaps,
                double(recvx_stats.constant_set_checks) / swaps,
                double(recvx_stats.constant_set_hits) / swaps);
    recvx_stats = {};""")
once(p,"    // System constants.\n    if (!(current_constant_buffers_up_to_date_ &","""#if REX_PLATFORM_ANDROID
    // Exact bytes, no hash-only match. Metadata expires before every new
    // submission; the existing upload pool owns all backing allocations.
    auto upload_immutable = [&](uint32_t slot, const void* data, size_t size) -> bool {
      auto& info = current_constant_buffer_infos_[slot];
      auto& entries = recvx_uniform_cache_[slot];
      ++recvx_stats.uniform_checks;
      for (auto it = entries.rbegin(); it != entries.rend(); ++it) {
        if (it->bytes.size() == size && !std::memcmp(it->bytes.data(), data, size)) {
          info = it->info;
          ++recvx_stats.uniform_hits;
          recvx_stats.uniform_bytes_avoided += size;
          return true;
        }
      }
      uint8_t* mapping = uniform_buffer_pool_->Request(
          frame_current_, size, uniform_buffer_alignment, info.buffer, info.offset);
      if (!mapping) return false;
      info.range = VkDeviceSize(size);
      std::memcpy(mapping, data, size);
      if (entries.size() >= 8) entries.erase(entries.begin());
      auto& entry = entries.emplace_back();
      entry.info = info;
      const auto* bytes = static_cast<const uint8_t*>(data);
      entry.bytes.assign(bytes, bytes + size);
      return true;
    };
#endif
    // System constants.
    if (!(current_constant_buffers_up_to_date_ &""")
# Preserve original allocation path when disabled; cache the full bytes of
# system, bool/loop and fetch constants. Float packing left unchanged.
for slot,expr,size,old in [
("kConstantBufferSystem","&system_constants_","sizeof(SpirvShaderTranslator::SystemConstants)", """      uint8_t* mapping = uniform_buffer_pool_->Request(
          frame_current_, sizeof(SpirvShaderTranslator::SystemConstants), uniform_buffer_alignment,
          buffer_info.buffer, buffer_info.offset);
      if (!mapping) {
        return false;
      }
      buffer_info.range = sizeof(SpirvShaderTranslator::SystemConstants);
      std::memcpy(mapping, &system_constants_, sizeof(SpirvShaderTranslator::SystemConstants));"""),
("kConstantBufferBoolLoop","&regs[XE_GPU_REG_SHADER_CONSTANT_BOOL_000_031]","kBoolLoopConstantsSize", """      uint8_t* mapping = uniform_buffer_pool_->Request(frame_current_, kBoolLoopConstantsSize,
                                                       uniform_buffer_alignment, buffer_info.buffer,
                                                       buffer_info.offset);
      if (!mapping) {
        return false;
      }
      buffer_info.range = VkDeviceSize(kBoolLoopConstantsSize);
      std::memcpy(mapping, &regs[XE_GPU_REG_SHADER_CONSTANT_BOOL_000_031], kBoolLoopConstantsSize);"""),
("kConstantBufferFetch","&regs[XE_GPU_REG_SHADER_CONSTANT_FETCH_00_0]","kFetchConstantsSize", """      uint8_t* mapping = uniform_buffer_pool_->Request(frame_current_, kFetchConstantsSize,
                                                       uniform_buffer_alignment, buffer_info.buffer,
                                                       buffer_info.offset);
      if (!mapping) {
        return false;
      }
      buffer_info.range = VkDeviceSize(kFetchConstantsSize);
      std::memcpy(mapping, &regs[XE_GPU_REG_SHADER_CONSTANT_FETCH_00_0], kFetchConstantsSize);""")]:
    once(p,old,'''#if REX_PLATFORM_ANDROID
      if (REXCVAR_GET(recvx_immutable_uniform_cache)) {
        if (!upload_immutable(SpirvShaderTranslator::'''+slot+''', '''+expr+''', '''+size+'''))
          return false;
      } else
#endif
      {
'''+old+'''
      }''')
once(p,"  // Constant buffers.\n  if (!(current_graphics_descriptor_set_values_up_to_date_ &","""  // Constant buffers.
#if REX_PLATFORM_ANDROID
  const uint32_t recvx_constants_bit = UINT32_C(1) << SpirvShaderTranslator::kDescriptorSetConstants;
  const bool recvx_uniform_reuse = REXCVAR_GET(recvx_immutable_uniform_cache);
  if (recvx_uniform_reuse && !(current_graphics_descriptor_set_values_up_to_date_ & recvx_constants_bit)) {
    ++recvx_stats.constant_set_checks;
    for (auto it = recvx_constants_sets_.rbegin(); it != recvx_constants_sets_.rend(); ++it) {
      bool same = true;
      for (uint32_t i = 0; i < SpirvShaderTranslator::kConstantBufferCount; ++i) {
        const auto& a = it->infos[i];
        const auto& b = current_constant_buffer_infos_[i];
        if (a.buffer != b.buffer || a.offset != b.offset || a.range != b.range) {
          same = false; break;
        }
      }
      if (same) {
        current_graphics_descriptor_sets_[SpirvShaderTranslator::kDescriptorSetConstants] = it->set;
        current_graphics_descriptor_set_values_up_to_date_ |= recvx_constants_bit;
        // The cached descriptor may differ from the set currently bound in
        // this command buffer. Force a rebind; never change an in-flight set.
        current_graphics_descriptor_sets_bound_up_to_date_ &= ~recvx_constants_bit;
        ++recvx_stats.constant_set_hits;
        break;
      }
    }
  }
#endif
  if (!(current_graphics_descriptor_set_values_up_to_date_ &""")
once(p,"  // Only make valid if all descriptor sets have been allocated and written","""#if REX_PLATFORM_ANDROID
  if (recvx_uniform_reuse && (write_descriptor_set_bits & recvx_constants_bit)) {
    if (recvx_constants_sets_.size() >= 32) recvx_constants_sets_.erase(recvx_constants_sets_.begin());
    auto& entry = recvx_constants_sets_.emplace_back();
    for (uint32_t i = 0; i < SpirvShaderTranslator::kConstantBufferCount; ++i)
      entry.infos[i] = current_constant_buffer_infos_[i];
    entry.set = current_graphics_descriptor_sets_[SpirvShaderTranslator::kDescriptorSetConstants];
  }
#endif
  // Only make valid if all descriptor sets have been allocated and written""")
print("RECVX immutable uniform and constant descriptor reuse applied")
