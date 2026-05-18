# my-code

Локальный AI-ассистент для программирования — аналог Claude Code.

## Goal

Создать полноценный локальный AI-ассистент для кодинга, работающий через терминал командой `my-code`.

## Constraints

- Запуск только через терминал, команда `my-code`
- Работать полностью локально (ollama + qwen3.5:9b), облачные провайдеры как опция
- Python 3.11+, uv для зависимостей
- Все новые фичи должны быть покрыты тестами

## Commands

| Команда | Действие |
|---------|----------|
| `/exit`, `/quit`, `/q` | Выйти |
| `/help`, `/h` | Справка |
| `/clear`, `/cls` | Очистить историю |
| `/model <name>` | Сменить модель |
| `/provider <name>` | Сменить провайдера |
| `/stream` | Вкл/выкл потоковый вывод |
| `/autotest` | Вкл/выкл авто-тесты |
| `/tools` | Список инструментов |
| `/info` | Информация о сессии |
| `/tokens` | Показать/скрыть токены |
| `/diff` | Git diff |
| `/diffs` | Изменения за сессию |
| `/commit <msg>` | Git commit |
| `/pr` | Pull Request |
| `/history` | История сессий |
| `/save` | Сохранить историю |
| `/skill <name> [args]` | Выполнить скилл |
| `/permissions <mode>` | Сменить режим (auto/accept-all/manual/plan) |
| `/agents` | Список активных агентов |
| `/memory list` | Список воспоминаний |
| `/memory search <q>` | Поиск в памяти |
| `/memory save <name> <type> <content>` | Сохранить воспоминание |
| `/memory delete <name>` | Удалить воспоминание |

## Architecture

```
src/my_code/
├── cli.py              — CLI entry point + Ollama auto-start
├── chat.py             — Facade: ChatSession (объединяет под-компоненты)
├── chat_controller.py  — ChatController: LLM-провайдер, PromptSession, AgentLoop
├── command_handler.py  — CommandHandler: все /команды (включая /skill, /agents, /permissions)
├── session_manager.py  — SessionManager: сохранение и экспорт сессий
├── config.py           — Pydantic-конфиг (включая memory, skills, subagent, permissions)
├── ollama_manager.py   — Авто-запуск Ollama
├── project_context.py  — Контекст проекта (MY_CODE.md)
├── git_commands.py     — Git diff/commit/pr + защита от коммита sensitive-файлов
├── session_history.py  — История сессий
├── ast_analyzer.py     — AST-анализ Python
├── file_diff.py        — DiffTracker
├── permissions.py       — 🆕 Permission System (auto/accept-all/manual/plan)
├── agent/
│   └── loop.py         — AgentLoop + LoopGuard + NudgeStrategy
├── llm/
│   ├── base.py         — BaseLLMProvider + streaming
│   ├── openai_compat.py — OpenAI API (chat + stream)
│   └── ollama_provider.py — Ollama
├── tools/
│   ├── base.py         — ToolRegistry, хуки, PermissionChecker
│   ├── think/read/write/edit/glob/grep/bash/ast_tool
│   ├── formatting.py   — Авто-форматирование ruff
│   ├── web_fetch.py    — Загрузка веб-страниц + SSRF protection
│   ├── docs_search.py  — Поиск документации
│   ├── memory_tools.py — 🆕 MemorySave/Search/Delete/List
│   ├── skill_tools.py  — 🆕 Skill/SkillList tools
│   └── agent_tools.py  — 🆕 Agent/SendMessage/CheckResult tools
├── memory/             — 🆕 NEW: Memory System
│   ├── store.py        — Save/Load/Search/Delete memories
│   ├── context.py      — Injection in system prompt
│   ├── types.py        — MEMORY_TYPES
│   └── tools.py        — MemorySave/Search/Delete/List
├── skill/              — 🆕 NEW: Skill System
│   ├── loader.py       — SkillDef, YAML parser, load/find
│   ├── builtin.py      — Built-in: commit, review
│   ├── executor.py     — Inline + fork execution
│   └── tools.py        — Skill/SkillList tools
├── subagent/           — 🆕 NEW: Multi-Agent System
│   ├── definitions.py  — AgentDefinition, built-in agents
│   ├── manager.py      — SubAgentManager + SubAgentTask
│   ├── tools.py        — Agent/SendMessage/CheckResult tools
│   └── worktree.py     — Git worktree isolation
├── security/           — 🆕 NEW: Security enhancements
│   ├── injection_detector.py — Prompt injection detection
│   └── ...
├── ui/                — 🆕 NEW: UI package (перенесено из ui_handler.py)
│   ├── handler.py      — UiHandler: Rich-рендеринг
│   ├── messages.py     — Message formatting
│   ├── components/     — UI components
│   └── ...
└── input/             — 🆕 NEW: Input handling
    ├── prompt.py       — PromptSession setup
    ├── completer.py    — Автодополнение команд
    ├── bindings.py     — Key bindings
    └── toolbar.py      — Bottom toolbar
```

