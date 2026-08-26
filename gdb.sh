#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
source "$ROOT_DIR/scripts/common.sh"

STAGE_DIR="$ROOT_DIR/out/stage/linux-$RECVX_HOST_ARCH-relwithdebinfo"
BINARY="$STAGE_DIR/recvx"
[[ -x "$BINARY" ]] || recvx_die "missing $BINARY; build RelWithDebInfo first"

mkdir -p "$ROOT_DIR/logs"
GDB_SCRIPT="$ROOT_DIR/logs/gdb-invalid-func.gdb"
TOML_CANDIDATES="$ROOT_DIR/logs/gdb-toml-functions.txt"
ADDRESS_HISTORY="$ROOT_DIR/logs/gdb-invalid-addresses.txt"
LAST_CAPTURE="$ROOT_DIR/logs/gdb-last-invalid-target.txt"
SWITCH_CANDIDATES="$ROOT_DIR/logs/gdb-switch-tables.toml"
SWITCH_OBSERVATIONS="$ROOT_DIR/logs/gdb-switch-observations.txt"
LAST_SWITCH="$ROOT_DIR/logs/gdb-last-switch-trap.txt"

# Per-run markers must not leak a previous trap into the summary.
rm -f "$LAST_CAPTURE" "$LAST_SWITCH"

# These paths are consumed by the embedded GDB Python command below.
export RECVX_GDB_TOML_OUT="$TOML_CANDIDATES"
export RECVX_GDB_ADDR_OUT="$ADDRESS_HISTORY"
export RECVX_GDB_LAST_OUT="$LAST_CAPTURE"
export RECVX_GDB_SWITCH_OUT="$SWITCH_CANDIDATES"
export RECVX_GDB_SWITCH_OBS="$SWITCH_OBSERVATIONS"
export RECVX_GDB_LAST_SWITCH="$LAST_SWITCH"
export RECVX_GDB_GENERATED_DIR="$ROOT_DIR/generated/default"
export RECVX_GDB_MANIFEST="$ROOT_DIR/recvx_manifest.toml"
export RECVX_GDB_GUEST_VMEM_BASE="${RECVX_GDB_GUEST_VMEM_BASE:-0x100000000}"

cat > "$GDB_SCRIPT" <<'GDB'
set pagination off
set confirm off
set breakpoint pending on
set print pretty off
set logging file logs/gdb-invalid-function.log
set logging overwrite on
set logging enabled on
handle SIGSEGV nostop noprint pass
handle SIGPIPE nostop noprint pass
handle SIGUSR1 nostop noprint pass
handle SIGUSR2 nostop noprint pass

# Turn the guest target caught by InvalidFunctionTrap into a TOML-ready line.
# The helper reads live big-endian PPC code from the guest virtual-memory arena,
# walks simple control flow, and emits an exact hexadecimal size when the
# boundary is unambiguous. It falls back to `{}` rather than guessing.
# The output file is kept sorted and deduplicated across GDB runs.
python
import gdb
import os
import re
from collections import deque
from pathlib import Path

_ADDR_RE = re.compile(r"0[xX]([0-9a-fA-F]{1,8})")
_ENTRY_RE = re.compile(
    r"^\s*0[xX]([0-9a-fA-F]{1,8})\s*=\s*\{([^}]*)\}\s*$"
)
_SIZE_RE = re.compile(r"\bsize\s*=\s*(0[xX][0-9a-fA-F]+|\d+)")
_MAPPING_RE = re.compile(r"\{\s*0[xX]([0-9a-fA-F]{8})\s*,")
_DEFINE_RE = re.compile(r"DEFINE_REX_FUNC\([^\n]*?([0-9a-fA-F]{8})\s*\)")
_MANIFEST_ENTRY_RE = re.compile(r"^\s*0[xX]([0-9a-fA-F]{8})\s*=\s*\{")
_SWITCH_RE = re.compile(r"^\s*switch\s*\(\s*((?:ctx\.)?r(\d+)\.u32)\s*\)\s*\{")
_CASE_RE = re.compile(r"^\s*case\s+(\d+)\s*:")
_GOTO_TARGET_RE = re.compile(r"\bgoto\s+loc_([0-9a-fA-F]{8})\s*;")
_CALL_TARGET_RE = re.compile(r"\b(?:__imp__)?sub_([0-9a-fA-F]{8})\s*\(")
_FUNC_ADDR_RE = re.compile(r"\bsub_([0-9a-fA-F]{8})\b")
_BCTR_COMMENT_RE = re.compile(r"//\s*bctr\b", re.IGNORECASE)

