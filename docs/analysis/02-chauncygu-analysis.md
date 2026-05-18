# Analysis: chauncygu/collection — Python Reimplementations + Docs

**Source:** `claude-code-references/chauncygu-claude-code/`
**Agent:** @researcher-pro
**Date:** 2026-05-12

---

## 1. clawspring — Python Reimplementation (WORKING)

### Modules
- `agent.py` — Generator-based agent loop
- `tools.py` — 17 tool implementations
- `tool_registry.py` — Tool registration + execution
- `providers.py` — 10 LLM providers
- `compaction.py` — **Two-layer context compression** 🔑
- `memory/consolidator.py` — AI memory extraction

---

## 2. Two-Layer Context Compaction (CRITICAL)

### Layer 1: Snip
Обрезает старые tool-результаты до 2000 символов. Первые 3 и последние 10 сообщений всегда сохраняются.

### Layer 2: LLM Summarization
Если после snipping всё ещё превышен лимит — вызывает LLM для суммаризации старых раундов.

### Trigger
`estimate_tokens(messages) >= context_limit * 0.75`

**Для my-code:** Текущий `trim_history()` просто обрезает — нужно заменить на двухслойную компактизацию.

---

## 3. Memory Consolidation
AI-извлечение 1-3 воспоминаний из последних 20 сообщений сессии. Интегрируется через `/memory consolidate`.

---

## 4. Original TypeScript Documentation

### Hidden Features
- Killswitch URL — remote disable
- Undercover mode — ANTHROPIC_UNDERCOVER=true
- Telemetry — hashed file paths
- Codenames: Tengu (Sonnet), Capybara (Opus), Fennec (Haiku)

### Roadmap
1. ✅ Remote bridge
2. ✅ Context compaction
3. 🔄 Web UI
4. 🔄 Multi-agent
5. 🔄 MCP ecosystem
6. ❌ Voice
7. ❌ Memory consolidation

---

## 5. Gap Analysis: my-code vs clawspring

### УЖЕ ЕСТЬ ✅
- Agent loop, BaseTool, ToolRegistry
- Memory store, Subagent system, Skill system
- Permissions (4 modes), CLI (20+ commands), Git

### НЕ ХВАТАЕТ ❌
- **Context compaction** — 🔴 HIGH priority
- **Memory consolidation** — 🟡 MEDIUM
- **Parallel tool execution** — 🟡 MEDIUM
- **Tool progress events** — 🟡 MEDIUM
