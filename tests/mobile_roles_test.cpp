// Host test for the Android topology policy; no affinity syscalls are made.
#include "../android/runtime/mobile_roles.h"
#include <cassert>
#include <cstdio>
using namespace recvx_mobile;
int main() {
  cpu_set_t all{};
  for(int i=0;i<8;++i) CPU_SET(i,&all);
  Topology t(false);
  for(int i=0;i<8;++i) {
    t.capacity[i]=i<3?350:(i<7?800:1024);
    t.frequency[i]=i<3?2016000:(i<7?2800000:3014400);
  }
  auto m=Select(all,t);
  assert(CPU_COUNT(&m.prime)==1 && CPU_ISSET(7,&m.prime));
  assert(CPU_COUNT(&m.fast)==5 && CPU_COUNT(&m.secondary)==4);
  assert(!CPU_ISSET(7,&m.secondary) && CPU_ISSET(3,&m.secondary));
  for(int i=0;i<8;++i) t.capacity[i]=0;
  m=Select(all,t);
  assert(CPU_COUNT(&m.prime)==1 && CPU_ISSET(7,&m.prime));
  assert(CPU_COUNT(&m.fast)==5 && CPU_COUNT(&m.secondary)==4);
  cpu_set_t restricted{};
  CPU_SET(0,&restricted); CPU_SET(1,&restricted); CPU_SET(2,&restricted);
  m=Select(restricted,t);
  assert(CPU_EQUAL(&m.prime,&restricted) && CPU_EQUAL(&m.fast,&restricted));
  for(int i=0;i<8;++i) {t.capacity[i]=1024;t.frequency[i]=2000000;}
  m=Select(all,t);
  assert(CPU_EQUAL(&m.prime,&all) && CPU_EQUAL(&m.secondary,&all));
  Topology empty(false);
  m=Select(all,empty);
  assert(CPU_COUNT(&m.fast)==0 && CPU_COUNT(&m.prime)==0);
  cpu_set_t none{};
  m=Select(none,t);
  assert(CPU_COUNT(&m.fast)==0 && CPU_COUNT(&m.prime)==0);
  std::puts("RECVX mobile topology tests passed");
}
