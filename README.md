# my-code 🤖

**Локальный AI-ассистент для программирования** — аналог Claude Code, работающий через терминал командой `my-code`.

100% локально (Ollama + любая модель). Никакие данные не уходят с вашей машины.

---

## Содержание

- [Быстрый старт](#быстрый-старт)
- [Установка](#установка)
- [Использование](#использование)
- [Системные команды](#системные-команды)
- [Инструменты (Tool Calling)](#инструменты-tool-calling)
- [Agent Loop](#agent-loop)
- [Loop Protection](#loop-protection)
- [Потоковый вывод (Streaming)](#потоковый-вывод-streaming)
- [Авто-запуск тестов](#авто-запуск-тестов)
- [Контекст проекта](#контекст-проекта)
- [Memory System](#memory-system)
- [Skill System](#skill-system)
- [Multi-Agent System](#multi-agent-system)
- [Permission System](#permission-system)
- [Git-интеграция](#git-интеграция)
- [История сессий](#история-сессий)
- [AST-анализ кода](#ast-анализ-кода)
- [Отслеживание изменений (Diff)](#отслеживание-изменений-diff)
- [Авто-форматирование](#авто-форматирование)
- [WEB / Docs поиск](#web--docs-поиск)
- [Рекомендуемые модели](#рекомендуемые-модели)
- [Провайдеры](#провайдеры)
- [Конфигурация](#конфигурация)
- [Безопасность](#безопасность)
- [Архитектура](#архитектура)
- [Подробная документация](#подробная-документация)
- [Разработка](#разработка)
- [Roadmap](#roadmap)

---

## Быстрый старт

```bash
# 1. Установи Ollama: https://ollama.ai
# 2. Скачай модель:
ollama pull qwen3:14b

# 3. Запусти my-code (Ollama стартует автоматически):
my-code
```

**my-code автоматически:**
- Запускает Ollama сервер (если не запущен)
- Загружает контекст проекта из `MY_CODE.md` / `CLAUDE.md`
- Сохраняет историю сессий
- Подсвечивает синтаксис кода в ответах

---

## Установка

```bash
# Клонировать
git clone <url> /home/egor/Рабочий\ стол/coding/my-code
cd /home/egor/Рабочий\ стол/coding/my-code

# Установить зависимости
uv sync

# my-code доступен как команда
my-code --version
```

Убедитесь, что `~/.local/bin` в `PATH`:
```bash
export PATH="$HOME/.local/bin:$PATH"
```

### Зависимости

| Пакет | Зачем |
|-------|-------|
| `openai>=1.0.0` | OpenAI-совместимый API (Ollama, OpenRouter, etc.) |
| `rich>=13.0.0` | Красивый терминальный вывод |
| `pydantic>=2.0.0` | Конфигурация и data models |
| `pyyaml>=6.0` | YAML-конфиг |
| `httpx>=0.25.0` | HTTP-запросы (Ollama статус, web_fetch) |
| `prompt-toolkit>=3.0.0` | Автодополнение команд, история ввода |
| `ruff>=0.11.0` (dev) | Авто-форматирование Python |
| `beautifulsoup4>=4.12.0` (optional) | Парсинг HTML для web_fetch |
| `markdownify>=1.0.0` (optional) | Конвертация HTML→Markdown |

---

## Использование

```bash
# Интерактивный чат (локальная модель по умолчанию)
my-code

# С конкретной моделью
my-code --model granite4.1:8b

# С облачным провайдером
my-code --provider openai --model gpt-4o

# Тихий режим (без приветствия)
my-code --quiet
```

### Пример сессии

```
╭─ my-code > напиши python скрипт для подсчёта строк в py-файлах
╰─

🔧 think
🔧 write `counter.py`
🔧 bash `python counter.py`

Вот скрипт `counter.py`:
```python
# ...код...
```

ℹ️ Файл отформатирован через ruff
```

---

## Системные команды

| Команда | Описание |
|---------|----------|
| `/exit`, `/quit`, `/q` | Выйти из чата |
| `/help`, `/h` | Полная справка |
| `/clear`, `/cls` | Очистить историю чата |
| `/model <name>` | Переключить модель |
| `/provider <name>` | Сменить провайдера |
| `/stream` | Вкл/выкл потоковый вывод |
| `/autotest` | Вкл/выкл авто-тесты после изменений |
| `/tools` | Показать доступные инструменты |
| `/info` | Информация о сессии |
| `/tokens` | Показать/скрыть токены |
| `/diff` | Показать git diff (staged + unstaged) |
| `/diffs` | Изменения файлов за текущую сессию |
| `/commit <msg>` | Создать git commit |
| `/pr` | Создать Pull Request |
| `/history` | Список сессий |
| `/history search <q>` | Поиск по сессиям |
| `/history load <id>` | Загрузить сессию |
| `/history delete <id>` | Удалить сессию |
| `/save` | Сохранить историю в JSON |
| `/skill <name> [args]` | Выполнить скилл |
| `/permissions <mode>` | Сменить режим доступа (auto/accept-all/manual/plan) |
| `/agents` | Список активных агентов |
| `/memory` | Управление памятью (list/search/save/delete) |

Подсказки команд работают при вводе `/` — выпадающий список с фильтрацией.

---

## Инструменты (Tool Calling)

my-code предоставляет LLM **20+ инструментов** для взаимодействия с вашим проектом:

### Файловая система

| Инструмент | Назначение | Параметры |
|-----------|------------|-----------|
| **read** | Чтение файлов с поддержкой offset/limit | `file_path`, `offset?`, `limit?` |
| **write** | Создание и перезапись файлов | `file_path`, `content` |
| **edit** | Точная замена текста (как Claude Code) | `file_path`, `old_string`, `new_string` |
| **glob** | Поиск файлов по glob pattern | `pattern`, `path?` |
| **grep** | Поиск содержимого по regex | `pattern`, `include?`, `path?` |

### Терминал

| Инструмент | Назначение | Параметры |
|-----------|------------|-----------|
| **bash** | Выполнение bash-команд (с защитой) | `command`, `description?`, `timeout?` |

### Анализ

| Инструмент | Назначение | Параметры |
|-----------|------------|-----------|
| **think** | Внутренний монолог модели | `thought` |
| **ast_analyze** | AST-анализ Python-файлов | `file_path` |

### Интернет

| Инструмент | Назначение | Параметры |
|-----------|------------|-----------|
| **web_fetch** | Получение веб-страниц (HTML→Markdown) | `url`, `selector?` |
| **docs_search** | Поиск документации (PyPI, npm, Rust, Web) | `query`, `source?`, `max_results?` |

### Memory System 🆕

| Инструмент | Назначение | Параметры |
|-----------|------------|-----------|
| **MemorySave** | Сохранение воспоминания | `name`, `type`, `content` |
| **MemorySearch** | Поиск релевантных воспоминаний | `query` |
| **MemoryDelete** | Удаление воспоминания | `name` |
| **MemoryList** | Список всех воспоминаний | - |

### Skill System 🆕

| Инструмент | Назначение | Параметры |
|-----------|------------|-----------|
| **Skill** | Выполнение скилла | `name`, `args?` |
| **SkillList** | Список доступных скиллов | - |

### Multi-Agent System 🆕

| Инструмент | Назначение | Параметры |
|-----------|------------|-----------|
| **Agent** | Запуск суб-агента | `prompt`, `subagent_type?` |
| **SendMessage** | Отправка сообщения агенту | `agent_name`, `message` |
| **CheckAgentResult** | Проверка результата агента | `agent_name` |
| **ListAgentTasks** | Список активных задач | - |

---

## Agent Loop

Агент автоматически делает цикл:
```
запрос → LLM думает → вызывает инструменты → читает результаты → повторяет → финальный ответ
```

**Характеристики:**
- Максимум **20 раундов** tool calling (настраивается)
- Максимум **5 инструментов** за раунд
- Автоматическое обнаружение: если модель вернула tool_calls — выполняем и продолжаем
- Если модель вернула текст — это финальный ответ

### Loop Protection

Система защиты от зацикливания (см. [Loop Protection](#loop-protection)):
- **Loop Guard**: отслеживание повторяющихся вызовов инструментов
- **Auto-Nudge**: подталкивание модели при неоптимальных паттернах
- Автоматическая остановка при обнаружении циклических паттернов

### Хуки ToolRegistry

Система поддерживает хуки до/после выполнения инструментов:
- **on_before_execute**: снепшот файла для diff
- **on_after_execute**: авто-форматирование + запись diff

---

## Потоковый вывод (Streaming)

`/stream` — переключает режим вывода.

**Без streaming:** модель генерирует весь ответ → Rich рендерит Markdown.
**Со streaming:** токены бегут в реальном времени через Rich Live Display.

```
💭 Генерация... 
┌──────────────────────────────────────┐
│ Вот Python скрипт для п...           │
│  ──Токены появляются один за одним── │
└──────────────────────────────────────┘
```

**Как это работает:**
- `OpenAICompatibleProvider.chat_stream()` — использует `stream=True` в OpenAI SDK
- `AgentLoop.run_stream()` — итератор, выдающий события: `token`, `tool_call`, `tool_result`, `done`
- `ChatSession._run_streaming()` — Rich Live Display для потокового вывода
- Tool calling раунды работают синхронно, стримится только финальный текст

**Поддержка провайдеров:**
- OpenAI-совместимые (OpenAI, OpenRouter, Ollama) — полноценный streaming
- BaseLLMProvider — fallback (выдаёт всё сразу)

---

## Авто-запуск тестов

`/autotest` — включает режим, при котором после каждого write/edit Python-файла AgentLoop автоматически запускает `pytest` и передаёт результат LLM.

**Логика:**
1. LLM пишет/редактирует `.py` файл
2. AgentLoop определяет изменённые файлы
3. Ищет соответствующие тест-файлы (`test_*.py`)
4. Запускает: `pytest <test_file> -x --timeout=30`
5. Если тесты упали — модель видит ошибку и может её исправить в следующем раунде

**Конфигурация:**
```yaml
agent:
  auto_test: false                    # По умолчанию выключено
  auto_test_command: "pytest {path} -x --timeout=30 2>&1 || true"
```

---

## Контекст проекта

my-code автоматически ищет файлы контекста проекта при запуске (от cwd до корня `/`):

| Файл | Приоритет |
|------|-----------|
| `MY_CODE.md` | 🥇 Высший |
| `CLAUDE.md` | 🥈 |
| `.my-code.md` | 🥉 |
| `.claude.md` | 4 |

**Формат MY_CODE.md:**
```markdown
# Project Title

## Goal
Описание цели проекта.

## Progress
- [x] Что сделано
- [ ] Что осталось

## Key Decisions
- Почему выбрана архитектура X
```

Секции парсятся и добавляются в system prompt как:
```
<context>
# Project Context
## Goal
...
</context>
```

---

## Memory System

my-code теперь имеет систему долгосрочной памяти для сохранения контекста между сессиями:

### Возможности

- **Два уровня памяти**:
  - **User-level**: `~/.my-code/memory/` — глобальные воспоминания пользователя
  - **Project-level**: `.my-code/memory/` — воспоминания конкретного проекта
- **Формат**: Markdown файлы с YAML frontmatter (метаданные)
- **Инструменты**: `MemorySave`, `MemorySearch`, `MemoryDelete`, `MemoryList`
- **AI-поиск**: автоматический поиск релевантных воспоминаний при запуске сессии

### Типы воспоминаний

| Тип | Описание |
|-----|----------|
| `rule` | Правила кодинга, конвенции |
| `preference` | Личные предпочтения пользователя |
| `context` | Важный контекст проекта |
| `decision` | Принятые архитектурные решения |
| `fact` | Факты о проекте/коде |

### Использование

```python
# Сохранить воспоминание
MemorySave(name="coding-style", type="rule", content="Always use type hints in function signatures")

# Найти релевантные воспоминания
MemorySearch(query="coding style preferences")

# Удалить воспоминание
MemoryDelete(name="old-preference")

# Показать все воспоминания
MemoryList()
```

### Автоматический поиск

При запуске сессии my-code автоматически ищет релевантные воспоминания и добавляет их в system prompt:
```
<memory>
# User Memories
## coding-style (rule)
Always use type hints in function signatures

## project-arch (context)  
Using FastAPI for backend, React for frontend
</memory>
```

---

## Skill System

my-code поддерживает навыки (skills) — специализированные инструкции для расширения функционала:

### Возможности

- **Built-in скиллы**: `/commit`, `/review` — встроенные навыки
- **Пользовательские скиллы**: загружаются из `~/.my-code/skills/*.md` и `.my-code/skills/*.md`
- **Формат**: Markdown файлы с YAML frontmatter
- **Вызов**: `/skill <name> [args]` или через LLM tool calling

### Структура скилла

```markdown
---
name: review
description: Code review with best practices
triggers: ["review", "code review", "check my code"]
tools: ["read", "grep", "bash", "ast_analyze"]
when_to_use: User asks for code review or code quality check
argument_hint: "[file_path or directory]"
context: inline
---

# Code Review Skill

Conduct a thorough code review:
1. Read the specified file(s)
2. Check for common issues
3. Verify best practices
4. Provide constructive feedback
```

### Поиск и выполнение

- **Поиск**: скиллы ищутся по `name`, `description`, `triggers`
- **Выполнение**: inline (в текущем контексте) или fork (новый sub-agent)
- **Автодополнение**: работает для `/skill` команды

### Пример использования

```bash
# Вызов скилла через команду
/skill review src/main.py

# Вызов через tool calling (LLM решает сам)
Agent(prompt="Review the code in src/", subagent_type="reviewer")
```

---

## Multi-Agent System

Запускайте специализированных агентов для параллельного выполнения задач:

### Типы агентов

| Тип | Назначение |
|-----|------------|
| `general-purpose` | Универсальный агент |
| `coder` | Написание и рефакторинг кода |
| `reviewer` | Code review, проверка качества |
| `researcher` | Поиск информации, анализ |
| `tester` | Написание и запуск тестов |

### Инструменты

- **Agent**: запуск нового агента с задачей
- **SendMessage**: отправка сообщения агенту
- **CheckAgentResult**: проверка результата выполнения
- **ListAgentTasks**: список активных задач

### Изоляция (опционально)

- **Git worktree**: каждый агент работает в отдельном worktree
- **Безопасность**: изоляция изменений между агентами

### Примеры

```python
# Запустить скилл (inline выполнение)
/skill review src/main.py

# Через LLM tool calling — запуск агента
Agent(prompt="Review this code and suggest improvements", subagent_type="reviewer")

# Проверить результат
CheckAgentResult(agent_name="reviewer-abc123")

# Список задач
ListAgentTasks()
```

---

## Permission System

Три режима работы для контроля действий ассистента:

| Режим | Описание |
|-------|----------|
| `auto` | Read-only операции разрешены, опасные bash-команды требуют подтверждения |
| `accept-all` | Все операции разрешены автоматически (как BUILD режим) |
| `manual` | Каждая операция требует подтверждения пользователя |
| `plan` | Только чтение + запись плана в файл (без изменений) |

### Переключение режима

```bash
/permissions auto       # Автоматический режим (по умолчанию)
/permissions accept-all # Разрешить всё
/permissions manual     # Ручной режим
/permissions plan       # Только планирование
```

### Интеграция с BashTool

- В режиме `auto` allowlist команд выполняется без подтверждения
- Опасные команды (не из allowlist) запрашивают подтверждение
- В режиме `accept-all` все проверки отключены

---

## Loop Protection

Защита от бесконечных циклов и неоптимальных паттернов поведения:

### Loop Guard

- **Обнаружение циклов**: отслеживание повторяющихся вызовов инструментов
- **Максимум раундов**: 20 (настраивается)
- **Максимум инструментов за раунд**: 5
- **Автоматическая остановка**: при обнаружении циклического паттерна

### Auto-Nudge

- **Подталкивание модели**: при неоптимальных ответах или зависаниях
- **Анализ паттернов**: обнаружение "зацикливания" на одной задаче
- **Подсказки**: автоматические советы модели для выхода из тупика

---

## Git-интеграция

| Команда | Действие |
|---------|----------|
| `/diff` | Показать staged + unstaged diff (Rich Syntax) |
| `/commit <msg>` | `git add -A` + `git commit -m "<msg>"` |
| `/pr` | Создать Pull Request через `gh pr create` |

Все команды проверяют, находитесь ли вы в git-репозитории.

---

## История сессий

Все сессии автоматически сохраняются в `~/.cache/my-code/sessions/`.

**Команды:**
```
/history              # Список последних 20 сессий
/history search json  # Поиск по содержимому
/history load 20260509_203015  # Загрузить сессию
/history delete 20260509_203015  # Удалить сессию
```

**Формат хранения:**
- JSON-файлы с полной структурой сообщений (включая tool_calls)
- Превью: первые 200 символов первого сообщения
- TTL: 30 дней (авто-очистка при загрузке)
- Лимит: максимум 100 файлов

---

## AST-анализ кода

Инструмент `ast_analyze` выполняет статический анализ Python-файлов:

**Что находит:**
- Функции и классы (включая декораторы, асинхронные)
- Импорты (обычные, from, wildcard)
- Цикломатическую сложность (if/for/while/and/or/try/except/assert/ternary/comprehension)
- Потенциальные проблемы:
  - Слишком длинные функции (>50 строк)
  - Высокая сложность (>10)
  - Слишком много аргументов (>5)
  - Отсутствие docstring у публичных функций/классов
  - `except:`
  - `from module import *`
- Вложенность конструкций

**Пример вывода:**
```
📊 Анализ: script.py
Функции: main (5→20), helper (30→40)
Классы: Config
Импорты: os, sys, json
⚠️ Проблемы:
  - main: высокая сложность (12)
  - helper: слишком длинная (40 строк)
```

---

## Отслеживание изменений (Diff)

Система `DiffTracker` автоматически отслеживает изменения файлов во время сессии:

**Как работает:**
1. Перед write/edit делается снепшот файла
2. После выполнения — unified diff
3. Diff хранится в памяти сессии

**Команды:**
- `/diffs` — показать все изменения за сессию
- `git.auto_summary: true` в конфиге — авто-показ diff после каждого изменения

---

## WEB / Docs поиск

Два новых инструмента для работы с внешними источниками.

### web_fetch

Читает веб-страницы и конвертирует HTML в Markdown:
- Таймаут: 15 секунд
- Лимит: 500KB
- User-Agent: `my-code/0.1`
- Поддержка CSS-селекторов (если есть BeautifulSoup)
- Конвертация через `markdownify` (если установлен) или встроенный fallback

**Пример использования LLM:**
```
web_fetch(url="https://docs.python.org/3/library/functions.html")
```

### docs_search

Поиск документации по публичным API:

| Источник | API | Пример запроса |
|----------|-----|---------------|
| **PyPI** | `pypi.org/pypi/{name}/json` | `requests post json` |
| **npm** | `registry.npmjs.org/-/v1/search` | `react hooks` |
| **Rust** | `crates.io/api/v1/crates` | `tokio async` |
| **Python** | `docs.python.org` | `python threading` |
| **Web** | DuckDuckGo Instant Answer | `latest AI news` |

Авто-определение источника по содержимому запроса.

---

## Рекомендуемые модели

| Железо | Модель | Размер | Tool Calling | Установка |
|--------|--------|--------|:---:|-----------|
| **30GB+ RAM + 12GB VRAM** 🚀 | Qwen3.5:32b | 20GB | ✅ | `ollama pull qwen3.5:32b` |
| **16GB RAM + 8GB VRAM** 🟢 | Qwen3.5:9b | 6.6GB | ✅ | `ollama pull qwen3.5:9b` |
| **16GB RAM** 🟢 | Granite 4.1:8b | 5.3GB | ✅ | `ollama pull granite4.1:8b` |
| **8GB RAM** 🟡 | Granite 4.1:3b | 2.1GB | ❌ | `ollama pull granite4.1:3b` |

> **Важно:** Для tool calling нужна модель, поддерживающая OpenAI-формат function calling.  
> Qwen3.5:9b — минимальная рекомендованная модель для agentic режима.

---

## Провайдеры

| Провайдер | Тип | API ключ | Команда запуска |
|-----------|-----|----------|----------------|
| **ollama** 🏠 | Локальный | Не требуется | `my-code` (по умолчанию) |
| **openai** ☁️ | Облачный | `OPENAI_API_KEY` | `my-code --provider openai --model gpt-4o` |
| **openrouter** ☁️ | Облачный | `OPENROUTER_API_KEY` | `my-code --provider openrouter` |
| **anthropic** ☁️ | Облачный | `ANTHROPIC_API_KEY` | `my-code --provider anthropic` |

Ollama запускается автоматически (OllamaManager):
- Поиск бинарника в `~/.local/bin/`, `PATH` и стандартных путях
- Запуск через `os.setsid` (отдельная сессия)
- Ожидание готовности через HTTP polling
- Проверка наличия модели

---

## Конфигурация

`~/.config/my-code/config.yaml`:

```yaml
llm:
  provider: ollama              # ollama | openai | anthropic | openrouter
  model: qwen3.5:9b            # или granite4.1:8b, gpt-4o, ...
  api_key: null                 # или из MY_CODE_API_KEY / OPENAI_API_KEY
  base_url: "http://localhost:11434/v1"
  max_tokens: 4096
  temperature: 0.7

ui:
  syntax_highlight: true        # Markdown подсветка кода
  show_tokens: false            # Показывать количество токенов
  compact_mode: false           # Компактный режим

formatting:
  enabled: true                 # Авто-форматирование включено
  ruff_enabled: true            # Форматирование Python через ruff
  ruff_args: ""                 # Доп. аргументы ruff format
  auto_format_on_write: true    # Форматировать после write
  auto_format_on_edit: true     # Форматировать после edit

project:
  enabled: true                 # Загрузка контекста проекта
  filename: "MY_CODE.md"        # Имя файла контекста
  max_size: 10000               # Макс. размер (символов)

git:
  enabled: true                 # Git-команды
  auto_summary: false           # Показывать diff после изменений

agent:
  auto_test: false              # Авто-запуск тестов
  auto_test_command: "pytest {path} -x --timeout=30 2>&1 || true"
  stream_output: false          # Потоковый вывод
```

### Переменные окружения

| Переменная | Переопределяет |
|-----------|---------------|
| `MY_CODE_PROVIDER` | `llm.provider` |
| `MY_CODE_MODEL` | `llm.model` |
| `MY_CODE_API_KEY` | `llm.api_key` |
| `MY_CODE_BASE_URL` | `llm.base_url` |
| `MY_CODE_MAX_TOKENS` | `llm.max_tokens` |
| `MY_CODE_TEMPERATURE` | `llm.temperature` |

**Приоритет:** YAML < Переменные окружения < Аргументы CLI

---

## Безопасность

### Permission System

my-code поддерживает 4 режима работы (см. [Permission System](#permission-system)):
- `auto` — read-only разрешены, опасные операции требуют подтверждения
- `accept-all` — все операции разрешены
- `manual` — каждая операция требует подтверждения
- `plan` — только чтение + запись плана

Переключение: `/permissions <mode>`

### BashTool — Allowlist вместо блоклиста
- **Allowlist (~70 команд):** git, python, pytest, uv, ruff, npm, cat, ls, curl, wget и др.
  Всё, чего нет в списке — заблокировано (в отличие от старого блоклиста, где было наоборот)
- **shell=False:** все команды выполняются как список аргументов через `subprocess.run` — shell-инъекции невозможны
- **Always-blocked:** `sudo`, `su`, `dd`, `fdisk`, `parted`, fork bomb (`:(){ }`), pipe-to-shell (`curl | bash`)
- **Path validation:** `rm`, `mv`, `cp`, `chmod` работают только внутри `cwd` (через `os.path.realpath`)
- **curl/wget:** запрещена запись в файл (`-o`, `-O`, `--output`)
- **Таймаут:** 30 секунд (настраивается)
- **Лимит вывода:** 100KB
- **Лимит команды:** 1000 символов

### Git Safety
- **Защита git add:** блокируется добавление в индекс `.env*`, `*.pem`, `*.key`, `*credentials*`, `*secret*`, `*password*`, `config.yaml`, `.git-credentials`, `*.log`
- **Commit safety:** `_check_sensitive_files()` автоматически делает unstage чувствительных файлов перед коммитом с предупреждением

### Path traversal
- Все файловые инструменты проверяют, что реальный путь (через `os.path.realpath`) внутри `cwd`
- Попытка выхода за пределы (`../`, symlink escape) блокируется

### Symlink protection
- Разрешение symlink + проверка всех parents через `os.path.realpath`
- Защита от symlink-атак на системные файлы

### Сессия
- **Лимит истории:** 100 сообщений (system prompt сохраняется)
- **Лимит раундов:** 20 (защита от бесконечных циклов)
- **Лимит инструментов за раунд:** 5

---

## Архитектура

```
my-code/
├── pyproject.toml                  # Зависимости и метаданные
├── src/my_code/
│   ├── cli.py                      # CLI entry point + Ollama auto-start
│   ├── chat.py                     # Facade: ChatSession (объединяет под-компоненты)
│   ├── chat_controller.py          # ChatController: LLM-провайдер, PromptSession, AgentLoop
│   ├── command_handler.py          # CommandHandler: все /команды (включая /skill, /agents)
│   ├── session_manager.py          # SessionManager: сохранение и экспорт сессий
│   ├── ui_handler.py               # UiHandler: Rich-рендеринг интерфейса (устаревший, см. ui/)
│   ├── config.py                   # Pydantic-конфиг (включая memory, skills, subagent)
│   ├── ollama_manager.py           # Авто-запуск Ollama сервера
│   ├── project_context.py          # Загрузка MY_CODE.md/CLAUDE.md
│   ├── git_commands.py             # Git diff/commit/pr + защита sensitive-файлов
│   ├── session_history.py          # Сохранение/поиск сессий
│   ├── ast_analyzer.py             # AST-анализ Python-кода
│   ├── file_diff.py                # Отслеживание изменений файлов
│   ├── permissions.py              # 🆕 Permission System (auto/accept-all/manual/plan)
│   ├── agent/
│   │   └── loop.py                # AgentLoop + LoopGuard + NudgeStrategy
│   ├── llm/
│   │   ├── base.py                 # BaseLLMProvider + data models + chat_stream
│   │   ├── openai_compat.py       # OpenAI-совместимый API (chat + streaming)
│   │   └── ollama_provider.py     # Ollama-специфичный провайдер
│   ├── tools/
│   │   ├── base.py                 # ToolRegistry + кэширование + PermissionChecker
│   │   ├── think/read/write/edit/glob/grep/bash/ast_tool
│   │   ├── formatting.py           # Авто-форматирование через ruff
│   │   ├── web_fetch.py           # + SSRF protection
│   │   ├── docs_search.py         # Поиск документации
│   │   ├── memory_tools.py        # 🆕 MemorySave/Search/Delete/List
│   │   ├── skill_tools.py         # 🆕 Skill/SkillList tools
│   │   └── agent_tools.py         # 🆕 Agent/SendMessage/CheckResult tools
│   ├── memory/                    # 🆕 NEW: Memory System
│   │   ├── store.py               # Save/Load/Search/Delete memories
│   │   ├── context.py             # Injection in system prompt
│   │   ├── types.py               # MEMORY_TYPES
│   │   └── tools.py               # MemorySave/Search/Delete/List
│   ├── skill/                     # 🆕 NEW: Skill System
│   │   ├── loader.py              # SkillDef, YAML parser, load/find
│   │   ├── builtin.py             # Built-in: commit, review
│   │   ├── executor.py            # Inline + fork execution
│   │   └── tools.py               # Skill/SkillList tools
│   ├── subagent/                  # 🆕 NEW: Multi-Agent System
│   │   ├── definitions.py         # AgentDefinition, built-in agents
│   │   ├── manager.py             # SubAgentManager + SubAgentTask
│   │   ├── tools.py               # Agent/SendMessage/CheckResult tools
│   │   └── worktree.py            # Git worktree isolation
│   ├── security/                  # 🆕 NEW: Security enhancements
│   │   ├── __init__.py            # Security module init (exports scan_text)
│   │   └── injection_detector.py  # Prompt injection detection
│   ├── ui/                        # 🆕 NEW: UI package
│   │   ├── handler.py             # UiHandler (перенесен из корня)
│   │   ├── messages.py            # Message formatting
│   │   ├── components/            # UI components
│   │   └── ...
│   └── input/                     # 🆕 NEW: Input handling
│       ├── prompt.py              # PromptSession setup
│       ├── completer.py           # Автодополнение команд
│       ├── bindings.py            # Key bindings
│       └── toolbar.py             # Bottom toolbar
└── tests/
    ├── conftest.py                 # Фикстуры (Ollama провайдеры, ToolRegistry)
    ├── test_tool_calling.py        # 14 тестов — интеграционные с Ollama
    ├── test_ollama_manager.py      # 10 тестов — Ollama auto-start
    ├── test_project_context.py     # 34 теста — контекст проекта
    ├── test_git_commands.py        # 14 тестов — git-интеграция
    ├── test_session_history.py     # 34 теста — история сессий
    ├── test_ast_analyzer.py        # 37 тестов — AST-анализ
    ├── test_file_diff.py           # 18 тестов — DiffTracker
    ├── test_formatting.py          # 17 тестов — авто-форматирование
    ├── test_chat_handlers.py       # 28 тестов — хендлеры chat.py
    ├── test_cli_config.py          # 78 тестов — Config + CLI parser
    ├── test_tools_base.py          # 82 теста — ToolCall, ToolRegistry, BashTool security
    ├── test_agent_auto_test.py     # 11 тестов — авто-тесты + run_stream
    ├── test_web_fetch.py           # 13 тестов — web_fetch tool
    ├── test_docs_search.py         # 12 тестов — docs_search tool
    ├── test_streaming.py           # 7 тестов — streaming
    ├── test_memory.py              # 🆕 Memory System tests
    ├── test_skill.py               # 🆕 Skill System tests
    └── test_subagent.py            # 🆕 Multi-Agent System tests
```

**Всего: 400+ тестов** (unit + integration)

---

## Подробная документация

Подробная документация по новым системам находится в папке `docs/`:

| Документ | Описание |
|----------|----------|
| [docs/memory.md](docs/memory.md) | Memory System — долгосрочная память между сессиями |
| [docs/skills.md](docs/skills.md) | Skill System — создание и использование навыков |
| [docs/multi-agent.md](docs/multi-agent.md) | Multi-Agent System — запуск специализированных агентов |
| [docs/security.md](docs/security.md) | Security — обзор улучшений безопасности |

### Быстрые ссылки

- **Memory System**: сохранение контекста, правил кодинга, принятых решений
- **Skill System**: расширение функционала через пользовательские навыки
- **Multi-Agent**: параллельное выполнение задач изолированными агентами
- **Security**: permission system, защита от инъекций, SSRF, loop protection

---

## Разработка

```bash
# Установка зависимостей
uv sync

# Unit-тесты (без Ollama)
uv run pytest tests/ -v --ignore=tests/test_tool_calling.py --ignore=tests/test_ollama_manager.py

# Интеграционные тесты (нужен работающий Ollama)
uv run pytest tests/test_tool_calling.py tests/test_ollama_manager.py -v

# Все тесты
uv run pytest tests/ -v --ignore=tests/test_ollama_manager.py::TestStartAndWait::test_start_and_wait

# Запуск
uv run my-code

# Линтинг
ruff check src/
ruff format src/ --check
```

---

## Roadmap

### ✅ Реализовано
- [x] Базовый чат с LLM
- [x] Tool calling (20+ инструментов)
- [x] Agent Loop (LLM → tools → LLM), макс 20 раундов
- [x] Ollama auto-start
- [x] Автодополнение команд (prompt_toolkit)
- [x] Контекст проекта (MY_CODE.md / CLAUDE.md)
- [x] Git-интеграция (/diff, /commit, /pr)
- [x] История сессий с авто-сохранением
- [x] AST-анализ Python-кода
- [x] Отслеживание изменений (/diffs)
- [x] Авто-форматирование (ruff)
- [x] WEB-загрузка страниц (web_fetch)
- [x] Поиск документации (docs_search)
- [x] Потоковый вывод (streaming)
- [x] Авто-запуск тестов
- [x] **Безопасность BashTool**: allowlist (~70 команд), shell=False, path validation, git safety, symlink protection
- [x] **Git safety**: защита git add от .env, *.pem, credentials; auto-unstage при коммите
- [x] **Декомпозиция ChatSession**: God-класс разбит на 5 модулей (UiHandler, ChatController, CommandHandler, SessionManager + Facade)
- [x] **except:pass → logging**: core-модули переведены на структурированное логирование
- [x] **Новые тесты**: 137 тестов для core-модулей (test_tools_base.py, test_cli_config.py), всего 400+ тестов
- [x] **Зависимости**: ruff, beautifulsoup4, markdownify — для форматирования и HTML-to-Markdown
- [x] **Модель по умолчанию**: синхронизирована на qwen3:14b
- [x] **Memory System**: долгосрочная память (user + project levels)
- [x] **Skill System**: пользовательские навыки с YAML frontmatter
- [x] **Multi-Agent System**: запуск специализированных агентов
- [x] **Permission System**: 4 режима работы (auto/accept-all/manual/plan)
- [x] **Loop Protection**: Loop Guard + Auto-Nudge
- [x] **UI рефакторинг**: выделение ui/ и input/ пакетов
- [x] **Security enhancements**: injection detector, SSRF protection

### 🚧 В планах
- [ ] MCP (Model Context Protocol) сервер
- [ ] Режим pipe (одноразовые промпты)
- [ ] Поддержка картинок (multimodal)
- [ ] Поддержка audio (voice input)
- [ ] Advanced memory: векторный поиск, embeddings
- [ ] Distributed agents: оркестрация нескольких агентов