MAX_SCAN_BYTES = 0x10000
FALLBACK_SCAN_BYTES = 0x1000


def _u32(expr):
    return int(gdb.parse_and_eval(expr)) & 0xFFFFFFFF


def _read_entries(path):
    entries = {}
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return entries
    for line in text.splitlines():
        match = _ENTRY_RE.match(line)
        if not match:
            continue
        address = int(match.group(1), 16)
        size_match = _SIZE_RE.search(match.group(2))
        size = int(size_match.group(1), 0) if size_match else None
        entries[address] = size
    return entries


def _write_sorted_toml(path, entries):
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = []
    for address in sorted(entries):
        size = entries[address]
        if size is None:
            lines.append(f"0x{address:08X} = {{}}\n")
        else:
            lines.append(f"0x{address:08X} = {{ size = 0x{size:X} }}\n")
    path.write_text("".join(lines), encoding="utf-8")


def _write_sorted_addresses(path, addresses):
    path.parent.mkdir(parents=True, exist_ok=True)
    body = "".join(f"0x{address:08X}\n" for address in sorted(addresses))
    path.write_text(body, encoding="utf-8")


def _known_function_starts():
    """Collect function starts already known to codegen and the manifest."""
    starts = set()
    generated_dir = Path(os.environ.get("RECVX_GDB_GENERATED_DIR", "generated/default"))
    manifest = Path(os.environ.get("RECVX_GDB_MANIFEST", "recvx_manifest.toml"))

    # The generated init file is authoritative and cheap to parse: it contains
    # PPCFuncMappings[] with every function that codegen emitted.
    for init_path in generated_dir.glob("*_init.cpp"):
        try:
            text = init_path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue
        starts.update(int(m.group(1), 16) for m in _MAPPING_RE.finditer(text))

    # Older/newer layouts may not have the mapping in the expected filename.
    # Fall back to DEFINE_REX_FUNC declarations only if necessary.
    if not starts and generated_dir.is_dir():
        for cpp_path in generated_dir.glob("*_recomp.*.cpp"):
            try:
                text = cpp_path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            starts.update(int(m.group(1), 16) for m in _DEFINE_RE.finditer(text))

    try:
        in_functions = False
        for line in manifest.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if stripped == "[entrypoint.functions]" or stripped == "[functions]":
                in_functions = True
                continue
            if in_functions and stripped.startswith("[") and stripped.endswith("]"):
                in_functions = False
            if in_functions:
                match = _MANIFEST_ENTRY_RE.match(line)
                if match:
                    starts.add(int(match.group(1), 16))
    except FileNotFoundError:
        pass

    return starts


def _sign_extend(value, bits):
    sign = 1 << (bits - 1)
    return (value ^ sign) - sign


def _decode_successors(pc, insn, region_start, region_end):
    """Return (successors, has_exit, ambiguous_external_branch, kind)."""
    op = (insn >> 26) & 0x3F
    lk = insn & 1
    aa = (insn >> 1) & 1

    # b / bl
    if op == 18:
        disp = _sign_extend(insn & 0x03FFFFFC, 26)
        target = (disp if aa else (pc + disp)) & 0xFFFFFFFF
        if lk:
            return [pc + 4], False, False, "call"
        if region_start <= target < region_end:
            return [target], False, False, "branch"
        return [], True, False, "tail-branch"

    # bc / bcl
    if op == 16:
        disp = _sign_extend(insn & 0x0000FFFC, 16)
        target = (disp if aa else (pc + disp)) & 0xFFFFFFFF
        bo = (insn >> 21) & 0x1F
        unconditional = bo == 20
        if lk:
            # Link branches are calls; execution resumes after the call.
            return [pc + 4], False, False, "conditional-call"
        if unconditional:
            if region_start <= target < region_end:
                return [target], False, False, "conditional-op-unconditional"
            return [], True, False, "tail-branch"
        successors = [pc + 4]
        if region_start <= target < region_end:
            successors.append(target)
            return successors, False, False, "conditional-branch"
        # A conditional branch escaping the candidate region may be a chunk,
        # so don't claim an exact size from this CFG.
        return successors, True, True, "conditional-external"

    if op == 19:
        xo = (insn >> 1) & 0x3FF
        bo = (insn >> 21) & 0x1F
        unconditional = bo == 20

        # bclr / blr / conditional return through LR.
        if xo == 16:
            if lk:
                return [pc + 4], False, False, "bclrl"
            if unconditional:
                return [], True, False, "blr"
            return [pc + 4], True, False, "conditional-bclr"

        # bcctr / bctr. Non-link form is an indirect tail/jump-table exit.
        if xo == 528:
            if lk:
                return [pc + 4], False, False, "bcctrl"
            if unconditional:
                return [], True, False, "bctr"
            return [pc + 4], True, True, "conditional-bcctr"

    return [pc + 4], False, False, "normal"


