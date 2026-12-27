#pragma once

#include <algorithm>
#include <array>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <type_traits>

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
  static constexpr unsigned kCapacity = 32;
  std::array<Entry, kCapacity> entries_{};
  // Each bit names one of the 32 live slots. Colliding keys share a mask
  // and never evict each other early. Every slot remains fully usable.
  std::array<std::uint32_t, kBuckets> masks_{};
  std::array<std::uint8_t, kCapacity> buckets_{};
  unsigned used_ = 0, next_ = 0, last_ = 0;

  template <class Buffer>
  static std::uint64_t BufferKey(Buffer value) {
    if constexpr (std::is_pointer_v<Buffer>) {
      return reinterpret_cast<std::uintptr_t>(value);
    } else {
      return static_cast<std::uint64_t>(value);
    }
  }

  static unsigned Bucket(const Info* src) {
    std::uint64_t key = 0;
    for (std::size_t i = 0; i < Count; ++i) {
      const auto& v = src[i];
      const auto buffer = BufferKey(v.buffer);
      key = key * 131 + buffer + v.offset * 17 + v.range;
    }
    return unsigned(((key ^ (key >> 33)) * UINT64_C(0x9e3779b97f4a7c15)) >> 60);
  }

  bool Match(unsigned slot, const Info* src) const {
    const auto& key = entries_[slot].infos;
    // The ARM64 Vulkan binding tuple has no padding. Use a fixed-size
    // comparison there and a field-by-field check on other layouts.
    if constexpr (std::has_unique_object_representations_v<Info>) {
      return std::memcmp(key.data(), src, sizeof(Info) * Count) == 0;
    }
    for (std::size_t i = 0; i < Count; ++i) {
      if (key[i].buffer != src[i].buffer || key[i].offset != src[i].offset ||
          key[i].range != src[i].range) return false;
    }
    return true;
  }

 public:
  void Clear() {
    masks_.fill(0);
    used_ = next_ = last_ = 0;
  }

  Handle Find(const Info* src) {
    if (!used_) return {};
    if (Match(last_, src)) return entries_[last_].handle;
    // A single page or a small repeating set is usual with dynamic offsets.
    if (used_ <= 4) {
      for (unsigned slot = 0; slot < used_; ++slot) {
        if (slot != last_ && Match(slot, src)) {
          last_ = slot;
          return entries_[slot].handle;
        }
      }
      return {};
    }
    auto mask = masks_[Bucket(src)] & ~(UINT32_C(1) << last_);
    while (mask) {
      const auto slot = static_cast<unsigned>(__builtin_ctz(mask));
      if (Match(slot, src)) {
        last_ = slot;
        return entries_[slot].handle;
      }
      mask &= mask - 1;
    }
    return {};
  }

  // Only inserted on a lookup miss after a successful descriptor write.
  void Insert(const Info* src, Handle handle) {
    const unsigned slot = next_;
    const auto bit = UINT32_C(1) << slot;
    if (used_ == kCapacity) {
      masks_[buckets_[slot]] &= ~bit;
    } else {
      ++used_;
    }
    const unsigned b = Bucket(src);
    buckets_[slot] = static_cast<std::uint8_t>(b);
    masks_[b] |= bit;
    std::copy_n(src, Count, entries_[slot].infos.begin());
    entries_[slot].handle = handle;
    last_ = slot;
    next_ = (slot + 1) % kCapacity;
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
