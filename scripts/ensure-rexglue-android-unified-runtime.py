#!/usr/bin/env python3
"""Title-specific runtime integration: I/O, topology, and cache persistence.

Preserve the pinned SDK and existing renderer. Independent implementations of
ideas observed in the supplied reference projects, not copied reference code.
"""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel, old, new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unified runtime anchor mismatch: {rel}: {old[:100]!r}")
    p.write_text(s.replace(old,new,1))

# POSIX read completion: ordinary short reads at EOF remain short.
p="src/core/filesystem_posix.cpp"
once(p,"#include <iostream>","""#include <iostream>
#include <algorithm>
#include <cerrno>
#include <limits>""")
once(p,"""    ssize_t out = pread(handle_, buffer, buffer_length, file_offset);
    if (out < 0) {
      *out_bytes_read = 0;
      return false;
    }
    *out_bytes_read = static_cast<size_t>(out);
    return true;""","""#if defined(__ANDROID__)
    *out_bytes_read = 0;
    const auto max_offset = static_cast<size_t>(std::numeric_limits<off_t>::max());
    if (file_offset > max_offset) { errno = EOVERFLOW; return false; }
    auto* bytes = static_cast<unsigned char*>(buffer);
    while (*out_bytes_read < buffer_length) {
      const size_t done = *out_bytes_read;
      if (done > max_offset - file_offset) { errno = EOVERFLOW; return done != 0; }
      const size_t chunk = std::min(buffer_length - done,
                                    static_cast<size_t>(std::numeric_limits<ssize_t>::max()));
      const ssize_t n = pread(handle_, bytes + done, chunk,
                              static_cast<off_t>(file_offset + done));
      if (n < 0 && errno == EINTR) continue;
      if (n < 0) return done != 0;
      if (n == 0) break;
      *out_bytes_read += static_cast<size_t>(n);
    }
    return true;
#else
    ssize_t out = pread(handle_, buffer, buffer_length, file_offset);
    if (out < 0) {
      *out_bytes_read = 0;
      return false;
    }
    *out_bytes_read = static_cast<size_t>(out);
    return true;
#endif""")

# Diagnose rejected alias pages, distinguish guest protection from GPU watch.
# An optional compatibility path permits only an unallocated virtual alias of
# a fully committed writable canonical physical range. Explicit read-only,
# reserved, uncommitted, and out-of-range pages remain rejected.
p="include/rex/system/xmemory.h"
once(p,"  rex::memory::PageAccess QueryRangeAccess(uint32_t low_address, uint32_t high_address);","""  rex::memory::PageAccess QueryRangeAccess(uint32_t low_address, uint32_t high_address);
  bool RecvXCommittedWriteRange(uint32_t low_address, uint32_t high_address,
                                 bool allow_free, uint32_t* rejected, bool* saw_free);""")
once(p,"  uint32_t GetPhysicalAddress(uint32_t address) const;\n\n protected:","""  uint32_t GetPhysicalAddress(uint32_t address) const;
  bool RecvXDiagnoseIoAlias(uint32_t address, uint32_t length, bool recover);

 protected:""")
