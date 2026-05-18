# Analysis: yasasbanukaofficial/claude-code — Bridge System

**Source:** `claude-code-references/yasasbanukaofficial-claude-code/`
**Agent:** @code-reviewer
**Date:** 2026-05-12

---

## 1. Bridge System (31 files)

Remote Control infrastructure — interact with local Claude Code via claude.ai.

### Two Architectures
1. **v1 (Environment-based):** Polling via Environments API
2. **v2 (Env-less):** Direct SSE + HTTP POST to session-ingress

---

## 2. Key Patterns

### Generation-Based Token Refresh
```typescript
const generations = new Map<string, number>()
async function doRefresh(sessionId, gen) {
  const token = await getAccessToken()
  if (generations.get(sessionId) !== gen) return  // stale!
}
```

### FlushGate State Machine
Write-gating — queue messages during initial flush, drain after.

### Crash Recovery (BridgePointer)
JSON file pointer with mtime staleness (4h TTL) + worktree fan-out.

### Four Backoff Strategies
Connection (2s→2min), General (500ms→30s), StopWork, Rate-limit

---

## 3. Python Adaptation

### Module Structure for Bridge
```
bridge/
├── types.py, config.py, api.py
├── messaging.py, transport.py
├── session.py, session_runner.py
├── jwt_utils.py, flush_gate.py
├── capacity_wake.py, pointer.py
```

### Critical Gotchas (TS → Python)
- AbortSignal → asyncio.Event (permanent! use Condition)
- setTimeout → call_later()
- Module singletons → contextvars
