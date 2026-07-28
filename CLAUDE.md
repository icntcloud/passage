@AGENTS.md

> New to Claude Code? You don't need to write any code. Just describe what you want in plain English — "build my trip site from this itinerary," "add these photos to the gallery," "make this site public" — and I'll do the work. The full project guide for you is in `README.md`; the canonical engineering instructions are in `AGENTS.md` above.

## Session memory

Claude Code additionally maintains `MEMORY.md` at `~/.claude/projects/<repo-path>/memory/` (per-machine, **not** repo-tracked). Keep it a thin pointer index under the budget, gated by the promotion test and **grouping pointers rather than accumulating one per file** as the corpus grows — that decay function is the binding lever. Prune landed-arc lines the same session and flip `status:` on the arc's topic file. It lives here rather than in `AGENTS.md` because that store is Claude-Code-only — Codex maintains its own and never loads this one.

Canon, including every threshold so none is restated here: [`coding-vault/conventions/memory-management-standard.md`](https://github.com/owenrenn/coding-vault/blob/master/conventions/memory-management-standard.md).
