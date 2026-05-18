# Тестовая стратегия my-code

## 1. Общая архитектура тестирования

```
┌─────────────────────────────────────────────────────┐
│                    CI (GitHub Actions)               │
│  ┌─────────────┐  ┌──────────────┐  ┌───────────┐  │
│  │ Go unit     │  │ Python unit  │  │ E2E       │  │
│  │ tests       │  │ tests        │  │ tests     │  │
│  │ (fast)      │  │ (fast)       │  │ (slow)    │  │
│  └──────┬──────┘  └──────┬───────┘  └─────┬─────┘  │
│         │                │                 │        │
│         ▼                ▼                 ▼        │
│  go test -race     pytest           go test -tags=e2e│
│  ./internal/...    tests/           ./e2e/           │
└─────────────────────────────────────────────────────┘
```

**Принципы:**
- **Пирамида тестирования:** много unit (быстрые, изолированные), мало e2e (медленные, интеграционные).
- **Изоляция:** все внешние зависимости (Python sidecar, LLM API, файловая система) мокируются на уровне unit-тестов.
- **Без `sleep()`:** только явные ожидания (context deadline, каналы, `require.Eventually`).
- **Параллельность:** тесты используют `t.Parallel()` где возможно, но не разделяют состояние.

---

## 2. Go unit-тесты (ядро)

### 2.1. Пакет `internal/ipc` (JSON-RPC транспорт)

**Что тестируем:**
- `Transport.Send` / `Receive` цикл: отправка Request, получение Response через stdio mock-процесса.
- `Transport.Close`: закрытие транспорта, ошибка при повторной отправке.
- Контекст: отмена контекста во время Send → `context.Canceled`.
- Конкурентность: несколько последовательных Send (мьютекс).

**Инструменты:**
- `exec.Command("python3", "-c", ...)` — запуск inline Python скрипта как mock-сервера.
- `context.WithTimeout` — защита от зависаний.

### 2.2. Пакет `internal/python` (типизированный клиент)

**Что тестируем:**
- Каждый из 37 методов Python клиента проверяет:
  - Формирование правильного JSON-RPC запроса (method, params).
  - Десериализацию ответа в Go-структуру.
  - Обработку `null` результата (→ `nil` для указателей).
  - Обработку RPC-ошибок (code, message).
- `Client.Close` — не паникует, можно вызывать多次.

**Инструменты:**
- `mockSidecar` — Python3 скрипт, читающий JSON-RPC из stdin и отвечающий предопределёнными ответами.
- Таблица тестов (table-driven tests) для покрытия 37 методов без дублирования.

### 2.3. Пакет `internal/llm` (LLM Provider)

**Что тестируем:**
- Реализации `Provider` интерфейса (OpenAI, Ollama).
- `Complete` — корректный HTTP-запрос, обработка ответа.
- `CompleteStream` — потоковая обработка SSE-событий.
- Ошибки: таймаут, некорректный ключ API, 4xx/5xx ответы.

**Инструменты:**
- `httptest.Server` — mock HTTP-сервер для OpenAI/Ollama API.
- `MockProvider` (в `mock.go`) — для тестов, зависящих от `llm.Provider`.

### 2.4. Пакет `internal/tools` (инструменты)

**Что тестируем:**
- `Registry.Register` / `Get` / `List` / `Count`.
- `Registry.ExecuteByName` — успешный вызов, ошибка "инструмент не найден".
- `Registry.Definitions` — формирование ToolDef списка.

**Инструменты:**
- `MockTool` — реализация `Tool` интерфейса с контролируемым поведением.
- Table-driven тесты.

### 2.5. Пакет `internal/permissions` (разрешения)

**Что тестируем:**
- `Checker.Check` — все 4 режима (allow, deny, ask, plan).
- `Checker.ValidateInput` — валидация параметров.

**Инструменты:**
- `MockChecker` (в `mock.go`) — для тестов, зависящих от `permissions.Checker`.

### 2.6. Пакет `internal/session` (сессии)

**Что тестируем:**
- `Manager.List`, `Create`, `Get`, `Delete`, `Search`.
- `Session.AddMessage`, `History`.
- Граничные случаи: пустая сессия, несуществующий ID.

**Инструменты:**
- `MockManager` + `MockSession` (в `mock.go`).

### 2.7. Пакет `internal/ui` (интерфейс)

**Что тестируем:**
- Контракт интерфейса `UI`: все методы не паникуют на `MockUI`.
- TUI заглушка: `Run` реагирует на отмену контекста.

**Инструменты:**
- `MockUI` (в `mock.go`).

### 2.8. Пакет `internal/app` (склейка)

**Что тестируем:**
- `New` — корректная инициализация, проброс зависимостей.
- `IsReady` — `true` после `New`, `false` если компонент `nil`.
- `Close` — не паникует, закрывает дочерние компоненты.

**Инструменты:**
- Все Mock'и из пакетов выше.

---

## 3. Python unit-тесты (sidecar)