def _infer_function_size(target):
    """Infer a conservative contiguous PPC function size from live guest RAM."""
    starts = _known_function_starts()
    next_starts = [address for address in starts if address > target]
    next_start = min(next_starts) if next_starts else None

    if next_start is not None:
        gap = next_start - target
        if gap <= 0 or gap > MAX_SCAN_BYTES or gap & 3:
            next_start = None

    region_end = next_start if next_start is not None else target + FALLBACK_SCAN_BYTES
    region_end = min(region_end, target + MAX_SCAN_BYTES)
    byte_count = region_end - target
    if byte_count < 4:
        return None, "invalid scan range", next_start

    guest_base = int(os.environ.get("RECVX_GDB_GUEST_VMEM_BASE", "0x100000000"), 0)
    host_address = guest_base + target
    try:
        data = gdb.selected_inferior().read_memory(host_address, byte_count).tobytes()
    except gdb.MemoryError as exc:
        return None, f"guest memory read failed at 0x{host_address:X}: {exc}", next_start

    queue = deque([target])
    visited = set()
    saw_exit = False
    ambiguous = False
    reached_boundary = False
    highest_end = target

    while queue:
        pc = queue.popleft()
        if pc in visited:
            continue
        if pc == region_end:
            reached_boundary = True
            continue
        if pc < target or pc + 4 > region_end or (pc & 3):
            ambiguous = True
            continue

        offset = pc - target
        insn = int.from_bytes(data[offset:offset + 4], "big")
        visited.add(pc)
        highest_end = max(highest_end, pc + 4)

        successors, has_exit, external_ambiguous, _kind = _decode_successors(
            pc, insn, target, region_end
        )
        saw_exit |= has_exit
        ambiguous |= external_ambiguous

        for successor in successors:
            if successor == region_end:
                reached_boundary = True
            elif target <= successor < region_end:
                if successor not in visited:
                    queue.append(successor)
            else:
                ambiguous = True

    if not visited:
        return None, "no PPC instructions were reachable", next_start
    if ambiguous:
        return None, "CFG has an ambiguous branch outside the candidate region", next_start
    if not saw_exit and not reached_boundary:
        return None, "no return/tail exit or known next-function boundary reached", next_start

    # If control flow reaches the next generated function by fall-through, the
    # known boundary is the safest exclusive end. Otherwise use the highest
    # reachable instruction, which correctly handles padding before the next
    # function and multiple early returns.
    inferred_end = region_end if reached_boundary and next_start is not None else highest_end
    size = inferred_end - target
    if size <= 0 or size > MAX_SCAN_BYTES or size & 3:
        return None, f"invalid inferred size 0x{size:X}", next_start

    method = "PPC CFG"
    if next_start is not None:
        method += f" (next known function 0x{next_start:08X})"
    return size, method, next_start



def _safe_eval_u32(expressions):
    last_error = None
    for expr in expressions:
        if not expr:
            continue
        try:
            return int(gdb.parse_and_eval(expr)) & 0xFFFFFFFF, expr
        except gdb.error as exc:
            last_error = exc
    return None, str(last_error) if last_error else "no expression"


def _selected_source_context(frame=None):
    if frame is None:
        frame = gdb.selected_frame()
    sal = frame.find_sal()
    if sal is None or sal.symtab is None or sal.line <= 0:
        raise gdb.GdbError("current frame has no source location")
    source_path = Path(sal.symtab.fullname())
    lines = source_path.read_text(encoding="utf-8", errors="ignore").splitlines()
    return frame, source_path, sal.line, lines


