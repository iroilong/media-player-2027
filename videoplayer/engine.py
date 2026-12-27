"""Playback engine contract and libVLC implementation."""

from __future__ import annotations

from collections import deque
from typing import Any, Protocol

import vlc


class PlayerError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


class PlaybackEngine(Protocol):
    def load(self, path: str) -> None: ...
    def play(self) -> None: ...
    def pause(self) -> None: ...
    def stop(self) -> None: ...
    def seek(self, position_ms: int) -> None: ...
    def snapshot(self) -> dict[str, Any]: ...
    def close(self) -> None: ...


class VlcEngine:
    """All public methods are called on the playback worker thread."""

    EVENT_NAMES = {
        vlc.EventType.MediaPlayerOpening: "opening",
        vlc.EventType.MediaPlayerBuffering: "buffering",
        vlc.EventType.MediaPlayerPlaying: "playing",
        vlc.EventType.MediaPlayerPaused: "paused",
        vlc.EventType.MediaPlayerStopped: "stopped",
        vlc.EventType.MediaPlayerEndReached: "ended",
        vlc.EventType.MediaPlayerEncounteredError: "error",
        vlc.EventType.MediaPlayerAudioDevice: "audio_device",
        vlc.EventType.MediaPlayerAudioVolume: "audio_volume",
        vlc.EventType.MediaPlayerMuted: "muted",
        vlc.EventType.MediaPlayerUnmuted: "unmuted",
    }

    def __init__(self, network_caching_ms: int, video_handle: int = 0):
        self.network_caching_ms = network_caching_ms
        self.video_handle = video_handle
        self.path: str | None = None
        self._events: deque[tuple[str, float | None]] = deque(maxlen=256)
        self._callbacks: list[Any] = []
        self._instance: vlc.Instance | None = None
        self._player: vlc.MediaPlayer | None = None
        self._media: vlc.Media | None = None
        self._create_player()

    def _create_player(self) -> None:
        self._instance = vlc.Instance(
            "--no-video-title-show", f"--network-caching={self.network_caching_ms}"
        )
        if self._instance is None:
            raise PlayerError("ENGINE_UNAVAILABLE", "Could not create libVLC instance")
        self._player = self._instance.media_player_new()
        if self.video_handle:
            self._player.set_hwnd(self.video_handle)
        manager = self._player.event_manager()
        self._callbacks.clear()
        for event_type, name in self.EVENT_NAMES.items():
            def callback(event: Any, event_name: str = name) -> None:
                # libVLC callbacks only copy event data; they never call libVLC.
                percent = float(event.u.new_cache) if event_name == "buffering" else None
                self._events.append((event_name, percent))

            self._callbacks.append(callback)
            manager.event_attach(event_type, callback)

    @property
    def player(self) -> vlc.MediaPlayer:
        assert self._player is not None
        return self._player

    def set_video_handle(self, handle: int) -> None:
        self.video_handle = handle
        self.player.set_hwnd(handle)

    def load(self, path: str) -> None:
        if not isinstance(path, str) or not path.strip():
            raise PlayerError("INVALID_ARGUMENT", "path must be a non-empty string")
        if "://" in path:
            media = self._instance.media_new_location(path)
        else:
            # Avoid a synchronous NAS existence check on the caller's path.
            media = self._instance.media_new_path(path)
        if media is None:
            raise PlayerError("MEDIA_LOAD_FAILED", "libVLC could not create media")
        self.player.stop()
        self.player.set_media(media)
        self._media = media
        self.path = path

    def play(self) -> None:
        if not self.path:
            raise PlayerError("NO_MEDIA", "Load media before playback")
        if self.player.play() == -1:
            raise PlayerError("PLAY_FAILED", "libVLC refused playback")

    def pause(self) -> None:
        if not self.path:
            raise PlayerError("NO_MEDIA", "No media is loaded")
        self.player.set_pause(1)

    def stop(self) -> None:
        self.player.stop()

    def seek(self, position_ms: int) -> None:
        if not self.path:
            raise PlayerError("NO_MEDIA", "No media is loaded")
        if not isinstance(position_ms, int) or isinstance(position_ms, bool) or position_ms < 0:
            raise PlayerError("INVALID_ARGUMENT", "position_ms must be a non-negative integer")
        length = self.player.get_length()
        if length > 0 and position_ms > length:
            raise PlayerError("INVALID_ARGUMENT", "position_ms exceeds media duration")
        if not self.player.is_seekable():
            raise PlayerError("UNSUPPORTED", "Media is not seekable yet")
        self.player.set_time(position_ms)

    def set_volume(self, level: int) -> None:
        if not isinstance(level, int) or isinstance(level, bool) or not 0 <= level <= 100:
            raise PlayerError("INVALID_ARGUMENT", "level must be an integer from 0 to 100")
        if self.player.audio_set_volume(level) != 0:
            raise PlayerError("AUDIO_COMMAND_FAILED", "libVLC rejected volume")

    def set_mute(self, enabled: bool) -> None:
        if not isinstance(enabled, bool):
            raise PlayerError("INVALID_ARGUMENT", "enabled must be a boolean")
        self.player.audio_set_mute(enabled)

    def select_audio_device(self, device: str) -> None:
        if not isinstance(device, str) or not device.strip():
            raise PlayerError("INVALID_ARGUMENT", "device must be a non-empty identifier")
        self.player.audio_output_device_set(None, device)

    def audio_devices(self) -> list[dict[str, str]] | None:
        head = self.player.audio_output_device_enum()
        if not head:
            return None
        devices: list[dict[str, str]] = []
        node = head
        try:
            while node:
                value = node.contents
                devices.append({
                    "id": value.device.decode("utf-8", "replace") if value.device else "",
                    "name": value.description.decode("utf-8", "replace") if value.description else "",
                })
                node = value.next
        finally:
            vlc.libvlc_audio_output_device_list_release(head)
        return devices

    def drain_events(self) -> list[tuple[str, float | None]]:
        items = list(self._events)
        self._events.clear()
        return items

    def snapshot(self) -> dict[str, Any]:
        player = self.player
        state = player.get_state()
        state_name = str(state).split(".")[-1].lower()
        position = player.get_time()
        duration = player.get_length()
        media_stats: dict[str, Any] | None = None
        if self._media is not None:
            stats = vlc.MediaStats()
            if self._media.get_stats(stats):
                media_stats = {
                    "read_bytes": stats.read_bytes,
                    "input_bitrate_bytes_per_second": round(stats.input_bitrate, 2),
                    "decoded_video_frames": stats.decoded_video,
                    "displayed_video_frames": stats.displayed_pictures,
                    "played_audio_buffers": stats.played_abuffers,
                    "lost_audio_buffers": stats.lost_abuffers,
                }
        mute_value = player.audio_get_mute()
        device_value = player.audio_output_device_get()
        if isinstance(device_value, bytes):
            device_value = device_value.decode("utf-8", "replace")
        return {
            "engine_state": state_name,
            "path": self.path,
            "position_ms": position if position >= 0 else None,
            "duration_ms": duration if duration >= 0 else None,
            "seekable": bool(player.is_seekable()),
            "volume": player.audio_get_volume(),
            "muted": None if mute_value == -1 else bool(mute_value),
            "audio_device": device_value,
            "audio_track": player.audio_get_track(),
            "audio_track_count": player.audio_get_track_count(),
            "media_stats": media_stats,
        }

    def rebuild(self, path: str | None, resume: bool) -> None:
        self.close()
        self._events.clear()
        self._create_player()
        if path:
            self.load(path)
            if resume:
                self.play()
        # PlaybackCore restores audio controls and seeks after playback starts.

    def close(self) -> None:
        if self._player is not None:
            self._player.stop()
            self._player = None
        self._media = None
        self._instance = None
        self._callbacks.clear()
