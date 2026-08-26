# Local logs

Build, codegen, runtime, GDB and bounded boot logs are written here.
Generated diagnostics and frame captures are intentionally ignored by Git.

Useful commands:

```bash
./test-boot.sh
./run.sh --debug
./gdb.sh
```

`./gdb.sh` automatically records an `InvalidFunctionTrap` guest target as a
TOML-ready entry. The cumulative, sorted list is written to:

```text
logs/gdb-toml-functions.txt
```

For example:

```toml
0x827E94B0 = {}
```

When sharing a bug report, include only the smallest relevant sanitized log.
Do not commit extracted game data or large local captures.
