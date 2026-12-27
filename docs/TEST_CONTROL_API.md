# Test Control API Specification

規格版本：`1.0`；應用程式版本：`0.1.1`。此 API 控制**正在執行的同一個應用程式與播放核心**，沒有模擬播放實作。

完整回傳欄位、狀態轉換圖與 System Test 交付資訊見 [System Test 交付文件](SYSTEM_TEST_DELIVERY.md)。

## 傳輸與生命週期

- 監聽：`127.0.0.1:8765`，可由 `--control-port` 改變。僅供同一台電腦上的可信任程式使用；目前沒有認證機制。
- 協定：TCP，每個請求與回應各為一行 UTF-8 JSON，符合 JSON-RPC 2.0。可在同一連線依序送多個請求；不支援 batch 與 notification。
- 最大請求行：1 MiB；命令等待上限 10 秒。逾時代表**結果不確定**，命令可能仍在背景執行，應查詢狀態和事件，不應盲目重送。
- `id` 為字串或整數，`params` 為物件。回應使用相同 `id`，成功含 `result`，失敗含 `error`。
- 程式關閉時 API 結束。`get_version` 可供測試程式確認連線與版本。

請求範例：

```json
{"jsonrpc":"2.0","id":1,"method":"load_media","params":{"path":"\\\\nas\\videos\\sample.mkv"}}
```

成功回應範例：

```json
{"jsonrpc":"2.0","id":1,"result":{"accepted":true}}
```

`accepted` 表示 libVLC 接受命令，**不表示**已開啟、已解碼、已出聲或已完成定位。以狀態與事件確認後續結果。

## 方法

| 方法 | 參數 | 結果與預期行為 |
|---|---|---|
| `get_version` | 無 | 回傳 `app`、`engine`、`libvlc` 版本。 |
| `load_media` | `path`: 非空字串；Windows 路徑或含 `://` 的 URL | 更換目前媒體但不自動播放；回傳 `accepted`。路徑可達性由非同步播放過程確認。 |
| `play` | 無 | 開始或恢復；未載入時回 `NO_MEDIA`。 |
| `pause` | 無 | 要求暫停；未載入時回 `NO_MEDIA`。 |
| `stop` | 無 | 要求停止目前播放。 |
| `seek` | `position_ms`: 非負整數，單位毫秒 | 來源需已可定位；若已知片長，不得超出片長。定位完成與否須讀回位置。 |
| `set_volume` | `level`: 0～100 整數 | 設定 libVLC 軟體音量；100 為 0 dB。 |
| `set_mute` | `enabled`: 布林值 | 要求靜音或解除靜音；部分音訊輸出或 passthrough 不支援。 |
| `select_audio_device` | `device`: 非空裝置 ID 字串 | 要求切換目前音訊輸出，回傳 `verified:false`。libVLC 不回報此呼叫的錯誤；讀回裝置 ID 也不能證明實際有聲。 |
| `get_audio_devices` | 無 | 回傳 `devices`（`id`、`name`）與 `enumeration_supported`。部分音訊輸出無法列舉。 |
| `recover_audio` | 無 | 重建 libVLC 實例、重載目前媒體，盡力恢復音量、靜音、裝置、位置與播放／暫停狀態；回傳 `recovery_id` 與 `audible_verified:false`。可追蹤對應事件。 |
| `get_player_state` | 無 | 回傳最近一次核心輪詢快照，含 `state`、`engine_state`、`path`、位置、音訊與媒體統計。輪詢週期約 200 毫秒。 |
| `get_playback_position` | 無 | 回傳 `position_ms`、`duration_ms`、`seekable`；未知值為 `null`。 |
| `get_media_info` | 無 | 回傳 `path`、`duration_ms`、`media_stats`；codec／解析度目前**不支援**。 |
| `get_audio_state` | 無 | 回傳音量、靜音、裝置 ID、音軌 ID／數量、`audio_health`、`audio_output_verified:false`。`audio_health=suspected_stall` 僅為統計推測。 |
| `get_buffer_state` | 無 | 回傳狀態、最近的 VLC buffering 百分比與時間、設定的 `network_caching_ms`。精確已預讀秒數與位元組為 `null`，目前**不支援**。 |
| `get_resource_usage` | 無 | 回傳整個應用程式 process 的 `rss_bytes`、`cpu_percent`、`thread_count`、時間戳記；CPU 值為上次呼叫以來的採樣。 |
| `get_events` | `since_seq`: 非負整數，預設 0 | 回傳序號較大的事件、`latest_seq` 與 `history_truncated`。記憶體最多保留最近 2000 筆，完整事件可查 `logs/*.jsonl`。 |

## 狀態、事件與診斷

- `state` 採 libVLC 狀態名稱小寫，例如 `nothingspecial`、`opening`、`buffering`、`playing`、`paused`、`stopped`、`ended`、`error`。初始 `starting`。
- 每個事件都有 `seq`、UTC ISO 8601 `timestamp`、`event`；錯誤事件有 `error_code`。主要事件：`media.loaded`、`playback.state_changed`（含 `previous`、`current`）、`playback.buffering`、`playback.error`、`playback.seek_requested`、`audio.output_event`、`audio.output_stall_suspected`、`audio.recovery_started`、`audio.recovery_restarted`、`audio.recovery_seek_restored`、`audio.recovery_failed`、`command.error`。
- `audio.output_stall_suspected` 表示影片畫格持續增加，但 libVLC 已播放音訊 buffer 計數約 5 秒未增加；它是診斷線索，不保證無聲。反過來，buffer 計數增加也**不能證明喇叭有聲**。
- `playback.buffering` 的百分比是 libVLC buffering 事件值，**不是**實際剩餘可播放時間。`get_buffer_state.buffered_seconds` 和 `buffered_bytes` 固定為 `null`。
- `recover_audio` 是手動恢復機制，不會自行判定實際可聽性或無限重試。若來源不能 seek，原位置可能無法恢復。
- JSON Lines 記錄位於 Application 的 `logs/`，每次啟動一個檔案。影片路徑與音訊裝置 ID 可能寫入記錄，測試時避免在路徑中放認證資訊。

## 錯誤

JSON-RPC 標準碼：`-32700` JSON 解析失敗、`-32600` 無效請求、`-32601` 方法不存在、`-32602` 參數無效、`-32603` 內部錯誤。應用程式碼置於 `error.data.error_code`：`QUEUE_FULL`、`ENGINE_TIMEOUT`、`NO_MEDIA`、`MEDIA_LOAD_FAILED`、`PLAY_FAILED`、`UNSUPPORTED`、`AUDIO_COMMAND_FAILED`、`RECOVERY_FAILED`。

錯誤範例：

```json
{"jsonrpc":"2.0","id":2,"error":{"code":-32010,"message":"Load media before playback","data":{"error_code":"NO_MEDIA"}}}
```

## 已知限制

- 不提供音訊 loopback 或聲壓量測，因此不能由 API 證明使用者真的聽到聲音。
- libVLC 的音訊裝置列舉可能不完整；裝置切換 API 本身不回報錯誤。
- VLC 的 `network-caching` 為毫秒設定，不能當作固定已預讀秒數，也不能保證弱網順播。
- 目前只在 Windows VLC 3.0.x 設計與基本驗證；NAS、弱網、多顯示器與不同音訊裝置要由 System Test Engineer 驗證。
