# Aquarium Chat Package

Use this folder to plan, review and ask rule questions in pure chatbots (Custom GPTs, ChatGPT projects, Gemini Gems,
Claude projects, Perplexity projects and similar tools that do not load `.agents/skills/` directly). Actual coding,
setup and gate runs belong in an AI coding agent tool.

## What is in this folder

| File | Role | How to use |
| --- | --- | --- |
| `core.md` | Core instruction (<= 8,000 characters): role, authority, question technique, start round, mandatory items, condensed binding rules and phase map | Paste into the chatbot's **Instructions** field |
| `knowledge-01-workflow.md` | Skills 1–9: `aquarium-main`, `aquarium-questions`, `aquarium-planning`, `aquarium-conversion`, `aquarium-setup`, `aquarium-workflow`, `aquarium-debugging`, `aquarium-review`, `aquarium-closing` | Upload as a **Knowledge** file |
| `knowledge-02-program.md` | Skills 10–14: `aquarium-architecture`, `aquarium-backend`, `aquarium-data`, `aquarium-frontend`, `aquarium-ui` | Upload as a **Knowledge** file |
| `knowledge-03-quality-and-delivery.md` | Skills 15–23: `aquarium-testing`, `aquarium-code-quality`, `aquarium-security`, `aquarium-container`, `aquarium-operations`, `aquarium-stack`, `aquarium-documentation`, `aquarium-release`, `aquarium-external-access` (removed when block `external-access` is pruned) | Upload as a **Knowledge** file |
| `knowledge-04-index-and-templates.md` | Complete rule index for every rule ID across all skills, plus all Markdown templates for records, reports, reviews, ADRs and project README | Upload as a **Knowledge** file |

## Platform setup and limits (as of December 2026)

| Platform | Instructions field | Knowledge upload | Notes |
| --- | --- | --- | --- |
| **Custom GPTs (ChatGPT)** | Paste `core.md` (fits the 8,000-character limit) | Upload all 4 `knowledge-*.md` files (limit: 20 files) | Leaves 16 file slots for your own project documents |
| **ChatGPT Projects** | Paste `core.md` (fits the 8,000-character limit) | Upload all 4 `knowledge-*.md` files (limit: 5 on Free, 25 on Plus/Go, 40 on Pro/Team) | Even on the Free plan, 1 slot stays free for your own notes or plan |
| **Gemini Gems** | Paste `core.md` | Upload all 4 `knowledge-*.md` files (limit: 10 files, 100 MB each) | Leaves 6 file slots for your own project documents |
| **Claude Projects** | Paste `core.md` | Upload all 4 `knowledge-*.md` files (30 MB/file) | Paid plans use automatic retrieval (RAG) across the full pack; on Free plans without RAG, upload `knowledge-01-workflow.md` and `knowledge-04-index-and-templates.md` for planning within a 200K context window |
| **Perplexity Projects** | Paste `core.md` (fits the 8,000-character limit) | Upload all 4 `knowledge-*.md` files | High file limit; works with full pack |

For a project that already exists, also upload its `AGENTS.md` (the project's rules and the summary of its decisions)
and `records/plan.md` as knowledge files. Without them the assistant knows neither the project's rules nor what is
already decided. Upload them again when they change.

## Generation and updates

The knowledge files are generated from `.agents/skills/` by `scripts/chat_package.py` (DOC-13); never edit them by
hand. Every skill's version notes ("Traps") and rules come in automatically from the single source.

```bash
scripts/dev scripts/chat_package.py --check
```

`chat/` is template-owned: `scripts/update_standards apply` updates it together with `.agents/skills/` while
respecting pruned building blocks.
