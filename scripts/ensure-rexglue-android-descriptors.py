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

(sdk / "include/rex/recvx_frame_budget.h").write_text(
    (Path(__file__).resolve().parents[1] / "android/runtime/frame_budget.h").read_text())
p="include/rex/graphics/vulkan/command_processor.h"
once(p, "#include <array>", "#include <array>\n#include <rex/recvx_frame_budget.h>")
once(p,"  std::array<std::vector<RecvXTextureSet>, 2> recvx_texture_sets_;","""  std::array<std::vector<RecvXTextureSet>, 2> recvx_texture_sets_;
  struct RecvXUniformEntry {
    VkDescriptorBufferInfo info{};
    std::vector<uint8_t> bytes;
  };
  std::array<std::vector<RecvXUniformEntry>, SpirvShaderTranslator::kConstantBufferCount>
      recvx_uniform_cache_;
  std::array<size_t, 2> recvx_texture_next_{};
  std::array<size_t, SpirvShaderTranslator::kConstantBufferCount> recvx_uniform_next_{};
  recvx_mobile::DescriptorTable<VkDescriptorBufferInfo, VkDescriptorSet,
                                SpirvShaderTranslator::kConstantBufferCount> recvx_constants_sets_;""")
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
    recvx_constants_sets_.Clear();
    recvx_texture_next_.fill(0);
    recvx_uniform_next_.fill(0);""")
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
      // Rotate metadata in place. Preserve storage for each byte comparison.
      auto& cursor = recvx_uniform_next_[slot];
      if (entries.size() < 8) entries.emplace_back();
      auto& entry = entries[cursor];
      cursor = (cursor + 1) % 8;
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
    if (auto cached = recvx_constants_sets_.Find(current_constant_buffer_infos_)) {
      current_graphics_descriptor_sets_[SpirvShaderTranslator::kDescriptorSetConstants] = cached;
      current_graphics_descriptor_set_values_up_to_date_ |= recvx_constants_bit;
      current_graphics_descriptor_sets_bound_up_to_date_ &= ~recvx_constants_bit;
      ++recvx_stats.constant_set_hits;
    }
  }
#endif
  if (!(current_graphics_descriptor_set_values_up_to_date_ &""")
once(p,"  // Only make valid if all descriptor sets have been allocated and written","""#if REX_PLATFORM_ANDROID
  if (recvx_uniform_reuse && (write_descriptor_set_bits & recvx_constants_bit)) {
    recvx_constants_sets_.Insert(current_constant_buffer_infos_,
        current_graphics_descriptor_sets_[SpirvShaderTranslator::kDescriptorSetConstants]);
  }
#endif
  // Only make valid if all descriptor sets have been allocated and written""")
print("RECVX immutable uniform and constant descriptor reuse applied")
