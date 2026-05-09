"""CLI entry point для my-code.

Обрабатывает аргументы командной строки и запускает чат.
Ollama запускается автоматически при необходимости.
"""

from __future__ import annotations

import argparse
import sys

from my_code import __version__
from my_code.chat import ChatSession, LLMMessage
from my_code.config import Config


def create_parser() -> argparse.ArgumentParser:
    """Создать парсер аргументов командной строки."""
    parser = argparse.ArgumentParser(
        prog="my-code",
        description="🤖 my-code — локальный AI-ассистент для программирования",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Примеры:
  my-code                         Запустить чат (Ollama запустится сам)
  my-code --no-auto-start         Не запускать Ollama автоматически
  my-code --model gpt-4o          Запустить с указанной моделью
  my-code --provider openai       Использовать OpenAI
  my-code --provider ollama       Использовать локальную LLM через Ollama
  my-code --auto-pull             Автоматически скачать модель если её нет
  my-code -p "refactor this"      Одноразовый промпт
  my-code --version               Показать версию
        """,
    )

    # Основные опции
    parser.add_argument(
        "--provider",
        type=str,
        choices=["openai", "anthropic", "ollama", "openrouter"],
        help="LLM провайдер (по умолчанию: ollama)",
    )
    parser.add_argument(
        "--model",
        type=str,
        help="Модель LLM (например, qwen3.5:9b, gpt-4o, claude-3-opus)",
    )
    parser.add_argument(
        "--api-key",
        type=str,
        help="API ключ (можно задать через переменную окружения)",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        help="Базовый URL для API (для OpenAI-совместимых серверов)",
    )
    parser.add_argument(
        "--max-tokens",
        type=int,
        help="Максимальное количество токенов в ответе",
    )
    parser.add_argument(
        "--temperature",
        type=float,
        help="Температура генерации (0.0-2.0)",
    )

    # Опции Ollama
    parser.add_argument(
        "--no-auto-start",
        action="store_true",
        help="Не запускать Ollama автоматически (нужен ручной ollama serve)",
    )
    parser.add_argument(
        "--auto-start-timeout",
        type=int,
        default=30,
        help="Таймаут ожидания запуска Ollama в секундах (по умолчанию: 30)",
    )
    parser.add_argument(
        "--auto-pull",
        action="store_true",
        help="Автоматически скачать модель если её нет в Ollama",
    )

    # Опции интерфейса
    parser.add_argument(
        "--no-syntax",
        action="store_true",
        help="Отключить подсветку синтаксиса",
    )
    parser.add_argument(
        "--show-tokens",
        action="store_true",
        help="Показывать количество токенов",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Компактный режим",
    )

    # Прочие
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    parser.add_argument(
        "-p", "--prompt",
        type=str,
        help="Одноразовый промпт (выполнить и выйти)",
    )

    return parser


def _ensure_ollama(config: Config, args: argparse.Namespace) -> None:
    """Проверить/запустить Ollama, если провайдер — ollama.

    Вызывается только для ollama-провайдера.
    Автоматически запускает ollama serve, ждёт готовности,
    проверяет наличие модели.
    """
    if config.llm.provider != "ollama":
        return

    # Если пользователь явно указал --no-auto-start, ничего не делаем
    auto_start = not args.no_auto_start

    try:
        from my_code.ollama_manager import ensure_model, ensure_ollama

        models = ensure_ollama(
            base_url=config.llm.base_url,
            timeout=args.auto_start_timeout,
            model=config.llm.model if auto_start else None,
            auto_start=auto_start,
        )

        # Проверяем наличие модели
        if config.llm.model and config.llm.model not in models:
            if args.auto_pull:
                ensure_model(
                    config.llm.model,
                    base_url=config.llm.base_url,
                    auto_pull=True,
                )
            else:
                print(
                    f"⚠️  Модель '{config.llm.model}' не найдена в Ollama.\n"
                    f"  Скачай: ollama pull {config.llm.model}\n"
                    f"  Или запусти с --auto-pull для авто-скачивания",
                    flush=True,
                )
    except Exception as e:
        print(f"❌ {e}", file=sys.stderr, flush=True)
        print(
            "\n💡 Попробуй:\n"
            f"  my-code --no-auto-start  (если Ollama уже запущен вручную)\n"
            f"  my-code --provider openai --model gpt-4o  (использовать облачную LLM)",
            file=sys.stderr,
            flush=True,
        )
        sys.exit(1)


def main() -> None:
    """Главная точка входа."""
    parser = create_parser()
    args = parser.parse_args()

    # Загружаем конфигурацию
    config = Config.load()

    # Переопределяем из аргументов командной строки
    if args.provider:
        config.llm.provider = args.provider
    if args.model:
        config.llm.model = args.model
    if args.api_key:
        config.llm.api_key = args.api_key
    if args.base_url:
        config.llm.base_url = args.base_url
    if args.max_tokens:
        config.llm.max_tokens = args.max_tokens
    if args.temperature is not None:
        config.llm.temperature = args.temperature

    if args.no_syntax:
        config.ui.syntax_highlight = False
    if args.show_tokens:
        config.ui.show_tokens = True
    if args.compact:
        config.ui.compact_mode = True

    # Автоматический запуск Ollama (если провайдер — ollama)
    _ensure_ollama(config, args)

    # Создаём и запускаем чат-сессию
    session = ChatSession(config)

    if args.prompt:
        # Режим одноразового промпта
        session.messages.append(LLMMessage(role="user", content=args.prompt))
        response = session.provider.chat(session.messages)
        if response:
            print(response.content)
        sys.exit(0)
    else:
        # Интерактивный режим
        try:
            session.run()
        except SystemExit:
            sys.exit(0)
        except KeyboardInterrupt:
            print("\n👋 До свидания!")
            sys.exit(0)
        except Exception as e:
            print(f"\n❌ Критическая ошибка: {e}")
            sys.exit(1)


if __name__ == "__main__":
    main()
