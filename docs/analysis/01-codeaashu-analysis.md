# Analysis: codeaashu/claude-code — Complete Claude Code Architecture

**Source:** `claude-code-references/codeaashu-claude-code/`
**Agent:** @architect
**Date:** 2026-05-12

---

## 1. Tool System (Tool.ts + tools/)

### Core Type: `Tool<Input, Output, P>`
Claude Code uses a **structural type** (not class hierarchy). Every tool defines ~30 lifecycle methods.

### Key Architecture: `buildTool()` Factory
```typescript
const TOOL_DEFAULTS = {
  isEnabled: () => true,
  isConcurrencySafe: (_input?) => false,
  isReadOnly: (_input?) => false,
  isDestructive: (_input?) => false,
  checkPermissions: (input, _ctx?) => Promise.resolve({ behavior: 'allow', updatedInput: input }),
}
export function buildTool<D extends AnyToolDef>(def: D): BuiltTool<D> {
  return { ...TOOL_DEFAULTS, userFacingName: () => def.name, ...def }
}
```

**Для my-code:** Создать `build_tool()` factory, оборачивающую BaseTool с safe defaults.

### ToolUseContext (~140 props)
Единый объект контекста для каждого вызова: options, abortController, readFileState, messages

### Tool Registry (tools.ts) — 3 уровня
1. `getAllBaseTools()` — 60+ инструментов с feature-gating
2. `getTools(permissionContext)` — фильтрация по deny rules
3. `assembleToolPool()` — слияние built-in + MCP, дедупликация

---

## 2. QueryEngine.ts (1297 lines)

Top-level orchestrator для сессии. State persist между `submitMessage()`.

### Context Management Pipeline
1. `applyToolResultBudget()` — per-message budget
2. `snipCompactIfNeeded()` — обрезка с protected tail
3. `microcompact()` — cached editing
4. `contextCollapse()` — projection-based compression
5. `autocompact()` — LLM-based summarization

### Streaming Tool Execution
Инструменты запускаются пока модель ещё стримит — критическая UX-оптимизация.

---

## 3. MCP Integration (23 файла)

5-state connection machine: `Pending → NeedsAuth → Connected | Failed | Disabled`

Транспорты: stdio, sse, http, ws, sdk

Normalization tool names: `mcp__server__toolname`

---

## 4. Priority Patterns for my-code

### Phase 1
1. ToolContext dataclass
2. FileStateCache LRU с mtime staleness
3. Formal state machine для agent/loop.py
4. build_tool() factory
5. Progress event system
6. Streaming tool execution

### Phase 2
7. Two-phase permission validation + wildcard matching
8. Output persistence для больших результатов
9. Command queue with priority

### Phase 3
10. MCP integration
11. Auto-compaction
12. Bridge/IDE integration
