# my-code 🤖

**Локальный AI-ассистент для программирования** — аналог Claude Code.

Работает полностью локально через Ollama + Laguna XS.2. Поддерживает tool calling:
чтение/запись файлов, выполнение команд, поиск по коду.

## Быстрый старт

```bash
# 1. Установи Ollama: https://ollama.ai
# 2. Скачай модель (рекомендуется):
ollama pull laguna-xs.2:q4_K_M

# 3. Запусти Ollama:
ollama serve

# 4. Запусти my-code:
my-code
```

## Установка

```bash
# Клонировать и настроить
cd /home/egor/Рабочий\ стол/coding/my-code
uv sync

# my-code уже доступен как команда
my-code --version
```

Убедитесь, что `~/.local/bin` есть в `PATH`:
```bash
export PATH="$HOME/.local/bin:$PATH"
```

## Использование

```bash
# Интерактивный чат (с локальной моделью по умолчанию)
my-code

# С конкретной моделью
my-code --model granite4.1:8b

# С облачным провайдером
my-code --provider openai --model gpt-4o
```

### Системные команды

| Команда | Описание |
|---------|----------|
| `/exit`, `/quit`, `/q` | Выйти из чата |
| `/help`, `/h` | Справка |
| `/clear`, `/cls` | Очистить историю |
| `/model <name>` | Переключить модель |
| `/provider <name>` | Сменить провайдера |
| `/tools` | Список инструментов |
| `/info` | Информация о сессии |
| `/tokens` | Показать/скрыть токены |
| `/save` | Сохранить историю |

## Tool Calling (инструменты)

my-code поддерживает 7 инструментов, которые LLM может вызывать:

| Инструмент | Назначение |
|-----------|------------|
| **think** | Внутренний монолог — подумать перед действием |
| **read** | Чтение файлов (с offset/limit) |
| **write** | Создание и перезапись файлов |
| **edit** | Точная замена текста в файлах (как Claude Code) |
| **glob** | Поиск файлов по glob pattern |
| **grep** | Поиск содержимого в файлах по regex |
| **bash** | Выполнение bash-команд (с защитой) |

Агент автоматически определяет, нужно ли вызвать инструмент, и делает цикл:
**запрос → вызов инструмента → результат → ... → финальный ответ**

## Рекомендуемая модель

| Железо | Модель | Размер | Установка |
|--------|--------|--------|-----------|
| **24GB+ RAM** | Laguna XS.2 🥇 | 23GB | `ollama pull laguna-xs.2:q4_K_M` |
| **12-16GB RAM** | Granite 4.1:8b 🥇 | 5.3GB | `ollama pull granite4.1:8b` |
| **8-12GB RAM** | Qwen3.5:9b | 6.6GB | `ollama pull qwen3.5:9b` |
| **8GB RAM** | Granite 4.1:3b | 2.1GB | `ollama pull granite4.1:3b` |

**Laguna XS.2** спроектирована специально для agentic coding на локальной машине.
MoE архитектура: 33B total, 3B active. SWE-bench Verified: 68.2%.

## Поддерживаемые провайдеры

| Провайдер | Тип | API ключ | Команда |
|-----------|-----|----------|---------|
| **ollama** | Локальный | Не требуется | По умолчанию |
| **openai** | Облачный | `OPENAI_API_KEY` | `--provider openai` |
| **openrouter** | Облачный | `OPENROUTER_API_KEY` | `--provider openrouter` |
| **anthropic** | Облачный | `ANTHROPIC_API_KEY` | `--provider anthropic` |

## Конфигурация

`~/.config/my-code/config.yaml`:

```yaml
llm:
  provider: ollama              # ollama | openai | anthropic | openrouter
  model: laguna-xs.2            # или granite4.1:8b, qwen3.5:9b, gpt-4o
  api_key: null
  base_url: "http://localhost:11434/v1"
  max_tokens: 8192
  temperature: 0.3              # Для кода лучше низкая температура

ui:
  syntax_highlight: true
  show_tokens: false
  compact_mode: false
```

Приоритет: **YAML** < **Переменные окружения** < **Аргументы CLI**

Переменные: `MY_CODE_PROVIDER`, `MY_CODE_MODEL`, `MY_CODE_API_KEY`, `MY_CODE_BASE_URL`

## Архитектура

```
my-code/
├── pyproject.toml
├── src/my_code/
│   ├── __init__.py
│   ├── __main__.py
│   ├── cli.py                  # CLI entry point
│   ├── chat.py                 # Чат-цикл + AgentLoop
│   ├── config.py               # Конфигурация
│   ├── agent/
│   │   └── loop.py             # AgentLoop (LLM → tools → LLM)
│   ├── llm/
│   │   ├── base.py             # BaseLLMProvider + data models
│   │   ├── openai_compat.py    # OpenAI-совместимый API
│   │   └── ollama_provider.py  # Ollama API
│   └── tools/
│       ├── base.py             # ToolCall, ToolRegistry, BaseTool
│       ├── think.py            # Внутренний монолог
│       ├── read.py             # Чтение файлов
│       ├── write.py            # Запись файлов
│       ├── edit.py             # Редактирование (exact match)
│       ├── glob_tool.py        # Поиск файлов
│       ├── grep.py             # Поиск содержимого
│       └── bash.py             # Выполнение команд
```

## Безопасность

- **Path traversal**: все файловые инструменты проверяют, что путь внутри `cwd`
- **Symlink protection**: resolve + проверка parents
- **Bash safety**: блокировка `rm -rf /`, fork bombs, `sudo`, `mkfs`, `dd`
- **Таймауты**: все bash-команды с timeout (по умолчанию 30с)
- **Лимит истории**: максимум 100 сообщений, system prompt сохраняется
- **Лимит раундов**: максимум 20 раундов tool calling

## Разработка

```bash
# Установка
uv sync

# Тесты
uv run python /tmp/my_code_test.py

# Запуск
uv run python -m my_code
```

## Roadmap

- [x] Базовый чат с LLM
- [x] Tool calling (7 инструментов)
- [x] Agent Loop (LLM → tools → LLM)
- [x] Локальная LLM по умолчанию (Ollama + Laguna XS.2)
- [ ] Контекст проекта (CLAUDE.md / MY_CODE.md)
- [ ] Sub-agent система (распределение задач)
- [ ] MCP (Model Context Protocol) поддержка
- [ ] Память между сессиями
- [ ] Режим pipe (одноразовые промпты)
- [ ] AST-анализ кода
