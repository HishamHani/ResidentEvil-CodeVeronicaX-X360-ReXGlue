// Android AArch64 implementation for ReXGlue's cooperative fibers.
#include <rex/thread/fiber.h>
#include <algorithm>
#include <cassert>
#include <cstdlib>
#include <new>

extern "C" void recvx_fiber_swap(void* from, const void* to);

namespace rex::thread {
thread_local Fiber* Fiber::tls_current_ = nullptr;

Fiber* Fiber::ConvertCurrentThread() {
    if (tls_current_) return nullptr;
    auto* f = new (std::nothrow) Fiber();
    if (!f) return nullptr;
    f->is_thread_fiber_ = true;
    tls_current_ = f;
    return f;
}

Fiber* Fiber::Create(size_t stack_size, void (*entry)(void*), void* arg) {
    if (!entry) return nullptr;
    auto* f = new (std::nothrow) Fiber();
    if (!f) return nullptr;
    try {
        f->stack_.resize(std::max<size_t>(stack_size, 64 * 1024));
    } catch (...) {
        delete f;
        return nullptr;
    }
    f->entry_ = entry;
    f->arg_ = arg;
    f->context_.sp = reinterpret_cast<uintptr_t>(f->stack_.data() + f->stack_.size()) & ~uintptr_t(15);
    f->context_.gpr[11] = reinterpret_cast<uintptr_t>(&Fiber::Trampoline);
    asm volatile("mrs %0, fpcr" : "=r"(f->context_.fpcr));
    return f;
}

void Fiber::Trampoline() {
    auto* f = tls_current_;
    f->entry_(f->arg_);
    // A guest fiber entry is not allowed to return without switching back.
    std::abort();
}

void Fiber::SwitchTo(Fiber* target) {
    auto* from = tls_current_;
    if (!from || !target) std::abort();
    if (from == target) return;
    tls_current_ = target;
    recvx_fiber_swap(&from->context_, &target->context_);
}

void Fiber::Destroy() {
    if (is_thread_fiber_) {
        if (tls_current_ != this) std::abort();
        tls_current_ = nullptr;
    } else if (tls_current_ == this) {
        std::abort();
    }
    delete this;
}
}  // namespace rex::thread
