"""Qt Widgets user interface for the production playback core."""

from __future__ import annotations

from concurrent.futures import Future

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QComboBox, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QPushButton, QSlider, QVBoxLayout, QWidget,
)

from videoplayer.core import PlaybackCore


class PlayerWindow(QMainWindow):
    def __init__(self, core: PlaybackCore, control_port: int):
        super().__init__()
        self.core = core
        self.control_port = control_port
        self._pending_load: Future | None = None
        self._pending_devices: Future | None = None
        self._last_event_seq = 0
        self._dragging = False
        self.setWindowTitle("NAS 影片播放器")
        self.resize(1050, 720)

        central = QWidget()
        layout = QVBoxLayout(central)
        source_row = QHBoxLayout()
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("輸入 NAS 路徑、映射磁碟路徑或影片 URL")
        browse_button = QPushButton("瀏覽")
        browse_button.clicked.connect(self._browse)
        load_button = QPushButton("載入並播放")
        load_button.clicked.connect(self._load_and_play)
        source_row.addWidget(self.path_edit, 1)
        source_row.addWidget(browse_button)
        source_row.addWidget(load_button)
        layout.addLayout(source_row)

        self.video = QWidget()
        self.video.setAttribute(Qt.WidgetAttribute.WA_NativeWindow, True)
        self.video.setStyleSheet("background-color: black;")
        layout.addWidget(self.video, 1)

        transport = QHBoxLayout()
        play_button = QPushButton("播放")
        pause_button = QPushButton("暫停")
        stop_button = QPushButton("停止")
        recover_button = QPushButton("重建音訊")
        play_button.clicked.connect(lambda: self.core.submit("play"))
        pause_button.clicked.connect(lambda: self.core.submit("pause"))
        stop_button.clicked.connect(lambda: self.core.submit("stop"))
        recover_button.clicked.connect(lambda: self.core.submit("recover_audio"))
        for button in (play_button, pause_button, stop_button, recover_button):
            transport.addWidget(button)
        transport.addStretch()
        layout.addLayout(transport)

        position_row = QHBoxLayout()
        self.position_slider = QSlider(Qt.Orientation.Horizontal)
        self.position_slider.setRange(0, 0)
        self.position_slider.sliderPressed.connect(self._on_slider_pressed)
        self.position_slider.sliderReleased.connect(self._on_slider_released)
        self.position_label = QLabel("00:00 / 00:00")
        position_row.addWidget(self.position_slider, 1)
        position_row.addWidget(self.position_label)
        layout.addLayout(position_row)

        audio_row = QHBoxLayout()
        audio_row.addWidget(QLabel("音量"))
        self.volume_slider = QSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setValue(100)
        self.volume_slider.setFixedWidth(150)
        self.volume_slider.sliderReleased.connect(
            lambda: self.core.submit("set_volume", {"level": self.volume_slider.value()}))
        self.mute_button = QPushButton("靜音")
        self.mute_button.setCheckable(True)
        self.mute_button.toggled.connect(
            lambda enabled: self.core.submit("set_mute", {"enabled": enabled}))
        self.device_combo = QComboBox()
        self.device_combo.addItem("系統預設音訊裝置", None)
        self.device_combo.currentIndexChanged.connect(self._select_device)
        refresh_button = QPushButton("更新裝置")
        refresh_button.clicked.connect(self._refresh_devices)
        audio_row.addWidget(self.volume_slider)
        audio_row.addWidget(self.mute_button)
        audio_row.addWidget(self.device_combo, 1)
        audio_row.addWidget(refresh_button)
        layout.addLayout(audio_row)

        self.status = QLabel(f"控制 API：127.0.0.1:{control_port}")
        layout.addWidget(self.status)
        self.setCentralWidget(central)

        self.timer = QTimer(self)
        self.timer.setInterval(250)
        self.timer.timeout.connect(self._refresh)
        self.timer.start()
        self._refresh_devices()

    def attach_video(self) -> None:
        self.core.submit("set_video_handle", {"handle": int(self.video.winId())})

    def _browse(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "選擇影片")
        if path:
            self.path_edit.setText(path)
            self._load_and_play()

    def _load_and_play(self) -> None:
        path = self.path_edit.text().strip()
        if not path:
            self.status.setText("請先輸入影片路徑。")
            return
        self._pending_load = self.core.submit("load_media", {"path": path})
        self.status.setText("載入中…")

    def _on_slider_pressed(self) -> None:
        self._dragging = True

    def _on_slider_released(self) -> None:
        self._dragging = False
        self.core.submit("seek", {"position_ms": self.position_slider.value() * 1000})

    def _select_device(self, index: int) -> None:
        device = self.device_combo.itemData(index)
        if device:
            self.core.submit("select_audio_device", {"device": device})

    def _refresh_devices(self) -> None:
        self._pending_devices = self.core.submit("get_audio_devices")

    def _refresh(self) -> None:
        if self._pending_load and self._pending_load.done():
            try:
                self._pending_load.result()
                self.core.submit("play")
            except Exception as exc:
                self.status.setText(f"載入失敗：{exc}")
            self._pending_load = None
        if self._pending_devices and self._pending_devices.done():
            try:
                devices = self._pending_devices.result()["devices"] or []
                self.device_combo.blockSignals(True)
                self.device_combo.clear()
                self.device_combo.addItem("系統預設音訊裝置", None)
                for device in devices:
                    self.device_combo.addItem(device["name"] or device["id"], device["id"])
                self.device_combo.blockSignals(False)
            except Exception as exc:
                self.status.setText(f"音訊裝置列舉失敗：{exc}")
            self._pending_devices = None
        snapshot = self.core.cached_snapshot()
        position = snapshot.get("position_ms") or 0
        duration = snapshot.get("duration_ms") or 0
        self.position_label.setText(f"{_format_time(position)} / {_format_time(duration)}")
        if not self._dragging:
            self.position_slider.setMaximum(max(0, duration // 1000))
            self.position_slider.setValue(max(0, position // 1000))
        volume = snapshot.get("volume")
        if isinstance(volume, int) and volume >= 0 and not self.volume_slider.isSliderDown():
            self.volume_slider.setValue(min(volume, 100))
        muted = snapshot.get("muted")
        if isinstance(muted, bool):
            self.mute_button.blockSignals(True)
            self.mute_button.setChecked(muted)
            self.mute_button.blockSignals(False)
        events = self.core.events.since(self._last_event_seq)
        self._last_event_seq = events["latest_seq"]
        for event in events["events"]:
            if event["event"] in ("command.error", "playback.error", "audio.output_stall_suspected",
                                  "audio.recovery_failed"):
                self.status.setText(f"{event['event']}: {event.get('message', event.get('error_code', ''))}")
            elif event["event"] == "playback.state_changed":
                self.status.setText(
                    f"播放狀態：{event['current']}｜控制 API：127.0.0.1:{self.control_port}")


def _format_time(milliseconds: int) -> str:
    seconds = max(0, milliseconds // 1000)
    hours, remainder = divmod(seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"
