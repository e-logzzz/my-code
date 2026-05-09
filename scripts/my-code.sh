#!/usr/bin/env bash
set -e

# Путь к проекту
PROJECT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

# Запуск через uv (автоматически использует .venv)
exec uv run --directory "$PROJECT_DIR" python -m my_code "$@"
