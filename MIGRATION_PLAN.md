# План миграции my-code: Python → Go + Python sidecar

## Решение: Go — новый основной язык

**Почему Go:**
- Идеальное совпадение: CLI + networking + concurrency
- Single binary (~8MB) для дистрибуции
- Bubble Tea TUI — Rich-подобный интерфейс
- Goroutines —天然ная модель для agent loop + streaming + IPC
- MVP за 2-4 месяца (Rust: 6-12 месяцев)
- Cobra + Viper — золотой стандарт CLI

---

## 1. Что переезжает на Go (ядро, ~6,000 LOC)

| Компонент | LOC | Описание |
|---|---|---|
| **CLI entry point** | ~120 | `cli.py` → `cmd/my-code/main.go` + Cobra |
| **ChatSession** | ~430 | Facade сессии → Go struct |
| **ChatController** | ~430 | LLM + ввод + AgentLoop → Go |
| **CommandHandler** | ~1,050 | Все `/команды` → Go |
| **Agent Loop** | ~1,000 | State machine, LoopGuard, Nudge → Go goroutines |
| **LLM Providers** | ~870 | OpenAI, Ollama → Go interface + реализация |
| **Tool Registry + базовые инструменты** | ~2,200 | Registry + Read/Write/Edit/Glob/Grep/Bash/Think/WebFetch/DocsSearch |
| **Permission System** | ~300 | PermissionChecker → Go |
| **Config** | ~500 | Pydantic → Viper (YAML + ENV + CLI) |
| **UI** | ~2,000 | Rich + prompt_toolkit → Bubble Tea + Lipgloss |
| **Sub-Agent система** | ~350 | goroutine-based вместо Python threading |
| **Context compaction** | ~390 | Переписать на Go |

**Итого на Go:** ~9,000 LOC (с учётом тестов)

---

## 2. Что остаётся на Python (sidecar, ~3,000 LOC)

Эти компоненты вызываются из Go через IPC (JSON-RPC over stdio).

| Компонент | LOC | Файл в sidecar | Причина оставить |
|---|---|---|---|
| **AST Analyzer** | ~500 | `src/my_code_python/ast_analyzer.py` | Использует Python `ast` — переносить сложно, не hot path |
| **Git Commands** | ~310 | `src/my_code_python/git_commands.py` | Простая обёртка над `git` CLI, IO-bound |
| **Ollama Manager** | ~310 | `src/my_code_python/ollama_manager.py` | subprocess + HTTP, не критично |
| **Project Context** | ~135 | `src/my_code_python/project_context.py` | Файловая система, IO-bound |
| **File Diff Tracker** | ~150 | `src/my_code_python/file_diff.py` | Только difflib, не hot path |
| **Permissions** | ~300 | `src/my_code_python/permissions.py` | Логика правил, можно и на Go |
| **Session History** | ~390 | `src/my_code_python/session/history.py` | Файловое хранение, IO-bound |
| **Session Manager** | ~240 | `src/my_code_python/session/manager.py` | Оркестрация сессий |
| **Memory System** | ~1,200 | `src/my_code_python/memory/` (6 файлов) | Файловая БД, не hot path |
| **Skill System** | ~500 | `src/my_code_python/skill/` (5 файлов) | Пользовательские плагины могут быть на Python |
| **MCP Client** | ~500 | `src/my_code_python/mcp/` (7 файлов) | Стандартный протокол |
| **Security** | ~150 | `src/my_code_python/security/` | re-based детектор, не критично |

**Итого на Python:** ~5,000 LOC (из них ~3,000 — основная логика, ~2,000 — заглушки для совместимости импортов)

---

## 3. Архитектура после миграции

```
┌───────────────────────────────────────────────┐
│              Go Binary (my-code)               │
│                                                 │
│  cmd/my-code/main.go                            │
│  ├── internal/cli/     (Cobra)                  │
│  ├── internal/config/  (Viper)                  │
│  ├── internal/agent/   (agent loop)             │
│  ├── internal/llm/     (LLM providers)          │
│  ├── internal/tools/   (tool registry + tools)  │
│  ├── internal/chat/    (session + controller)   │
│  ├── internal/ipc/     (JSON-RPC client)        │
│  ├── internal/python/  (типизированная обёртка) │
│  ├── internal/ui/      (Bubble Tea TUI)         │
│  └── internal/app/     (application glue)       │
│                          │                       │
│                  JSON-RPC over stdio             │
│                          │                       │
│  Python Sidecar (subprocess)                    │
│  ├── python -m my_code_python                   │
│  │   ├── ast_analyzer.py                        │
│  │   ├── git_commands.py                        │
│  │   ├── ollama_manager.py                      │
│  │   ├── project_context.py                     │
│  │   ├── file_diff.py                           │
│  │   ├── permissions.py                         │
│  │   ├── session/history.py                     │
│  │   ├── memory/                                │
│  │   ├── skill/                                 │
│  │   └── mcp/                                   │
│  └── JSON-RPC server (server.py)               │
└───────────────────────────────────────────────┘
```

---

## 4. IPC: JSON-RPC over stdio (Go ↔ Python)

