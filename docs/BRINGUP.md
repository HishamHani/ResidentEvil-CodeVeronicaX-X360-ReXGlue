# Bring-up workflow

The initial manifest is intentionally conservative. It contains no function
addresses copied from another title template.

## Codegen

```bash
./build.sh
```

or, when the SDK is already built:

```bash
./scripts/codegen.sh
```

Use `--ignore-stamp` only when intentionally forcing full re-analysis.

## Runtime evidence ladder

Record a milestone only when a log proves it:

1. XEX analyzed and generated function table registered.
2. Native executable loads the intended ReXGlue runtime and Xenos plugin.
3. Guest entrypoint executes and imports are resolved.
4. Guest submits real graphics work.
5. A guest-produced frame is presented.
6. Audio is initialized and fed by guest work.
7. SDL sees a controller and guest input APIs consume its state.

## Missing guest functions / indirect jump targets

Run:

```bash
./gdb.sh
```

The helper breaks on `rex::runtime::InvalidFunctionTrap`. It now captures
`last_indirect_target` automatically and prints a TOML-ready function seed:

```toml
0x827E94B0 = {}
```

Every captured target is also stored, sorted and deduplicated, in:

```text
logs/gdb-toml-functions.txt
logs/gdb-invalid-addresses.txt
logs/gdb-last-invalid-target.txt
```

Paste new entries from `logs/gdb-toml-functions.txt` under the existing
`[entrypoint.functions]` section, then rebuild and rerun GDB:

```bash
./build.sh
./gdb.sh
```

An empty override explicitly tells ReXGlue that the address is a function
start while leaving boundary discovery to the analyzer. If codegen still
cannot establish the function correctly, disassemble the exact guest code and
replace `{}` with a verified `size` or `end` boundary.