def _find_switch_context(lines, trap_line):
    # trap_line is 1-based. Find the closest generated switch before the trap.
    trap_idx = max(0, trap_line - 1)
    switch_idx = None
    switch_match = None
    for idx in range(trap_idx, max(-1, trap_idx - 800), -1):
        match = _SWITCH_RE.match(lines[idx])
        if match:
            switch_idx = idx
            switch_match = match
            break
    if switch_idx is None:
        return None

    cases = {}
    current_case = None
    for idx in range(switch_idx + 1, min(len(lines), trap_idx + 1)):
        line = lines[idx]
        case_match = _CASE_RE.match(line)
        if case_match:
            current_case = int(case_match.group(1), 10)
            cases.setdefault(current_case, None)
            continue
        if line.lstrip().startswith("default:"):
            current_case = None
            continue
        if current_case is None:
            continue
        target_match = _GOTO_TARGET_RE.search(line) or _CALL_TARGET_RE.search(line)
        if target_match:
            cases[current_case] = int(target_match.group(1), 16)

    return {
        "switch_idx": switch_idx,
        "expr": switch_match.group(1),
        "register": int(switch_match.group(2), 10),
        "cases": cases,
    }


def _find_function_source_start(lines, switch_idx, function_address):
    token = f"sub_{function_address:08X}"
    for idx in range(switch_idx, max(-1, switch_idx - 20000), -1):
        if token in lines[idx] and "(" in lines[idx]:
            return idx
    return None


def _is_unconditional_bctr(insn):
    op = (insn >> 26) & 0x3F
    xo = (insn >> 1) & 0x3FF
    bo = (insn >> 21) & 0x1F
    lk = insn & 1
    return op == 19 and xo == 528 and bo == 20 and lk == 0


def _read_guest_u32(address):
    guest_base = int(os.environ.get("RECVX_GDB_GUEST_VMEM_BASE", "0x100000000"), 0)
    data = gdb.selected_inferior().read_memory(guest_base + address, 4).tobytes()
    return int.from_bytes(data, "big")


def _decode_mtctr_source(insn):
    # mtspr CTR,rS: primary op 31, XO 467, SPR number 9.
    if ((insn >> 26) & 0x3F) != 31 or ((insn >> 1) & 0x3FF) != 467:
        return None
    spr = ((insn >> 16) & 0x1F) | ((insn >> 6) & 0x3E0)
    if spr != 9:
        return None
    return (insn >> 21) & 0x1F


def _decode_lwzx(insn):
    # lwzx rT,rA,rB
    if ((insn >> 26) & 0x3F) != 31 or ((insn >> 1) & 0x3FF) != 23:
        return None
    return ((insn >> 21) & 0x1F, (insn >> 16) & 0x1F, (insn >> 11) & 0x1F)


def _decode_slwi_source(insn, destination):
    # slwi rA,rS,n is the rlwinm alias with MB=0 and ME=31-n.
    if ((insn >> 26) & 0x3F) != 21:
        return None
    source = (insn >> 21) & 0x1F
    dest = (insn >> 16) & 0x1F
    sh = (insn >> 11) & 0x1F
    mb = (insn >> 6) & 0x1F
    me = (insn >> 1) & 0x1F
    if dest != destination or sh == 0 or mb != 0 or me != 31 - sh:
        return None
    return source, sh


def _infer_switch_index_register(bctr_address):
    """Recognize the common slwi/lwzx/mtctr/bctr jump-table tail.

    ReXGlue may occasionally pick the table-base register as indexRegister.
    For a sequence such as:
      slwi r6,r8,2
      lwzx r5,r6,r7
      mtctr r5
      bctr
    the actual zero-based switch index is r8, while r7 is the table base.
    """
    if bctr_address is None or bctr_address < 12:
        return None, "bctr unavailable for static index analysis"
    try:
        shift_insn = _read_guest_u32(bctr_address - 12)
        load_insn = _read_guest_u32(bctr_address - 8)
        mtctr_insn = _read_guest_u32(bctr_address - 4)
        bctr_insn = _read_guest_u32(bctr_address)
    except gdb.MemoryError as exc:
        return None, f"guest instruction read failed: {exc}"

    if not _is_unconditional_bctr(bctr_insn):
        return None, "guest instruction at mapped address is not bctr"
    mt_source = _decode_mtctr_source(mtctr_insn)
    load = _decode_lwzx(load_insn)
    if mt_source is None or load is None:
        return None, "no lwzx/mtctr/bctr table-tail pattern"
    load_target, ra, rb = load
    if load_target != mt_source:
        return None, "lwzx destination does not feed mtctr"

    for scaled_reg, base_reg in ((ra, rb), (rb, ra)):
        decoded = _decode_slwi_source(shift_insn, scaled_reg)
        if decoded is None:
            continue
        source_reg, shift = decoded
        return (
            source_reg,
            f"static PPC slwi/lwzx/mtctr/bctr pattern: r{source_reg} -> "
            f"r{scaled_reg} << {shift}, table base r{base_reg}",
        )

    return None, "lwzx address registers are not produced by adjacent slwi"


