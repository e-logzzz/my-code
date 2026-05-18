# Implementation Plan: Claude Code Patterns → my-code

**Based on analysis of:** codeaashu, MurrayTom, chauncygu, yasasbanukaofficial
**Date:** 2026-05-12

---

## Phase 1: Tool Calling + Agent Loop (HIGHEST PRIORITY)

### 1.1 ToolContext Dataclass
**Source:** codeaashu/src/Tool.ts:158-300 — ToolUseContext
**File:** `src/my_code/tools/context.py` (NEW)
**Desc:** Единый объект контекста для всех tool вызовов (options, abort, messages, file cache)

### 1.2 FileStateCache
**Source:** codeaashu/src/utils/fileStateCache.ts
**File:** `src/my_code/tools/file_state.py` (NEW)
**Desc:** LRU-кэш с mtime-проверкой для предотвращения stale reads

### 1.3 Formal State Machine for Agent Loop
**Source:** codeaashu/src/query.ts:204-217 — State dataclass + transitions
**File:** `src/my_code/agent/loop.py` (MODIFY)
**Desc:** Рефакторинг AgentLoop в формальную state machine с recovery paths

### 1.4 build_tool() Factory
**Source:** codeaashu/src/Tool.ts:783-792
**File:** `src/my_code/tools/base.py` (MODIFY)
**Desc:** Factory-функция, оборачивающая BaseTool с safe defaults

### 1.5 Two-Layer Context Compaction
**Source:** chauncygu/clawspring/compaction.py
**File:** `src/my_code/agent/compaction.py` (NEW)
**Desc:** Layer 1 Snip + Layer 2 LLM Summarization при >75% контекста

### 1.6 ToolName Enum + prompt_description()
**Source:** codeaashu/prompts/ + Tool.prompt() pattern
**File:** `src/my_code/tools/names.py` (NEW) + `tools/base.py` (MODIFY)
**Desc:** Enum вместо magic strings, метод prompt_description() на каждом tool

---

## Phase 2: System Prompt + Permissions + UI

### 2.1 Extended System Prompt (10-section)
**Source:** codeaashu/constants/prompts.ts
**File:** `src/my_code/agent/prompts.py` (NEW)
**Desc:** 10-секционная структура (Identity, Tools, Env, Memory, Guidelines, etc.)

### 2.2 Two-Phase Permission Validation
**Source:** codeaashu/src/Tool.ts:489-503
**File:** `src/my_code/permissions.py` (MODIFY)
**Desc:** validate_input() + check_permissions() + wildcard matching

### 2.3 Progress Event System
**Source:** codeaashu/src/query.ts:561-568
**File:** `src/my_code/tools/events.py` (NEW)
**Desc:** Async generator yield ToolProgress событий

### 2.4 Output Persistence
**Source:** codeaashu/BashTool.tsx — >30K chars → disk
**File:** `src/my_code/tools/base.py` (MODIFY)
**Desc:** При превышении лимита — сохранять в файл, возвращать preview

---

## Phase 3: MCP + Memory + Bridge

### 3.1 MCP Support (stdio transport)
**Source:** codeaashu/services/mcp/
**File:** `src/my_code/mcp/` (NEW)
**Desc:** MCP client, connection state machine, tool name normalization

### 3.2 Memory Consolidation
**Source:** chauncygu/clawspring/memory/consolidator.py
**File:** `src/my_code/memory/consolidator.py` (NEW)
**Desc:** AI-извлечение воспоминаний, `/memory consolidate` command

### 3.3 Parallel Tool Execution
**Source:** clawspring concurrent_safe pattern
**File:** `src/my_code/agent/loop.py` (MODIFY)
**Desc:** ThreadPoolExecutor для concurrent_safe инструментов

### 3.4 Bridge System Foundation
**Source:** yasasbanukaofficial/src/bridge/
**File:** `src/my_code/bridge/` (NEW)
**Desc:** Базовая архитектура для будущей IDE интеграции

---

## Dependency Graph

```
Phase 1                    Phase 2                 Phase 3
─────────────────────────────────────────────────────────────
1.1 ToolContext ──────┐
                      ├──→ 2.1 System Prompt ──→ 3.1 MCP
1.2 FileStateCache ───┘                         3.2 Memory Consol.
1.3 State Machine ────→ 2.2 Permissions ────→ 3.3 Parallel Tools
1.4 build_tool() ────→ 2.3 Progress Events     3.4 Bridge
1.5 Compaction
1.6 ToolName Enum ──→ 2.4 Output Persistence
```

---

## Files Changed

| Phase | New Files | Modified Files | Subagents |
|-------|-----------|----------------|-----------|
| 1 | 5 | 2 | @architect, @fixer, @tester |
| 2 | 2 | 2 | @architect, @prompt-engineer, @security-auditor |
| 3 | 4 | 1 | @architect, @fixer, @tester |
| **Total** | **11** | **5** | **7+ invocations** |

---

## Priorities

1. **HIGH (Phase 1):** State Machine + Compaction
2. **HIGH (Phase 1):** ToolName Enum + prompt_description()
3. **MEDIUM (Phase 2):** System Prompt rewrite
4. **MEDIUM (Phase 2):** Progress Events
5. **LOW (Phase 3):** MCP, Memory Consolidation, Bridge
