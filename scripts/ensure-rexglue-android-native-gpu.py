#!/usr/bin/env python3
"""Phase 3: guarded CPU fastpaths, optional shader optimization and thread diagnostics.
No render scale, guest timing, shader precision overrides or draw skipping.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected native GPU anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))

# PM4: only known constant banks with no scratch/MMIO side effects.
p="src/graphics/command_processor.cpp"
once(p,'REXCVAR_DEFINE_BOOL(vsync, true,','''REXCVAR_DEFINE_BOOL(recvx_pm4_bulk, false, "GPU",
                    "Use existing bulk constant writer for contiguous PM4 type-0 packets")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(vsync, true,''')
once(p,"  uint32_t write_one_reg = (packet >> 15) & 0x1;\n  for (uint32_t m = 0; m < count; m++) {","""  uint32_t write_one_reg = (packet >> 15) & 0x1;
#if REX_PLATFORM_ANDROID
  if (REXCVAR_GET(recvx_pm4_bulk) && !write_one_reg && count >= 4) {
    const uint32_t end = base_index + count - 1;
    if ((base_index >= XE_GPU_REG_SHADER_CONSTANT_000_X &&
         end <= XE_GPU_REG_SHADER_CONSTANT_511_W) ||
        (base_index >= XE_GPU_REG_SHADER_CONSTANT_BOOL_000_031 &&
         end <= XE_GPU_REG_SHADER_CONSTANT_LOOP_31) ||
        (base_index >= XE_GPU_REG_SHADER_CONSTANT_FETCH_00_0 &&
         end <= XE_GPU_REG_SHADER_CONSTANT_FETCH_31_5)) {
      WriteRegisterRangeFromRing(reader, base_index, count);
      return true;
    }
  }
#endif
  for (uint32_t m = 0; m < count; m++) {""")

# Primitive fastpath: only normal non-tessellated auto-indexed primitive types.
# No DMA access, no conversions, same output fields as original implementation.
p="src/graphics/primitive_processor.cpp"
once(p,'REXCVAR_DEFINE_BOOL(force_convert_line_loops_to_strips, false,','''REXCVAR_DEFINE_BOOL(recvx_primitive_fast, false, "GPU",
                    "Specialize ordinary non-tessellated auto-indexed draws")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(force_convert_line_loops_to_strips, false,''')
once(p,"  Shader::HostVertexShaderType host_vertex_shader_type;\n  if (tessellation_enabled) {","""#if REX_PLATFORM_ANDROID
  if (REXCVAR_GET(recvx_primitive_fast) && !tessellation_enabled &&
      vgt_draw_initiator.source_select == xenos::SourceSelect::kAutoIndex &&
      (guest_primitive_type == xenos::PrimitiveType::kLineList ||
       guest_primitive_type == xenos::PrimitiveType::kLineStrip ||
       guest_primitive_type == xenos::PrimitiveType::kTriangleList ||
       guest_primitive_type == xenos::PrimitiveType::kTriangleStrip)) {
    result_out.guest_primitive_type = guest_primitive_type;
    result_out.host_primitive_type = guest_primitive_type;
    result_out.host_vertex_shader_type = Shader::HostVertexShaderType::kVertex;
    result_out.tessellation_mode = tessellation_mode;
    result_out.guest_draw_vertex_count = vgt_draw_initiator.num_indices;
    result_out.host_draw_vertex_count = vgt_draw_initiator.num_indices;
    result_out.line_loop_closing_index = 0;
    result_out.index_buffer_type = ProcessedIndexBufferType::kNone;
    result_out.guest_index_base = 0;
    result_out.host_index_format = xenos::IndexFormat::kInt16;
    result_out.host_shader_index_endian = xenos::Endian::kNone;
    result_out.host_primitive_reset_enabled = false;
    result_out.host_index_buffer_handle = SIZE_MAX;
    return true;
  }
#endif
  Shader::HostVertexShaderType host_vertex_shader_type;
  if (tessellation_enabled) {""")

# Host RT: avoid scanning empty transfer lists, but preserve the original
# base ownership update, framebuffer selection and layout transitions.
p="src/graphics/vulkan/render_target_cache.cpp"
once(p,"#include <algorithm>","#include <algorithm>\n#include <chrono>")
once(p,"namespace rex::graphics::vulkan {","""REXCVAR_DEFINE_BOOL(recvx_native_rt_fast, false, "GPU/Vulkan",
                    "Skip empty host render-target transfer passes")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_resolve_profile, false, "GPU/Vulkan",
                    "Report resolve requests and requested destination extent bytes")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_resolve_legacy_dump, false, "GPU/Vulkan",
                    "Bypass redundant placeholder direct-resolve preflight")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);

