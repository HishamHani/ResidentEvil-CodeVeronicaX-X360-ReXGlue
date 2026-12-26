#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <functional>

namespace recvx_mobile {

// Borrowed handles, valid only for the current submission. Hashing chooses
// candidates. Matching always uses the complete Vulkan binding tuple.
template <class Info, class Handle, std::size_t Count>
class DescriptorTable {
  static_assert(Count > 0);
  struct Entry {
    std::array<Info, Count> infos{};
    Handle handle{};
  };
  static constexpr std::size_t kBuckets = 16;
  std::array<Entry, 2 * kBuckets> entries_{};
  std::uint32_t valid_ = 0;
  std::uint16_t victim_ = 0;
  unsigned last_ = 0;

  static unsigned Bucket(const Info* src) {
    std::uint64_t key = 0;
    for (std::size_t i = 0; i < Count; ++i) {
      const auto& v = src[i];
      const auto buffer = std::hash<decltype(v.buffer)>{}(v.buffer);
      key = key * 131 + buffer + v.offset * 17 + v.range;
    }
    return unsigned(((key ^ (key >> 33)) * UINT64_C(0x9e3779b97f4a7c15)) >> 60);
  }

  bool Match(unsigned slot, const Info* src) const {
    if (!(valid_ & (UINT32_C(1) << slot))) return false;
    const auto& key = entries_[slot].infos;
    for (std::size_t i = 0; i < Count; ++i) {
      if (key[i].buffer != src[i].buffer || key[i].offset != src[i].offset ||
          key[i].range != src[i].range) return false;
    }
    return true;
  }

 public:
  void Clear() { valid_ = victim_ = last_ = 0; }

  Handle Find(const Info* src) {
    if (!valid_) return {};
    if (Match(last_, src)) return entries_[last_].handle;
    const unsigned first = 2 * Bucket(src);
    for (unsigned slot = first; slot < first + 2; ++slot) {
      if (slot != last_ && Match(slot, src)) {
        last_ = slot;
        return entries_[slot].handle;
      }
    }
    return {};
  }

  // Only inserted on a lookup miss after a successful descriptor write.
  void Insert(const Info* src, Handle handle) {
    const unsigned b = Bucket(src);
    last_ = 2 * b + ((victim_ >> b) & 1u);
    victim_ ^= std::uint16_t(1u << b);
    std::copy_n(src, Count, entries_[last_].infos.begin());
    entries_[last_].handle = handle;
    valid_ |= UINT32_C(1) << last_;
  }
};

// Advance only at a guest swap. This policy affects work distribution, never
// the guest clock, command order, render resolution or presentation count.
class StreamBudget {
  unsigned cooldown_ = 0;
  unsigned stalls_ = 0;
  unsigned chunk_kib_ = 128;

 public:
  unsigned ChunkKiB() const { return cooldown_ ? 0 : chunk_kib_; }

  bool Ready(std::uint32_t draws, std::size_t total, std::size_t offset) const {
    // Poll a busy worker only occasionally. The unsent tail is always replayed.
    return !cooldown_ && draws >= 128 && !(draws & 15u) && total >= offset &&
           (total - offset) >= (chunk_kib_ * 1024u / sizeof(std::uintmax_t));
  }

  void Finish(std::uint64_t draws, double interval_ms, double worker_ms, double wait_ms,
              bool failed) {
    if (failed) {
      cooldown_ = 60;
      stalls_ = 0;
    } else if (cooldown_) {
      --cooldown_;
    } else if (wait_ms > 2.0 && wait_ms * 2 > worker_ms) {
      if (++stalls_ >= 2) {
        cooldown_ = 12;
        stalls_ = 0;
      }
    } else {
      stalls_ = 0;
    }
    if (draws < 512 || interval_ms > 250.0) {
      chunk_kib_ = 128;
    } else if (interval_ms >= 34.0 && draws >= 768) {
      chunk_kib_ = 64;
    }
  }
};

// Guest swap intervals, not display refreshes. Keep long intervals in the
// distribution. Do the percentile calculation once per reporting window.
struct FrameWindow {
  std::array<double, 512> ms{};
  std::size_t used = 0;
  std::uint32_t over_40 = 0;
  std::uint32_t over_50 = 0;
  std::uint32_t excess = 0;
  void Add(double elapsed_ms) {
    if (used == ms.size()) { ++excess; return; }
    ms[used++] = elapsed_ms;
    over_40 += elapsed_ms > 40.;
    over_50 += elapsed_ms > 50.;
  }
  double P95() {
    if (!used) return 0;
    const auto index = (95 * used + 99) / 100 - 1;
    std::nth_element(ms.begin(), ms.begin() + index, ms.begin() + used);
    return ms[index];
  }
  void Reset() { used = over_40 = over_50 = excess = 0; }
};

}  // namespace recvx_mobile
