#!/usr/bin/env python3
"""ARM64 command-processor constant fast path.
No draw elimination, guest timing change, or memory readback changes.
Applied after the dynamic UBO patch; original paths remain selectable.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected CPU fastpath anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))
p="src/graphics/vulkan/command_processor.cpp"
once(p,"#include <array>","""#include <array>
#include <bit>
#if defined(__ANDROID__) && defined(__aarch64__)
#include <arm_neon.h>
#endif""")
once(p,'REXCVAR_DEFINE_BOOL(recvx_skip_same_constants, false, "GPU/Vulkan",','''REXCVAR_DEFINE_BOOL(recvx_cpu_constant_fastpath, false, "GPU/Vulkan",
                    "Fuse constant compare/copy and pack contiguous float registers on Android ARM64")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_skip_same_constants, false, "GPU/Vulkan",''')
once(p,"  uint64_t constant_copy_words_avoided = 0;","""  uint64_t constant_copy_words_avoided = 0;
  uint64_t fused_register_words = 0;
  uint64_t float_pack_vectors = 0;
  uint64_t float_pack_runs = 0;""")
once(p,"    recvx_stats = {};","""    REXGPU_INFO("RECVX PERF: cpu_constant_fastpath={} fused_register_words/frame={:.1f} float_pack_vectors/frame={:.1f} float_pack_runs/frame={:.1f}",
                REXCVAR_GET(recvx_cpu_constant_fastpath),
                double(recvx_stats.fused_register_words) / swaps,
                double(recvx_stats.float_pack_vectors) / swaps,
                double(recvx_stats.float_pack_runs) / swaps);
    recvx_stats = {};""")
once(p,"  auto range_unchanged = [&]() -> bool {","""  bool recvx_range_copied = false;
  auto range_unchanged = [&]() -> bool {""")
once(p,"""      ++recvx_stats.constant_checks;
      for (uint32_t i = 0; i < num_registers; ++i) {""","""      ++recvx_stats.constant_checks;
#if defined(__aarch64__)
      if (REXCVAR_GET(recvx_cpu_constant_fastpath)) {
        // The PM4 source is guest memory, the destination is the separate
        // host register file. Read exactly the requested words, once each.
        // Test equality against the actual endian-converted bytes written.
        uint32_t* dst = register_file_->values + start_index;
        uint32_t i = 0;
        uint32x4_t equal = vdupq_n_u32(UINT32_MAX);
        const bool skip_same = REXCVAR_GET(recvx_skip_same_constants);
        uint32_t skipped_words = 0;
        for (; num_registers - i >= 4; i += 4) {
          const uint8x16_t raw = vld1q_u8(reinterpret_cast<const uint8_t*>(base + i));
          const uint32x4_t incoming = vreinterpretq_u32_u8(vrev32q_u8(raw));
          const uint32x4_t matches = vceqq_u32(vld1q_u32(dst + i), incoming);
          equal = vandq_u32(equal, matches);
          if (skip_same && vminvq_u32(matches) == UINT32_MAX) skipped_words += 4;
          else vst1q_u32(dst + i, incoming);
        }
        bool unchanged = vminvq_u32(equal) == UINT32_MAX;
        for (; i < num_registers; ++i) {
          const uint32_t incoming = memory::load_and_swap<uint32_t>(base + i);
          const bool same = dst[i] == incoming;
          unchanged &= same;
          if (skip_same && same) ++skipped_words;
          else dst[i] = incoming;
        }
        recvx_stats.constant_copy_words_avoided += skipped_words;
        recvx_range_copied = true;
        recvx_stats.fused_register_words += num_registers;
        recvx_stats.constant_unchanged += unchanged;
        return unchanged;
      }
#endif
      for (uint32_t i = 0; i < num_registers; ++i) {""")
# Both float and bool/loop sites use the same copy block. Replace exactly two.
old="""    if (unchanged_range && REXCVAR_GET(recvx_skip_same_constants)) {"""
new="""    if (recvx_range_copied) {
      // Already copied and compared in one pass.
    } else if (unchanged_range && REXCVAR_GET(recvx_skip_same_constants)) {"""
file=sdk/p
s=file.read_text()
if s.count(new)!=2:
    if s.count(old)!=2: raise SystemExit("Unexpected float/bool copy anchors")
    file.write_text(s.replace(old,new))
once(p,"""    const bool unchanged_range = range_unchanged();
    memory::copy_and_swap(register_file_->values + start_index, base, num_registers);
    if (!unchanged_range) {""","""    const bool unchanged_range = range_unchanged();
    if (!recvx_range_copied)
      memory::copy_and_swap(register_file_->values + start_index, base, num_registers);
    if (!unchanged_range) {""")
# Pack the identical ascending sequence of 16-byte float vectors with one
# memcpy per contiguous run. No register ABI or shader layout changes.
for stage,reg in [("vertex","000"),("pixel","256")]:
    old=f"""      for (uint32_t i = 0; i < 4; ++i) {{
        uint64_t float_constant_map_entry = current_float_constant_map_{stage}_[i];
        uint32_t float_constant_index;"""
    new=f"""#if REX_PLATFORM_ANDROID
      if (REXCVAR_GET(recvx_cpu_constant_fastpath)) {{
        for (uint32_t i = 0; i < 4; ++i) {{
          uint64_t bits = current_float_constant_map_{stage}_[i];
          while (bits) {{
            const unsigned first = std::countr_zero(bits);
            const unsigned count = std::countr_one(bits >> first);
            const size_t bytes = size_t(count) * sizeof(float) * 4;
            std::memcpy(mapping, &regs[XE_GPU_REG_SHADER_CONSTANT_{reg}_X + (i << 8) + (first << 2)], bytes);
            mapping += bytes;
            recvx_stats.float_pack_vectors += count;
            ++recvx_stats.float_pack_runs;
            // Avoid shifting a 64-bit value by 64 on a full bitmap word.
            bits &= count == 64 ? UINT64_C(0) : ~(((UINT64_C(1) << count) - 1) << first);
          }}
        }}
      }} else
#endif
      {{
"""+old
    once(p,old,new)
    tail=f"""      current_constant_buffers_up_to_date_ |= UINT32_C(1)
                                              << SpirvShaderTranslator::kConstantBufferFloat{stage.capitalize()};"""
    once(p,tail,"      }  // RECVX float packing fallback\n"+tail)
print("RECVX ARM64 CPU constant fast path applied")
