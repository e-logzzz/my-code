"""CLI entry point для my-code.

Обрабатывает аргументы командной строки и запускает чат.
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
  my-code                    Запустить интерактивный чат
  my-code --model gpt-4o     Запустить с указанной моделью
  my-code --provider ollama  Использовать локальную LLM через Ollama
  my-code --version          Показать версию
        """,
    )

    # Основные опции
    parser.add_argument(
        "--provider",
        type=str,
        choices=["openai", "anthropic", "ollama", "openrouter"],
        help="LLM провайдер (по умолчанию: openai)",
    )
    parser.add_argument(
        "--model",
        type=str,
        help="Модель LLM (например, gpt-4o, llama3.2, claude-3-opus)",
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