p="src/system/xmemory.cpp"
once(p,"VirtualHeap::VirtualHeap() = default;","""bool BaseHeap::RecvXCommittedWriteRange(uint32_t low, uint32_t high, bool allow_free,
                                       uint32_t* rejected, bool* saw_free) {
  if (saw_free) *saw_free = false;
  if (rejected) *rejected = low;
  if (low > high || low < heap_base_ || high - heap_base_ >= heap_size_) return false;
  const uint32_t first = (low - heap_base_) >> page_size_shift_;
  const uint32_t last = (high - heap_base_) >> page_size_shift_;
  std::lock_guard<std::recursive_mutex> lock(heap_mutex_);
  for (uint32_t i = first; i <= last; ++i) {
    const auto page = page_table_[i];
    if (allow_free && page.state == 0) {
      if (saw_free) *saw_free = true;
      continue;
    }
    if (!(page.state & memory::kMemoryAllocationCommit) ||
        !(page.current_protect & memory::kMemoryProtectRead) ||
        !(page.current_protect & (memory::kMemoryProtectWrite |
                                  memory::kMemoryProtectWriteCombine))) {
      if (rejected) *rejected = heap_base_ + (i << page_size_shift_);
      return false;
    }
  }
  return true;
}

VirtualHeap::VirtualHeap() = default;""")
once(p,"uint32_t PhysicalHeap::GetPhysicalAddress(uint32_t address) const {","""bool PhysicalHeap::RecvXDiagnoseIoAlias(uint32_t address, uint32_t length, bool recover) {
  if (!length || address < heap_base_ || address - heap_base_ >= heap_size_ ||
      length > heap_size_ - (address - heap_base_)) return false;
  const uint32_t high = address + length - 1;
  const uint32_t physical = GetPhysicalAddress(address);
  const uint32_t physical_high = GetPhysicalAddress(high);
  uint32_t rejected = address, parent_rejected = physical;
  bool saw_free = false;
  const bool alias_writable = RecvXCommittedWriteRange(address, high, false, &rejected, nullptr);
  const bool canonical_writable = parent_heap_->RecvXCommittedWriteRange(
      physical, physical_high, false, &parent_rejected, nullptr);
  const bool alias_compatible = RecvXCommittedWriteRange(
      address, high, true, nullptr, &saw_free);
  HeapAllocationInfo alias_info{}, canonical_info{};
  QueryRegionInfo(rejected, &alias_info);
  const uint32_t canonical_probe = canonical_writable ? GetPhysicalAddress(rejected) : parent_rejected;
  if (canonical_probe >= parent_heap_->heap_base() &&
      canonical_probe - parent_heap_->heap_base() < parent_heap_->heap_size())
    parent_heap_->QueryRegionInfo(canonical_probe, &canonical_info);
  const bool accepted = recover && !alias_writable && alias_compatible &&
                        saw_free && canonical_writable;
  REXSYS_WARN("RECVX IO: alias_check address={:08X} length={} rejected={:08X} guest_state={:X} guest_protect={:X} guest_alloc_protect={:X} physical={:08X} canonical_probe={:08X} canonical_state={:X} canonical_protect={:X} canonical_full_rw={} alias_free_compatible={} recovered={}",
              address, length, rejected, alias_info.state, alias_info.protect,
              alias_info.allocation_protect, physical, canonical_probe,
              canonical_info.state, canonical_info.protect, canonical_writable,
              alias_compatible && saw_free, accepted);
  return accepted;
}

uint32_t PhysicalHeap::GetPhysicalAddress(uint32_t address) const {""")
p="src/system/xfile.cpp"
once(p,"namespace rex::system {\nnamespace {","""REXCVAR_DEFINE_BOOL(recvx_io_alias_recovery, false, "Kernel",
                    "Experimental: permit free physical alias only if canonical range is committed writable")
    .lifecycle(rex::cvar::Lifecycle::kInitOnly);
namespace rex::system {
namespace {""")
once(p,"""        if (buffer_physical_heap && buffer_physical_heap->QueryRangeAccess(
                                        buffer_guest_address, buffer_guest_high_address) !=
                                        memory::PageAccess::kReadWrite) {
          result = X_STATUS_ACCESS_VIOLATION;""","""        if (buffer_physical_heap && buffer_physical_heap->QueryRangeAccess(
                                        buffer_guest_address, buffer_guest_high_address) !=
                                        memory::PageAccess::kReadWrite &&
            !buffer_physical_heap->RecvXDiagnoseIoAlias(buffer_guest_address, buffer_length,
                                                        REXCVAR_GET(recvx_io_alias_recovery))) {
          result = X_STATUS_ACCESS_VIOLATION;""")