def _infer_bctr_address(function_address, source_lines, function_source_start, switch_idx):
    if function_source_start is None:
        return None, "generated function source start not found"

    source_bctr_count = sum(
        1 for line in source_lines[function_source_start:switch_idx + 1]
        if _BCTR_COMMENT_RE.search(line)
    )
    if source_bctr_count <= 0:
        return None, "no // bctr marker found before generated switch"
    ordinal = source_bctr_count - 1

    starts = sorted(address for address in _known_function_starts() if address > function_address)
    if starts:
        region_end = starts[0]
    else:
        region_end = function_address + MAX_SCAN_BYTES
    if region_end <= function_address or region_end - function_address > MAX_SCAN_BYTES:
        region_end = function_address + MAX_SCAN_BYTES

    guest_base = int(os.environ.get("RECVX_GDB_GUEST_VMEM_BASE", "0x100000000"), 0)
    byte_count = region_end - function_address
    try:
        data = gdb.selected_inferior().read_memory(guest_base + function_address, byte_count).tobytes()
    except gdb.MemoryError as exc:
        return None, f"guest function read failed: {exc}"

    addresses = []
    for offset in range(0, len(data) - 3, 4):
        insn = int.from_bytes(data[offset:offset + 4], "big")
        if _is_unconditional_bctr(insn):
            addresses.append(function_address + offset)

    if ordinal >= len(addresses):
        return None, f"source bctr #{ordinal + 1}, but only {len(addresses)} guest bctr instruction(s) found"
    return addresses[ordinal], f"mapped generated bctr #{ordinal + 1}"


def _format_switch_table(address, register, labels):
    labels_text = ", ".join(f"0x{label:08X}" for label in labels)
    return (
        "[[entrypoint.switch_tables]]\n"
        f"address = 0x{address:08X}\n"
        f"register = {register}\n"
        f"labels = [{labels_text}]\n"
    )


def _append_switch_observation(path, *, function_address, bctr_address, register,
                               index, target, source_path, source_line, note):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(
            f"function=0x{function_address:08X} "
            f"bctr={f'0x{bctr_address:08X}' if bctr_address is not None else 'unknown'} "
            f"r{register}={f'0x{index:X}' if index is not None else 'unknown'} "
            f"target={f'0x{target:08X}' if target is not None else 'unknown'} "
            f"source={source_path}:{source_line} note={note}\n"
        )


def _write_switch_candidate(path, block):
    path.parent.mkdir(parents=True, exist_ok=True)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    if block.strip() not in existing:
        if existing and not existing.endswith("\n\n"):
            existing = existing.rstrip() + "\n\n"
        path.write_text(existing + block.rstrip() + "\n", encoding="utf-8")


