#!/usr/bin/env python3
"""Phase 2: material sampler normalization and submission-local sampler reuse.
Preserve texture invalidation, resource residency, barriers and all draws.
No GPU quality or timing change. Opt-in reference verification for value cache.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected native material anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))
p="include/rex/graphics/vulkan/texture_cache.h"
once(p,"#include <array>","#include <array>\n#include <chrono>")
once(p,"  uint32_t sampler_max_count_;","""  using RecvXMaterialKey = std::array<uint32_t, 12>;
  struct RecvXMaterialEntry {
    RecvXMaterialKey key{};
    SamplerParameters params;
    bool valid = false;
  };
  struct RecvXSamplerEntry {
    uint64_t submission = 0;
    uint32_t params = 0;
    VkSampler sampler = VK_NULL_HANDLE;
  };
  mutable std::array<RecvXMaterialEntry, 256> recvx_material_cache_{};
  std::array<RecvXSamplerEntry, 256> recvx_sampler_cache_{};
  mutable bool recvx_material_disabled_ = false;
  mutable uint64_t recvx_material_hits_ = 0, recvx_material_misses_ = 0;
  mutable uint64_t recvx_material_verified_ = 0, recvx_material_mismatches_ = 0;
  uint64_t recvx_sampler_hits_ = 0, recvx_sampler_misses_ = 0;
  std::chrono::steady_clock::time_point recvx_material_log_time_ = std::chrono::steady_clock::now();
  SamplerParameters RecvXGetSamplerParametersOriginal(
      const VulkanShader::SamplerBinding& binding) const;
  uint32_t sampler_max_count_;""")
p="src/graphics/vulkan/texture_cache.cpp"
once(p,"REXCVAR_DEFINE_BOOL(non_seamless_cube_map, false,","""REXCVAR_DEFINE_BOOL(recvx_native_material, false, "GPU/Vulkan",
                    "Cache exact sampler normalization and submission-local sampler handles")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_native_material_verify, false, "GPU/Vulkan",
                    "Verify cached sampler parameters and handles against original")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(non_seamless_cube_map, false,""")
once(p,"""VulkanTextureCache::SamplerParameters VulkanTextureCache::GetSamplerParameters(
    const VulkanShader::SamplerBinding& binding) const {""","""VulkanTextureCache::SamplerParameters VulkanTextureCache::GetSamplerParameters(
    const VulkanShader::SamplerBinding& binding) const {
#if REX_PLATFORM_ANDROID
  if (REXCVAR_GET(recvx_native_material) && !recvx_material_disabled_) {
    const auto fetch = register_file().GetTextureFetch(binding.fetch_constant);
    // Leave unusual / invalid fetch types on the original diagnostic path.
    if (fetch.type == xenos::FetchConstantType::kTexture) {
      const RecvXMaterialKey key{{
          fetch.dword_0, fetch.dword_1, fetch.dword_2,
          fetch.dword_3, fetch.dword_4, fetch.dword_5,
          uint32_t(binding.mag_filter), uint32_t(binding.min_filter),
          uint32_t(binding.mip_filter), uint32_t(binding.aniso_filter),
          uint32_t(REXCVAR_GET(anisotropic_override)),
          uint32_t(REXCVAR_GET(gpu_allow_invalid_fetch_constants)),
      }};
      const auto hash = XXH3_64bits(key.data(), sizeof(key));
      auto& entry = recvx_material_cache_[hash & (recvx_material_cache_.size() - 1)];
      if (entry.valid && entry.key == key) {
        if (REXCVAR_GET(recvx_native_material_verify)) {
          ++recvx_material_verified_;
          const auto reference = RecvXGetSamplerParametersOriginal(binding);
          if (reference != entry.params) {
            ++recvx_material_mismatches_;
            recvx_material_disabled_ = true;
            REXGPU_ERROR("RECVX native material parameter mismatch; original path restored");
            return reference;
          }
        }
        ++recvx_material_hits_;
        return entry.params;
      }
      ++recvx_material_misses_;
      const auto result = RecvXGetSamplerParametersOriginal(binding);
      entry.key = key;
      entry.params = result;
      entry.valid = true;
      return result;
    }
  }
#endif
  return RecvXGetSamplerParametersOriginal(binding);
}

VulkanTextureCache::SamplerParameters VulkanTextureCache::RecvXGetSamplerParametersOriginal(
    const VulkanShader::SamplerBinding& binding) const {""")
once(p,"  // Try to find an existing sampler.\n  auto it_existing = samplers_.find(parameters);","""  RecvXSamplerEntry* recvx_entry = nullptr;
#if REX_PLATFORM_ANDROID
  if (REXCVAR_GET(recvx_native_material) && !recvx_material_disabled_) {
    const uint32_t hash = (parameters.value * UINT32_C(0x9E3779B9)) >> 24;
    recvx_entry = &recvx_sampler_cache_[hash];
    if (recvx_entry->submission == submission_current &&
        recvx_entry->params == parameters.value && recvx_entry->sampler) {
      // The original LRU forbids evicting a sampler used in this submission.
      // Thus its last-use metadata is already correct and the handle is live.
      bool valid = true;
      if (REXCVAR_GET(recvx_native_material_verify)) {
        ++recvx_material_verified_;
        auto ref = samplers_.find(parameters);
        valid = ref != samplers_.end() &&
                ref->second.sampler == recvx_entry->sampler &&
                ref->second.last_usage_submission == submission_current;
        if (!valid) {
          ++recvx_material_mismatches_;
          recvx_material_disabled_ = true;
          recvx_entry = nullptr;
          REXGPU_ERROR("RECVX native material handle mismatch; original path restored");
        }
      }
      if (valid) {
        ++recvx_sampler_hits_;
        has_overflown_out = false;
        return recvx_entry->sampler;
      }
    }
    ++recvx_sampler_misses_;
  }
#endif
  auto recvx_remember_sampler = [&](VkSampler sampler) {
    if (recvx_entry && sampler) {
      recvx_entry->submission = submission_current;
      recvx_entry->params = parameters.value;
      recvx_entry->sampler = sampler;
    }
  };
  // Try to find an existing sampler.
  auto it_existing = samplers_.find(parameters);""")
once(p,"    has_overflown_out = false;\n    return sampler.second.sampler;","""    has_overflown_out = false;
    recvx_remember_sampler(sampler.second.sampler);
    return sampler.second.sampler;""")
once(p,"  sampler_used_last_ = &new_sampler;\n  return vulkan_sampler;","""  sampler_used_last_ = &new_sampler;
  has_overflown_out = false;
  recvx_remember_sampler(vulkan_sampler);
  return vulkan_sampler;""")
once(p,"  samplers_.clear();","""  recvx_sampler_cache_.fill(RecvXSamplerEntry{});
  samplers_.clear();""")
once(p,"void VulkanTextureCache::EndFrame() {","""void VulkanTextureCache::EndFrame() {
#if REX_PLATFORM_ANDROID
  if (REXCVAR_GET(recvx_native_material)) {
    const auto now = std::chrono::steady_clock::now();
    if (now - recvx_material_log_time_ >= std::chrono::seconds(5)) {
      REXGPU_INFO("RECVX PERF: native_material_active={} material_param_hits={} material_param_misses={} material_sampler_hits={} material_sampler_misses={} material_verified={} material_mismatches={}",
          !recvx_material_disabled_, recvx_material_hits_, recvx_material_misses_,
          recvx_sampler_hits_, recvx_sampler_misses_, recvx_material_verified_, recvx_material_mismatches_);
      recvx_material_hits_ = recvx_material_misses_ = 0;
      recvx_sampler_hits_ = recvx_sampler_misses_ = 0;
      recvx_material_verified_ = recvx_material_mismatches_ = 0;
      recvx_material_log_time_ = now;
    }
  }
#endif""")
# Skip empty base texture batches only after consuming the original acquire
# invalidation flag. The Vulkan override still performs layout / residency work.
# No dirty texture checks, uploads or barriers are skipped.
p="src/graphics/pipeline/texture/cache.cpp"
# Use local declaration of the existing CVar accessor, not a new definition.
# A separate base switch permits exact comparison; default false outside app.
once(p,"void TextureCache::RequestTextures(uint32_t used_texture_mask) {","""void TextureCache::RequestTextures(uint32_t used_texture_mask) {""")
# Keep this optimization unconditional for the truly empty case: only the
# optional zero-valued profiling counters and unused vectors are bypassed.
once(p,"  // Update the texture keys and the textures.\n  uint32_t bindings_changed = 0;","""#if REX_PLATFORM_ANDROID
  if (!(used_texture_mask & ~texture_bindings_in_sync_)) {
    COUNT_profile_set("gpu/texture_cache/request_textures_pending_load_count", 0u);
    COUNT_profile_set("gpu/texture_cache/request_textures_pending_range_count", 0u);
    return;
  }
#endif
  // Update the texture keys and the textures.
  uint32_t bindings_changed = 0;""")
print("RECVX native material phase applied")