namespace rex::graphics::vulkan {""")
once(p,"        if (REXCVAR_GET(direct_host_resolve)) {","""        // The pinned SDK's direct path ultimately calls DumpRenderTargets
        // anyway; no source-image direct shader exists. Avoid duplicate
        // preflight and pipeline lookup when this optimization is requested.
        if (REXCVAR_GET(direct_host_resolve) && !REXCVAR_GET(recvx_resolve_legacy_dump)) {""")
once(p,"      PerformTransfersAndResolveClears(1 + xenos::kMaxColorRenderTargets,\n                                       depth_and_color_render_targets, last_update_transfers());","""      bool recvx_transfer_needed = true;
#if REX_PLATFORM_ANDROID
      if (REXCVAR_GET(recvx_native_rt_fast)) {
        recvx_transfer_needed = false;
        const auto* transfers = last_update_transfers();
        for (uint32_t i = 0; i < 1 + xenos::kMaxColorRenderTargets; ++i) {
          if (!transfers[i].empty()) {
            recvx_transfer_needed = true;
            break;
          }
        }
        static thread_local uint64_t skipped = 0, full = 0;
        static thread_local auto last_log = std::chrono::steady_clock::now();
        if (recvx_transfer_needed) ++full; else ++skipped;
        if (((skipped + full) & 1023) == 0) {
          const auto now = std::chrono::steady_clock::now();
          if (now - last_log >= std::chrono::seconds(5)) {
            REXGPU_INFO("RECVX PERF: native_rt_empty_transfer_skips={} native_rt_full_transfers={}", skipped, full);
            skipped = full = 0;
            last_log = now;
          }
        }
      }
#endif
      if (recvx_transfer_needed)
        PerformTransfersAndResolveClears(1 + xenos::kMaxColorRenderTargets,
                                         depth_and_color_render_targets, last_update_transfers());""")

once(p,"  // Nothing to copy/clear.\n  if (!resolve_info.coordinate_info.width_div_8 || !resolve_info.height_div_8) {","""#if REX_PLATFORM_ANDROID
  if (REXCVAR_GET(recvx_resolve_profile)) {
    static thread_local uint64_t requests = 0, bytes = 0, clears = 0, empty = 0;
    static thread_local auto last = std::chrono::steady_clock::now();
    ++requests;
    bytes += resolve_info.copy_dest_extent_length;
    if (resolve_info.IsClearingDepth() || resolve_info.IsClearingColor()) ++clears;
    if (!resolve_info.coordinate_info.width_div_8 || !resolve_info.height_div_8) ++empty;
    if ((requests & 63) == 0) {
      const auto now = std::chrono::steady_clock::now();
      if (now - last >= std::chrono::seconds(5)) {
        REXGPU_INFO("RECVX PERF: resolve_requests={} resolve_requested_extent_bytes={} resolve_clear_requests={} resolve_empty_requests={} window_ms={:.1f}",
          requests, bytes, clears, empty,
          std::chrono::duration<double, std::milli>(now - last).count());
        requests = bytes = clears = empty = 0;
        last = now;
      }
    }
  }
#endif
  // Nothing to copy/clear.
  if (!resolve_info.coordinate_info.width_div_8 || !resolve_info.height_div_8) {""")

# Build the SDK-pinned SPIRV-Tools submodule for Android only.
p="thirdparty/CMakeLists.txt"
once(p,"    add_subdirectory(spirv-headers)", """    add_subdirectory(spirv-headers)
    if(ANDROID)
        set(SPIRV-Headers_SOURCE_DIR "${CMAKE_CURRENT_SOURCE_DIR}/spirv-headers" CACHE PATH "" FORCE)
        set(SPIRV_SKIP_TESTS ON CACHE BOOL "" FORCE)
        set(SPIRV_SKIP_EXECUTABLES ON CACHE BOOL "" FORCE)
        set(SPIRV_WERROR OFF CACHE BOOL "" FORCE)
        add_subdirectory(spirv-tools EXCLUDE_FROM_ALL)
    endif()""")

# Optional SPIRV-Tools. No fast-math, precision reduction, descriptor remapping,
# or aggressive DCE. The optimizer validates input/output; on failure keep
# original SPIR-V. If dependency unavailable build original shader path.
p="src/graphics/CMakeLists.txt"
once(p,"if(REXGLUE_USE_VULKAN)\n    target_link_libraries(rexgpu-xenos PRIVATE","""if(ANDROID AND REXGLUE_USE_VULKAN AND TARGET SPIRV-Tools-opt)
    target_link_libraries(rexgpu-xenos PRIVATE SPIRV-Tools-opt)
    target_compile_definitions(rexgpu-xenos PRIVATE RECVX_HAVE_SPIRV_OPT=1)
endif()

if(REXGLUE_USE_VULKAN)
    target_link_libraries(rexgpu-xenos PRIVATE""")
p="src/graphics/vulkan/shader.cpp"
once(p,"#include <cstdint>","""#include <cstdint>
#include <vector>
#include <algorithm>
#include <cstring>
#include <string>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <array>
#include <rex/cvar.h>
#if defined(RECVX_HAVE_SPIRV_OPT)
#include <spirv-tools/optimizer.hpp>
#endif

REXCVAR_DEFINE_BOOL(recvx_spirv_persistent, false, "GPU/Vulkan",
                    "Cache validated optimized modules in a bounded driver-private cache")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_spirv_advanced, false, "GPU/Vulkan",
                    "Optional additional conservative SPIR-V control flow and memory passes")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_spirv_opt, false, "GPU/Vulkan",
                    "Optional conservative SPIR-V optimization with validation")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);""")
once(p,"  if (vulkan_device->functions().vkCreateShaderModule(vulkan_device->device(),","""#if defined(RECVX_HAVE_SPIRV_OPT)
  std::vector<uint32_t> optimized;
  if (REXCVAR_GET(recvx_spirv_opt) && shader_module_create_info.codeSize >= 20 &&
      shader_module_create_info.codeSize % sizeof(uint32_t) == 0) {
    const uint32_t version = shader_module_create_info.pCode[1];
    const auto* original_code = shader_module_create_info.pCode;
    const size_t original_bytes = shader_module_create_info.codeSize;
    const size_t words = original_bytes / sizeof(uint32_t);
    const spv_target_env env = version <= 0x00010000 ? SPV_ENV_VULKAN_1_0 :
        version <= 0x00010300 ? SPV_ENV_VULKAN_1_1 :
        version <= 0x00010400 ? SPV_ENV_VULKAN_1_1_SPIRV_1_4 :
        version <= 0x00010500 ? SPV_ENV_VULKAN_1_2 : SPV_ENV_VULKAN_1_3;
    // Fixed-slot disk cache: exact original module and option tag must match.
    // Store the original bytes as a collision guard; validate cached output.
    // No guest memory or driver-native binary is read from another title/driver.
    const bool advanced = REXCVAR_GET(recvx_spirv_advanced);
    const char* cache_root = std::getenv("RECVX_RT_CACHE_ROOT");
    const bool cache_enabled = REXCVAR_GET(recvx_spirv_persistent) && cache_root && *cache_root;
    const auto hash_words = [](const uint32_t* data, size_t count) {
      uint64_t hash = 14695981039346656037ULL;
      for (size_t i = 0; i < count; ++i) {
        hash ^= uint64_t(data[i]);
        hash *= 1099511628211ULL;
      }
      return hash;
    };
    const auto& device_props = vulkan_device->properties();
    const uint64_t cache_tag = 0x03020001ULL |
        (uint64_t(advanced) << 32) |
        (uint64_t(device_props.uniformBufferStandardLayout) << 33) |
        (uint64_t(device_props.scalarBlockLayout) << 34) |
        (uint64_t(uint32_t(env)) << 40);
    constexpr size_t max_words = 65536;
    static std::mutex cache_mutex;
    std::filesystem::path cache_path;
    if (cache_enabled && words <= max_words) {
      cache_path = std::filesystem::path(cache_root) / "spirv-optimized-v1" /
          (std::to_string(hash_words(original_code, words) % 512) + ".bin");
    }
    auto read_optimized = [&]() {
      if (cache_path.empty()) return false;
      std::lock_guard<std::mutex> lock(cache_mutex);
      std::ifstream in(cache_path, std::ios::binary);
      std::array<uint64_t, 4> h{};
      if (!in.read(reinterpret_cast<char*>(h.data()), sizeof(h)) ||
          h[0] != cache_tag || h[1] != words || h[2] < 5 || h[2] > max_words) return false;
      std::vector<uint32_t> original(words);
      if (!in.read(reinterpret_cast<char*>(original.data()), original_bytes) ||
          !std::equal(original.begin(), original.end(), original_code)) return false;
      optimized.resize(size_t(h[2]));
      if (!in.read(reinterpret_cast<char*>(optimized.data()), optimized.size() * sizeof(uint32_t)) ||
          hash_words(optimized.data(), optimized.size()) != h[3]) {
        optimized.clear();
        return false;
      }
      return true;
    };
    auto save_optimized = [&]() {
      if (cache_path.empty() || optimized.size() > max_words) return;
      std::lock_guard<std::mutex> lock(cache_mutex);
      std::error_code ec;
      std::filesystem::create_directories(cache_path.parent_path(), ec);
      if (ec) return;
      auto temp = cache_path; temp += ".tmp";
      std::array<uint64_t, 4> h{cache_tag, words, optimized.size(),
                                hash_words(optimized.data(), optimized.size())};
      std::ofstream out(temp, std::ios::binary | std::ios::trunc);
      out.write(reinterpret_cast<const char*>(h.data()), sizeof(h));
      out.write(reinterpret_cast<const char*>(original_code), original_bytes);
      out.write(reinterpret_cast<const char*>(optimized.data()), optimized.size() * sizeof(uint32_t));
      out.close();
      if (out) std::filesystem::rename(temp, cache_path, ec);
      if (!out || ec) std::filesystem::remove(temp, ec);
    };
    const char* stage = "header";
    std::string diagnostic;
    size_t diagnostic_word = 0;
    auto consumer = [&](spv_message_level_t level, const char*, const spv_position_t& pos,
                        const char* message) {
      if (level <= SPV_MSG_ERROR && diagnostic.empty()) {
        diagnostic_word = pos.index;
        if (message) diagnostic.assign(message, std::min<size_t>(std::strlen(message), 512));
      }
    };
    if (original_code[0] == 0x07230203 && version >= 0x00010000 && version <= 0x00010600) {
      // Mirror features actually enabled on the logical Vulkan device.
      // Uniform offsets and shader ABI remain untouched.
      const auto& props = vulkan_device->properties();
      spvtools::ValidatorOptions validation_options;
      validation_options.SetUniformBufferStandardLayout(props.uniformBufferStandardLayout);
      validation_options.SetScalarBlockLayout(props.scalarBlockLayout);
      spvtools::SpirvTools validator(env);
      validator.SetMessageConsumer(consumer);
      static const bool logged_layout = [&] {
        REXGPU_INFO("RECVX PERF: spirv_opt_layout uniform_standard={} scalar_block={}",
                    props.uniformBufferStandardLayout, props.scalarBlockLayout);
        return true;
      }();
      (void)logged_layout;
      stage = "input_validation";
      // A cache hit still validates the exact source and resulting module.
      if (validator.Validate(original_code, words, validation_options)) {
        if (read_optimized()) {
          if (validator.Validate(optimized.data(), optimized.size(), validation_options)) {
            shader_module_create_info.codeSize = optimized.size() * sizeof(uint32_t);
            shader_module_create_info.pCode = optimized.data();
            if (vulkan_device->functions().vkCreateShaderModule(vulkan_device->device(),
                &shader_module_create_info, nullptr, &shader_module_) == VK_SUCCESS) {
              REXGPU_INFO("RECVX PERF: spirv_opt_disk_hit=true shader={:016X} modification={:016X}",
                          shader().ucode_data_hash(), modification());
              return shader_module_;
            }
            shader_module_ = VK_NULL_HANDLE;
            shader_module_create_info.codeSize = original_bytes;
            shader_module_create_info.pCode = original_code;
          }
          optimized.clear();
          diagnostic.clear();
        }
        stage = "optimizer";
        spvtools::Optimizer optimizer(env);
        optimizer.SetMessageConsumer(consumer);
        // Conservative passes: no interface elimination, fast math or remapping.
        optimizer.RegisterPass(spvtools::CreateRemoveDuplicatesPass());
        optimizer.RegisterPass(spvtools::CreateDeadBranchElimPass());
        optimizer.RegisterPass(spvtools::CreateSimplificationPass());
        if (advanced) {
          optimizer.RegisterPass(spvtools::CreateEliminateDeadFunctionsPass());
          optimizer.RegisterPass(spvtools::CreateLocalSingleBlockLoadStoreElimPass());
          optimizer.RegisterPass(spvtools::CreateLocalSingleStoreElimPass());
          optimizer.RegisterPass(spvtools::CreateRedundancyEliminationPass());
          optimizer.RegisterPass(spvtools::CreateCFGCleanupPass());
          optimizer.RegisterPass(spvtools::CreateSimplificationPass());
        }
        spvtools::OptimizerOptions options;
        options.set_run_validator(true);
        options.set_validator_options(validation_options);
        options.set_preserve_bindings(true);
        if (optimizer.Run(original_code, words, &optimized, options) && !optimized.empty()) {
          stage = "output_validation";
          if (validator.Validate(optimized.data(), optimized.size(), validation_options)) {
            if (optimized.size() == words &&
                std::equal(optimized.begin(), optimized.end(), original_code)) {
              stage = "unchanged";
            } else {
              stage = "vkCreateShaderModule";
              shader_module_create_info.codeSize = optimized.size() * sizeof(uint32_t);
              shader_module_create_info.pCode = optimized.data();
              const VkResult result = vulkan_device->functions().vkCreateShaderModule(
                  vulkan_device->device(), &shader_module_create_info, nullptr, &shader_module_);
              if (result == VK_SUCCESS) {
                save_optimized();
                REXGPU_INFO("RECVX PERF: spirv_opt_bytes_before={} after={} shader={:016X} modification={:016X}",
                            original_bytes, shader_module_create_info.codeSize,
                            shader().ucode_data_hash(), modification());
                return shader_module_;
              }
              diagnostic = std::to_string(int(result));
              shader_module_ = VK_NULL_HANDLE;
              shader_module_create_info.codeSize = original_bytes;
              shader_module_create_info.pCode = original_code;
            }
          }
        }
      }
    }
    if (std::strcmp(stage, "unchanged") == 0) {
      REXGPU_INFO("RECVX PERF: spirv_opt_unchanged=true shader={:016X} modification={:016X}",
                  shader().ucode_data_hash(), modification());
    } else {
      REXGPU_INFO("RECVX PERF: spirv_opt_fallback=true stage={} version={:08X} env={} word={} shader={:016X} modification={:016X} reason={}",
                  stage, version, int(env), diagnostic_word, shader().ucode_data_hash(),
                  modification(), diagnostic.empty() ? "no diagnostic" : diagnostic);
    }
  }
#else
  if (REXCVAR_GET(recvx_spirv_opt)) {
    static const bool logged = [] {
      REXGPU_INFO("RECVX PERF: spirv_opt_available=false");
      return true;
    }();
    (void)logged;
  }
#endif
  if (vulkan_device->functions().vkCreateShaderModule(vulkan_device->device(),""")

# Thread-level CPU deltas, sampled only in diagnostic mode. This identifies
# active host threads, not automatically which are recompiled guest routines.
p="src/graphics/vulkan/command_processor.cpp"
once(p,"#include <algorithm>","""#include <algorithm>
#if defined(__ANDROID__)
#include <cstdlib>
#include <dirent.h>
#include <unistd.h>
#include <fstream>
#include <sstream>
#include <map>
#include <string>
#endif""")
once(p,'REXCVAR_DEFINE_BOOL(recvx_gpu_timestamps, false, "GPU/Vulkan",','''REXCVAR_DEFINE_BOOL(recvx_thread_profile, false, "GPU/Vulkan",
                    "Sample process thread CPU time in the diagnostic window")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_gpu_timestamps, false, "GPU/Vulkan",''')
once(p,"    recvx_stats = {};","""#if REX_PLATFORM_ANDROID
    if (REXCVAR_GET(recvx_thread_profile)) {
      struct RecvXThreadSample { uint64_t ticks; uint64_t started; std::string name; };
      static thread_local std::map<int, RecvXThreadSample> previous;
      std::map<int, RecvXThreadSample> current;
      std::vector<std::pair<uint64_t, int>> deltas;
      if (DIR* tasks = opendir("/proc/self/task")) {
        while (dirent* task = readdir(tasks)) {
          char* end = nullptr;
          const long id = std::strtol(task->d_name, &end, 10);
          if (id <= 0 || !end || *end || id > INT32_MAX) continue;
          std::ifstream file(std::string("/proc/self/task/") + task->d_name + "/stat");
          std::string line;
          if (!std::getline(file, line)) continue;
          const auto open = line.find('('), close = line.rfind(')');
          if (open == std::string::npos || close == std::string::npos || close <= open) continue;
          std::istringstream fields(line.substr(close + 1));
          std::string token;
          uint64_t utime = 0, stime = 0, started = 0;
          bool valid = true;
          for (int field = 3; field <= 22; ++field) {
            if (!(fields >> token)) { valid = false; break; }
            if (field == 14) utime = std::strtoull(token.c_str(), nullptr, 10);
            if (field == 15) stime = std::strtoull(token.c_str(), nullptr, 10);
            if (field == 22) started = std::strtoull(token.c_str(), nullptr, 10);
          }
          if (!valid) continue;
          auto sample = RecvXThreadSample{utime + stime, started, line.substr(open + 1, close - open - 1)};
          auto old = previous.find(int(id));
          if (old != previous.end() && old->second.started == started && sample.ticks >= old->second.ticks)
            deltas.emplace_back(sample.ticks - old->second.ticks, int(id));
          current.emplace(int(id), std::move(sample));
        }
        closedir(tasks);
      }
      const long hz = sysconf(_SC_CLK_TCK);
      std::sort(deltas.rbegin(), deltas.rend());
      if (hz > 0) {
        for (size_t i = 0; i < std::min<size_t>(deltas.size(), 8); ++i) {
          auto [ticks, tid] = deltas[i];
          REXGPU_INFO("RECVX PERF: thread_profile tid={} name={} cpu_ms_window={:.2f}",
                      tid, current.at(tid).name, 1000.0 * double(ticks) / double(hz));
        }
      }
      previous.swap(current);
    }
#endif
    recvx_stats = {};""")
print("RECVX phase 3 guarded optimizations applied")
