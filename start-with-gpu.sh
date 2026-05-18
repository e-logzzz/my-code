#!/bin/bash
# Запуск my-code с GPU-ускорением через Ollama
# Убеждается, что Ollama запущен с CUDA, и запускает my-code

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OLLAMA_BIN="$HOME/.local/bin/ollama-new"
OLLAMA_LIB="$HOME/.local/lib/ollama/cuda_v13"
MY_CODE_CMD="python -m my_code"
OLLAMA_PID=""

# Проверяем, запущен ли Ollama
check_ollama() {
    if command -v curl &>/dev/null; then
        curl -sf http://127.0.0.1:11434/api/tags > /dev/null 2>&1
        return $?
    fi
    return 1
}

# Запускаем Ollama если не запущен
start_ollama() {
    if [ ! -f "$OLLAMA_BIN" ]; then
        echo "❌ Ollama с GPU не найден: $OLLAMA_BIN"
        echo "   Установи: ./install-ollama-gpu.sh"
        exit 1
    fi

    echo "🚀 Запускаю Ollama с GPU (CUDA)..."
    cd /tmp
    LD_LIBRARY_PATH="$OLLAMA_LIB" nohup "$OLLAMA_BIN" serve > /tmp/ollama-gpu.log 2>&1 &
    OLLAMA_PID=$!

    # Ждём готовности (до 15 секунд)
    for i in $(seq 1 30); do
        sleep 0.5
        if check_ollama; then
            echo "✅ Ollama запущен на GPU (PID: $OLLAMA_PID)"
            return 0
        fi
    done

    echo "❌ Ollama не запустился за 15с. Лог: /tmp/ollama-gpu.log"
    tail -10 /tmp/ollama-gpu.log
    exit 1
}

# Главная логика
echo "╔══════════════════════════════════════════╗"
echo "║   my-code — локальный AI-ассистент       ║"
echo "║   Режим: GPU (NVIDIA CUDA)               ║"
echo "╚══════════════════════════════════════════╝"

if ! check_ollama; then
    start_ollama
else
    echo "✅ Ollama уже запущен"
    # Проверим что это GPU-версия
    if [ -f /tmp/ollama-gpu.log ] && grep -q "CUDA" /tmp/ollama-gpu.log 2>/dev/null; then
        echo "✅ GPU-ускорение активно"
    else
        echo "⚠️  GPU не обнаружен в логах. Проверь /tmp/ollama-gpu.log"
    fi
fi

# Запускаем my-code
cd "$SCRIPT_DIR"
echo "▶️  Запуск my-code..."
LD_LIBRARY_PATH="$OLLAMA_LIB:$LD_LIBRARY_PATH" $MY_CODE_CMD "$@"

# При выходе — спрашиваем, выгружать ли модель
echo
echo "💤 Выгрузить модель из GPU? (Ctrl+C чтобы пропустить)"
read -t 3 -p "  [Y/n]: " answer || echo ""
if [[ ! "$answer" =~ ^[nN] ]]; then
    LD_LIBRARY_PATH="$OLLAMA_LIB" "$OLLAMA_BIN" stop qwen3:14b 2>/dev/null
    echo "✅ Модель выгружена"
fi