class RECVXCaptureSwitch(gdb.Command):
    """Capture a generated bctr switch out-of-range trap as a TOML switch-table candidate."""

    def __init__(self):
        super().__init__("recvx-capture-switch", gdb.COMMAND_USER)

    def invoke(self, arg, from_tty):
        stop_frame = gdb.selected_frame()
        stop_name = stop_frame.name() or ""
        helper_stop = "DebugSwitchTableTrap" in stop_name

        explicit_bctr = None
        explicit_bctr_expr = "not captured"
        if helper_stop:
            # The dedicated ReXGlue helper is noinline+optnone. Prefer named
            # arguments, with SysV ABI registers as a second line of defense.
            index, index_expr = _safe_eval_u32(["index", "$esi"])
            explicit_bctr, explicit_bctr_expr = _safe_eval_u32(
                ["bctr_address", "$edx"]
            )
            target, target_expr = _safe_eval_u32([
                "ctx.last_indirect_target",
                "((PPCContext*)$rdi)->last_indirect_target",
            ])
            source_frame = stop_frame.older()
            if source_frame is None:
                raise gdb.GdbError("DebugSwitchTableTrap has no generated-code caller frame")
            frame, source_path, source_line, lines = _selected_source_context(source_frame)
        else:
            index = None
            index_expr = "raw SIGILL fallback"
            target = None
            target_expr = "raw SIGILL fallback"
            frame, source_path, source_line, lines = _selected_source_context(stop_frame)

        source_text = lines[source_line - 1] if 0 < source_line <= len(lines) else ""
        if "Switch case out of range" not in source_text:
            # Clang may report the instruction on a nearby line, so tolerate a
            # short window around the selected source line.
            nearby = lines[max(0, source_line - 4):min(len(lines), source_line + 3)]
            if not any("Switch case out of range" in line for line in nearby):
                gdb.write("\n===== SIGILL (NOT RECVX SWITCH TRAP) =====\n")
                gdb.write(f"source: {source_path}:{source_line}\n")
                gdb.write("No switch-table candidate generated.\n")
                return

        switch = _find_switch_context(lines, source_line)
        if switch is None:
            raise gdb.GdbError("could not locate generated switch before trap")

        frame_name = frame.name() or ""
        fn_match = _FUNC_ADDR_RE.search(frame_name)
        if not fn_match:
            # Fall back to searching backward in the source file.
            fn_match = None
            for idx in range(switch["switch_idx"], max(-1, switch["switch_idx"] - 20000), -1):
                candidate = _FUNC_ADDR_RE.search(lines[idx])
                if candidate and "(" in lines[idx]:
                    fn_match = candidate
                    break
        if not fn_match:
            raise gdb.GdbError("could not determine guest function address from generated source")
        function_address = int(fn_match.group(1), 16)

        expr = switch["expr"]
        register = switch["register"]
        if not helper_stop:
            # Legacy raw-SIGILL fallback. This may fail under optimization,
            # which is why the dedicated helper path above is preferred.
            index, index_expr = _safe_eval_u32([
                expr,
                f"ctx.r{register}.u32",
                f"((PPCContext*)$rdi)->r{register}.u32",
            ])
            target, target_expr = _safe_eval_u32([
                "ctx.last_indirect_target",
                "ctx.last_indirect_target.u32",
                "((PPCContext*)$rdi)->last_indirect_target",
            ])

        function_source_start = _find_function_source_start(
            lines, switch["switch_idx"], function_address
        )
        inferred_bctr, inferred_bctr_note = _infer_bctr_address(
            function_address, lines, function_source_start, switch["switch_idx"]
        )
        if helper_stop and explicit_bctr is not None:
            bctr_address = explicit_bctr
            if inferred_bctr is not None and inferred_bctr != explicit_bctr:
                bctr_note = (
                    f"captured helper bctr 0x{explicit_bctr:08X}; "
                    f"source mapping disagreed (0x{inferred_bctr:08X})"
                )
            else:
                bctr_note = f"captured helper argument ({explicit_bctr_expr})"
        else:
            bctr_address = inferred_bctr
            bctr_note = inferred_bctr_note

        cases = switch["cases"]
        contiguous_count = 0
        while contiguous_count in cases and cases[contiguous_count] is not None:
            contiguous_count += 1
        labels = [cases[i] for i in range(contiguous_count)]
        parsed_label_count = len(labels)

        note_parts = [bctr_note]
        complete_block = None
        candidate_register = register

        # Before assuming a missing case, inspect the actual PPC table tail.
        # This catches a particularly important failure mode where codegen chose
        # the table-base register as the switch index. If all existing cases are
        # already known, correcting the register is sufficient and requires no
        # runtime ctx symbol at all.
        static_register, static_note = _infer_switch_index_register(bctr_address)
        if (
            static_register is not None
            and static_register != register
            and bctr_address is not None
            and labels
        ):
            candidate_register = static_register
            complete_block = _format_switch_table(
                bctr_address, candidate_register, labels
            )
            note_parts.append(
                f"corrected generated index register r{register} -> r{candidate_register}; "
                f"{static_note}"
            )
        elif index is None:
            note_parts.append(f"runtime index unavailable ({index_expr})")
            if static_note:
                note_parts.append(static_note)
        elif target is None:
            note_parts.append(f"runtime CTR target unavailable ({target_expr})")
        elif bctr_address is None:
            note_parts.append("bctr address unavailable")
        elif index < len(labels):
            note_parts.append(
                f"runtime index {index} is already within {len(labels)} parsed case(s); source/debug mismatch"
            )
        elif index == len(labels):
            labels.append(target)
            complete_block = _format_switch_table(
                bctr_address, candidate_register, labels
            )
            note_parts.append(f"appended missing case {index}")
        else:
            note_parts.append(
                f"missing case gap: have 0..{len(labels) - 1}, observed {index}; refusing to invent intermediate labels"
            )

        obs_path = Path(os.environ["RECVX_GDB_SWITCH_OBS"])
        out_path = Path(os.environ["RECVX_GDB_SWITCH_OUT"])
        last_path = Path(os.environ["RECVX_GDB_LAST_SWITCH"])
        note = "; ".join(note_parts)
        _append_switch_observation(
            obs_path,
            function_address=function_address,
            bctr_address=bctr_address,
            register=candidate_register,
            index=index,
            target=target,
            source_path=source_path,
            source_line=source_line,
            note=note,
        )
        last_path.write_text(
            f"function=0x{function_address:08X}\n"
            f"bctr={f'0x{bctr_address:08X}' if bctr_address is not None else 'unknown'}\n"
            f"register={candidate_register}\n"
            f"index={f'0x{index:X}' if index is not None else 'unknown'}\n"
            f"target={f'0x{target:08X}' if target is not None else 'unknown'}\n",
            encoding="utf-8",
        )
        if complete_block is not None:
            _write_switch_candidate(out_path, complete_block)

        gdb.write("\n===== SWITCH TABLE TRAP =====\n")
        gdb.write(f"guest function: 0x{function_address:08X}\n")
        gdb.write(f"generated source: {source_path}:{source_line}\n")
        if bctr_address is not None:
            gdb.write(f"bctr address: 0x{bctr_address:08X}\n")
        else:
            gdb.write(f"bctr address: UNKNOWN ({bctr_note})\n")
        gdb.write(f"generated index register: r{register}\n")
        if candidate_register != register:
            gdb.write(f"corrected index register: r{candidate_register}\n")
        gdb.write(f"capture mode: {'DebugSwitchTableTrap arguments' if helper_stop else 'raw SIGILL fallback'}\n")
        gdb.write(f"runtime index: {f'0x{index:X}' if index is not None else 'UNKNOWN'}\n")
        gdb.write(f"runtime CTR target: {f'0x{target:08X}' if target is not None else 'UNKNOWN'}\n")
        gdb.write(f"parsed existing labels: {parsed_label_count}\n")
        gdb.write(f"analysis: {note}\n")
        if complete_block is not None:
            gdb.write("\n===== TOML SWITCH TABLE CANDIDATE =====\n")
            gdb.write(complete_block)
            gdb.write(f"saved TOML: {out_path}\n")
        else:
            gdb.write("\nNo complete TOML block emitted; observation was saved without guessing.\n")
        gdb.write(f"observations: {obs_path}\n")
        gdb.write("=======================================\n")