once(p,"""          if (XSUCCEEDED(result)) {
            if (buffer_physical_heap) {
              buffer_physical_heap->TriggerCallbacks(
                  rex::thread::global_critical_region::AcquireDirect(), buffer_guest_address,
                  buffer_length, true, true);
            }

            if (byte_offset || REXCVAR_GET(recvx_io_offsets)) {""","""          // The host read may end early. Invalidate precisely the bytes written,
          // even if the backend reports an error after a partial transfer.
          if (buffer_physical_heap && bytes_read) {
            buffer_physical_heap->TriggerCallbacks(
                rex::thread::global_critical_region::AcquireDirect(), buffer_guest_address,
                uint32_t(std::min<size_t>(bytes_read, buffer_length)), true, true);
          }
          if (XSUCCEEDED(result)) {
            if (byte_offset || REXCVAR_GET(recvx_io_offsets)) {""")

# Common topology-aware scheduling policy. Only explicit hot roles are
# changed. Capacity preferred; clocks used if capacity is incomplete.
# Kernel/cpuset remains authoritative. Never assume a successful syscall
# means the requested mask persisted.
header=sdk/"include/rex/recvx_mobile_roles.h"
header.write_text(r"""#pragma once
#if defined(__ANDROID__)
#include <algorithm>
#include <cerrno>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <sched.h>
#include <unistd.h>
namespace recvx_mobile {
inline bool Flag(const char* key) {
  const char* v = std::getenv(key);
  return v && std::strcmp(v, "true") == 0;
}
struct Topology {
  long capacity[CPU_SETSIZE]{}, frequency[CPU_SETSIZE]{};
  Topology() {
    const long n = std::clamp<long>(sysconf(_SC_NPROCESSORS_CONF), 1, CPU_SETSIZE);
    for (int i=0; i<n; ++i) {
      char path[128];
      auto read = [&](const char* field) {
        std::snprintf(path,sizeof(path),"/sys/devices/system/cpu/cpu%d/%s",i,field);
        FILE* f=std::fopen(path,"r"); long x=0;
        if (f) { if (std::fscanf(f,"%ld",&x)!=1) x=0; std::fclose(f); }
        return std::max(0L,x);
      };
      capacity[i]=read("cpu_capacity");
      frequency[i]=read("cpufreq/cpuinfo_max_freq");
    }
  }
};
inline const Topology& Cpus() { static const Topology topology; return topology; }
struct Masks {
  cpu_set_t prime{}, fast{}, secondary{};
  long max_khz=0;
};
inline Masks Select(const cpu_set_t& allowed) {
  Masks m{};
  const auto& t=Cpus();
  bool use_capacity=true;
  long best=0, best_freq=0;
  for(int i=0;i<CPU_SETSIZE;++i) if(CPU_ISSET(i,&allowed)) {
    if(!t.capacity[i]) use_capacity=false;
    m.max_khz=std::max(m.max_khz,t.frequency[i]);
  }
  const long* rank=use_capacity?t.capacity:t.frequency;
  for(int i=0;i<CPU_SETSIZE;++i) if(CPU_ISSET(i,&allowed)) best=std::max(best,rank[i]);
  if(!best) return m;
  for(int i=0;i<CPU_SETSIZE;++i) if(CPU_ISSET(i,&allowed)&&rank[i]==best)
    best_freq=std::max(best_freq,t.frequency[i]);
  const long threshold=use_capacity?best*6/10:best*4/5;
  for(int i=0;i<CPU_SETSIZE;++i) if(CPU_ISSET(i,&allowed)) {
    if(rank[i] && rank[i]>=threshold) CPU_SET(i,&m.fast);
    if(rank[i]==best && (!best_freq || t.frequency[i]==best_freq)) CPU_SET(i,&m.prime);
  }
  m.secondary=m.fast;
  if(CPU_COUNT(&m.prime)==1) {
    for(int i=0;i<CPU_SETSIZE;++i) if(CPU_ISSET(i,&m.prime)) CPU_CLR(i,&m.secondary);
  }
  return m;
}
struct Result {
  bool attempted=false, verified=false;
  int status=0, error=0, count=0, cpu=-1;
  long max_khz=0;
};
inline Result ApplyMask(const cpu_set_t& wanted,long max_khz) {
  Result r; r.max_khz=max_khz;
  long selected_khz=0;
  for(int i=0;i<CPU_SETSIZE;++i) if(CPU_ISSET(i,&wanted))
    selected_khz=std::max(selected_khz,Cpus().frequency[i]);
  if(selected_khz) r.max_khz=selected_khz;
  if(!CPU_COUNT(&wanted)) return r;
  cpu_set_t actual{};
  if(sched_getaffinity(0,sizeof(actual),&actual)!=0) return r;
  r.attempted=true;
  if(!CPU_EQUAL(&actual,&wanted)) {
    r.status=sched_setaffinity(0,sizeof(wanted),&wanted);
    if(r.status) r.error=errno;
  }
  CPU_ZERO(&actual);
  if(sched_getaffinity(0,sizeof(actual),&actual)==0) {
    r.verified=CPU_EQUAL(&actual,&wanted);
    r.count=CPU_COUNT(&actual);
  }
  r.cpu=sched_getcpu();
  return r;
}
inline Result Command(bool prime) {
  cpu_set_t allowed{};
  if(sched_getaffinity(0,sizeof(allowed),&allowed)!=0) return {};
  // A previously narrowed thread may be on the wrong singleton. The process
  // leader's current mask is a candidate, not an entitlement; the kernel
  // still applies the target thread's cpuset.
  cpu_set_t leader{};
  if(sched_getaffinity(getpid(),sizeof(leader),&leader)==0 && CPU_COUNT(&leader)>CPU_COUNT(&allowed))
    allowed=leader;
  const Masks m=Select(allowed);
  return ApplyMask(prime?m.prime:(CPU_COUNT(&m.secondary)>=2?m.secondary:m.fast),m.max_khz);
}
inline Result Aux(bool inherited_worker=false) {
  cpu_set_t allowed{};
  if(sched_getaffinity(0,sizeof(allowed),&allowed)!=0) return {};
  if(inherited_worker) {
    cpu_set_t leader{};
    if(sched_getaffinity(getpid(),sizeof(leader),&leader)==0 && CPU_COUNT(&leader)>CPU_COUNT(&allowed))
      allowed=leader;
  }
  const Masks m=Select(allowed);
  const cpu_set_t wanted=(Flag("RECVX_MOBILE_PRIME")&&CPU_COUNT(&m.secondary)>=2)
                           ?m.secondary:m.fast;
  if(CPU_COUNT(&wanted)<2) return {};
  return ApplyMask(wanted,m.max_khz);
}
inline Result Background() {
  cpu_set_t allowed{};
  if(sched_getaffinity(0,sizeof(allowed),&allowed)!=0) return {};
  cpu_set_t leader{};
  if(sched_getaffinity(getpid(),sizeof(leader),&leader)==0 && CPU_COUNT(&leader)>CPU_COUNT(&allowed))
    allowed=leader;
  const Masks m=Select(allowed);
  if(!CPU_COUNT(&m.fast)) return {};
  cpu_set_t wanted=allowed;
  for(int i=0;i<CPU_SETSIZE;++i) if(CPU_ISSET(i,&m.fast)) CPU_CLR(i,&wanted);
  if(!CPU_COUNT(&wanted)) wanted=m.secondary;
  if(!CPU_COUNT(&wanted)) return {};
  return ApplyMask(wanted,m.max_khz);
}
}
#endif
""")

