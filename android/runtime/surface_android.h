#pragma once
// Android implementation of ReXGlue's existing AndroidNativeWindow surface type.
#include <android/native_window.h>
#include <rex/ui/surface.h>

namespace rex::ui {

class AndroidNativeWindowSurface final : public Surface {
 public:
  explicit AndroidNativeWindowSurface(ANativeWindow* window) : window_(window) {
    if (window_) ANativeWindow_acquire(window_);
  }
  ~AndroidNativeWindowSurface() override {
    if (window_) ANativeWindow_release(window_);
  }
  TypeIndex GetType() const override { return kTypeIndex_AndroidNativeWindow; }
  ANativeWindow* window() const { return window_; }

 protected:
  bool GetSizeImpl(uint32_t& width_out, uint32_t& height_out) const override {
    width_out = height_out = 0;
    if (!window_) return false;
    const int32_t width = ANativeWindow_getWidth(window_);
    const int32_t height = ANativeWindow_getHeight(window_);
    if (width <= 0 || height <= 0) return false;
    width_out = static_cast<uint32_t>(width);
    height_out = static_cast<uint32_t>(height);
    return true;
  }

 private:
  ANativeWindow* const window_;
};

}  // namespace rex::ui
