cmake_minimum_required(VERSION 3.25)
project(recvx_android_guest LANGUAGES CXX)
if(NOT ANDROID OR NOT ANDROID_ABI STREQUAL "arm64-v8a")
  message(FATAL_ERROR "Android arm64-v8a NDK toolchain required")
endif()
set(CMAKE_CXX_STANDARD 23)
set(CMAKE_CXX_STANDARD_REQUIRED ON)
set(CMAKE_POSITION_INDEPENDENT_CODE ON)
get_filename_component(ROOT "${CMAKE_CURRENT_LIST_DIR}/../.." ABSOLUTE)
set(SDK "${ROOT}/.deps/rexglue-sdk")
set(GEN "${ROOT}/generated/default")
file(GLOB_RECURSE GUEST_SOURCES CONFIGURE_DEPENDS "${GEN}/*.cpp")
list(LENGTH GUEST_SOURCES GUEST_COUNT)
if(GUEST_COUNT LESS 4)
  message(FATAL_ERROR "Expected complete generated source tree")
endif()
message(STATUS "Compiling ${GUEST_COUNT} generated C++ translation units")
add_library(recvx_guest STATIC ${GUEST_SOURCES})
target_include_directories(recvx_guest PRIVATE
  "${ROOT}" "${ROOT}/src" "${GEN}" "${SDK}/include"
  "${SDK}/out/build/linux-amd64/include"
  "${SDK}/thirdparty" "${SDK}/thirdparty/simde" "${SDK}/thirdparty/simde/simde"
  "${SDK}/thirdparty/fmt/include" "${SDK}/thirdparty/spdlog/include"
  "${SDK}/thirdparty/xxHash" "${SDK}/thirdparty/tomlplusplus/include")
target_compile_options(recvx_guest PRIVATE -O2 -g0 -fno-strict-aliasing -ffp-contract=off)
target_compile_definitions(recvx_guest PRIVATE REX_PLATFORM_ANDROID=1)