RECVXCaptureSwitch()


class RECVXCaptureToml(gdb.Command):
    """Capture InvalidFunctionTrap guest target as a TOML-ready function entry."""

    def __init__(self):
        super().__init__("recvx-capture-toml", gdb.COMMAND_USER)

    def invoke(self, arg, from_tty):
        target = _u32("((PPCContext*)$rdi)->last_indirect_target")
        lr = _u32("((PPCContext*)$rdi)->lr")

        toml_path = Path(os.environ["RECVX_GDB_TOML_OUT"])
        addr_path = Path(os.environ["RECVX_GDB_ADDR_OUT"])
        last_path = Path(os.environ["RECVX_GDB_LAST_OUT"])

        entries = _read_entries(toml_path)
        was_new = target not in entries
        previous_size = entries.get(target)

        size, method, next_start = _infer_function_size(target)
        if size is not None:
            # Upgrade an older {} capture to a sized entry. Never throw away a
            # size already captured if a later run happens to lose confidence.
            entries[target] = size
        elif target not in entries:
            entries[target] = None

        _write_sorted_toml(toml_path, entries)
        _write_sorted_addresses(addr_path, entries.keys())
        last_path.write_text(f"0x{target:08X}\n", encoding="utf-8")

        if was_new:
            state = "NEW"
        elif previous_size is None and entries.get(target) is not None:
            state = "UPDATED WITH SIZE"
        else:
            state = "ALREADY CAPTURED"

        final_size = entries.get(target)
        if final_size is None:
            line = f"0x{target:08X} = {{}}"
        else:
            line = f"0x{target:08X} = {{ size = 0x{final_size:X} }}"

        gdb.write("\n===== TOML FUNCTION CANDIDATE =====\n")
        gdb.write(line + "\n")
        gdb.write(f"guest LR: 0x{lr:08X}\n")
        if size is not None:
            gdb.write(f"size detection: {method}\n")
            gdb.write(f"exclusive end: 0x{target + size:08X}\n")
        else:
            gdb.write(f"size detection: FALLBACK {{}} ({method})\n")
            if next_start is not None:
                gdb.write(f"next known function: 0x{next_start:08X}\n")
        gdb.write(f"state: {state}\n")
        gdb.write(f"saved TOML: {toml_path}\n")
        gdb.write(f"address history: {addr_path}\n")
        gdb.write("===================================\n")


