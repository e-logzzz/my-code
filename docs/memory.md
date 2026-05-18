# Memory System

Система долгосрочной памяти my-code позволяет сохранять и извлекать контекст между сессиями.

## Обзор

Memory System предоставляет механизм для сохранения важной информации о проекте, предпочтениях пользователя и принятых решениях. Воспоминания автоматически подгружаются в системный промпт при запуске новой сессии.

## Архитектура

```
src/my_code/memory/
├── store.py          # Сохранение, загрузка, поиск, удаление воспоминаний
├── context.py        # Внедрение воспоминаний в system prompt
├── types.py          # Типы воспоминаний (MEMORY_TYPES, PROCESSING_TYPES)
├── tools.py          # Инструменты для LLM
├── consolidator.py   # Dream system: сканирование, консолидация, очистка
└── __init__.py       # Экспорт всех публичных API
```

## Уровни памяти

Система поддерживает два уровня хранения воспоминаний:

### 1. User-level (глобальный)
- **Путь**: `~/.my-code/memory/`
- **Назначение**: глобальные настройки и предпочтения пользователя
- **Примеры**: стиль кодирования, предпочитаемые библиотеки, общие правила

### 2. Project-level (локальный)
- **Путь**: `.my-code/memory/` (в корне проекта)
- **Назначение**: специфичные для проекта воспоминания
- **Примеры**: архитектурные решения, особенности проекта, контекст доменной области

## Формат файлов

Воспоминания хранятся в Markdown файлах с YAML frontmatter:

```markdown
---
name: coding-style
type: rule
created: 2026-05-11T10:30:00
---

# Coding Style Rules

Always use type hints in function signatures.
Prefer dataclasses over plain classes for data containers.
Use asyncio for I/O-bound operations.
```

### Поля YAML frontmatter

| Поле | Обязательное | Описание |
|------|-------------|----------|
| `name` | ✅ | Уникальное имя воспоминания |
| `type` | ✅ | Тип воспоминания (см. ниже) |
| `created` | ❌ | Время создания (ISO 8601) |
| `updated` | ❌ | Время последнего обновления |

## Типы воспоминаний

Доступные типы определены в `memory/types.py`:

| Тип | Описание | Примеры |
|-----|----------|---------|
| `rule` | Правила кодинга, конвенции | "Always use type hints" |
| `preference` | Личные предпочтения пользователя | "Prefer pytest over unittest" |
| `context` | Важный контекст проекта | "Using FastAPI for backend" |
| `decision` | Принятые архитектурные решения | "Chose PostgreSQL over MongoDB" |
| `fact` | Факты о проекте/коде | "Main module is in src/my_code/" |

### Processing типы (авто-генерируемые)

Эти типы создаются автоматически системой консолидации:

| Тип | Описание |
|-----|----------|
| `extracted` | Кандидат, извлечённый из сессий, ожидающий консолидации |
| `consolidated` | Объединённое воспоминание из нескольких источников |
| `suggestion` | Предложенное воспоминание, требующее подтверждения пользователя |

## Инструменты (Tool Calling)

### MemorySave
Сохраняет новое воспоминание.

**Параметры:**
- `name` (string, required): Имя воспоминания
- `type` (string, required): Тип (rule/preference/context/decision/fact)
- `content` (string, required): Содержимое воспоминания

**Пример:**
```python
MemorySave(
    name="python-style",
    type="rule",
    content="Always use f-strings instead of .format() or % formatting"
)
```

### MemorySearch
Ищет релевантные воспоминания по запросу.

**Параметры:**
- `query` (string, required): Поисковый запрос

**Пример:**
```python
MemorySearch(query="coding style preferences")
```

**Результат:** Список воспоминаний, отсортированных по релевантности.

### MemoryDelete
Удаляет воспоминание по имени.

**Параметры:**
- `name` (string, required): Имя воспоминания

**Пример:**
```python
MemoryDelete(name="old-preference")
```

### MemoryList
Возвращает список всех сохраненных воспоминаний.

**Пример:**
```python
MemoryList()
```

**Результат:** Список всех воспоминаний с метаданными.

## Автоматический поиск

При запуске сессии my-code автоматически:

1. Загружает все воспоминания из user-level и project-level директорий
2. Ищет релевантные воспоминания на основе контекста проекта
3. Внедряет найденные воспоминания в system prompt в формате:

```
<memory>
# User Memories
## coding-style (rule)
Always use type hints in function signatures

## python-preferences (preference)
Prefer pytest over unittest

# Project Memories
## architecture (decision)
Using FastAPI for backend, React for frontend
</memory>
```

## Команды

