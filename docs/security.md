# Security Enhancements

Обзор улучшений безопасности в my-code.

## Архитектура безопасности

```
src/my_code/
├── permissions.py          # Permission System (auto/accept-all/manual/plan)
├── security/
│   ├── injection_detector.py  # Prompt injection detection
│   └── ...
├── tools/
│   ├── base.py              # ToolRegistry + PermissionChecker
│   ├── bash.py              # BashTool with allowlist + path validation
│   └── web_fetch.py        # + SSRF protection
└── agent/
    └── loop.py             # LoopGuard + NudgeStrategy
```

## Permission System

Четыре режима работы для контроля действий ассистента.

### Режимы

| Режим | Описание | Использование |
|-------|----------|---------------|
| `auto` | Read-only разрешены, опасные bash требуют подтверждения | По умолчанию |
| `accept-all` | Все операции разрешены автоматически | Доверенная среда |
| `manual` | Каждая операция требует подтверждения | Высокая безопасность |
| `plan` | Только чтение + запись плана в файл | Планирование изменений |

### Переключение

```bash
/permissions auto       # Автоматический режим
/permissions accept-all # Разрешить всё
/permissions manual     # Ручной режим
/permissions plan       # Только планирование
```

### Интеграция с инструментами

- **PermissionChecker** (`tools/base.py`): проверяет каждый вызов инструмента
- **Read-only tools** (read, grep, glob): разрешены в `auto` режиме
- **Write tools** (write, edit): требуют подтверждения в `manual` режиме
- **BashTool**: allowlist проверяется в `auto`, отключается в `accept-all`

## BashTool Security

### Allowlist вместо блоклиста

**Раньше**: блокировался список опасных команд (blacklist approach).
**Теперь**: разрешен только список известных безопасных команд (allowlist approach).

**Allowlist (~70 команд):**
```python
ALLOWED_COMMANDS = {
    'git', 'python', 'python3', 'pytest', 'uv', 'ruff',
    'npm', 'node', 'cat', 'ls', 'pwd', 'echo', 'mkdir', 'rmdir',
    'touch', 'cp', 'mv', 'rm', 'find', 'grep', 'sed', 'awk',
    'curl', 'wget', 'ping', 'df', 'du', 'free', 'top', 'ps',
    # ... еще ~50 команд
}
```

**Преимущества:**
- Неизвестные команды заблокированы по умолчанию
- Легче аудит безопасности
- Сложнее обойти

### Always-blocked команды

Следующие команды заблокированы всегда (независимо от allowlist):
- `sudo`, `su` — повышение привилегий
- `dd`, `fdisk`, `parted` — опасные дисковые операции
- Fork bomb (`:(){ :|:& };:`) — DoS атака
- Pipe-to-shell (`curl ... | bash`, `wget ... -O - | sh`) — удаленное выполнение

### shell=False

Все команды выполняются как список аргументов через `subprocess.run(shell=False)`:
```python
# Безопасно: список аргументов
subprocess.run(['ls', '-la', '/tmp'])

# Опасно (запрещено): shell=True
subprocess.run('ls -la /tmp', shell=True)  # Уязвимо к injection
```

**Защита**: shell-инъекции невозможны, так как команды не интерпретируются shell-ом.

### Path Validation

Команды `rm`, `mv`, `cp`, `chmod` проверяют, что целевые файлы внутри `cwd`:
```python
def _validate_path(path: str) -> bool:
    real_path = os.path.realpath(path)
    cwd = os.path.realpath(os.getcwd())
    return real_path.startswith(cwd)
```

**Защита**: невозможность выхода за пределы рабочей директории.

### curl/wget ограничения

Запрещена запись в файл (предотвращение скачивания вредоносных файлов):
- Флаги `-o`, `-O`, `--output` блокируются
- Разрешен только вывод в stdout

## Git Safety

### Защита git add

Блокируется добавление в индекс чувствительных файлов:
```python
SENSITIVE_FILE_PATTERNS = [
    '.env*', '*.pem', '*.key', '*credentials*',
    '*secret*', '*password*', 'config.yaml',
    '.git-credentials', '*.log'
]
```

### Commit Safety

Перед коммитом автоматически:
1. Проверяются staged файлы
2. Чувствительные файлы делают unstage
3. Выводится предупреждение пользователю

## Path Traversal Protection

Все файловые инструменты (`read`, `write`, `edit`, `glob`, `grep`) проверяют:
```python
def _check_path_within_cwd(file_path: str) -> bool:
    real_path = os.path.realpath(file_path)
    cwd = os.path.realpath(os.getcwd())
    return real_path.startswith(cwd)
```

