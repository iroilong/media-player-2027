"""Thread-isolated production playback logic shared by GUI and control API."""

from __future__ import annotations

import json
import os
import queue
import threading
import time
from collections import deque
from concurrent.futures import Future
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import psutil

from videoplayer import __version__
from videoplayer.engine import PlayerError, VlcEngine


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class EventStore:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self._file = path.open("a", encoding="utf-8", newline="\n")
        self._lock = threading.Lock()
        self._events: deque[dict[str, Any]] = deque(maxlen=2000)
        self._sequence = 0

    def emit(self, name: str, **details: Any) -> dict[str, Any]:
        with self._lock:
            self._sequence += 1
            event = {"seq": self._sequence, "timestamp": utc_now(), "event": name, **details}
            self._events.append(event)
            self._file.write(json.dumps(event, ensure_ascii=False) + "\n")
            self._file.flush()
            return event

    def since(self, sequence: int) -> dict[str, Any]:
        with self._lock:
            earliest = self._events[0]["seq"] if self._events else self._sequence + 1
            return {
                "events": [item for item in self._events if item["seq"] > sequence],
                "latest_seq": self._sequence,
                "history_truncated": sequence < earliest - 1,
            }

    def close(self) -> None:
        with self._lock:
            self._file.close()


class PlaybackCore:
    """Serializes all engine calls on a dedicated worker thread."""

    def __init__(self, log_path: Path, network_caching_ms: int = 5000):
        if not 0 <= network_caching_ms <= 120000:
            raise ValueError("network_caching_ms must be between 0 and 120000")
        self.events = EventStore(log_path)
        self.network_caching_ms = network_caching_ms
        self._requests: queue.Queue[tuple[str, dict[str, Any], Future] | None] = queue.Queue(maxsize=128)
        self._snapshot_lock = threading.Lock()
        self._snapshot: dict[str, Any] = {"state": "starting", "engine_state": None, "path": None}
        self._thread = threading.Thread(target=self._run, name="playback-core", daemon=True)
        self._ready = threading.Event()
        self._startup_error: Exception | None = None
        self._engine: VlcEngine | None = None
        self._last_state: str | None = None
        self._buffer_percent: float | None = None
        self._buffer_time: str | None = None
        self._pending_seek: int | None = None
        self._pending_audio_restore: dict[str, Any] | None = None
        self._pending_pause = False
        self._recovery_id = 0
        self._audio_stall_since: float | None = None
        self._audio_stall_reported = False
        self._last_stats: dict[str, Any] | None = None
        self._process = psutil.Process(os.getpid())
        self._process.cpu_percent(None)
        self._thread.start()
        if not self._ready.wait(15):
            raise PlayerError("ENGINE_TIMEOUT", "Playback worker did not start")
        if self._startup_error:
            raise PlayerError("ENGINE_UNAVAILABLE", str(self._startup_error))

    def submit(self, method: str, params: dict[str, Any] | None = None) -> Future:
        future: Future = Future()
        try:
            self._requests.put_nowait((method, params or {}, future))
        except queue.Full:
            future.set_exception(PlayerError("QUEUE_FULL", "Playback request queue is full"))
        return future

    def call(self, method: str, params: dict[str, Any] | None = None,
             timeout: float = 10) -> Any:
        return self.submit(method, params).result(timeout=timeout)

    def cached_snapshot(self) -> dict[str, Any]:
        with self._snapshot_lock:
            return dict(self._snapshot)

    def _run(self) -> None:
        try:
            self._engine = VlcEngine(self.network_caching_ms)
            self.events.emit("application.started", version=__version__, engine="libvlc")
        except Exception as exc:
            self._startup_error = exc
            self.events.emit("application.error", error_code="ENGINE_UNAVAILABLE", message=str(exc))
            self._ready.set()
            return
        self._ready.set()
        while True:
            try:
                request = self._requests.get(timeout=0.2)
            except queue.Empty:
                request = False
            if request is None:
                break
            if request is not False:
                method, params, future = request
                if not future.cancelled():
                    try:
                        result = self._execute(method, params)
                        future.set_result(result)
                    except PlayerError as exc:
                        self.events.emit("command.error", method=method, error_code=exc.code,
                                         message=str(exc))
                        future.set_exception(exc)
                    except Exception as exc:
                        self.events.emit("command.error", method=method, error_code="INTERNAL_ERROR",
                                         message=str(exc))
                        future.set_exception(PlayerError("INTERNAL_ERROR", str(exc)))
            self._poll()
        self._engine.close()
        self.events.emit("application.stopped")
        self.events.close()

    def _execute(self, method: str, params: dict[str, Any]) -> Any:
        engine = self._engine
        assert engine is not None
        if method == "get_version":
            return {"app": __version__, "engine": "libvlc", "libvlc":
                    __import__("vlc").libvlc_get_version().decode("utf-8", "replace")}
        if method == "set_video_handle":
            engine.set_video_handle(params["handle"])
            return {"accepted": True}
        if method == "load_media":
            engine.load(params.get("path"))
            self._buffer_percent = None
            self.events.emit("media.loaded", path=engine.path)
            return {"accepted": True}
        if method == "play":
            engine.play()
            return {"accepted": True}
        if method == "pause":
            engine.pause()
            return {"accepted": True}
        if method == "stop":
            engine.stop()
            return {"accepted": True}
        if method == "seek":
            engine.seek(params.get("position_ms"))
            self.events.emit("playback.seek_requested", position_ms=params["position_ms"])
            return {"accepted": True}
        if method == "set_volume":
            engine.set_volume(params.get("level"))
            self.events.emit("audio.volume_requested", level=params["level"])
            return {"accepted": True}
        if method == "set_mute":
            engine.set_mute(params.get("enabled"))
            self.events.emit("audio.mute_requested", enabled=params["enabled"])
            return {"accepted": True}
        if method == "select_audio_device":
            engine.select_audio_device(params.get("device"))
            self.events.emit("audio.device_requested", device=params["device"])
            return {"accepted": True, "verified": False}
        if method == "get_audio_devices":
            devices = engine.audio_devices()
            return {"devices": devices, "enumeration_supported": devices is not None}
        if method == "recover_audio":
            return self._recover_audio()
        if method == "get_player_state":
            return self.cached_snapshot()
        if method == "get_playback_position":
            state = self.cached_snapshot()
            return {key: state.get(key) for key in ("position_ms", "duration_ms", "seekable")}
        if method == "get_media_info":
            state = self.cached_snapshot()
            return {key: state.get(key) for key in ("path", "duration_ms", "media_stats")}
        if method == "get_audio_state":
            state = self.cached_snapshot()
            return {key: state.get(key) for key in (
                "volume", "muted", "audio_device", "audio_track", "audio_track_count",
                "audio_health", "audio_output_verified")}
        if method == "get_buffer_state":
            return {
                "state": self.cached_snapshot().get("state"),
                "last_buffering_percent": self._buffer_percent,
                "last_buffering_at": self._buffer_time,
                "network_caching_ms": self.network_caching_ms,
                "buffered_seconds": None,
                "buffered_bytes": None,
            }
        if method == "get_resource_usage":
            memory = self._process.memory_info()
            return {"rss_bytes": memory.rss, "cpu_percent": self._process.cpu_percent(None),
                    "thread_count": self._process.num_threads(), "timestamp": utc_now()}
        if method == "get_events":
            sequence = params.get("since_seq", 0)
            if not isinstance(sequence, int) or isinstance(sequence, bool) or sequence < 0:
                raise PlayerError("INVALID_ARGUMENT", "since_seq must be a non-negative integer")
            return self.events.since(sequence)
        raise PlayerError("METHOD_NOT_FOUND", f"Unknown method: {method}")

    def _recover_audio(self) -> dict[str, Any]:
        engine = self._engine
        assert engine is not None
        state = engine.snapshot()
        self._recovery_id += 1
        recovery_id = self._recovery_id
        self.events.emit("audio.recovery_started", recovery_id=recovery_id,
                         position_ms=state["position_ms"], previous_state=state["engine_state"])
        try:
            should_resume = state["engine_state"] in ("playing", "paused")
            engine.rebuild(state["path"], should_resume)
            self._pending_seek = state["position_ms"] if should_resume else None
            self._pending_pause = state["engine_state"] == "paused"
            self._pending_audio_restore = {
                "volume": state["volume"] if state["volume"] >= 0 else 100,
                "muted": bool(state["muted"]),
                "device": state["audio_device"],
                "recovery_id": recovery_id,
                "deadline": time.monotonic() + 10,
            } if should_resume else None
            self.events.emit("audio.recovery_restarted", recovery_id=recovery_id,
                             audible_verified=False)
            return {"accepted": True, "recovery_id": recovery_id, "audible_verified": False}
        except Exception as exc:
            self.events.emit("audio.recovery_failed", recovery_id=recovery_id,
                             error_code="RECOVERY_FAILED", message=str(exc))
            raise PlayerError("RECOVERY_FAILED", str(exc)) from exc

    def _poll(self) -> None:
        engine = self._engine
        if engine is None:
            return
        for name, percent in engine.drain_events():
            if name == "buffering":
                self._buffer_percent = percent
                self._buffer_time = utc_now()
                self.events.emit("playback.buffering", percent=percent)
            elif name == "error":
                self.events.emit("playback.error", error_code="VLC_PLAYBACK_ERROR")
            elif name.startswith("audio_") or name in ("muted", "unmuted"):
                self.events.emit("audio.output_event", kind=name)
        try:
            state = engine.snapshot()
            if self._pending_audio_restore and state["engine_state"] == "playing":
                pending = self._pending_audio_restore
                try:
                    engine.set_volume(max(0, min(pending["volume"], 100)))
                    engine.set_mute(pending["muted"])
                    if pending["device"]:
                        engine.select_audio_device(pending["device"])
                    self.events.emit("audio.recovery_output_restored",
                                     recovery_id=pending["recovery_id"], audible_verified=False)
                    self._pending_audio_restore = None
                except PlayerError:
                    if time.monotonic() >= pending["deadline"]:
                        self.events.emit("audio.recovery_failed",
                                         recovery_id=pending["recovery_id"],
                                         error_code="AUDIO_RESTORE_FAILED",
                                         message="Audio controls could not be restored")
                        self._pending_audio_restore = None
            if self._pending_seek is not None and state["seekable"]:
                engine.seek(self._pending_seek)
                self.events.emit("audio.recovery_seek_restored", position_ms=self._pending_seek)
                self._pending_seek = None
            if self._pending_pause and state["engine_state"] == "playing":
                engine.pause()
                self._pending_pause = False
            current = state["engine_state"]
            if current != self._last_state:
                self.events.emit("playback.state_changed", previous=self._last_state, current=current)
                self._last_state = current
            state["state"] = current
            state["audio_health"] = self._audio_health(state)
            state["audio_output_verified"] = False
            with self._snapshot_lock:
                self._snapshot = state
        except Exception as exc:
            self.events.emit("playback.poll_error", error_code="POLL_FAILED", message=str(exc))

    def _audio_health(self, state: dict[str, Any]) -> str:
        stats = state.get("media_stats")
        previous = self._last_stats
        self._last_stats = stats
        if state["engine_state"] != "playing" or not stats or not previous:
            self._audio_stall_since = None
            self._audio_stall_reported = False
            return "unverified"
        video_moving = stats["displayed_video_frames"] > previous["displayed_video_frames"]
        audio_still = stats["played_audio_buffers"] == previous["played_audio_buffers"]
        has_audio = state["audio_track_count"] > 0 and state["audio_track"] >= 0
        if video_moving and audio_still and has_audio and not state["muted"] and state["volume"] > 0:
            if self._audio_stall_since is None:
                self._audio_stall_since = time.monotonic()
            if time.monotonic() - self._audio_stall_since >= 5:
                if not self._audio_stall_reported:
                    self.events.emit("audio.output_stall_suspected", error_code="AUDIO_STALL_SUSPECTED",
                                     displayed_video_frames=stats["displayed_video_frames"],
                                     played_audio_buffers=stats["played_audio_buffers"])
                    self._audio_stall_reported = True
                return "suspected_stall"
        else:
            self._audio_stall_since = None
            self._audio_stall_reported = False
        return "unverified"

    def close(self) -> None:
        self._requests.put(None)
        self._thread.join(timeout=10)
