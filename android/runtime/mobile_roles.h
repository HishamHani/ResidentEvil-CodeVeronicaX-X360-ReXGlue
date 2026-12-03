#pragma once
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
  explicit Topology(bool probe=true) {
    if (!probe) return;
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
inline Masks Select(const cpu_set_t& allowed, const Topology& t) {
  Masks m{};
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
inline Masks Select(const cpu_set_t& allowed) { return Select(allowed,Cpus()); }
struct Result {
  bool attempted=false, verified=false;
  int status=0, error=0, count=0, cpu=-1;
  int wanted_count=0, before_count=0, readback_error=0;
  bool changed=false;
  long max_khz=0;
};
inline Result ApplyMask(const cpu_set_t& wanted,long max_khz) {
  Result r; r.max_khz=max_khz;
  long selected_khz=0;
  for(int i=0;i<CPU_SETSIZE;++i) if(CPU_ISSET(i,&wanted))
    selected_khz=std::max(selected_khz,Cpus().frequency[i]);
  if(selected_khz) r.max_khz=selected_khz;
  r.wanted_count=CPU_COUNT(&wanted);
  if(!r.wanted_count) return r;
  cpu_set_t actual{};
  if(sched_getaffinity(0,sizeof(actual),&actual)!=0) { r.readback_error=errno; return r; }
  r.before_count=CPU_COUNT(&actual);
  r.count=r.before_count;
  r.attempted=true;
  if(!CPU_EQUAL(&actual,&wanted)) {
    r.changed=true;
    r.status=sched_setaffinity(0,sizeof(wanted),&wanted);
    if(r.status) r.error=errno;
  }
  CPU_ZERO(&actual);
  if(sched_getaffinity(0,sizeof(actual),&actual)==0) {
    r.verified=CPU_EQUAL(&actual,&wanted);
    r.count=CPU_COUNT(&actual);
  } else {
    r.readback_error=errno;
    r.count=0;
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
  return ApplyMask(prime?m.prime:m.fast,m.max_khz);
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
  if(CPU_COUNT(&wanted)<2) {
    Result r;
    r.wanted_count=CPU_COUNT(&wanted);
    r.count=CPU_COUNT(&allowed);
    r.before_count=r.count;
    r.cpu=sched_getcpu();
    r.max_khz=m.max_khz;
    return r;
  }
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