# Replace the old topology computation, including misleading success status.
p="src/graphics/command_processor.cpp"
once(p,"#include <sched.h>\n#endif","#include <sched.h>\n#include <rex/recvx_mobile_roles.h>\n#endif")
file=sdk/p
s=file.read_text()
new=r"""void RecvXPreferFastCluster() {
  const bool prime = RecvXMobileFlag("RECVX_MOBILE_PRIME");
  if (!prime && !RecvXMobileFlag("RECVX_MOBILE_AFFINITY")) return;
  const auto r = recvx_mobile::Command(prime);
  static thread_local int prev_count=-1, prev_status=-2;
  static thread_local bool prev_verified=false;
  static thread_local auto next_log=std::chrono::steady_clock::time_point{};
  const auto now=std::chrono::steady_clock::now();
  if (r.count!=prev_count || r.status!=prev_status || r.verified!=prev_verified || now>=next_log) {
    REXGPU_INFO("RECVX PERF: mobile_affinity_verified={} allowed_count={} running_cpu={} attempted={}",
                r.verified, r.count, r.cpu, r.attempted);
    REXGPU_INFO("RECVX PERF: mobile_affinity status={} errno={} target_khz={} prime={}",
                r.status, r.error, r.max_khz, prime);
    prev_count=r.count; prev_status=r.status; prev_verified=r.verified;
    next_log=now+std::chrono::seconds(60);
  }
}"""
if new not in s:
    start=s.index("void RecvXPreferFastCluster() {")
    end=s.index("\n}  // namespace\n#endif\nvoid CommandProcessor::WorkerThreadMain()",start)
    if "sched_setaffinity" not in s[start:end]: raise SystemExit("Old affinity body missing")
    file.write_text(s[:start]+new+s[end:])
