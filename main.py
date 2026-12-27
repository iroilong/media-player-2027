"""Application entry point."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from PySide6.QtWidgets import QApplication, QMessageBox

from videoplayer.control_api import ControlServer
from videoplayer.core import PlaybackCore
from videoplayer.window import PlayerWindow


def main() -> int:
    parser = argparse.ArgumentParser(description="NAS media player")
    parser.add_argument("--control-port", type=int, default=8765)
    parser.add_argument("--network-caching-ms", type=int, default=5000)
    args = parser.parse_args()

    app = QApplication(sys.argv[:1])
    log_path = Path(__file__).resolve().parent / "logs" / (
        datetime.now().strftime("%Y%m%d_%H%M%S_%f") + ".jsonl")
    core: PlaybackCore | None = None
    try:
        core = PlaybackCore(log_path, args.network_caching_ms)
        server = ControlServer(core, args.control_port)
    except Exception as exc:
        if core is not None:
            core.close()
        QMessageBox.critical(None, "啟動失敗", str(exc))
        return 1
    window = PlayerWindow(core, server.port)
    window.show()
    window.attach_video()
    result = app.exec()
    server.close()
    core.close()
    return result


if __name__ == "__main__":
    raise SystemExit(main())
