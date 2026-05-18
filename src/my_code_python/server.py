"""JSON-RPC 2.0 сервер над stdio для Python sidecar.

Формат: одно JSON-сообщение на строку (newline-delimited JSON).
- Читает запросы из stdin
- Пишет ответы в stdout
- Логирование и ошибки → stderr

Спецификация: https://www.jsonrpc.org/specification
"""

from __future__ import annotations

import json
import sys
import traceback
from typing import Any, Callable


class JSONRPCServer:
    """JSON-RPC 2.0 сервер. Регистрирует методы и диспатчит запросы."""

    def __init__(self) -> None:
        self._methods: dict[str, Callable[..., Any]] = {}
        self._shutdown_requested = False

    def register(self, name: str, fn: Callable[..., Any]) -> None:
        """Зарегистрировать метод.

        Args:
            name: Имя метода (например, "git.is_repo")
            fn: Функция-обработчик
        """
        self._methods[name] = fn

    def handle_request(self, line: str) -> str | None:
        """Обработать одну строку запроса.

        Args:
            line: Строка с JSON-RPC запросом

        Returns:
            JSON-строка ответа или None (для уведомлений без id)
        """
        # Парсинг запроса
        try:
            req = json.loads(line)
        except json.JSONDecodeError as e:
            return json.dumps({
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": f"Parse error: {e}"},
            })

        req_id = req.get("id")
        method_name = req.get("method", "")
        params = req.get("params", {})

        if not isinstance(params, dict):
            params = {}

        # Проверка наличия метода
        if method_name not in self._methods:
            return json.dumps({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32601,
                    "message": f"Method not found: {method_name}",
                },
            })

        # Выполнение метода
        try:
            result = self._methods[method_name](**params)
            # Для уведомлений (нет id) не возвращаем ответ
            if req_id is None:
                return None
            return json.dumps({
                "jsonrpc": "2.0",
                "id": req_id,
                "result": _to_json_compat(result),
            })
        except Exception as e:
            tb = traceback.format_exc()
            print(f"  [sidecar:error] {method_name}: {e}", file=sys.stderr, flush=True)
            print(f"  [sidecar:traceback] {tb}", file=sys.stderr, flush=True)
            if req_id is None:
                return None
            return json.dumps({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {
                    "code": -32000,
                    "message": str(e),
                },
            })

    def serve_stdio(self) -> None:
        """Главный цикл: читает строки из stdin, пишет ответы в stdout."""
        print("  [sidecar] JSON-RPC server started", file=sys.stderr, flush=True)
        for line in sys.stdin:
            line = line.strip()
            if not line:
                continue

            # Проверка на сигнал завершения
            if line == "__shutdown__":
                self._shutdown_requested = True
                break

            response = self.handle_request(line)
            if response:
                print(response, flush=True)


def _to_json_compat(obj: Any) -> Any:
    """Рекурсивно конвертировать объект в JSON-совместимый тип.

    Поддерживает dataclass, Enum, set, tuple, bytes.
    """
    if obj is None:
        return None
    if isinstance(obj, (str, int, float, bool)):
        return obj
    if isinstance(obj, bytes):
        return obj.decode("utf-8", errors="replace")
    if isinstance(obj, (set, tuple)):
        return [_to_json_compat(v) for v in obj]
    if isinstance(obj, list):
        return [_to_json_compat(v) for v in obj]
    if isinstance(obj, dict):
        return {str(k): _to_json_compat(v) for k, v in obj.items()}
    if hasattr(obj, "__dataclass_fields__"):
        return {
            f.name: _to_json_compat(getattr(obj, f.name))
            for f in obj.__dataclass_fields__.values()
        }
    # Enum
    if hasattr(obj, "value"):
        return obj.value
    # Объекты с __dict__
    if hasattr(obj, "__dict__"):
        return {k: _to_json_compat(v) for k, v in obj.__dict__.items() if not k.startswith("_")}
    return str(obj)