### 3.1. Что тестируем

- Каждый модуль sidecar индивидуально:
  - `ast_analyzer.py` — парсинг Python/JS файлов.
  - `git_commands.py` — git операции (через `gitpython` или mock subprocess).
  - `ollama_manager.py` — HTTP-взаимодействие (через `responses` / `pytest-httpserver`).
  - `project_context.py` — обход файловой системы.
  - `file_diff.py` — diff-логика.
  - `permissions.py` — правила разрешений.
  - `session/` — управление сессиями.
  - `memory/` — CRUD + консолидация + очистка.
  - `skill/` — CRUD навыков.
  - `mcp/` — MCP протокол.

### 3.2. Инструменты

- **pytest** — runner.
- **pytest-asyncio** — для async тестов.
- **responses** / **pytest-httpserver** — mock HTTP.
- **unittest.mock** / **pytest-mock** — mock функций/методов.
- **tmp_path** fixture — для файловых операций.

### 3.3. JSON-RPC протокольные тесты

- `tests/test_jsonrpc_server.py`:
  - Запуск `python -m my_code_python` как subprocess.
  - Отправка JSON-RPC запросов в stdin.
  - Проверка ответов из stdout.
  - Тесты: ping, error handling, invalid JSON.

---

## 4. Integration-тесты (Go ↔ Python sidecar)

### 4.1. Что тестируем

- Реальный цикл: Go IPC клиент ↔ настоящий Python sidecar.
- Health check (Ping).
- AST-анализ реального файла.
- Git-операции (в temp-репозитории).

### 4.2. Mark: `//go:build integration`

- Тесты в `internal/python/integration_test.go` с build tag `integration`.
- Запуск: `go test -tags=integration ./internal/python/`.
- **Не** запускаются в обычном `go test ./...`.

---

## 5. End-to-end тесты

### 5.1. Что тестируем

- Полный цикл: запуск бинарника → инициализация → выполнение команды.
- `go build -o /tmp/my-code ./cmd/my-code/` → запуск с флагами.
- Проверка stdout/stderr, exit code.

### 5.2. Mark: `//go:build e2e`

- Тесты в `e2e/` директории с build tag `e2e`.
- Запуск: `go test -tags=e2e ./e2e/`.
- Используют `exec.Command` для запуска бинарника.

---

## 6. CI прогон (GitHub Actions)

```yaml
name: Tests
on: [push, pull_request]
jobs:
  go-unit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-go@v5
        with: { go-version: '1.22' }
      - run: go test -race -count=1 ./internal/...

  python-unit:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: '3.12' }
      - run: pip install -e ".[dev]"
      - run: pytest tests/ -v --cov=src/my_code_python

  integration:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-go@v5
        with: { go-version: '1.22' }
      - uses: actions/setup-python@v5
        with: { python-version: '3.12' }
      - run: pip install -e ".[dev]"
      - run: go test -tags=integration -count=1 ./internal/python/

  e2e:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-go@v5
        with: { go-version: '1.22' }
      - uses: actions/setup-python@v5
        with: { python-version: '3.12' }
      - run: pip install -e ".[dev]"
      - run: go build -o /tmp/my-code ./cmd/my-code/
      - run: go test -tags=e2e -count=1 ./e2e/
```

---

## 7. Запуск тестов локально

```bash
# Все Go unit-тесты
go test -race -count=1 ./internal/...

# Конкретный пакет
go test -race -v -count=1 ./internal/ipc/
go test -race -v -count=1 ./internal/python/

# Python тесты
pytest tests/ -v

# Integration-тесты (нужен Python sidecar)
go test -tags=integration -v -count=1 ./internal/python/

# Все сразу
make test-all
```

---

## 8. Покрытие (цели)

| Уровень | Покрытие | Метрика |
|---------|----------|---------|
| Go unit | ≥80% | `go test -cover` |
| Python unit | ≥85% | `pytest --cov` |
| Integration | Ключевые сценарии | 10-15 тестов |
| E2E | Основной флоу | 3-5 тестов |

---

## 9. Моки (Go)

Все моки располагаются в том же пакете, что и интерфейс, в файле `mock.go`:

| Пакет | Файл мока | Для чего |
|-------|-----------|----------|
| `internal/llm` | `mock.go` | `MockProvider` |
| `internal/permissions` | `mock.go` | `MockChecker` |
| `internal/session` | `mock.go` | `MockManager` + `MockSession` |
| `internal/ui` | `mock.go` | `MockUI` |
| `internal/tools` | `mock.go` | `MockTool` |

Использование:

```go
// Пример: MockProvider в тесте
llmMock := &llm.MockProvider{
    NameFn: func() string { return "test-model" },
    CompleteFn: func(ctx context.Context, req llm.CompletionRequest) (*llm.CompletionResponse, error) {
        return &llm.CompletionResponse{
            Message: llm.Message{Role: llm.RoleAssistant, Content: "Hello"},
        }, nil
    },
}
```
