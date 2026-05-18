# Skill System

Система навыков (skills) позволяет расширять функционал my-code специализированными инструкциями.

## Обзор

Skills — это Markdown-файлы с YAML frontmatter, которые содержат инструкции для LLM. Они позволяют создавать переиспользуемые навыки для типичных задач (code review, рефакторинг, поиск багов и т.д.).

## Архитектура

```
src/my_code/skill/
├── loader.py      # SkillDef, YAML parser, load/find skills
├── builtin.py     # Встроенные скиллы (commit, review)
├── executor.py    # Выполнение: inline + fork (sub-agent)
└── tools.py       # Инструменты для LLM: Skill, SkillList
```

## Типы скиллов

### 1. Built-in (встроенные)
Поставляются с my-code, реализованы в коде (`skill/builtin.py`):
- **commit** — создание git commit с правильным сообщением
- **review** — code review кода

### 2. Пользовательские
Загружаются из файлов:
- **User-level**: `~/.my-code/skills/*.md`
- **Project-level**: `.my-code/skills/*.md` (в корне проекта)

## Формат скилла

Скилл — это Markdown файл с YAML frontmatter:

```markdown
---
name: review
description: Code review with best practices
triggers:
  - "review"
  - "code review"
  - "check my code"
tools:
  - "read"
  - "grep"
  - "bash"
  - "ast_analyze"
when_to_use: User asks for code review or code quality check
argument_hint: "[file_path or directory]"
context: inline
---

# Code Review Skill

You are an expert code reviewer. Follow these steps:

1. Read the specified file(s) using the read tool
2. Analyze the code for:
   - Code style violations
   - Potential bugs
   - Performance issues
   - Security concerns
3. Use ast_analyze for deeper understanding
4. Provide constructive feedback with specific suggestions
5. Rate the code quality (1-10)

Remember to be constructive and specific in your feedback.
```

### Поля YAML frontmatter

| Поле | Обязательное | Описание |
|------|-------------|----------|
| `name` | ✅ | Уникальное имя скилла |
| `description` | ✅ | Краткое описание |
| `triggers` | ❌ | Список фраз для авто-вызова |
| `tools` | ❌ | Список инструментов, доступных скиллу |
| `when_to_use` | ❌ | Когда использовать этот скилл |
| `argument_hint` | ❌ | Подсказка по аргументам |
| `context` | ❌ | Тип выполнения: `inline` или `fork` |

### Context: inline vs fork

- **inline**: выполняется в текущем контексте чата (по умолчанию)
- **fork**: запускает нового sub-agent для выполнения (изоляция)

## Инструменты (Tool Calling)

### Skill
Выполняет указанный скилл.

**Параметры:**
- `name` (string, required): Имя скилла
- `args` (string, optional): Аргументы для скилла

**Пример:**
```python
Skill(name="review", args="src/main.py")
```

### SkillList
Возвращает список всех доступных скиллов.

**Пример:**
```python
SkillList()
```

## Поиск скиллов

Система ищет скиллы по:
1. **name** — точное совпадение имени
2. **description** — частичное совпадение
3. **triggers** — совпадение с триггерами

При вводе `/skill` работает автодополнение.

## Выполнение скиллов

### Через команду
```bash
/skill review src/main.py
/skill commit "Add new feature"
/skill test tests/
```

### Через tool calling (LLM)
LLM может сам решить вызвать скилл:
```python
Skill(name="review", args="src/")
```

## Создание своего скилла

### 1. Создайте файл

**User-level** (для всех проектов):
```bash
mkdir -p ~/.my-code/skills
nano ~/.my-code/skills/my-skill.md
```

**Project-level** (для конкретного проекта):
```bash
mkdir -p .my-code/skills
nano .my-code/skills/code-review.md
```

### 2. Заполните frontmatter и инструкции

```markdown
---
name: python-refactor
description: Refactor Python code to follow best practices
triggers: ["refactor", "clean code"]
tools: ["read", "edit", "bash", "ast_analyze"]
when_to_use: User asks to refactor or clean up Python code
argument_hint: "<file_path>"
context: inline
---

# Python Refactoring Skill

You are a Python expert. Refactor the given code:

1. Read the file
2. Identify code smells:
   - Long functions (>50 lines)
   - High complexity
   - Missing docstrings
   - No type hints
3. Apply refactoring:
   - Extract long functions
   - Add type hints
   - Add docstrings
   - Simplify complex conditions
4. Run tests to verify
5. Report changes made
```

### 3. Используйте

```bash
/skill python-refactor src/utils.py
```

## Built-in скиллы

### commit
Автоматическое создание git commit с анализом изменений.

**Использование:**
```bash
/skill commit
# или с сообщением
/skill commit "Add user authentication"
```

**Что делает:**
1. Анализирует `git diff`
2. Определяет суть изменений
3. Генерирует осмысленное commit message
4. Выполняет `git add` и `git commit`

### review
Code review кода.

**Использование:**
```bash
/skill review src/main.py
# или для всей директории
/skill review src/
```

**Что делает:**
1. Читает файлы
2. Проверяет стиль, баги, производительность
3. Использует `ast_analyze` для анализа
4. Предоставляет конструктивный фидбек

## Примеры использования

### Пример 1: Code Review
```bash
# Пользователь
/skill review src/chat.py

# my-code выполняет скилл:
# 1. read src/chat.py
# 2. ast_analyze src/chat.py
# 3. Проверяет код
# 4. Возвращает отчет
```

### Пример 2: Авто-коммит
```bash
# Пользователь
/skill commit

# my-code:
# 1. git diff
# 2. Анализ изменений
# 3. Generate commit message
# 4. git add -A && git commit -m "..."
```

### Пример 3: Через LLM
```
User: "Can you review my code in src/tools/?"
LLM: Вызывает Skill(name="review", args="src/tools/")
```

## Executor: inline vs fork

### Inline execution
- Выполняется в текущем контексте
- Имеет доступ ко всей истории чата
- Быстрее, но нет изоляции

### Fork execution (Sub-agent)
- Запускает нового sub-agent
- Полная изоляция контекста
- Может работать параллельно с основным чатом
- Использует `SubAgentManager`

## Структура SkillDef

```python
@dataclass
class SkillDef:
    name: str
    description: str
    triggers: List[str]
    tools: List[str]
    when_to_use: str
    argument_hint: str
    context: str  # 'inline' or 'fork'
    content: str  # Markdown content after frontmatter
    file_path: str
    level: str  # 'user' or 'project'
```

## Лучшие практики

1. **Четкое описание**: `description` должно точно отражать суть
2. **Правильные триггеры**: добавляйте все возможные фразы для вызова
3. **Ограничивайте инструменты**: указывайте только необходимые для скилла
4. **Структурируйте инструкции**: используйте нумерованные списки
5. **Примеры**: добавляйте примеры в инструкцию
6. **Project-specific**: кладите специфичные для проекта скиллы в `.my-code/skills/`

## Отладка

### Проверка доступных скиллов
```bash
/skill list
# или через LLM
SkillList()
```

### Где искать файлы
- User: `~/.my-code/skills/`
- Project: `.my-code/skills/`

### Ошибки загрузки
Скиллы с невалидным YAML frontmatter игнорируются. Проверьте логи.

## Будущие улучшения

- [ ] Skill dependencies (один скилл может вызывать другой)
- [ ] Skill versioning
- [ ] Skill marketplace (шаринг скиллов)
- [ ] Автоматическое определение когда применить скилл (без явного вызова)
