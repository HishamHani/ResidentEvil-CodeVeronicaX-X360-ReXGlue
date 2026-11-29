// Touch input uses SDL's virtual gamepad. Physical pads continue through SDL3.
#include "touch_gamepad.h"
#include <SDL3/SDL.h>
#include <jni.h>
#include <android/log.h>
#include <algorithm>
#include <cmath>
#include <mutex>

namespace {
std::mutex pad_lock;
SDL_JoystickID pad_id = 0;
SDL_Joystick* pad = nullptr;
Sint16 Axis(float f) {
    if (!std::isfinite(f)) return 0;
    return static_cast<Sint16>(std::clamp(f, -1.f, 1.f) * 32767.f);
}
Sint16 Trigger(int n) {
    return static_cast<Sint16>(std::clamp(n, 0, 255) * 257 - 32768);
}
void Apply(int bits, int lt, int rt, float lx, float ly, float rx, float ry) {
    if (!pad) return;
    for (int b = 0; b < 15; ++b)
        SDL_SetJoystickVirtualButton(pad, b, (bits & (1 << b)) != 0);
    const Sint16 axes[] = {Axis(lx), Axis(ly), Axis(rx), Axis(ry), Trigger(lt), Trigger(rt)};
    for (int a = 0; a < 6; ++a) SDL_SetJoystickVirtualAxis(pad, a, axes[a]);
}
}

namespace recvx {
void StartTouchGamepad() {
    std::lock_guard lock(pad_lock);
    if (pad || !SDL_WasInit(SDL_INIT_GAMEPAD)) return;
    SDL_VirtualJoystickDesc d{};
    SDL_INIT_INTERFACE(&d);
    d.type = SDL_JOYSTICK_TYPE_GAMEPAD;
    d.name = "RECVX Touch Controller";
    d.naxes = 6;
    d.nbuttons = 15;
    d.axis_mask = (1u << 6) - 1;
    d.button_mask = (1u << 15) - 1;
    pad_id = SDL_AttachVirtualJoystick(&d);
    if (pad_id) pad = SDL_OpenJoystick(pad_id);
    if (!pad) {
        __android_log_print(ANDROID_LOG_ERROR, "RECVX", "Virtual pad: %s", SDL_GetError());
        if (pad_id) SDL_DetachVirtualJoystick(pad_id);
        pad_id = 0;
    } else {
        Apply(0, 0, 0, 0, 0, 0, 0);
    }
}
void StopTouchGamepad() {
    std::lock_guard lock(pad_lock);
    if (pad) SDL_CloseJoystick(pad);
    pad = nullptr;
    if (pad_id) SDL_DetachVirtualJoystick(pad_id);
    pad_id = 0;
}
}
extern "C" JNIEXPORT void JNICALL
Java_com_recvx_android_GameActivity_nativeTouchState(JNIEnv*, jclass, jint buttons,
    jint lt, jint rt, jfloat lx, jfloat ly, jfloat rx, jfloat ry) {
    std::lock_guard lock(pad_lock);
    Apply(buttons, lt, rt, lx, ly, rx, ry);
}
