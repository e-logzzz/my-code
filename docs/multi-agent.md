# Multi-Agent System

Система мульти-агентов позволяет запускать специализированных агентов для параллельного выполнения задач.

## Обзор

Multi-Agent System позволяет распределять задачи между специализированными агентами (coder, reviewer, researcher, tester), которые могут работать параллельно и изолированно.

## Архитектура

```
src/my_code/subagent/
├── definitions.py  # AgentDefinition, built-in agents (coder, reviewer, etc.)
├── manager.py      # SubAgentManager + SubAgentTask
├── tools.py        # Инструменты для LLM: Agent, SendMessage, CheckAgentResult, ListAgentTasks
└── worktree.py     # Git worktree isolation (опционально)
```

## Типы агентов

### Built-in агенты

| Тип | Назначение | Инструменты |
|-----|------------|-------------|
| `general-purpose` | Универсальный агент для общих задач | Все доступные |
| `coder` | Написание и рефакторинг кода | read, write, edit, bash, grep, glob |
| `reviewer` | Code review, проверка качества | read, grep, ast_analyze, bash |
| `researcher` | Поиск информации, анализ | web_fetch, docs_search, read, grep |
| `tester` | Написание и запуск тестов | read, write, edit, bash, grep |

### Создание своего типа агента

Агенты определяются в `subagent/definitions.py` через `AgentDefinition`:

```python
AgentDefinition(
    name="security-auditor",
    description="Security audit of code",
    tools=["read", "grep", "bash", "web_fetch"],
    system_prompt="You are a security expert...",
    model="qwen3.5:9b"  # опционально
)
```

## Инструменты (Tool Calling)

### Agent
Запускает нового агента с задачей.

**Параметры:**
- `prompt` (string, required): Задача для агента
- `subagent_type` (string, optional): Тип агента (coder/reviewer/researcher/tester/general-purpose)
- `model` (string, optional): Модель для агента

**Пример:**
```python
Agent(
    prompt="Review the code in src/tools/ and suggest improvements",
    subagent_type="reviewer"
)
```

### SendMessage
Отправляет сообщение запущенному агенту.

**Параметры:**
- `agent_name` (string, required): Имя агента
- `message` (string, required): Сообщение

**Пример:**
```python
SendMessage(
    agent_name="reviewer-abc123",
    message="Also check for security issues"
)
```

### CheckAgentResult
Проверяет результат выполнения агента.

**Параметры:**
- `agent_name` (string, required): Имя агента

**Пример:**
```python
CheckAgentResult(agent_name="reviewer-abc123")
```

### ListAgentTasks
Возвращает список активных задач агентов.

**Пример:**
```python
ListAgentTasks()
```

## Изоляция (Git Worktree)

Для полной изоляции изменений агентов используется git worktree:

### Включение изоляции

В конфигурации (`~/.config/my-code/config.yaml`):
```yaml
subagent:
  use_worktree: true
  worktree_dir: ".my-code/worktrees"
```

### Как это работает

1. При запуске агента создается новый worktree: `git worktree add .my-code/worktrees/<agent_name>`
2. Агент работает в изолированном дереве
3. После завершения worktree удаляется (или остается для проверки)
4. Изменения не смешиваются между агентами

### Преимущества

- **Изоляция**: изменения одного агента не влияют на других
- **Параллельность**: несколько агентов могут работать одновременно
- **Безопасность**: основная ветка защищена

## Выполнение агентов

### Через команду (inline скиллы)
```bash
/skill review src/main.py
```

### Через tool calling (LLM)
```python
# Запуск агента
Agent(
    prompt="Write unit tests for src/tools/base.py",
    subagent_type="tester"
)

# Проверка результата
CheckAgentResult(agent_name="tester-xyz789")
```

### Через SubAgentManager (программно)
```python
from my_code.subagent.manager import SubAgentManager

manager = SubAgentManager()
task = manager.create_task(
    prompt="Refactor src/agent/loop.py",
    subagent_type="coder"
)
result = manager.wait_for_result(task.agent_name)
```