RECVXCaptureToml()
end

# Preferred path: the local ReXGlue compatibility helper routes an out-of-range
# generated bctr through a noinline/optnone function. Its arguments remain
# debugger-visible even when the generated guest function's ctx/CTR locals do not.
break rex::runtime::DebugSwitchTableTrap
commands
silent
echo \n========================================\n
echo ===== SWITCH TABLE DEBUG TRAP =====\n
echo ========================================\n
recvx-capture-switch

echo \n===== HOST/GUEST CONTEXT =====\n
bt 5
set logging enabled off
quit
end

# Fallback for stale generated code or a toolchain that still reaches a raw
# __builtin_trap() without the helper. The capture command remains conservative
# and refuses to invent an index/target if optimization hid them.
catch signal SIGILL
commands
silent
echo \n========================================\n
echo ===== SWITCH TABLE OUT OF RANGE =====\n
echo ========================================\n
recvx-capture-switch

echo \n===== HOST/GUEST CONTEXT =====\n
bt 4
info locals
set logging enabled off
quit
end

break rex::runtime::InvalidFunctionTrap
commands
silent
echo \n========================================\n
echo ===== INVALID GUEST FUNCTION =======\n
echo ========================================\n
recvx-capture-toml

echo \n===== CALL STACK =====\n
bt

echo \n===== PPC CONTEXT POINTER =====\n
p/x $rdi

echo \n===== INVALID TARGET =====\n
p/x ((PPCContext*)$rdi)->last_indirect_target

echo \n===== PPC LR / CTR =====\n
p/x ((PPCContext*)$rdi)->lr
p/x ((PPCContext*)$rdi)->ctr

echo \n===== PPC ARGUMENT REGISTERS =====\n
p/x ((PPCContext*)$rdi)->r3.u32
p/x ((PPCContext*)$rdi)->r4.u32
p/x ((PPCContext*)$rdi)->r5.u32
p/x ((PPCContext*)$rdi)->r6.u32
p/x ((PPCContext*)$rdi)->r7.u32
p/x ((PPCContext*)$rdi)->r8.u32
p/x ((PPCContext*)$rdi)->r9.u32
p/x ((PPCContext*)$rdi)->r10.u32
p/x ((PPCContext*)$rdi)->r11.u32
p/x ((PPCContext*)$rdi)->r12.u32

echo \n===== CALLER SOURCE =====\n
frame 1
list

echo \n===== NEXT STEP =====\n
echo Copy the sized candidate above into [entrypoint.functions], rebuild, then rerun ./gdb.sh.\n
set logging enabled off
quit
end
run
GDB

export LD_LIBRARY_PATH="$STAGE_DIR${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cd "$ROOT_DIR"

set +e
gdb -q -x "$GDB_SCRIPT" --args "$BINARY" \
  "--game_data_root=$ROOT_DIR/game" \
  "--gpu_plugin=xenos" \
  "--input_backend=sdl" \
  "--resolution=1280x720" \
  "--log_file=$ROOT_DIR/logs/gdb-invalid-runtime.log"
GDB_STATUS=$?
set -e

if [[ -s "$LAST_SWITCH" ]]; then
  printf '\n[recvx] last switch-table trap:\n'
  cat "$LAST_SWITCH"
  if [[ -s "$SWITCH_CANDIDATES" ]]; then
    printf '\n[recvx] TOML-ready switch-table candidates (%s):\n' "$SWITCH_CANDIDATES"
    cat "$SWITCH_CANDIDATES"
  fi
  printf '\n[recvx] switch observations: %s\n' "$SWITCH_OBSERVATIONS"
elif [[ -s "$LAST_CAPTURE" ]]; then
  printf '\n[recvx] last invalid guest target: %s\n' "$(tr -d '\r\n' < "$LAST_CAPTURE")"
  printf '[recvx] TOML-ready candidates (%s):\n' "$TOML_CANDIDATES"
  cat "$TOML_CANDIDATES"
  printf '\n[recvx] Paste any new line above under [entrypoint.functions], then run:\n'
  printf '  ./build.sh\n'
  printf '  ./gdb.sh\n\n'
else
  printf '\n[recvx] GDB exited without capturing InvalidFunctionTrap or a switch-table SIGILL.\n'
fi

exit "$GDB_STATUS"
