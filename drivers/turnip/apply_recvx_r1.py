#!/usr/bin/env python3
"""RECVX Turnip R1: source-level, mutually exclusive diagnostic variants."""
import argparse
from pathlib import Path
import subprocess

MESA = "c5ef4bdfabf2e1a76d5e41ab8e5d75ddbc121275"
BUILDER = "4b796491db77b896852354e5484a0ac839e63adc"

def replace(root, rel, before, after):
    p = root / rel
    text = p.read_text()
    if text.count(before) != 1:
        raise SystemExit(f"Unexpected anchor in {rel}: {before!r}")
    p.write_text(text.replace(before, after, 1))

def patch(root, profile):
    sha = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if sha != MESA:
        raise SystemExit(f"Expected Mesa {MESA}, got {sha}")
    if profile == "precision":
        # Existing IR3 switch prevents lowering mediump ALU to FP16.
        # Preserve explicit FP16 instructions and Vulkan feature advertising.
        replace(root, "src/freedreno/ir3/ir3_compiler.c",
                "   ir3_shader_debug = debug_get_option_ir3_shader_debug();",
                "   ir3_shader_debug = debug_get_option_ir3_shader_debug() | IR3_DBG_NOFP16;")
        # Keep relaxed-precision SPIR-V ALU at its declared width.
        replace(root, "src/freedreno/vulkan/tu_shader.cc",
                "   .mediump_16bit_alu = true,",
                "   .mediump_16bit_alu = false,")
        # Do not narrow application variables marked mediump. Leave the
        # internal soft-float library path and explicit 16-bit types alone.
        replace(root, "src/freedreno/vulkan/tu_shader.cc",
                "   NIR_PASS(_, nir, nir_lower_mediump_vars,\n            nir_var_function_temp | nir_var_shader_temp | nir_var_mem_shared);",
                "   /* RECVX precision probe: keep application mediump variables at declared width. */")
    elif profile == "sysmem":
        # Reuse Mesa's supported forced-SYSMEM path, bypassing GMEM autotune.
        # No changes to shaders, synchronization or blending equations.
        replace(root, "src/freedreno/vulkan/tu_cmd_buffer.cc",
                '   if (TU_DEBUG(SYSMEM)) {\n      cmd->state.rp.force_render_mode_reason = "TU_DEBUG(SYSMEM)";',
                '   if (true) {\n      cmd->state.rp.force_render_mode_reason = "RECVX R1 SYSMEM probe";')
    else:
        raise SystemExit(f"Unknown profile: {profile}")
    replace(root, "src/freedreno/vulkan/tu_util.cc",
            '   tu_env.start_debug = tu_env.debug = parse_debug_string(os_get_option("TU_DEBUG"), tu_debug_options);',
            '   tu_env.start_debug = tu_env.debug = parse_debug_string(os_get_option("TU_DEBUG"), tu_debug_options);\n'
            f'   mesa_logi("RECVX Turnip R1: {profile} / Mesa c5ef4bdfab");')

def hook(builder):
    sha = subprocess.check_output(["git", "-C", str(builder.parent), "rev-parse", "HEAD"], text=True).strip()
    if sha != BUILDER:
        raise SystemExit(f"Expected builder {BUILDER}, got {sha}")
    old = "    apply_android_ndk_fixes\n    build_android"
    new = ('    apply_android_ndk_fixes\n'
           '    python3 "$RECVX_PATCH_SCRIPT" --mesa "$WORKDIR/mesa" --profile "$RECVX_PROFILE"\n'
           '    build_android')
    replace(builder.parent, builder.name, old, new)

if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--builder", type=Path)
    p.add_argument("--mesa", type=Path)
    p.add_argument("--profile", choices=["precision", "sysmem"])
    a = p.parse_args()
    if a.builder and not a.mesa:
        hook(a.builder.resolve())
    elif a.mesa and a.profile and not a.builder:
        patch(a.mesa.resolve(), a.profile)
    else:
        p.error("provide --builder or --mesa and --profile")
