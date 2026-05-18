"""Tests for OllamaManager — automatic startup and management of Ollama.

Эти тесты проверяют:
- Поиск бинарника Ollama в системе
- Проверку статуса сервера
- Запуск сервера
- Ожидание готовности
- Обработку ошибок (бинарник не найден, таймаут)
"""

from __future__ import annotations

import time
from pathlib import Path

import pytest

from my_code.ollama_manager import (
    OllamaError,
    check_ollama_running,
    ensure_ollama,
    find_ollama_binary,
    get_ollama_models,
    start_ollama,
    wait_for_ollama,
)


class TestFindBinary:
    """Поиск бинарника ollama в системе."""

    def test_find_binary_returns_path(self):
        """Должен найти ollama в системе (установлена)."""
        binary = find_ollama_binary()
        assert binary is not None, "Ollama должна быть установлена на этой машине"
        assert Path(binary).is_file(), f"Бинарник не найден: {binary}"
        assert Path(binary).is_file(), f"Бинарник {binary} не является файлом"
        print(f"\n✅ Ollama найден: {binary}")

    def test_find_binary_executable(self):
        """Бинарник должен быть исполнимым."""
        binary = find_ollama_binary()
        assert binary is not None
        import os
        assert os.access(binary, os.X_OK), f"Бинарник {binary} не исполняемый"


class TestCheckRunning:
    """Проверка статуса сервера."""

    def test_check_running_returns_true(self):
        """Ollama сервер должен быть запущен (тесты идут после общего запуска)."""
        running = check_ollama_running()
        assert running, "Ollama сервер не запущен. Запусти: ollama serve"

    def test_check_running_wrong_port(self):
        """Неверный порт — сервер не отвечает."""
        running = check_ollama_running("http://127.0.0.1:19999")
        assert not running, "Не должен отвечать на неверном порту"


class TestGetModels:
    """Получение списка моделей."""

    def test_get_models_returns_list(self):
        """Должен вернуть список моделей."""
        models = get_ollama_models()
        assert isinstance(models, list)
        print(f"\n📦 Модели в Ollama: {models}")

    def test_get_models_contains_expected(self):
        """Должен содержать glm-4.7-flash (которую мы скачали)."""
        models = get_ollama_models()
        assert any("glm-4.7-flash" in m for m in models), (
            "Модель glm-4.7-flash не найдена. Скачай: ollama pull glm-4.7-flash"
        )


class TestStartAndWait:
    """Запуск и ожидание сервера.

    Эти тесты временно останавливают Ollama, чтобы проверить
    автоматический запуск.
    """

    @pytest.fixture
    def temp_ollama_dir(self, tmp_path: Path) -> Path:
        """Временная директория для тестовых файлов."""
        return tmp_path

    def test_wait_for_ollama_timeout(self):
        """Таймаут ожидания должен вернуть False."""
        started = wait_for_ollama(
            base_url="http://127.0.0.1:19999",
            timeout=1,
        )
        assert not started, "Не должен дождаться запуска на неверном порту"

    def test_start_and_wait(self):
        """Полный цикл: найти → запустить → дождаться.

        ВНИМАНИЕ: этот тест временно останавливает текущий Ollama процесс,
        запускает новый и проверяет, что всё работает.
        Пропускаем если OLLAMA_TEST_START не установлен.
        """
        import os
        if not os.environ.get("OLLAMA_TEST_START"):
            pytest.skip(
                "Настоящий тест запуска. Установи OLLAMA_TEST_START=1 "
                "чтобы выполнить (временно остановит текущий ollama сервер)"
            )

        binary = find_ollama_binary()
        assert binary is not None

        # Проверяем, что сейчас запущен
        was_running = check_ollama_running()
        if was_running:
            print("\n⚠️  Ollama сейчас запущен. Останавливаю для теста...")
            import subprocess
            subprocess.run(["pkill", "-x", "ollama"], check=False)
            time.sleep(2)

        # Запускаем
        start_ollama(binary)
        started = wait_for_ollama(timeout=30)
        assert started, "Ollama не запустилась за 30 секунд"
        print("\n✅ Ollama успешно запущен и отвечает")


class TestEnsureOllama:
    """Интеграционный тест ensure_ollama (без остановки сервера)."""

    def test_ensure_ollama_already_running(self):
        """Если сервер уже запущен — should succeed quickly."""
        models = ensure_ollama(
            base_url="http://127.0.0.1:11434",
            timeout=5,
            auto_start=False,
        )
        assert isinstance(models, list)
        assert len(models) > 0
        print(f"\n✅ ensure_ollama: {len(models)} моделей найдено")

    def test_ensure_ollama_no_server_no_start(self):
        """Если сервер не запущен и auto_start=False — должна быть ошибка."""
        with pytest.raises(OllamaError) as exc_info:
            ensure_ollama(
                base_url="http://127.0.0.1:19999",
                timeout=1,
                auto_start=False,
            )
        assert "не запущен" in str(exc_info.value).lower()
        print(f"\n✅ Ожидаемая ошибка: {exc_info.value}")
