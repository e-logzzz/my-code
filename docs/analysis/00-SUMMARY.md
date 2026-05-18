# Claude Code Reference Analysis — Summary

**Date:** 2026-05-12
**Sources:** 4 leaked/forked Claude Code repositories cloned from GitHub

## Repositories Analyzed

| # | Repo | Language | Files | Key Value |
|---|------|----------|-------|-----------|
| 1 | codeaashu/claude-code | TypeScript | 2,160 | Полный Claude Code: src/, prompts/, mcp-server/, web/ |
| 2 | MurrayTom/claude-code | TypeScript | 1,903 | Форк (репозиторий отключён, получен через tar) |
| 3 | chauncygu/collection-claude-code-source-code | TS + Python | 4,090 | Python reimplementations + документы + оригинальный TS |
| 4 | yasasbanukaofficial/claude-code | TypeScript | 1,906 | Форк, полная bridge-система |

## Analysis Documents Generated

| # | File | Agent | Focus |
|---|------|-------|-------|
| 01 | `01-codeaashu-analysis.md` | @architect | Полный архитектурный анализ: Tool System, QueryEngine, CLI/UI, Commands, MCP, Prompts |
| 02 | `02-chauncygu-analysis.md` | @researcher-pro | Python reimplementations (clawspring), compaction, memory consolidation, gap analysis |
| 03 | `03-yasasbanukaofficial-analysis.md` | @code-reviewer | Bridge system, session management, transport, auth, error recovery |
| 04 | `04-prompts-and-ui-analysis.md` | @prompt-engineer | Prompts structure, terminal UI patterns, Web UI architecture |
