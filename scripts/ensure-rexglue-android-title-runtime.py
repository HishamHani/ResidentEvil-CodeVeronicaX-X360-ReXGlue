#!/usr/bin/env python3
"""Code Veronica X runtime: bounded file-read history, offset correctness,
short-read handling and shorter audio callback lock scope.
Independent implementation; retain ReXGlue guest semantics and error UI.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected title runtime anchor {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))

p="src/system/xfile.cpp"
once(p,"#include <span>","""#include <span>
#include <array>
#include <chrono>
#include <cstdio>
#include <algorithm>
#include <rex/cvar.h>

REXCVAR_DEFINE_BOOL(recvx_io_history, true, "Kernel",
                    "Keep bounded file read history for disc error investigation")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
REXCVAR_DEFINE_BOOL(recvx_io_offsets, true, "Kernel",
                    "Correct explicit zero file offsets and scatter short-read accounting")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);""")
once(p,"namespace rex::system {\n","""namespace rex::system {
namespace {
struct RecvXReadRecord {
  uint64_t sequence = 0, offset = 0;
  uint32_t address = 0, requested = 0, received = 0, status = 0;
  bool synchronous = false, scatter = false;
  char name[96] = {};
};
std::mutex recvx_read_history_mutex;
std::array<RecvXReadRecord, 64> recvx_read_history{};
uint64_t recvx_read_sequence = 0;
void RecvXRememberRead(const XFile& file, uint64_t offset, uint32_t address,
                       uint32_t requested, uint32_t received, X_STATUS status, bool scatter = false) {
  if (!REXCVAR_GET(recvx_io_history)) return;
  std::lock_guard<std::mutex> lock(recvx_read_history_mutex);
  auto& item = recvx_read_history[recvx_read_sequence % recvx_read_history.size()];
  item.sequence = ++recvx_read_sequence;
  item.offset = offset;
  item.address = address;
  item.requested = requested;
  item.received = received;
  item.status = uint32_t(status);
  item.synchronous = file.is_synchronous();
  item.scatter = scatter;
  std::snprintf(item.name, sizeof(item.name), "%s", file.name().c_str());
}
}
void RecvXDumpReadHistory() {
  if (!REXCVAR_GET(recvx_io_history)) return;
  std::array<RecvXReadRecord, 64> snapshot;
  uint64_t sequence;
  {
    std::lock_guard<std::mutex> lock(recvx_read_history_mutex);
    snapshot = recvx_read_history;
    sequence = recvx_read_sequence;
  }
  const uint64_t count = std::min<uint64_t>(sequence, snapshot.size());
  REXSYS_WARN("RECVX IO: disc_error_read_history count={}", count);
  for (uint64_t i = sequence - count; i < sequence; ++i) {
    const auto& v = snapshot[i % snapshot.size()];
    REXSYS_WARN("RECVX IO: seq={} file={} offset={} address={:08X} requested={} received={} status={:08X} sync={} scatter={}",
                v.sequence, v.name, v.offset, v.address, v.requested,
                v.received, v.status, v.synchronous, v.scatter);
  }
}
""")
once(p,"            if (byte_offset) {\n              position_ = byte_offset;\n            }","""            if (byte_offset || REXCVAR_GET(recvx_io_offsets)) {
              position_ = byte_offset;
            }""")
once(p,"  if (out_bytes_read) {\n    *out_bytes_read = uint32_t(bytes_read);\n  }\n\n  if (notify_completion) {","""  if (notify_completion)
    RecvXRememberRead(*this, byte_offset, buffer_guest_address, buffer_length,
                      uint32_t(bytes_read), result);
  if (out_bytes_read) {
    *out_bytes_read = uint32_t(bytes_read);
  }

  if (notify_completion) {""")
once(p,"        byte_offset\n            ? ((byte_offset != -1 && byte_offset != -2) ? byte_offset + read_total : byte_offset)\n            : -1,","""        (byte_offset || REXCVAR_GET(recvx_io_offsets))
            ? ((byte_offset != uint64_t(-1) && byte_offset != uint64_t(-2))
                   ? byte_offset + read_total : byte_offset)
            : uint64_t(-1),""")
once(p,"    read_total += bytes_read;\n    read_remain -= read_length;","""    read_total += bytes_read;
    // A short successful read must not skip to the next destination page
    // while leaving an unfilled hole in this one.
    if (REXCVAR_GET(recvx_io_offsets) && bytes_read < read_length) break;
    read_remain -= read_length;""")
once(p,"  uint32_t read_total = 0;\n  uint32_t read_remain = length;","""  const uint64_t recvx_scatter_offset = byte_offset == uint64_t(-1) ? position_ : byte_offset;
  uint32_t read_total = 0;
  uint32_t read_remain = length;""")
once(p,"  if (out_bytes_read) {\n    *out_bytes_read = uint32_t(read_total);\n  }","""  RecvXRememberRead(*this, recvx_scatter_offset, segments_guest_address, length,
                    read_total, result, true);
  if (out_bytes_read) {
    *out_bytes_read = uint32_t(read_total);
  }""")
p="include/rex/system/xfile.h"
once(p,"namespace rex::system {","""namespace rex::system {
void RecvXDumpReadHistory();""")
p="src/kernel/xam/xam_ui.cpp"
once(p,"#include <rex/system/kernel_state.h>","#include <rex/system/kernel_state.h>\n#include <rex/system/xfile.h>")
once(p,'  REXKRNL_ERROR("XamShowDirtyDiscErrorUI called! user_index={}", uint32_t(user_index));','''  REXKRNL_ERROR("XamShowDirtyDiscErrorUI called! user_index={}", uint32_t(user_index));
  rex::system::RecvXDumpReadHistory();''')

# Preserve I/O status and completion ordering, record syscall errors before
# existing STATUS_PENDING translation, including invalid handles.
p="src/kernel/xboxkrnl/xboxkrnl_io.cpp"
once(p,"#include <rex/filesystem/device.h>","#include <atomic>\n#include <rex/filesystem/device.h>")
once(p,"      if (!file->is_synchronous() && result != X_STATUS_END_OF_FILE) {","""      if (XFAILED(result) || bytes_read < buffer_length) {
        static std::atomic<uint64_t> anomalies{0};
        const auto count = anomalies.fetch_add(1, std::memory_order_relaxed);
        if (count < 16 || count % 128 == 0) REXKRNL_WARN("RECVX IO: NtReadFile short_or_failed handle={:08X} requested={} received={} status={:08X} apc={}",
                    uint32_t(file_handle), uint32_t(buffer_length), bytes_read,
                    uint32_t(result), apc_requested);
      }
      if (!file->is_synchronous() && result != X_STATUS_END_OF_FILE) {""")
# The same pending conversion also exists in NtWriteFile; isolate Scatter.
def scatter_once(old,new):
    file=sdk/p
    src=file.read_text()
    start=src.index("u32 NtReadFileScatter_entry(")
    end=src.index("u32 NtWriteFile_entry(",start)
    region=src[start:end]
    if new in region: return
    if region.count(old)!=1: raise SystemExit("Unexpected NtReadFileScatter anchor")
    file.write_text(src[:start]+region.replace(old,new,1)+src[end:])
scatter_once("      if (!file->is_synchronous()) {\n        result = X_STATUS_PENDING;\n      }\n\n      // Mark that we should signal the event now.","""      if (XFAILED(result) || bytes_read < length) {
        static std::atomic<uint64_t> anomalies{0};
        const auto count = anomalies.fetch_add(1, std::memory_order_relaxed);
        if (count < 16 || count % 128 == 0) REXKRNL_WARN("RECVX IO: NtReadFileScatter short_or_failed handle={:08X} requested={} received={} status={:08X}",
                    uint32_t(file_handle), uint32_t(length), bytes_read, uint32_t(result));
      }
      if (!file->is_synchronous()) {
        result = X_STATUS_PENDING;
      }

      // Mark that we should signal the event now.""")
# Keep the existing SDL backend and Xbox audio frame/credit semantics.
# Avoid holding the queue mutex during downmix and SDL stream submission.
p="src/audio/sdl/sdl_audio_driver.cpp"
once(p,'REXCVAR_DEFINE_BOOL(audio_mute, false, "Audio", "Mute audio output");','''REXCVAR_DEFINE_BOOL(audio_mute, false, "Audio", "Mute audio output");
REXCVAR_DEFINE_BOOL(recvx_audio_short_lock, true, "Audio",
                    "Release audio queue lock during sample conversion and stream write")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);''')
once(p,"      std::memset(data, 0, len);\n      if (!SDL_PutAudioStreamData(stream, data, len)) {","""      if (REXCVAR_GET(recvx_audio_short_lock)) guard.unlock();
      std::memset(data, 0, len);
      if (!SDL_PutAudioStreamData(stream, data, len)) {""")
once(p,"      driver->frames_queued_.pop();\n      if (REXCVAR_GET(audio_mute)) {","""      driver->frames_queued_.pop();
      if (REXCVAR_GET(recvx_audio_short_lock)) guard.unlock();
      if (REXCVAR_GET(audio_mute)) {""")
once(p,"      if (!SDL_PutAudioStreamData(stream, data, len)) {\n        REXAPU_ERROR(\"SDL_PutAudioStreamData() failed: {}\", SDL_GetError());\n        driver->frames_unused_.push(buffer);\n        break;\n      }\n      driver->frames_unused_.push(buffer);","""      const bool written = SDL_PutAudioStreamData(stream, data, len);
      if (!guard.owns_lock()) guard.lock();
      driver->frames_unused_.push(buffer);
      if (!written) {
        REXAPU_ERROR("SDL_PutAudioStreamData() failed: {}", SDL_GetError());
        if (REXCVAR_GET(recvx_audio_short_lock)) {
          guard.unlock();
          // The frame was consumed from the queue even on backend failure.
          auto ret = driver->semaphore_->Release(1, nullptr);
          assert_true(ret);
        }
        break;
      }
      if (REXCVAR_GET(recvx_audio_short_lock)) guard.unlock();""")
# Remove the unsynchronized diagnostic size read from the producer.
once(p,"  static uint32_t sdl_submit_count = 0;\n  if (sdl_submit_count < 10) {","""  std::unique_lock<std::mutex> queue_guard(frames_mutex_);
  static thread_local uint32_t sdl_submit_count = 0;
  if (sdl_submit_count < 10) {""")
once(p,"  {\n    std::unique_lock<std::mutex> guard(frames_mutex_);\n    frames_queued_.push(output_frame);\n    PROFILE_BUFFER_QUEUE_DEPTH(static_cast<int64_t>(frames_queued_.size()));\n  }","""  frames_queued_.push(output_frame);
  PROFILE_BUFFER_QUEUE_DEPTH(static_cast<int64_t>(frames_queued_.size()));""")

# Measure actual guest audio callback CPU time and wall time separately.
p="src/audio/audio_system.cpp"
once(p,"#include <rex/cvar.h>","""#include <rex/cvar.h>
#include <chrono>
#if defined(__ANDROID__)
#include <time.h>
#endif
REXCVAR_DEFINE_BOOL(recvx_audio_profile, false, "Audio",
                    "Profile guest audio callback CPU and wall time")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);""")
once(p,"  uint32_t diag_pump_count = 0;\n  while (worker_running_) {","""  uint32_t diag_pump_count = 0;
#if REX_PLATFORM_ANDROID
  uint64_t recvx_audio_calls = 0;
  double recvx_audio_cpu_ms = 0, recvx_audio_wall_ms = 0;
  auto recvx_audio_window = std::chrono::steady_clock::now();
  auto recvx_cpu_now = [] {
    timespec t{};
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &t);
    return double(t.tv_sec) * 1000.0 + double(t.tv_nsec) / 1000000.0;
  };
#endif
  while (worker_running_) {""")
once(p,"        function_dispatcher_->Execute(worker_thread_->thread_state(), client_callback, args,\n                                      rex::countof(args));","""#if REX_PLATFORM_ANDROID
        const bool profile = REXCVAR_GET(recvx_audio_profile);
        auto start = std::chrono::steady_clock::time_point{};
        double cpu_start = 0;
        if (profile) { start = std::chrono::steady_clock::now(); cpu_start = recvx_cpu_now(); }
#endif
        function_dispatcher_->Execute(worker_thread_->thread_state(), client_callback, args,
                                      rex::countof(args));
#if REX_PLATFORM_ANDROID
        if (profile) {
          const auto now = std::chrono::steady_clock::now();
          recvx_audio_cpu_ms += recvx_cpu_now() - cpu_start;
          recvx_audio_wall_ms += std::chrono::duration<double, std::milli>(now - start).count();
          ++recvx_audio_calls;
          if (now - recvx_audio_window >= std::chrono::seconds(5)) {
            REXAPU_INFO("RECVX PERF: audio_guest_callbacks={} audio_guest_cpu_ms={:.2f} audio_guest_wall_ms={:.2f} window_ms={:.2f}",
                        recvx_audio_calls, recvx_audio_cpu_ms, recvx_audio_wall_ms,
                        std::chrono::duration<double, std::milli>(now - recvx_audio_window).count());
            recvx_audio_calls = 0;
            recvx_audio_cpu_ms = recvx_audio_wall_ms = 0;
            recvx_audio_window = now;
          }
        }
#endif""")
# UI already waits on SDL events; profile rendering instead of inserting sleeps.
p="src/ui/windowed_app_context_sdl.cpp"
once(p,"#include <cstdlib>","""#include <cstdlib>
#include <chrono>
#if REX_PLATFORM_ANDROID
#include <time.h>
#endif""")
once(p,"namespace rex::ui {","""REXCVAR_DEFINE_BOOL(recvx_present_profile, false, "UI",
                    "Measure SDL paint callback CPU and wall time")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
namespace rex::ui {""")
once(p,"    if (WindowSDL* window = GetWindow(event.user.windowID)) {\n      window->HandlePaintEvent();\n    }","""    if (WindowSDL* window = GetWindow(event.user.windowID)) {
#if REX_PLATFORM_ANDROID
      const bool profile = REXCVAR_GET(recvx_present_profile);
      static thread_local uint64_t paints = 0;
      static thread_local double cpu_ms = 0, wall_ms = 0;
      static thread_local auto window_start = std::chrono::steady_clock::now();
      auto cpu_now = [] {
        timespec ts{};
        clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts);
        return double(ts.tv_sec) * 1000.0 + double(ts.tv_nsec) / 1000000.0;
      };
      auto start = std::chrono::steady_clock::time_point{};
      double cpu_start = 0;
      if (profile) { start = std::chrono::steady_clock::now(); cpu_start = cpu_now(); }
#endif
      window->HandlePaintEvent();
#if REX_PLATFORM_ANDROID
      if (profile) {
        const auto now = std::chrono::steady_clock::now();
        ++paints;
        cpu_ms += cpu_now() - cpu_start;
        wall_ms += std::chrono::duration<double, std::milli>(now - start).count();
        if (now - window_start >= std::chrono::seconds(5)) {
          REXLOG_INFO("RECVX PERF: sdl_paint_calls={} sdl_paint_cpu_ms={:.2f} sdl_paint_wall_ms={:.2f} window_ms={:.2f}",
                      paints, cpu_ms, wall_ms,
                      std::chrono::duration<double, std::milli>(now - window_start).count());
          paints = 0; cpu_ms = wall_ms = 0; window_start = now;
        }
      }
#endif
    }""")
print("RECVX title runtime: file offsets, read history, audio queue, audio/present profiling")