## SubAgentTask

Структура задачи агента:

```python
@dataclass
class SubAgentTask:
    agent_name: str          # Уникальное имя (например, "coder-abc123")
    prompt: str              # Задача
    subagent_type: str       # Тип агента
    status: str              # 'pending' | 'running' | 'completed' | 'failed'
    result: Optional[str]    # Результат выполнения
    created_at: datetime     # Время создания
    completed_at: Optional[datetime]
    worktree_path: Optional[str]  # Путь к worktree (если используется)
```

## SubAgentManager

Основной класс для управления агентами:

### Методы

- `create_task(prompt, subagent_type, model=None) -> SubAgentTask`: создание задачи
- `get_task(agent_name) -> Optional[SubAgentTask]`: получение задачи
- `list_tasks() -> List[SubAgentTask]`: список всех задач
- `wait_for_result(agent_name, timeout=300) -> str`: ожидание результата
- `cleanup_task(agent_name)`: очистка (удаление worktree)

## Примеры использования

### Пример 1: Code Review через агента
```python
# Запуск reviewer агента
Agent(
    prompt="Review src/tools/ for code quality issues",
    subagent_type="reviewer"
)

# Агент выполняет:
# 1. Читает файлы в src/tools/
# 2. Анализирует код
# 3. Проверяет стиль, баги, производительность
# 4. Возвращает отчет
```

### Пример 2: Параллельная работа
```python
# Запускаем несколько агентов параллельно
Agent(prompt="Write tests for module A", subagent_type="tester")
Agent(prompt="Refactor module B", subagent_type="coder")
Agent(prompt="Review module C", subagent_type="reviewer")

# Проверяем результаты
ListAgentTasks()
```

### Пример 3: С изоляцией (worktree)
```python
# Включено use_worktree=true
# Каждый агент работает в своем worktree
Agent(prompt="Add new feature", subagent_type="coder")
# Создается worktree: .my-code/worktrees/coder-abc123/

# После завершения можно проверить изменения
# и слить их вручную или через /pr
```

## Команды

| Команда | Описание |
|---------|----------|
| `/agents` | Список активных агентов |
| `/agents list` | То же что `/agents` |
| `/agents result <name>` | Проверить результат агента |
| `/agents cleanup <name>` | Очистить задачу агента |

## Конфигурация

`~/.config/my-code/config.yaml`:

```yaml
subagent:
  enabled: true                    # Включить multi-agent систему
  use_worktree: false              # Использовать git worktree для изоляции
  worktree_dir: ".my-code/worktrees"  # Директория для worktrees
  default_timeout: 300             # Таймаут выполнения (секунды)
  max_agents: 5                   # Максимум одновременных агентов
```

## Agent Loop в агентах

Агенты используют тот же AgentLoop, что и основной чат:
- Максимум 20 раундов tool calling
- LoopGuard для защиты от циклов
- Auto-Nudge при зависаниях

## Лучшие практики

1. **Выбирайте правильный тип**: coder для кода, reviewer для проверки
2. **Используйте изоляцию**: для опасных операций включите worktree
3. **Параллельность**: запускайте независимые задачи параллельно
4. **Проверяйте результаты**: всегда проверяйте `CheckAgentResult`
5. **Очистка**: удаляйте завершенные задачи через `cleanup`

## Отличия от скиллов

| Аспект | Skill | Sub-agent |
|--------|-------|-----------|
| Выполнение | В текущем контексте или fork | Всегда отдельный агент |
| Изоляция | Опционально (fork) | Всегда (новый AgentLoop) |
| Worktree | Нет | Опционально |
| Параллельность | Один за раз (inline) | Много одновременно |

## Будущие улучшения

- [ ] Оркестрация: автоматическое распределение задач между агентами
- [ ] Communication: агенты могут общаться друг с другом
- [ ] Shared state: обмен результатами между агентами
- [ ] Agent templates: готовые шаблоны для типичных задач
- [ ] Web UI: мониторинг агентов через веб-интерфейс