## Key Decisions

- **Модель по умолчанию — qwen3.5:9b** — минимальная, поддерживающая tool calling
- **Ollama auto-start** — поиск бинарника, setsid, HTTP polling
- **prompt_toolkit для ввода** — автодополнение `/`, история команд
- **Контекст проекта** — поиск от cwd до корня, приоритет MY_CODE.md > CLAUDE.md
- **DiffTracker** — снепшоты до выполнения, unified diff после, ToolRegistry хуки
- **Форматирование** — только Python, только ruff, опционально
- **История сессий** — JSON, TTL 30 дней
- **Streaming** — chat_stream провайдера, Rich Live Display, только финальный ответ
- **Авто-тесты** — после write/edit .py, поиск test_*.py, результат в историю LLM
- **ChatSession декомпозиция** — God-класс разбит на 5 модулей: UiHandler (UI/рендеринг), ChatController (LLM + ввод), CommandHandler (/команды), SessionManager (сохранение) + ChatSession Facade (связывание)
- **Безопасность BashTool** — allowlist (~70 команд) вместо блоклиста, shell=False, path validation (rm/mv/cp/chmod только внутри cwd), git safety (защита git add), symlink protection
- **Git safety при коммите** — auto-unstage чувствительных файлов (.env*, *.pem, *credentials*, *secret*, *password* и др.) через SENSITIVE_FILE_PATTERNS
- **Обработка ошибок** — except:pass заменены на logging во всех core-модулях
- **Memory System** — два уровня (user + project), Markdown + YAML frontmatter, авто-поиск при запуске
- **Skill System** — YAML frontmatter формат, inline/fork выполнение, встроенные скиллы (commit, review)
- **Multi-Agent System** — специализированные агенты (coder, reviewer, researcher, tester), опциональная изоляция через git worktree
- **Permission System** — 4 режима (auto/accept-all/manual/plan), интеграция с BashTool
- **Loop Protection** — LoopGuard (обнаружение циклов), Auto-Nudge (подталкивание при зависаниях)
- **UI рефакторинг** — выделение ui/ и input/ пакетов, разделение ответственности
- **Security enhancements** — injection detector, SSRF protection в web_fetch

## Security

### Permission System

my-code поддерживает 4 режима работы:
- `auto` — read-only разрешены, опасные операции требуют подтверждения
- `accept-all` — все операции разрешены автоматически
- `manual` — каждая операция требует подтверждения пользователя
- `plan` — только чтение + запись плана в файл

Переключение: `/permissions <mode>`

### BashTool — Allowlist вместо блоклиста
- **Разрешены только команды из allowlist** (~70 команд: git, python, pytest, uv, ruff, npm, cat, ls, curl и др.)
- **shell=False** — команды выполняются как список аргументов через `subprocess.run`, shell-инъекции невозможны
- **Always-blocked**: sudo, su, dd, fdisk, parted, fork bomb, pipe-to-shell
- **Path validation**: rm, mv, cp, chmod работают только внутри `cwd`
- **curl/wget**: запрещена запись в файл (-o, -O, --output)

### Git Safety
- **Защита git add**: блокируется добавление в индекс файлов по паттернам: `.env*`, `*.pem`, `*.key`, `*credentials*`, `*secret*`, `*password*`, `config.yaml`, `.git-credentials`, `*.log`
- **Commit safety**: `_check_sensitive_files()` автоматически делает unstage чувствительных файлов перед коммитом с предупреждением пользователя

### Symlink Protection
- Все файловые инструменты проверяют, что реальный путь (через `os.path.realpath`) находится внутри `cwd`
- Защита от symlink-атак на системные файлы

### Лимиты BashTool
- **Длина команды**: макс. 1000 символов
- **Таймаут**: 30 секунд (настраивается)
- **Вывод**: макс. 100KB (обрезается)

## Test Commands

```bash
# Unit-тесты (все)
uv run pytest tests/ -v --ignore=tests/test_tool_calling.py --ignore=tests/test_ollama_manager.py

# Интеграционные (с Ollama)
uv run pytest tests/test_tool_calling.py tests/test_ollama_manager.py -v

# Core-модули: безопасность BashTool + база инструментов
uv run pytest tests/test_tools_base.py -v

# Core-модули: конфиг и CLI
uv run pytest tests/test_cli_config.py -v

# Конкретный файл
uv run pytest tests/test_web_fetch.py tests/test_docs_search.py tests/test_streaming.py tests/test_agent_auto_test.py -v

# Быстрая проверка синтаксиса
uv run python -m py_compile src/my_code/chat.py
```
