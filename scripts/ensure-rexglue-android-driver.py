#!/usr/bin/env python3
"""App-private custom Vulkan driver loader, independent ReXGlue integration."""
from pathlib import Path
import sys
sdk=Path(sys.argv[1])
def once(rel,old,new):
    p=sdk/rel
    s=p.read_text()
    if new in s: return
    if s.count(old)!=1: raise SystemExit(f"Unexpected driver anchor: {rel}: {old!r}")
    p.write_text(s.replace(old,new,1))
p="src/ui/vulkan/vulkan_instance.cpp"
once(p,"#include <rex/ui/vulkan/presenter.h>", """#include <rex/ui/vulkan/presenter.h>
#if REX_PLATFORM_ANDROID
#include <cstdlib>
#include <dlfcn.h>
#include <android/api-level.h>
#endif""")
once(p,"""#else
  loader_loaded = vulkan_instance->loader_.Load(platform::lib_names::kVulkanLoader);""","""#else
#if REX_PLATFORM_ANDROID
  // Keep the namespace and hooks alive for the lifetime of this game process.
  // Never alter Android's global driver. Load only the explicit app-private ZIP.
  void* custom_loader = nullptr;
  const char* driver_dir = std::getenv("RECVX_DRIVER_DIR");
  const char* driver_name = std::getenv("RECVX_DRIVER_NAME");
  const char* hook_dir = std::getenv("RECVX_DRIVER_HOOKS");
  if (driver_dir && driver_name && hook_dir && android_get_device_api_level() >= 29) {
    const std::string tools_path = std::string(hook_dir) + "/libadrenotools.so";
    void* tools = dlopen(tools_path.c_str(), RTLD_NOW | RTLD_LOCAL);
    if (tools) {
      // Signature and flag from libadrenotools's pinned public driver.h.
      using Open = void* (*)(int, int, const char*, const char*, const char*,
                            const char*, const char*, void**);
      auto open = reinterpret_cast<Open>(dlsym(tools, "adrenotools_open_libvulkan"));
      if (open) custom_loader = open(RTLD_NOW, 1, nullptr, hook_dir,
                                    driver_dir, driver_name, nullptr, nullptr);
    }
    if (custom_loader) {
      ifn.vkGetInstanceProcAddr = reinterpret_cast<PFN_vkGetInstanceProcAddr>(
          dlsym(custom_loader, "vkGetInstanceProcAddr"));
      ifn.vkDestroyInstance = reinterpret_cast<PFN_vkDestroyInstance>(
          dlsym(custom_loader, "vkDestroyInstance"));
      loader_loaded = ifn.vkGetInstanceProcAddr && ifn.vkDestroyInstance;
    }
    REXLOG_INFO("RECVX PERF: custom Vulkan loader requested={} symbols_ready={}",
                driver_name, loader_loaded);
    if (!loader_loaded) REXLOG_WARN("RECVX PERF: custom loader failed; using system Vulkan");
  }
  if (!loader_loaded) {
#endif
  loader_loaded = vulkan_instance->loader_.Load(platform::lib_names::kVulkanLoader);
#if REX_PLATFORM_ANDROID
  }
#endif""")
once(p,"""  XE_VULKAN_LOAD_LOADER_FUNCTION(vkGetInstanceProcAddr);
  XE_VULKAN_LOAD_LOADER_FUNCTION(vkDestroyInstance);""","""#if REX_PLATFORM_ANDROID
  if (!(ifn.vkGetInstanceProcAddr && ifn.vkDestroyInstance)) {
    ifn.vkGetInstanceProcAddr = nullptr;
    ifn.vkDestroyInstance = nullptr;
#endif
  XE_VULKAN_LOAD_LOADER_FUNCTION(vkGetInstanceProcAddr);
  XE_VULKAN_LOAD_LOADER_FUNCTION(vkDestroyInstance);
#if REX_PLATFORM_ANDROID
  }
#endif""")

p="src/ui/vulkan/vulkan_device.cpp"
once(p,"""  REXLOG_INFO(
      "Vulkan device '{}': API {}.{}.{}, vendor 0x{:04X}, device 0x{:04X}, "
      "driver version 0x{:X}",""","""  REXLOG_INFO(
      "RECVX PERF: Vulkan device '{}': API {}.{}.{}, vendor 0x{:04X}, device 0x{:04X}, "
      "driver version 0x{:X}",""")
once(p,'    REXLOG_INFO("* driverName: {}", properties_1_2_KHR_driver_properties.driverName);',
       '    REXLOG_INFO("RECVX PERF: driverName: {}", properties_1_2_KHR_driver_properties.driverName);')
print("RECVX app-private custom Vulkan driver loader applied")