```
Go (ядро)                          Python (sidecar)
   │                                      │
   │  spawn: exec("python3", "-m",        │
   │         "my_code_python")            │
   │ ──────────────────────────────────→  │
   │                                      │
   │  stdin: {"jsonrpc":"2.0",            │
   │          "id":1,                     │
   │          "method":"ast.analyze",     │
   │          "params":{"file_path":"..."}}│
   │ ──────────────────────────────────→  │
   │                                      │
   │  stdout: {"jsonrpc":"2.0",           │
   │           "id":1,                    │
   │           "result":{...}}            │
   │ ←────────────────────────────────── │
   │                                      │
   │  stderr: [sidecar] logs, errors      │
   │ (Go читает для диагностики)          │
```

---

## 5. Инкрементальный план (4 фазы)

### Phase 0: Подготовка (2 недели) ← СЕЙЧАС
- [x] **Шаг 1**: Выделить Python sidecar (`src/my_code_python/`)
  - [x] JSON-RPC 2.0 сервер (`server.py`)
  - [x] 37 RPC методов (`handlers.py`)
  - [x] Скопированы модули (memory, skill, mcp, session)
  - [x] Созданы заглушки (agent, tools.base)
  - [x] Проверена работа через stdin/stdout
- [ ] **Шаг 2**: JSON-RPC контракты + Go-клиент (`internal/ipc/client.go`)
- [ ] **Шаг 3**: Go skeleton (Cobra + структура `internal/`)
- [ ] **Шаг 4**: CI/CD (GitHub Actions: Go + Python)
- [ ] **Шаг 5**: Go интерфейсы (LLMProvider, BaseTool, AgentLoop)
- [ ] **Шаг 6**: Bubble Tea boilerplate (Model/Update/View)
- [ ] **Шаг 7**: Тестовая стратегия + моки

### Phase 1: MVP на Go (2 месяца)
**Цель:** Go-ядро с вызовом Python sidecar для AST/Memory/Git

- [ ] Go: Cobra CLI + Viper config
- [ ] Go: Agent Loop (state machine)
- [ ] Go: LLM Provider (OpenAI-compatible, streaming)
- [ ] Go: 6 базовых инструментов (read, write, edit, glob, grep, think)
- [ ] Go: Bubble Tea TUI (минимальный чат)
- [ ] Go: JSON-RPC client ↔ Python sidecar
- [ ] Python sidecar: AST/Memory/Git через IPC
- [ ] Go unit tests + Python pytest

**Критерий:** `my-code chat` работает, модель отвечает, read/write/edit через Go

### Phase 2: Полный функционал (2 месяца)
**Цель:** Feature parity с Python-версией

- [ ] Go: Все 20+ инструментов (bash, web_fetch, docs_search, ...)
- [ ] Go: Permission System (4 режима)
- [ ] Go: Streaming LLM ответов в TUI
- [ ] Go: Bubble Tea TUI (diff panels, spinner, toolbar)
- [ ] Go: LoopGuard + NudgeStrategy
- [ ] Go: Context compaction
- [ ] Go: Multi-Agent System (goroutines)
- [ ] Python sidecar: Session/Memory через IPC

### Phase 3: Чистый Go (1 месяц, опционально)
**Цель:** Убрать Python runtime зависимость

- [ ] Go: AST Analyzer (через go/ast или tree-sitter)
- [ ] Go: Memory System (file-based store)
- [ ] Go: Skill System (plugin через WASM или Go plugin)
- [ ] Go: MCP Client
- **ИЛИ** оставить Python sidecar как опциональную зависимость

---

## 6. Что НЕ нужно переписывать (остаётся как есть)

| Компонент | Причина |
|---|---|
| Логика Permission System | Те же 4 режима, те же проверки — переносится 1:1 |
| Agent Loop алгоритм | Тот же state machine — переписывается синтаксически |
| LLM API контракты | OpenAI-compatible — те же форматы |
| Tool definitions (JSON Schema) | Те же схемы |
| Memory file format | Те же MARKDOWN/YAML файлы |
| Config file format | Тот же config.yaml (Viper совместим) |
| System prompt template | Тот же текст |
| Python sidecar | Любой код, который не мигрируем |

---

## 7. Риски

| Риск | Вероятность | Mitigation |
|---|---|---|
| Bubble Tea TUI не дотягивает до Rich | Средняя | Fallback: простой CLI без TUI |
| JSON-RPC deadlock при параллельных вызовах | Средняя | Mutex + request-id мультиплексация |
| Python subprocess не стартует | Низкая | Graceful degradation, лог в stderr |
| Потеря streaming UX | Низкая | Go channels → Bubble Tea Cmd — нативная поддержка |
| 400+ тестов надо переписывать | Высокая | Phase 1: Go unit + Python pytest параллельно |

---

## 8. Команды для работы

```bash
# Запуск Python sidecar (текущий этап)
cd /home/egor/.my-local-code-asisstant/my-code
PYTHONPATH=src python3 -m my_code_python

# Тест RPC метода
echo '{"jsonrpc":"2.0","id":1,"method":"ping","params":{}}' | \
  PYTHONPATH=src python3 -m my_code_python

# Go build (когда будет реализован)
go build -o my-code ./cmd/my-code/

# Запуск всех тестов
make test-all     # Go tests + Python tests
```
