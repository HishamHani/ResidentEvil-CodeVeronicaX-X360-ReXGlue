cmake_minimum_required(VERSION 3.25)
project(recvx_android_runtime LANGUAGES C CXX ASM)
if(NOT ANDROID OR NOT ANDROID_ABI STREQUAL "arm64-v8a")
    message(FATAL_ERROR "Android ARM64 NDK required")
endif()
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
get_filename_component(ROOT "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
set(REXGLUE_BUILD_TESTS OFF CACHE BOOL "" FORCE)
set(REXGLUE_ENABLE_TRACY OFF CACHE BOOL "" FORCE)
set(REXGLUE_ENABLE_PERF_COUNTERS OFF CACHE BOOL "" FORCE)
set(REXGLUE_ENABLE_FIDELITYFX OFF CACHE BOOL "" FORCE)
set(REXGLUE_USE_VULKAN ON CACHE BOOL "" FORCE)
set(REXGLUE_USE_D3D12 OFF CACHE BOOL "" FORCE)
add_subdirectory("${ROOT}/.deps/rexglue-sdk" rexglue-sdk)
target_sources(rexcore PRIVATE
    "${CMAKE_CURRENT_LIST_DIR}/fiber_switch.S"
    "${CMAKE_CURRENT_LIST_DIR}/filesystem_android.cpp")
target_link_libraries(rexcore PRIVATE SDL3::SDL3)
target_link_libraries(rexruntime PRIVATE android log dl)
target_link_options(rexruntime PRIVATE -Wl,--no-undefined)
target_link_options(rexgpu-xenos PRIVATE -Wl,--no-undefined)
target_link_libraries(rexgpu-xenos PRIVATE dl)

# Optional exact-title game library. No game data is bundled.
option(RECVX_BUILD_GAME "Link the generated game into an Android SDL application" OFF)
if(RECVX_BUILD_GAME)
    add_subdirectory("${ROOT}/android/guest" "${CMAKE_CURRENT_BINARY_DIR}/guest")
    add_library(recvx SHARED
        "${CMAKE_CURRENT_LIST_DIR}/android_main.cpp"
        "${CMAKE_CURRENT_LIST_DIR}/touch_gamepad.cpp"
        "${ROOT}/src/main.cpp"
        "${ROOT}/.deps/rexglue-sdk/src/ui/rex_app.cpp")
    set_target_properties(recvx PROPERTIES
        CXX_STANDARD 23 CXX_STANDARD_REQUIRED ON
        LIBRARY_OUTPUT_DIRECTORY "${CMAKE_BINARY_DIR}/game")
    target_include_directories(recvx PRIVATE
        "${ROOT}" "${ROOT}/src" "${ROOT}/generated/default"
        "${ROOT}/.deps/rexglue-sdk/thirdparty/imgui")
    target_compile_definitions(recvx PRIVATE REXGLUE_BUILD_CONFIG="$<CONFIG>")
    target_compile_options(recvx PRIVATE -O2 -fno-char8_t -fno-strict-aliasing -ffp-contract=off)
    target_link_libraries(recvx PRIVATE
        "$<LINK_LIBRARY:WHOLE_ARCHIVE,recvx_guest>" rexruntime SDL3::SDL3 android log dl)
    target_link_options(recvx PRIVATE -Wl,--no-undefined)
    add_dependencies(recvx rexgpu-xenos)
    add_custom_command(TARGET recvx POST_BUILD
        COMMAND ${CMAKE_COMMAND} -E make_directory "${CMAKE_BINARY_DIR}/jniLibs/arm64-v8a"
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "$<TARGET_FILE:recvx>" "$<TARGET_FILE:rexruntime>"
            "$<TARGET_FILE:rexgpu-xenos>" "$<TARGET_FILE:SDL3::SDL3>"
            "${CMAKE_BINARY_DIR}/jniLibs/arm64-v8a"
        VERBATIM)
endif()

# Optimize across translation units of the GPU plugin only. No guest ABI change.
option(RECVX_GPU_THINLTO "Use ThinLTO for the ARM64 Xenos plugin" ON)
if(RECVX_GPU_THINLTO AND CMAKE_CXX_COMPILER_ID STREQUAL "Clang")
    target_compile_options(rexgpu-xenos PRIVATE -flto=thin)
    target_link_options(rexgpu-xenos PRIVATE -flto=thin -Wl,--thinlto-jobs=2)
endif()

# This target never compiles or stages the title-specific library.
if(NOT RECVX_BUILD_GAME)
    add_custom_target(recvx_mobile_runtime
        COMMAND ${CMAKE_COMMAND} -E make_directory "${CMAKE_BINARY_DIR}/jniLibs/arm64-v8a"
        COMMAND ${CMAKE_COMMAND} -E copy_if_different
            "$<TARGET_FILE:rexruntime>" "$<TARGET_FILE:rexgpu-xenos>" "$<TARGET_FILE:SDL3::SDL3>"
            "${CMAKE_BINARY_DIR}/jniLibs/arm64-v8a"
        DEPENDS rexruntime rexgpu-xenos SDL3::SDL3
        VERBATIM)
endif()
