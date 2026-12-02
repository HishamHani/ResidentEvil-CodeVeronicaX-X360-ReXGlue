#include <cstdio>
// Entry point invoked by SDLActivity, on the SDL application thread.
#include <SDL3/SDL.h>
#include <SDL3/SDL_system.h>
#include <android/log.h>
#include <rex/cvar.h>
#include <rex/logging.h>
#include <rex/ui/windowed_app.h>
#include <rex/ui/windowed_app_context_sdl.h>
#include <filesystem>
#include <cstdlib>
#include <map>
#include <string>
#include <vector>
#include <algorithm>
#include <utility>
#include <mutex>
#include <dlfcn.h>
#include <jni.h>
#include "touch_gamepad.h"

namespace {
// The pinned libadrenotools function returns void. It does not report whether
// KGSL accepted the request. Do not claim a locked hardware clock.
std::mutex turbo_mutex;
bool turbo_game_live = false;
bool turbo_requested = false;
using SetTurbo = void (*)(bool);
SetTurbo turbo_function = nullptr;
void* turbo_library = nullptr;
int SetTurboLocked(bool enable, bool reassert = false) {
    if (!enable) {
        if (turbo_requested && turbo_function) {
            turbo_function(false);
            turbo_requested = false;
            return 1;
        }
        return 0;
    }
    if (!turbo_game_live) return 0;
    if (turbo_requested && !reassert) return 1;
    if (!turbo_library) turbo_library = dlopen("libadrenotools.so", RTLD_NOW | RTLD_LOCAL);
    if (!turbo_library) return -1;
    if (!turbo_function)
        turbo_function = reinterpret_cast<SetTurbo>(dlsym(turbo_library, "adrenotools_set_turbo"));
    if (!turbo_function) return -1;
    turbo_function(true);
    turbo_requested = true;
    return 1;
}
struct GpuTurboSession {
    GpuTurboSession() {
        std::lock_guard<std::mutex> lock(turbo_mutex);
        turbo_game_live = true;
    }
    ~GpuTurboSession() {
        std::lock_guard<std::mutex> lock(turbo_mutex);
        SetTurboLocked(false);
        turbo_game_live = false;
    }
};
}

extern "C" JNIEXPORT jint JNICALL
Java_com_recvx_android_GameActivity_nativeSetGpuTurbo(JNIEnv*, jclass, jboolean enable, jboolean reassert) {
    std::lock_guard<std::mutex> lock(turbo_mutex);
    return SetTurboLocked(enable == JNI_TRUE, reassert == JNI_TRUE);
}

