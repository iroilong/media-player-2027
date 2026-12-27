"""Local JSON-RPC 2.0 transport for the production playback core."""

from __future__ import annotations

import json
import socketserver
from concurrent.futures import TimeoutError
from typing import Any

from videoplayer.core import PlaybackCore
from videoplayer.engine import PlayerError


PUBLIC_METHODS = {
    "get_version", "load_media", "play", "pause", "stop", "seek", "set_volume",
    "set_mute", "select_audio_device", "get_audio_devices", "recover_audio",
    "get_player_state", "get_playback_position", "get_media_info", "get_audio_state",
    "get_buffer_state", "get_resource_usage", "get_events",
}

ERROR_NUMBERS = {
    "INVALID_ARGUMENT": -32602,
    "METHOD_NOT_FOUND": -32601,
    "INTERNAL_ERROR": -32603,
    "QUEUE_FULL": -32001,
    "ENGINE_TIMEOUT": -32002,
    "NO_MEDIA": -32010,
    "MEDIA_LOAD_FAILED": -32011,
    "PLAY_FAILED": -32012,
    "UNSUPPORTED": -32013,
    "AUDIO_COMMAND_FAILED": -32014,
    "RECOVERY_FAILED": -32015,
}


class _Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, address: tuple[str, int], core: PlaybackCore):
        self.core = core
        super().__init__(address, _Handler)


class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        self.request.settimeout(15)
        while True:
            line = self.rfile.readline(1_048_577)
            if not line:
                return
            if len(line) > 1_048_576:
                self._send_error(None, -32600, "Request exceeds 1 MiB")
                return
            request_id: Any = None
            try:
                request = json.loads(line)
                if not isinstance(request, dict) or request.get("jsonrpc") != "2.0":
                    self._send_error(None, -32600, "Expected JSON-RPC 2.0 object")
                    continue
                request_id = request.get("id")
                if not isinstance(request_id, (str, int)) or isinstance(request_id, bool):
                    raise PlayerError("INVALID_ARGUMENT", "id must be a string or integer")
                method = request.get("method")
                if method not in PUBLIC_METHODS:
                    raise PlayerError("METHOD_NOT_FOUND", f"Unknown method: {method}")
                params = request.get("params", {})
                if not isinstance(params, dict):
                    raise PlayerError("INVALID_ARGUMENT", "params must be an object")
                result = self.server.core.call(method, params, timeout=10)
                self._send({"jsonrpc": "2.0", "id": request_id, "result": result})
            except json.JSONDecodeError:
                self._send_error(None, -32700, "Invalid JSON")
            except TimeoutError:
                self._send_error(request_id, -32002, "Playback command timed out; outcome may be pending")
            except PlayerError as exc:
                self._send_error(request_id, ERROR_NUMBERS.get(exc.code, -32603), str(exc), exc.code)
            except (OSError, ValueError, TypeError) as exc:
                self._send_error(request_id, -32602, str(exc), "INVALID_ARGUMENT")

    def _send_error(self, request_id: Any, number: int, message: str,
                    code: str | None = None) -> None:
        error: dict[str, Any] = {"code": number, "message": message}
        if code:
            error["data"] = {"error_code": code}
        self._send({"jsonrpc": "2.0", "id": request_id, "error": error})

    def _send(self, payload: dict[str, Any]) -> None:
        self.wfile.write((json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8"))
        self.wfile.flush()


class ControlServer:
    def __init__(self, core: PlaybackCore, port: int):
        import threading

        if not 0 <= port <= 65535:
            raise ValueError("port must be between 0 and 65535")
        self._server = _Server(("127.0.0.1", port), core)
        self.port = self._server.server_address[1]
        self._thread = threading.Thread(target=self._server.serve_forever,
                                        name="control-api", daemon=True)
        self._thread.start()

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)
