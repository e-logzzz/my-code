"""OllamaManager — автоматический запуск и управление Ollama.

Позволяет my-code работать без ручного запуска `ollama serve`:
1. Проверяет, запущен ли Ollama сервер
2. Если нет — находит бинарник и запускает
3. Дожидается готовности сервера
4. Проверяет наличие модели (опционально)
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import time
from pathlib import Path

# Типичные места, где может быть установлена Ollama
OLLAMA_LOCATIONS: list[str] = [
    "~/.local/bin/ollama",
    "/usr/local/bin/ollama",
    "/usr/bin/ollama",
    "/opt/homebrew/bin/ollama",  # macOS Homebrew
    "/home/linuxbrew/.linuxbrew/bin/ollama",  # Linuxbrew
]

# URL по умолчанию для проверки Ollama API
DEFAULT_OLLAMA_URL = "http://127.0.0.1:11434"

# Таймаут ожидания запуска сервера (секунд)
DEFAULT_START_TIMEOUT = 30

# Интервал опроса сервера (секунд)
POLL_INTERVAL = 0.5

logger = logging.getLogger(__name__)


class OllamaError(Exception):
    """Ошибка, связанная с Ollama."""

    pass


def find_ollama_binary() -> str | None:
    """Найти бинарник ollama в системе.

    Проверяет:
    1. Известные пути (OLLAMA_LOCATIONS)
    2. PATH через shutil.which
    """
    # Проверяем известные пути
    for path in OLLAMA_LOCATIONS:
        expanded = Path(path).expanduser()
        if expanded.is_file() and os.access(expanded, os.X_OK):
            return str(expanded.resolve())

    # Проверяем PATH
    found = shutil.which("ollama")
    if found:
        return found

    return None


def check_ollama_running(base_url: str | None = None) -> bool:
    """Проверить, отвечает ли Ollama сервер на API запросы.

    Args:
        base_url: Базовый URL Ollama API (например, http://127.0.0.1:11434)
    """
    import httpx

    url = base_url or DEFAULT_OLLAMA_URL
    # Нормализуем URL: убираем /v1 если есть
    api_url = url.replace("/v1", "").replace("/v1/", "").rstrip("/")
    api_url = f"{api_url}/api/tags"

    try:
        with httpx.Client(timeout=httpx.Timeout(2.0)) as client:
            response = client.get(api_url)
            response.raise_for_status()
            return True
    except (httpx.RequestError, httpx.HTTPStatusError):
        return False


def start_ollama(binary_path: str, base_url: str | None = None) -> None:
    """Запустить Ollama сервер как фоновый процесс.

    Использует setsid для создания новой сессии процесса,
    чтобы сервер продолжал работать после завершения my-code.

    Args:
        binary_path: Путь к бинарнику ollama
    """
    # Определяем переменную окружения OLLAMA_HOST, если задан кастомный URL
    env = os.environ.copy()
    if base_url:
        # Из base_url (http://127.0.0.1:11434/v1) извлекаем хост:порт
        import re

        match = re.match(r"https?://([^/]+)", base_url)
        if match:
            env["OLLAMA_HOST"] = match.group(1)

    try:
        subprocess.Popen(
            [binary_path, "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            stdin=subprocess.DEVNULL,
            preexec_fn=os.setsid,  # Новая сессия — процесс живёт после выхода
            env=env,
        )
        # Не ждём процесс — он фоновый
    except FileNotFoundError:
        raise OllamaError(f"Бинарник не найден: {binary_path}")
    except PermissionError:
        raise OllamaError(f"Нет прав на запуск: {binary_path}")
    except Exception as e:
        raise OllamaError(f"Ошибка запуска Ollama: {e}")


def wait_for_ollama(
    base_url: str | None = None,
    timeout: int = DEFAULT_START_TIMEOUT,
) -> bool:
    """Дождаться, пока Ollama сервер начнёт отвечать.

    Args:
        base_url: Базовый URL Ollama API
        timeout: Максимальное время ожидания в секундах

    Returns:
        True если сервер запущен, False если таймаут
    """
    deadline = time.time() + timeout
    while time.time() < deadline:
        if check_ollama_running(base_url):
            return True
        time.sleep(POLL_INTERVAL)
    return False


def get_ollama_models(base_url: str | None = None) -> list[str]:
    """Получить список доступных моделей в Ollama.

    Args:
        base_url: Базовый URL Ollama API

    Returns:
        Список имён моделей (например, ["qwen3.5:9b", "granite4.1:8b"])
    """
    import httpx

    url = base_url or DEFAULT_OLLAMA_URL
    api_url = url.replace("/v1", "").replace("/v1/", "").rstrip("/")
    api_url = f"{api_url}/api/tags"

    try:
        with httpx.Client(timeout=5.0) as client:
            response = client.get(api_url)
            response.raise_for_status()
            data = response.json()
            return [m["name"] for m in data.get("models", [])]
    except Exception as exc:
        logger.debug("Failed to fetch Ollama models from %s: %s", api_url, exc)
        return []


def ensure_ollama(
    base_url: str | None = None,
    timeout: int = DEFAULT_START_TIMEOUT,
    model: str | None = None,
    auto_start: bool = True,
) -> list[str]:
    """Главная функция: проверить/запустить Ollama и проверить модель.

    Алгоритм:
    1. Проверить, запущен ли Ollama сервер
    2. Если нет и auto_start=True — найти бинарник и запустить
    3. Дождаться готовности сервера
    4. Если указана модель — проверить её наличие

    Args:
        base_url: Базовый URL Ollama API
        timeout: Таймаут ожидания запуска
        model: Имя модели для проверки (опционально)
        auto_start: Автоматически запускать Ollama если не запущен

    Returns:
        Список доступных моделей

    Raises:
        OllamaError: Если Ollama не найден, не запустился или нет модели
    """
    # Нормализуем base_url
    url = base_url or DEFAULT_OLLAMA_URL
    api_url = url.replace("/v1", "").replace("/v1/", "").rstrip("/")

    # Шаг 1: Проверяем, запущен ли сервер
    if check_ollama_running(url):
        models = get_ollama_models(url)
        if model and model not in models:
            # Модель не найдена — не фатально, но сообщим
            pass
        return models

    # Шаг 2: Сервер не запущен
    if not auto_start:
        raise OllamaError(
            f"Ollama сервер не запущен на {api_url}\n"
            f"  Запусти вручную: ollama serve\n"
            f"  Или используй флаг --auto-start (по умолчанию включён)"
        )

    # Шаг 3: Ищем бинарник
    binary = find_ollama_binary()
    if not binary:
        raise OllamaError(
            "Ollama не найдена в системе.\n"
            "  Установи: curl -fsSL https://ollama.com/install.sh | sh\n"
            "  Или скачай с https://ollama.com/download"
        )

    # Шаг 4: Запускаем сервер
    print("🚀 Запускаю Ollama...", flush=True)
    try:
        start_ollama(binary, url)
    except OllamaError:
        raise

    # Шаг 5: Ждём готовности
    print(f"⏳ Ожидаю запуск Ollama (до {timeout}с)...", flush=True)
    if not wait_for_ollama(url, timeout):
        raise OllamaError(
            f"Ollama не запустилась за {timeout}с.\n"
            f"  Проверь логи: {binary} serve\n"
            f"  Или увеличь таймаут: --auto-start-timeout {timeout * 2}"
        )

    # Шаг 6: Проверяем модель
    models = get_ollama_models(url)
    if model and model not in models:
        print(
            f"⚠️  Модель '{model}' не найдена в Ollama.\n  Скачай: ollama pull {model}",
            flush=True,
        )

    print(f"✅ Ollama запущен на {api_url}", flush=True)
    return models


def ensure_model(
    model_name: str,
    base_url: str | None = None,
    auto_pull: bool = False,
) -> bool:
    """Проверить наличие модели и опционально скачать.

    Args:
        model_name: Имя модели (например, "qwen3.5:9b")
        base_url: Базовый URL Ollama API
        auto_pull: Автоматически скачать модель если её нет

    Returns:
        True если модель доступна
    """
    models = get_ollama_models(base_url)
    if model_name in models:
        return True

    if not auto_pull:
        print(
            f"⚠️  Модель '{model_name}' не найдена.\n"
            f"  Скачай вручную: ollama pull {model_name}\n"
            f"  Или включи авто-скачивание: --auto-pull",
            flush=True,
        )
        return False

    # Авто-скачивание
    binary = find_ollama_binary()
    if not binary:
        raise OllamaError("Ollama не найдена, невозможно скачать модель")

    print(f"📥 Скачиваю модель {model_name}...", flush=True)
    try:
        result = subprocess.run(
            [binary, "pull", model_name],
            capture_output=False,  # Показываем прогресс пользователю
            timeout=3600,  # Максимум час на скачивание
        )
        if result.returncode != 0:
            raise OllamaError(
                f"Ошибка скачивания модели {model_name}.\n"
                f"  Попробуй вручную: ollama pull {model_name}"
            )
        print(f"✅ Модель {model_name} скачана", flush=True)
        return True
    except subprocess.TimeoutExpired:
        raise OllamaError(
            f"Скачивание модели {model_name} превысило 1 час.\n"
            f"  Попробуй вручную: ollama pull {model_name}"
        )