extern "C" __attribute__((visibility("default"))) int SDL_main(int argc, char** argv) {
    const char* internal = SDL_GetAndroidInternalStoragePath();
    if (!internal || !*internal) {
        __android_log_print(ANDROID_LOG_ERROR, "RECVX", "No app-private storage path");
        return EXIT_FAILURE;
    }
    const auto root = std::filesystem::path(internal);
    auto game = root / "game";
    std::error_code ec;
    std::filesystem::create_directories(root / "logs", ec);
    if (ec) return EXIT_FAILURE;
    GpuTurboSession turbo_session;

    // The launcher will import the complete user-owned game into files/game.
    // Explicit --game_data_root overrides the default for developer tests.
    std::vector<std::string> args{"recvx", "--gpu_plugin=xenos",
        "--game_data_root=" + game.string(), "--user_data_root=" + (root / "user").string(),
        "--cache_root=" + (root / "cache").string(), "--log_file=" + (root / "logs/recvx.log").string()};
    // Consume app-only switches before the SDK command-line parser.
    // Set defaults before starting any native worker threads.
    const std::pair<const char*, const char*> mobile_switches[] = {
        {"--recvx-mobile-hint=", "RECVX_MOBILE_HINT"},
        {"--recvx-mobile-multi-hint=", "RECVX_MOBILE_MULTI_HINT"},
        {"--recvx-mobile-affinity-audit=", "RECVX_MOBILE_AFFINITY_AUDIT"},
        {"--recvx-mobile-idle=", "RECVX_MOBILE_IDLE"},
        {"--recvx-mobile-affinity=", "RECVX_MOBILE_AFFINITY"},
        {"--recvx-mobile-role-sched=", "RECVX_MOBILE_ROLE_SCHED"},
        {"--recvx-mobile-prime=", "RECVX_MOBILE_PRIME"}};
    for (const auto& option : mobile_switches) setenv(option.second, "false", 1);
    std::string driver_dir, driver_name, driver_hooks;
    for (int i = 1; i < argc; ++i) {
        if (!argv[i]) continue;
        std::string argument(argv[i]);
        if (argument.starts_with("--recvx-direct-game=")) {
            auto path = argument.substr(std::string("--recvx-direct-game=").size());
            if (!path.empty()) {
                std::filesystem::path direct(path);
                std::error_code access_error;
                if (!direct.is_absolute() ||
                    !std::filesystem::is_regular_file(direct / "Default.xex", access_error) || access_error ||
                    !std::filesystem::is_directory(direct / "BHCV", access_error) || access_error) {
                    __android_log_print(ANDROID_LOG_ERROR, "RECVX", "Direct game folder unavailable");
                    return EXIT_FAILURE;
                }
                args[2] = "--game_data_root=" + direct.string();
            }
            continue;
        }
        if (argument.starts_with("--recvx-driver-dir=")) { driver_dir = argument.substr(std::string("--recvx-driver-dir=").size()); continue; }
        if (argument.starts_with("--recvx-driver-name=")) { driver_name = argument.substr(std::string("--recvx-driver-name=").size()); continue; }
        if (argument.starts_with("--recvx-driver-hooks=")) { driver_hooks = argument.substr(std::string("--recvx-driver-hooks=").size()); continue; }
        bool consumed = false;
        for (const auto& option : mobile_switches) {
            if (argument.starts_with(option.first)) {
                setenv(option.second, argument.substr(std::string(option.first).size()) == "true" ? "true" : "false", 1);
                consumed = true;
                break;
            }
        }
        if (!consumed) args.emplace_back(std::move(argument));
    }
    __android_log_print(ANDROID_LOG_INFO, "RECVX",
        "Mobile settings: ADPF=%s adaptive_idle=%s affinity=%s prime=%s",
        std::getenv("RECVX_MOBILE_HINT"), std::getenv("RECVX_MOBILE_IDLE"),
        std::getenv("RECVX_MOBILE_AFFINITY"), std::getenv("RECVX_MOBILE_PRIME"));
    unsetenv("RECVX_DRIVER_DIR"); unsetenv("RECVX_DRIVER_NAME"); unsetenv("RECVX_DRIVER_HOOKS");
    // SDL and Java may report different aliases of the same private directory.
    // Compare canonical paths, not strings, and reject paths outside gpu-drivers.
    std::error_code root_ec, dir_ec, lib_ec, hooks_ec;
    auto driver_root = std::filesystem::canonical(root / "gpu-drivers", root_ec);
    auto imported = std::filesystem::canonical(driver_dir, dir_ec);
    auto driver_lib = std::filesystem::canonical(imported / driver_name, lib_ec);
    bool requested = !driver_name.empty() && driver_name != "null";
    bool name_ok = requested && driver_name != "." && driver_name != ".." &&
        std::filesystem::path(driver_name).filename() == driver_name;
    bool path_ok = !root_ec && !dir_ec && imported.parent_path() == driver_root;
    bool library_ok = !lib_ec && driver_lib.parent_path() == imported &&
        std::filesystem::is_regular_file(driver_lib, lib_ec) && !lib_ec;
    bool hooks_ok = !driver_hooks.empty() &&
        std::filesystem::is_regular_file(std::filesystem::path(driver_hooks) / "libadrenotools.so", hooks_ec) && !hooks_ec;
    auto trace_path = (root / "logs" / "driver-loader.log").string();
    setenv("RECVX_DRIVER_TRACE", trace_path.c_str(), 1);
    if (FILE* trace = fopen(trace_path.c_str(), "a")) {
        fprintf(trace, "request=%d name_ok=%d canonical_parent_ok=%d library_ok=%d hooks_ok=%d\n",
                int(requested), int(name_ok), int(path_ok), int(library_ok), int(hooks_ok));
        fclose(trace);
    }
    if (requested && name_ok && path_ok && library_ok && hooks_ok) {
        auto dir = imported.string() + "/";
        setenv("RECVX_DRIVER_DIR", dir.c_str(), 1);
        setenv("RECVX_DRIVER_NAME", driver_name.c_str(), 1);
        auto hooks = driver_hooks.back() == '/' ? driver_hooks : driver_hooks + "/";
        setenv("RECVX_DRIVER_HOOKS", hooks.c_str(), 1);
        // Keep system and each installed driver shader caches isolated.
        args[4] = "--cache_root=" + (root / "cache-drivers" / imported.filename()).string();
    }
    // Same app-private driver-specific root as game pipeline storage.
    setenv("RECVX_RT_CACHE_ROOT", args[4].substr(std::string("--cache_root=").size()).c_str(), 1);
    std::vector<char*> ptrs;
    for (auto& arg : args) ptrs.push_back(arg.data());
    ptrs.push_back(nullptr);
    auto remaining = rex::cvar::Init(static_cast<int>(args.size()), ptrs.data());
    rex::cvar::ApplyEnvironment();
    rex::InitLoggingEarly();

    rex::ui::SDLWindowedAppContext context;
    if (!context.Initialize()) return EXIT_FAILURE;
    auto creator = rex::ui::WindowedApp::GetCreator("recvx");
    if (!creator) {
        __android_log_print(ANDROID_LOG_ERROR, "RECVX", "Game registration missing");
        return EXIT_FAILURE;
    }
    auto app = creator(context);
    std::map<std::string, std::string> parsed;
    const auto& options = app->GetPositionalOptions();
    for (size_t i = 0; i < std::min(options.size(), remaining.size()); ++i)
        parsed[options[i]] = remaining[i];
    app->SetParsedArguments(std::move(parsed));
    bool initialized = app->OnInitialize();
    if (initialized) recvx::StartTouchGamepad();
    int result = initialized ? context.RunMainMessageLoop() : EXIT_FAILURE;
    recvx::StopTouchGamepad();
    app->InvokeOnDestroy();
    return result;
}
