# Archived compiler-campaign scripts

These files preserve the scripts used in the original compiler campaign. They are
evidence of how the imported layouts were produced, not portable entry points.
Their absolute paths refer to the original checkout and scratch directories.
The upstream source revisions and invocations are recorded in
`results/thirdparty/tool_runs.json` and the corresponding `entry.json` files.
Recreating the compiler campaign requires installing those upstream revisions and
relocating the scripts' `S`, `W` and (for rtl2mc) `R` paths. Some compiler runs need
more than 32 GB of RAM. Do not execute these snapshots unmodified.

To reproduce this project's verification results from the shipped imports, use
`python3 tools/run_thirdparty.py` from the artifact root. That command uses
`circuits_thirdparty/` and does not need any original scratch path or upstream
compiler installation. `python3 artifact/check_imports.py` is a smaller check:
REDA NOT is accepted, REDA XOR and the exported Redstone-Compiler AND are rejected,
and the AND diagnostic with levers at the ports is accepted. The diagnostic is
explicitly a modified control, not output attributed to the compiler.