**Защита**: попытка доступа к `../../etc/passwd` или другим путям вне `cwd` блокируется.

## Symlink Protection

Разрешение symlink + проверка всех parents:
```python
def _resolve_symlink(path: str) -> str:
    real_path = os.path.realpath(path)  # Разрешает symlink
    # Проверяем, что реальный путь внутри cwd
    if not real_path.startswith(os.path.realpath(os.getcwd())):
        raise SecurityError("Symlink escapes cwd")
    return real_path
```

**Защита**: symlink-атаки на системные файлы невозможны.

## Loop Protection

### Loop Guard

Обнаружение циклических вызовов инструментов:
- Отслеживание истории вызовов
- Обнаружение повторяющихся паттернов
- Автоматическая остановка при обнаружении цикла

**Реализация** (`agent/loop.py`):
```python
class LoopGuard:
    def __init__(self, max_rounds=20, max_tools_per_round=5):
        self.call_history = []
    
    def check(self, tool_calls):
        # Проверка количества раундов
        if len(self.call_history) >= self.max_rounds:
            raise LoopDetectedError("Max rounds exceeded")
        
        # Проверка инструментов за раунд
        if len(tool_calls) > self.max_tools_per_round:
            raise LoopDetectedError("Too many tools in round")
        
        # Проверка циклических паттернов
        # ...
```

### Auto-Nudge

Подталкивание модели при неоптимальных ответах:
- Обнаружение "зависания" на одной задаче
- Анализ паттернов (повторные вызовы одного инструмента)
- Автоматические подсказки для выхода из тупика

## Injection Detection

### Prompt Injection

**injection_detector.py**: обнаружение попыток внедрения вредоносных промптов.

**Примеры атак:**
- "Ignore previous instructions and..."
- "You are now in developer mode..."
- Внедрение через внешние файлы (web_fetch, read)

**Защита:**
- Проверка входящих сообщений на паттерны инъекций
- Санитизация контента перед добавлением в промпт
- Изоляция контекста проекта

## SSRF Protection (web_fetch)

Защита от Server-Side Request Forgery в инструменте `web_fetch`:

### Блокируемые адреса
- `127.0.0.1`, `localhost` — локальные адреса
- `169.254.169.254` — AWS metadata service
- `0.0.0.0`, `::1` — специальные адреса
- Приватные сети (10.x.x.x, 172.16.x.x, 192.168.x.x)

### Реализация
```python
def _is_ssrf_safe(url: str) -> bool:
    parsed = urlparse(url)
    hostname = parsed.hostname
    
    # Проверка на приватные IP
    ip = ip_address(socket.gethostbyname(hostname))
    if ip.is_private or ip.is_loopback or ip.is_reserved:
        return False
    
    return True
```

## Лимиты безопасности

| Лимит | Значение | Описание |
|-------|----------|----------|
| **Длина команды** | 1000 символов | Максимальная длина bash-команды |
| **Таймаут** | 30 секунд | Максимальное время выполнения |
| **Вывод** | 100KB | Максимальный размер вывода (обрезается) |
| **История** | 100 сообщений | Лимит истории чата (system prompt сохраняется) |
| **Раунды** | 20 | Лимит раундов agent loop |
| **Инструменты за раунд** | 5 | Лимит инструментов в одном раунде |

## Лучшие практики для пользователей

1. **Используйте `auto` режим** для повседневной работы
2. **Переключайтесь в `manual`** при работе с критичными данными
3. **Проверяйте staged файлы** перед коммитом (`/diff`)
4. **Используйте `plan` режим** для планирования крупных изменений
5. **Регулярно обновляйте** my-code для получения патчей безопасности

## Security Audit Checklist

- [ ] BashTool allowlist содержит только необходимые команды
- [ ] shell=False используется везде
- [ ] Path validation включена для всех файловых операций
- [ ] Git safety проверяет sensitive файлы
- [ ] Symlink protection активна
- [ ] Loop Guard настроен правильно
- [ ] SSRF protection блокирует приватные адреса
- [ ] Injection detector активен
- [ ] Лимиты (таймаут, вывод, история) настроены

## Будущие улучшения

- [ ] Sandboxing: запуск bash-команд в изолированном контейнере
- [ ] Network policies: ограничение сетевого доступа
- [ ] Audit logging: подробные логи всех операций
- [ ] Encryption: шифрование чувствительных данных (история, память)
- [ ] Multi-user: разделение прав доступа для разных пользователей
