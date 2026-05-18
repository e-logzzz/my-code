"""Entry point: python -m my_code_python.

Запускает JSON-RPC сервер над stdio.
Go-ядро spawn-ит этот процесс как subprocess.
"""

from __future__ import annotations

import sys

from my_code_python.handlers import create_server


def main() -> None:
    """Запустить JSON-RPC сервер."""
    server = create_server()
    try:
        server.serve_stdio()
    except KeyboardInterrupt:
        print("  [sidecar] Shutting down", file=sys.stderr, flush=True)
        sys.exit(0)
    except BrokenPipeError:
        # Go-ядро закрыло stdin — завершаемся
        print("  [sidecar] stdin closed, exiting", file=sys.stderr, flush=True)
        sys.exit(0)


if __name__ == "__main__":
    main()
