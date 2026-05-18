"""CLI entry point for my-code.

Запускает чат-сессию с загрузкой конфига из YAML.
"""

from __future__ import annotations

import argparse
import sys


def main(argv: list[str] | None = None) -> int:
    """Main entry point."""
    if argv is None:
        argv = sys.argv[1:]

    from my_code.config import Config, _resolve_config_path
    from my_code.chat import ChatSession

    # Парсим CLI аргументы
    parser = create_parser()
    args = parser.parse_args(argv)

    # Загружаем конфиг
    config_path = _resolve_config_path()
    config = Config.load(config_path)

    # Применяем CLI аргументы к конфигу
    config.merge_cli(args)

    # Создаём и запускаем чат-сессию
    session = ChatSession(config, initial_prompt=args.prompt)
    session.run()

    return 0


def create_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser for my-code.
    
    Returns:
        Configured ArgumentParser instance.
    """
    from my_code import __version__
    
    parser = argparse.ArgumentParser(
        prog="my-code",
        description="Local AI coding assistant",
    )
    
    # LLM arguments
    parser.add_argument(
        "--provider",
        choices=["ollama", "openai", "openrouter", "anthropic"],
        default=None,
        help="LLM provider",
    )
    parser.add_argument("--model", default=None, help="Model name")
    parser.add_argument("--api-key", default=None, help="API key")
    parser.add_argument("--base-url", default=None, help="Base URL for API")
    parser.add_argument(
        "--max-tokens", type=int, default=None, help="Max tokens for responses"
    )
    parser.add_argument(
        "--temperature", type=float, default=None, help="Temperature (0.0-2.0)"
    )
    
    # UI arguments
    parser.add_argument(
        "--no-syntax",
        action="store_true",
        help="Disable syntax highlighting",
    )
    parser.add_argument(
        "--show-tokens",
        action="store_true",
        help="Show token usage",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="Compact UI mode",
    )
    
    # Mode arguments
    parser.add_argument(
        "--no-auto-start",
        action="store_true",
        help="Don't auto-start model",
    )
    parser.add_argument(
        "--auto-pull",
        action="store_true",
        help="Auto-pull model if not found",
    )
    parser.add_argument(
        "--auto-start-timeout",
        type=int,
        default=30,
        help="Auto-start timeout in seconds",
    )
    
    # Prompt
    parser.add_argument(
        "-p", "--prompt",
        default=None,
        help="Initial prompt",
    )
    
    # Version
    parser.add_argument(
        "--version",
        action="version",
        version=f"my-code v{__version__}",
    )
    
    return parser


if __name__ == "__main__":
    sys.exit(main())
