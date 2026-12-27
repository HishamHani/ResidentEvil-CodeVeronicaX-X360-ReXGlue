#include "../android/runtime/frame_budget.h"
#include <cassert>
#include <deque>
#include <random>

namespace {
struct Info { std::uint64_t buffer, offset, range; };
using Key = std::array<Info, 5>;
using Cache = recvx_mobile::DescriptorTable<Info, unsigned, 5>;
void descriptors() {
  Cache table;
  Key key{};
  assert(table.Find(key.data()) == 0);
  table.Insert(key.data(), 7);
  for (auto& i : key) {
    for (auto* field : {&i.buffer, &i.offset, &i.range}) {
      *field = UINT64_C(1) << 42;
      assert(!table.Find(key.data()));
      *field = 0;
      assert(table.Find(key.data()) == 7);
    }
  }
  table.Clear();
  assert(!table.Find(key.data()));
  // All slots must remain available even when offset*17 + range is
  // constant. Exercise the top mask bit, then FIFO eviction and reset.
  std::array<Key, 33> colliding{};
  for (unsigned n = 0; n < colliding.size(); ++n) {
    colliding[n][3] = {123, n * 256, 262144 - n * 256 * 17};
    assert(!table.Find(colliding[n].data()));
    table.Insert(colliding[n].data(), n + 1);
    for (unsigned i = n >= 32 ? 1 : 0; i <= n; ++i)
      assert(table.Find(colliding[i].data()) == i + 1);
  }
  assert(!table.Find(colliding[0].data()));
  table.Clear();
  for (auto& entry : colliding) assert(!table.Find(entry.data()));

  // Randomized reuse, eviction and new submissions. A hit may never point
  // at the data for a different binding or a retired descriptor.
  std::mt19937 rand(1337);
  std::array<Key, 80> keys{};
  for (unsigned i = 0; i < keys.size(); ++i)
    for (auto& v : keys[i]) v = {rand() % 3, 256 * (rand() % 16), rand() % 7};
  for (unsigned epoch = 1; epoch <= 100; ++epoch) {
    table.Clear();
    std::deque<unsigned> fifo;
    for (unsigned j = 0; j < 1000; ++j) {
      const unsigned id = rand() % keys.size();
      const auto* src = keys[id].data();
      const unsigned expected = epoch * 100 + id;
      unsigned hit = table.Find(src);
      const bool resident = std::find(fifo.begin(), fifo.end(), id) != fifo.end();
      assert(hit == (resident ? expected : 0));
      if (!hit) {
        table.Insert(src, expected);
        if (fifo.size() == 32) fifo.pop_front();
        fifo.push_back(id);
      }
      assert(table.Find(src) == expected);
    }
  }
  struct PtrInfo { const int* buffer; std::uint64_t offset, range; };
  recvx_mobile::DescriptorTable<PtrInfo, const int*, 1> pointer_table;
  int backing = 42;
  PtrInfo b{&backing, 0, 16};
  pointer_table.Insert(&b, &backing);
  assert(pointer_table.Find(&b) == &backing);
  pointer_table.Clear();
  assert(!pointer_table.Find(&b));
}

void recording() {
  recvx_mobile::StreamBudget budget;
  constexpr auto block = 65536 / sizeof(std::uintmax_t);
  assert(!budget.Ready(128, 2 * block - 1, 0));
  assert(!budget.Ready(128, block, 2 * block));
  assert(!budget.Ready(127, 8 * block, 0));
  assert(budget.Ready(128, 2 * block, 0));
  budget.Finish(3600, 44, 6, 0.1, false);
  assert(budget.ChunkKiB() == 64);
  assert(budget.Ready(144, 2 * block, block));
  assert(!budget.Ready(145, 3 * block, block));
  budget.Finish(3600, 44, 6, 4, false);
  budget.Finish(3600, 45, 7, 4, false);
  for (unsigned i = 0; i < 12; ++i) {
    assert(!budget.Ready(1024, block * 4, 0));
    budget.Finish(3600, 44, 0, 0, false);
  }
  assert(budget.Ready(1024, block, 0));
  budget.Finish(10, 33, 0, 0, true);
  for (unsigned i = 0; i < 60; ++i) {
    assert(!budget.ChunkKiB());
    budget.Finish(10, 33, 0, 0, false);
  }
  assert(budget.ChunkKiB() == 128);
}

void timing() {
  recvx_mobile::FrameWindow w;
  assert(w.P95() == 0);
  for (int i = 100; i > 0; --i) w.Add(i);
  assert(w.P95() == 95 && w.over_40 == 60 && w.over_50 == 50);
  w.Reset();
  for (int i = 0; i < 520; ++i) w.Add(33.33);
  assert(w.used == 512 && w.excess == 8 && w.over_40 == 0 && w.P95() == 33.33);
  w.Reset();
  w.Add(501);
  assert(w.used == 1 && w.P95() == 501 && w.over_50 == 1);
}
}
int main() { descriptors(); recording(); timing(); }
