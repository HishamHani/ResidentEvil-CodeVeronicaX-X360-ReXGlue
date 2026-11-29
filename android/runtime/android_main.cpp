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
#include "touch_gamepad.h"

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

    // The launcher will import the complete user-owned game into files/game.
    // Explicit --game_data_root overrides the default for developer tests.
    std::vector<std::string> args{"recvx", "--gpu_plugin=xenos",
        "--game_data_root=" + game.string(), "--user_data_root=" + (root / "user").string(),
        "--cache_root=" + (root / "cache").string(), "--log_file=" + (root / "logs/recvx.log").string()};
    // Consume app-only switches before the SDK command-line parser.
    // Set defaults before starting any native worker threads.
    const std::pair<const char*, const char*> mobile_switches[] = {
        {"--recvx-mobile-hint=", "RECVX_MOBILE_HINT"},
        {"--recvx-mobile-idle=", "RECVX_MOBILE_IDLE"},
        {"--recvx-mobile-affinity=", "RECVX_MOBILE_AFFINITY"}};
    for (const auto& option : mobile_switches) setenv(option.second, "false", 1);
    for (int i = 1; i < argc; ++i) {
        if (!argv[i]) continue;
        std::string argument(argv[i]);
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
        "Mobile settings: ADPF=%s adaptive_idle=%s affinity=%s",
        std::getenv("RECVX_MOBILE_HINT"), std::getenv("RECVX_MOBILE_IDLE"),
        std::getenv("RECVX_MOBILE_AFFINITY"));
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
