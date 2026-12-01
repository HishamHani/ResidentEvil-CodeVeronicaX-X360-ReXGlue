#!/usr/bin/env python3
"""Phase 1 of the RECVX specialized renderer: exact-state pipeline dispatch.
No new shader ABI or draw reordering. Generic pipeline creation, texture
coherency, render targets, synchronization and all unusual states stay intact.
The key lists every mutable input of pinned SDK GetCurrentStateDescription.
Validation mode recomputes the reference description and disables the fast
path on the first mismatch. This is not a replacement GPU backend yet.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected native renderer anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))

p="include/rex/graphics/vulkan/pipeline_cache.h"
once(p,"#include <atomic>","#include <array>\n#include <chrono>\n#include <atomic>")
once(p,"  const std::pair<const PipelineDescription, Pipeline>* last_pipeline_ = nullptr;","""  const std::pair<const PipelineDescription, Pipeline>* last_pipeline_ = nullptr;
  using RecvXStateKey = std::array<uint64_t, 23>;
  using RecvXPipelineEntry = std::pair<const PipelineDescription, Pipeline>;
  struct RecvXStateEntry {
    RecvXStateKey key{};
    const RecvXPipelineEntry* pipeline = nullptr;
  };
  // Fixed memory, exact equality after hashing. No persistent pointer cache.
  std::array<RecvXStateEntry, 256> recvx_state_cache_{};
  bool recvx_state_disabled_ = false;
  uint64_t recvx_state_hits_ = 0, recvx_state_misses_ = 0;
  uint64_t recvx_state_verified_ = 0, recvx_state_mismatches_ = 0;
  std::chrono::steady_clock::time_point recvx_state_log_time_ = std::chrono::steady_clock::now();""")
p="src/graphics/vulkan/pipeline_cache.cpp"
once(p,"REXCVAR_DEFINE_BOOL(vulkan_tessellation_wireframe, false,","""REXCVAR_DEFINE_BOOL(recvx_native_renderer, false, "GPU/Vulkan",
                    "RECVX exact-state pipeline dispatch prototype")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_native_renderer_verify, false, "GPU/Vulkan",
                    "Validate each specialized pipeline hit against original state derivation")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(vulkan_tessellation_wireframe, false,""")
# No cached pipeline survives a destruction or erase. Only producer accesses cache.
once(p,"  // Destroy all pipelines.\n  last_pipeline_ = nullptr;","""  // Destroy all pipelines.
  recvx_state_cache_.fill(RecvXStateEntry{});
  last_pipeline_ = nullptr;""")
once(p,"      pipelines_.erase(pipeline_description);","""      recvx_state_cache_.fill(RecvXStateEntry{});
      pipelines_.erase(pipeline_description);""")
# Both erase sites only remove unsuccessful newly created entries, but clear
# bounded cache as an additional lifetime safeguard.
file=sdk/p
s=file.read_text()
old="    pipelines_.erase(description);"
new="    recvx_state_cache_.fill(RecvXStateEntry{});\n    pipelines_.erase(description);"
if s.count(new)!=2:
    if s.count(old)!=2: raise SystemExit("Unexpected pipeline erase anchors")
    file.write_text(s.replace(old,new))
once(p,"  PipelineDescription description;\n  if (!GetCurrentStateDescription(vertex_shader, pixel_shader, primitive_processing_result,","""  RecvXStateEntry* recvx_slot = nullptr;
  RecvXStateKey recvx_key{};
#if REX_PLATFORM_ANDROID
  if (REXCVAR_GET(recvx_native_renderer) && !recvx_state_disabled_) {
    const auto& regs = register_file_;
    const bool tessellated = primitive_processing_result.IsTessellated();
    // All state inputs of GetCurrentStateDescription + its two draw_util
    // helpers. Device feature properties are immutable for this cache's life.
    // Do not key on draw vertex count, vertex data, uniforms or index address:
    // those do not determine a graphics pipeline and are still handled below.
    recvx_key = {{
        vertex_shader->shader().ucode_data_hash(),
        vertex_shader->modification(),
        pixel_shader ? pixel_shader->shader().ucode_data_hash() : 0,
        pixel_shader ? pixel_shader->modification() : 0,
        pixel_shader ? (pixel_shader->shader().writes_depth() ? 2u : 1u) : 0u,
        uint64_t(primitive_processing_result.host_primitive_type),
        tessellated ? 1u + uint64_t(primitive_processing_result.tessellation_mode) : 0u,
        uint64_t(primitive_processing_result.host_primitive_reset_enabled),
        uint64_t(tessellated || draw_util::IsPrimitivePolygonal(regs)),
        regs.Get<reg::PA_CL_CLIP_CNTL>().value,
        regs.Get<reg::PA_SU_SC_MODE_CNTL>().value,
        regs.Get<reg::RB_MODECONTROL>().value,
        regs.Get<reg::SQ_PROGRAM_CNTL>().value,
        regs.Get<reg::RB_SURFACE_INFO>().value,
        normalized_depth_control.value,
        normalized_color_mask,
        render_pass_key.key,
        regs.Get<reg::RB_BLENDCONTROL>(reg::RB_BLENDCONTROL::rt_register_indices[0]).value,
        regs.Get<reg::RB_BLENDCONTROL>(reg::RB_BLENDCONTROL::rt_register_indices[1]).value,
        regs.Get<reg::RB_BLENDCONTROL>(reg::RB_BLENDCONTROL::rt_register_indices[2]).value,
        regs.Get<reg::RB_BLENDCONTROL>(reg::RB_BLENDCONTROL::rt_register_indices[3]).value,
        uint64_t(render_target_cache_.GetPath()),
        uint64_t(REXCVAR_GET(vulkan_tessellation_wireframe)),
    }};
    const uint64_t hash = XXH3_64bits(recvx_key.data(), sizeof(recvx_key));
    recvx_slot = &recvx_state_cache_[hash & (recvx_state_cache_.size() - 1)];
    if (recvx_slot->pipeline && recvx_slot->key == recvx_key) {
      const auto* cached = recvx_slot->pipeline;
      bool verified = true;
      if (REXCVAR_GET(recvx_native_renderer_verify)) {
        PipelineDescription reference;
        ++recvx_state_verified_;
        verified = GetCurrentStateDescription(vertex_shader, pixel_shader,
            primitive_processing_result, normalized_depth_control,
            normalized_color_mask, render_pass_key, reference) &&
            reference == cached->first;
        if (!verified) {
          ++recvx_state_mismatches_;
          recvx_state_disabled_ = true;
          recvx_state_cache_.fill(RecvXStateEntry{});
          recvx_slot = nullptr;
          REXGPU_ERROR("RECVX native renderer state mismatch: generic fallback for session");
        }
      }
      if (verified && !cached->second.is_placeholder.load(std::memory_order_acquire)) {
        const VkPipeline pipeline = cached->second.pipeline.load(std::memory_order_acquire);
        const auto* layout = cached->second.pipeline_layout.load(std::memory_order_acquire);
        if (pipeline != VK_NULL_HANDLE && layout) {
          ++recvx_state_hits_;
          last_pipeline_ = cached;
          pipeline_out = pipeline;
          pipeline_layout_out = layout;
          if (pipeline_handle_out) *pipeline_handle_out = const_cast<Pipeline*>(&cached->second);
          return true;
        }
      }
    }
    ++recvx_state_misses_;
  }
#endif
  auto recvx_remember = [&](const RecvXPipelineEntry* entry) {
    if (recvx_slot && entry &&
        !entry->second.is_placeholder.load(std::memory_order_acquire) &&
        entry->second.pipeline.load(std::memory_order_acquire) != VK_NULL_HANDLE &&
        entry->second.pipeline_layout.load(std::memory_order_acquire)) {
      recvx_slot->key = recvx_key;
      recvx_slot->pipeline = entry;
    }
  };
  PipelineDescription description;
  if (!GetCurrentStateDescription(vertex_shader, pixel_shader, primitive_processing_result,""")
once(p,"      pipeline_out = last_pipeline;\n      pipeline_layout_out = last_pipeline_layout;","""      recvx_remember(last_pipeline_);
      pipeline_out = last_pipeline;
      pipeline_layout_out = last_pipeline_layout;""")
once(p,"    last_pipeline_ = &*it;\n    pipeline_out = found_pipeline;","""    last_pipeline_ = &*it;
    recvx_remember(last_pipeline_);
    pipeline_out = found_pipeline;""")
once(p,"  last_pipeline_ = &pipeline;\n  pipeline_out = pipeline.second.pipeline.load(std::memory_order_acquire);","""  last_pipeline_ = &pipeline;
  recvx_remember(last_pipeline_);
  pipeline_out = pipeline.second.pipeline.load(std::memory_order_acquire);""")
once(p,"void VulkanPipelineCache::EndSubmission() {","""void VulkanPipelineCache::EndSubmission() {
#if REX_PLATFORM_ANDROID
  if (REXCVAR_GET(recvx_native_renderer)) {
    const auto now = std::chrono::steady_clock::now();
    if (now - recvx_state_log_time_ >= std::chrono::seconds(5)) {
      const uint64_t total = recvx_state_hits_ + recvx_state_misses_;
      REXGPU_INFO("RECVX PERF: native_renderer_active={} native_pipeline_hits={} native_pipeline_misses={} native_pipeline_hit_pct={:.1f} native_verified={} native_mismatches={}",
                  !recvx_state_disabled_, recvx_state_hits_, recvx_state_misses_,
                  total ? 100.0 * double(recvx_state_hits_) / double(total) : 0.0,
                  recvx_state_verified_, recvx_state_mismatches_);
      recvx_state_hits_ = recvx_state_misses_ = recvx_state_verified_ = recvx_state_mismatches_ = 0;
      recvx_state_log_time_ = now;
    }
  }
#endif""")
print("RECVX specialized pipeline dispatch prototype applied")