once(p,"""      cpu_set_t actual;
      CPU_ZERO(&actual);
      if (sched_getaffinity(0, sizeof(actual), &actual) == 0 &&
          RecvXMobileFlag("RECVX_MOBILE_PRIME") && CPU_COUNT(&actual) > 1)
        RecvXPreferFastCluster();""","""      if (RecvXMobileFlag("RECVX_MOBILE_PRIME") ||
          RecvXMobileFlag("RECVX_MOBILE_AFFINITY"))
        RecvXPreferFastCluster();""")

p="include/rex/graphics/vulkan/command_processor.h"
once(p,"#include <pthread.h>","#include <pthread.h>\n#include <rex/recvx_mobile_roles.h>")
once(p,"""      cpu_set_t allowed;
      CPU_ZERO(&allowed);
      if (sched_getaffinity(getpid(), sizeof(allowed), &allowed) == 0 &&
          CPU_COUNT(&allowed) > 1) {
        int inherited = sched_getcpu();
        if (inherited >= 0 && inherited < CPU_SETSIZE) CPU_CLR(inherited, &allowed);
        if (CPU_COUNT(&allowed)) sched_setaffinity(0, sizeof(allowed), &allowed);
      }""","""      if (recvx_mobile::Flag("RECVX_MOBILE_ROLE_SCHED")) {
        const auto r = recvx_mobile::Aux(true);
        REXGPU_INFO("RECVX PERF: mobile_role=record verified={} status={} errno={} allowed_count={} cpu={}",
                    r.verified,r.status,r.error,r.count,r.cpu);
      } else {
        cpu_set_t allowed;
        CPU_ZERO(&allowed);
        if (sched_getaffinity(getpid(), sizeof(allowed), &allowed) == 0 &&
            CPU_COUNT(&allowed) > 1) {
          int inherited = sched_getcpu();
          if (inherited >= 0 && inherited < CPU_SETSIZE) CPU_CLR(inherited, &allowed);
          if (CPU_COUNT(&allowed)) sched_setaffinity(0, sizeof(allowed), &allowed);
        }
      }""")