| Команда | Описание |
|---------|----------|
| `/memory list` | Показать все воспоминания |
| `/memory search <query>` | Поиск воспоминаний |
| `/memory save <name> <type> <content>` | Сохранить воспоминание |
| `/memory delete <name>` | Удалить воспоминание |
| `/memory consolidate` | Запустить консолидацию памяти (Dream system) |
| `/memory prune [дней]` | Очистить старые воспоминания |
| `/memory stats` | Показать статистику |

## Примеры использования

### Сохранение правила кодирования
```python
MemorySave(
    name="type-hints",
    type="rule",
    content="Always add type hints to function parameters and return values. Use Optional[] for nullable types."
)
```

### Сохранение архитектурного решения
```python
MemorySave(
    name="db-choice",
    type="decision",
    content="Selected PostgreSQL as main database because of ACID compliance and JSONB support for flexible schema."
)
```

### Поиск контекста
```python
# LLM автоматически вызовет при необходимости
MemorySearch(query="database decisions")
```

## Реализация

### store.py
Основной модуль для работы с хранилищем:
- `save_memory(name, type, content, level='user')` — сохранение
- `load_memory(name, level=None)` — загрузка по имени
- `search_memories(query, level=None)` — поиск по содержимому
- `delete_memory(name, level=None)` — удаление
- `list_memories(level=None)` — список всех воспоминаний

### context.py
Модуль для внедрения воспоминаний в системный промпт:
- `inject_memories(system_prompt, project_context)` — добавление релевантных воспоминаний в prompt
- `format_memories_for_prompt(memories)` — форматирование в XML-стиль

### types.py
Определение типов и констант:
- `MEMORY_TYPES` — список допустимых типов
- `MemoryEntry` — dataclass для воспоминания

## Memory Consolidation (Dream System)

Система консолидации памяти (Dream system) автоматически анализирует историю
сессий и извлекает важную информацию для долговременного хранения.

### Архитектура

```
consolidator.py
├── MemoryScanner      # Сканирование сессий, поиск паттернов
├── MemoryConsolidator # Оркестрация полного цикла консолидации
├── MemoryPruner       # Очистка устаревших/противоречивых воспоминаний
└── ConsolidationLock  # Файловая блокировка для координации процессов
```

### Цикл консолидации

1. **Scan** — MemoryScanner анализирует последние N сессий через SessionHistory
2. **Extract** — Извлекает кандидаты 5 типов:
   - Архитектурные решения (выбор БД, фреймворка, подходов)
   - Баги и проблемы (частые ошибки, регрессии)
   - Стиль кода (конвенции, предпочтения форматирования)
   - Предпочтения пользователя (инструменты, подходы)
   - Факты о проекте (структура, зависимости)
3. **Consolidate** — Сохраняет новые воспоминания, объединяет с существующими
4. **Prune** — Удаляет устаревшие (>90 дней), противоречивые, низко-доверительные

### Триггеры консолидации

| Триггер | Описание |
|---------|----------|
| `/memory consolidate` | Ручной запуск через команду |
| После сохранения сессии | Автоматически, если настроено |
| Через LLM инструмент | `MemoryConsolidate()` может быть вызван моделью |

### Пороги консолидации

Настраиваются в `config.yaml` в секции `memory`:

```yaml
memory:
  enabled: true
  consolidation_enabled: true
  consolidation_min_hours: 24        # Min часов между полными циклами
  consolidation_min_sessions: 5      # Min новых сессий для триггера
  consolidation_min_messages: 20     # Min новых сообщений для авто-запуска
  consolidation_max_candidates: 10   # Max кандидатов за одно сканирование
  prune_max_age_days: 90             # Max возраст воспоминаний (дни)
  prune_auto: true                   # Авто-очистка при консолидации
```

### Инструменты для LLM

В дополнение к основным инструментам, доступны:

- `MemoryConsolidate` — запустить полный цикл консолидации
- `MemoryPrune` — очистить старые/противоречивые воспоминания
- `MemoryStats` — показать статистику хранилища

## Лучшие практики

1. **Именуйте осмысленно**: используйте понятные имена (`python-style`, а не `mem1`)
2. **Выбирайте правильный тип**: это помогает в организации и поиске
3. **Храните проектное отдельно**: project-level для специфичного, user-level для общего
4. **Обновляйте при изменениях**: если решение изменилось, обновите воспоминание
5. **Не дублируйте**: проверяйте существующие перед созданием нового

## Будущие улучшения

- [x] Автоматическое создание воспоминаний на основе анализа сессий (Dream system)
- [ ] Векторный поиск (embeddings) для семантического поиска
- [ ] Теги для категоризации
- [ ] Экспорт/импорт
- [ ] Web UI для просмотра и редактирования памяти
- [ ] Интеграция с LLM для семантического извлечения (вместо эвристик) воспоминаний
