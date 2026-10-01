# LLM design runs (2026-09-28)

Model: Claude Opus 5.5 (`claude-opus-5-5`), used as Claude Code sub-agents; agent A is the main
assistant session. Each design agent received the task prompt (see the paper), `materials/HINTS.md`,
the example layouts in `materials/examples/` and the truth-table helper `materials/tt.py`, and was
asked to log every evaluation. The logs (`*.jsonl`) were written by the agents themselves, not by a
harness. `layouts/<agent>/` holds every layout they wrote, including failed and intermediate ones.
`summary.json` is produced by `tools/llm_summary.py` (mechanics probes excluded).