p="src/system/xthread.cpp"
once(p,"#include <cstring>","#include <cstring>\n#include <rex/recvx_mobile_roles.h>")
once(p,"void XThread::Execute() {","""void XThread::Execute() {
#if defined(__ANDROID__)
  if (main_thread_ && recvx_mobile::Flag("RECVX_MOBILE_ROLE_SCHED")) {
    const auto r = recvx_mobile::Aux();
    REXSYS_INFO("RECVX PERF: mobile_role=guest_main verified={} status={} errno={} allowed_count={} cpu={}",
                r.verified,r.status,r.error,r.count,r.cpu);
  }
#endif""")
p="src/ui/windowed_app_context_sdl.cpp"
once(p,"#include <cstdlib>","#include <cstdlib>\n#include <rex/recvx_mobile_roles.h>")
once(p,"int SDLWindowedAppContext::RunMainMessageLoop() {","""int SDLWindowedAppContext::RunMainMessageLoop() {
#if defined(__ANDROID__)
  if (recvx_mobile::Flag("RECVX_MOBILE_ROLE_SCHED")) {
    const auto r = recvx_mobile::Aux();
    REXLOG_INFO("RECVX PERF: mobile_role=present verified={} status={} errno={} allowed_count={} cpu={}",
                r.verified,r.status,r.error,r.count,r.cpu);
  }
#endif""")

# Driver cache snapshot: keep all Vulkan accesses on the owning path.
# Only a copied blob and its destination are handed to the disk worker.
p="include/rex/graphics/vulkan/pipeline_cache.h"
once(p,"  void RecvXSaveDriverCache();","""  std::future<void> recvx_cache_writer_;
  void RecvXWaitDriverCacheWriter();
  void RecvXSaveDriverCache(bool final_save = false);""")
file=sdk/p
s=file.read_text()
if "#include <future>" not in s:
    if "#pragma once" not in s: raise SystemExit("Missing pipeline header pragma")
    file.write_text(s.replace("#pragma once","#pragma once\n#include <future>",1))
p="src/graphics/vulkan/pipeline_cache.cpp"
once(p,"#include <cstring>","#include <cstring>\n#include <rex/recvx_mobile_roles.h>")
once(p,"void VulkanPipelineCache::RecvXSaveDriverCache() {","""void VulkanPipelineCache::RecvXWaitDriverCacheWriter() {
  if (!recvx_cache_writer_.valid()) return;
  try { recvx_cache_writer_.get(); }
  catch (...) { REXGPU_WARN("RECVX PERF: native cache disk worker failed"); }
}
void VulkanPipelineCache::RecvXSaveDriverCache(bool final_save) {
  if (recvx_cache_writer_.valid()) {
    if (!final_save && recvx_cache_writer_.wait_for(std::chrono::seconds(0)) !=
                         std::future_status::ready) return;
    RecvXWaitDriverCacheWriter();
  }""")
once(p,"""  auto temp = recvx_driver_cache_path_;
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
  }""","""  const auto path = recvx_driver_cache_path_;
  auto write = [path, blob=std::move(blob), size, final_save]() {
    if (!final_save && recvx_mobile::Flag("RECVX_MOBILE_ROLE_SCHED"))
      (void)recvx_mobile::Background();
    auto temp=path;
    temp += ".tmp";
    std::ofstream out(temp, std::ios::binary | std::ios::trunc);
    out.write(reinterpret_cast<const char*>(blob.data()), std::streamsize(size));
    out.close();
    std::error_code ec;
    if (out) std::filesystem::rename(temp,path,ec);
    if (!out || ec) {
      std::filesystem::remove(temp,ec);
      REXGPU_WARN("RECVX PERF: native pipeline cache save failed");
    } else {
      REXGPU_INFO("RECVX PERF: native_pipeline_cache_saved_bytes={} background={}",size,!final_save);
    }
  };
  if (final_save) {
    write();
  } else {
    try { recvx_cache_writer_=std::async(std::launch::async,std::move(write)); }
    catch (...) { REXGPU_WARN("RECVX PERF: native cache disk worker launch failed"); }
  }""")
once(p,"""  if (recvx_driver_cache_) {
    RecvXSaveDriverCache();
    const auto* vd = command_processor_.GetVulkanDevice();""","""  if (recvx_driver_cache_) {
    RecvXSaveDriverCache(true);
    RecvXWaitDriverCacheWriter();
    const auto* vd = command_processor_.GetVulkanDevice();""")
print("RECVX unified runtime: resilient pread, alias analysis, role scheduling, async cache disk writer")
