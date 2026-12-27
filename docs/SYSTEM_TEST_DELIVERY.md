# VideoPlayer System Test 交付文件

文件版本：`1.0`｜交付日期：2026-12-27｜Application 版本：`0.1.1`｜Test Control API 規格版本：`1.0`

## 1. 交付識別

| 項目 | 值 |
|---|---|
| 專案 | `Application/` |
| 播放引擎 | libVLC 3.0.x；本機驗證版本 `3.0.21 Vetinari` |
| Application Git branch | `main` |
| Application Git Commit ID | 以發行包內 `BUILD_INFO.json.git_commit_id` 及本文件末尾「本次 Release 建置識別」為準 |
| Application Git remote | `https://github.com/iroilong/media-player-2027.git`；是否已 push 需另以 remote 狀態確認 |
| Release Package | `dist/NASVideoPlayer-0.1.1.zip` 與同名 `.zip.sha256` |
| Release 建置識別 | ZIP 內 `BUILD_INFO.json` 記錄版本、Commit ID 與 dirty 狀態；發行腳本也會將同一資訊附在本文件末尾 |

Commit ID 不可由版本號或 ZIP 雜湊推導。此原始碼文件不硬編碼自己的 Commit ID；發行腳本在建置時擷取 Git 狀態，寫入 ZIP 內 `BUILD_INFO.json` 及文件末尾。未提交建置的 `git_commit_id` 為 `null`。

## 2. 環境、啟動與關閉

目標環境為 Windows x64、Python 3.13 x64、VLC 3.0.x x64。Python 相依版本固定於 `requirements.txt`：`PySide6==6.12.1`、`python-vlc==3.0.21203`、`psutil==7.2.2`。本機已驗證 Python 3.13.14 x64 與 VLC 3.0.21 x64；其他主機組合尚未驗證。`python-vlc` 只是 libVLC 綁定，仍須安裝相容位元數的 VLC。

從現有專案主目錄啟動：

```powershell
.\Application\.venv\Scripts\python.exe .\Application\main.py
```

在發行包解壓目錄首次準備及啟動：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
pwsh -NoProfile -ExecutionPolicy Bypass -File .\run.ps1
```

可加 `--control-port <0..65535>` 與 `--network-caching-ms <0..120000>`；預設分別為 `8765` 與 `5000`。`--control-port 0` 由系統分配埠，實際埠顯示在 GUI。正常關閉方式為點視窗右上角關閉鈕或按 `Alt+F4`；GUI 關閉後控制 API 隨應用程式停止。強制終止程序可能使最後的事件與資源釋放不完整。

## 3. Test Control API：傳輸及訊息格式

API 僅綁定 `127.0.0.1`，協定是 **TCP 上的 UTF-8、每行一筆 JSON-RPC 2.0**，不是 HTTP 或 WebSocket。可在同一 TCP 連線依序送多筆請求；不支援 batch 與無 `id` 的 notification。只供同一台電腦上的可信任程式使用，目前沒有身分驗證。

```json
{"jsonrpc":"2.0","id":1,"method":"get_version","params":{}}
```

`id` 必須是字串或整數（布林值不接受）；`params` 可省略，若提供則必須是 JSON object。每筆請求以 `\n` 結尾，服務端回一行 JSON。成功：

```json
{"jsonrpc":"2.0","id":1,"result":{"app":"0.1.1","engine":"libvlc","libvlc":"3.0.21 Vetinari"}}
```

失敗：

```json
{"jsonrpc":"2.0","id":2,"error":{"code":-32010,"message":"Load media before playback","data":{"error_code":"NO_MEDIA"}}}
```

最大請求行為 **1,048,576 bytes**；超出時回 `-32600` 並關閉該連線。socket 讀取逾時為 **15 秒**，播放器命令等待逾時為 **10 秒**，背景命令佇列上限為 **128 筆**。命令逾時後可能仍會執行，應讀取狀態與事件確認，避免盲目重送。`accepted:true` 只代表命令已由核心處理，**不代表** NAS 已開啟、畫面已顯示、定位完成或喇叭有聲。

GUI 與 API 都把命令送往同一個 `PlaybackCore` 佇列，再由同一個 libVLC 引擎執行。API 沒有測試專用的模擬播放路徑。

## 4. Command 規格

以下「無」表示 `params:{}` 或省略 `params`。讀取方法回傳最近一次核心輪詢快照，約每 200 毫秒更新；一次取回的多個欄位屬同一快照。

| Command | 參數與範圍 | 成功 `result` | 預期行為與限制 |
|---|---|---|---|
| `get_version` | 無 | `app:string`、`engine:"libvlc"`、`libvlc:string` | 回報程式及載入的 libVLC 版本。 |
| `load_media` | `path:string`，不可為空；Windows 本機／UNC／映射路徑或含 `://` 的 URL | `accepted:true` | 更換媒體，**不自動播放**。不先同步檢查 NAS 可達性；後續開啟失敗由狀態／事件呈現。 |
| `play` | 無 | `accepted:true` | 要求開始或恢復播放。未載入時回 `NO_MEDIA`。 |
| `pause` | 無 | `accepted:true` | 要求暫停；未載入時回 `NO_MEDIA`。需讀回狀態確認。 |
| `stop` | 無 | `accepted:true` | 停止目前播放；未載入媒體也可呼叫。媒體路徑保留。 |
| `seek` | `position_ms:int`，`>=0`；若片長已知，不可超過片長 | `accepted:true` | 僅在引擎回報 `seekable:true` 時可要求定位；不支援或尚未準備好時回 `UNSUPPORTED`。讀回位置確認結果。 |
| `set_volume` | `level:int`，`0..100` | `accepted:true` | libVLC 軟體音量；100 為 0 dB。未有可用音訊輸出時可能回 `AUDIO_COMMAND_FAILED`。 |
| `set_mute` | `enabled:bool` | `accepted:true` | 呼叫 libVLC 靜音設定；部分輸出／passthrough 不支援，回應不保證實際靜音。 |
| `select_audio_device` | `device:string`，非空裝置 ID | `accepted:true, verified:false` | 要求切換裝置。libVLC 不回報此呼叫的錯誤；用 `get_audio_state` 讀回 ID，仍不能證明有聲。 |
| `get_audio_devices` | 無 | `devices:[{id,name}]\|null`、`enumeration_supported:bool` | 列舉可能不完整或不可用。某些平台列出的預設裝置 ID 為空字串，現版 `select_audio_device` 不接受空字串。 |
| `recover_audio` | 無 | `accepted:true`、`recovery_id:int`、`audible_verified:false` | 手動重建 libVLC 實例與播放鏈，盡力重載媒體、還原音量／靜音／裝置／播放狀態及位置。追蹤同一 `recovery_id` 的事件；不保證實際有聲。 |
| `get_player_state` | 無 | 完整狀態物件，見下表 | 讀取輪詢快照；初期可能只有 `state:"starting"` 等少數欄位。 |
| `get_playback_position` | 無 | `position_ms:int\|null`、`duration_ms:int\|null`、`seekable:bool\|null` | 單位毫秒；無媒體或未知片長回 `null`。 |
| `get_media_info` | 無 | `path:string\|null`、`duration_ms:int\|null`、`media_stats:object\|null` | 尚不提供 codec、解析度、影格率或字幕資訊。 |
| `get_audio_state` | 無 | 音訊狀態物件，見下表 | 不提供 OS loopback 或聲壓測量。 |
| `get_buffer_state` | 無 | 緩衝狀態物件，見下表 | VLC buffering 百分比不是剩餘可播時間；精確預讀秒數／位元組不支援。 |
| `get_resource_usage` | 無 | `rss_bytes:int`、`cpu_percent:number`、`thread_count:int`、`timestamp:string` | 量測**整個應用程式 process**，非單一播放器執行緒。CPU 為上次採樣以來數值，首筆可能為 0。 |
| `get_events` | `since_seq:int`，`>=0`，預設 0 | `events:array`、`latest_seq:int`、`history_truncated:bool` | 查詢序號較大的事件；記憶體只保留最近 2000 筆，序號每次啟動重設。 |

`get_player_state` 回傳欄位：

| 欄位 | 型別與意義 |
|---|---|
| `state`、`engine_state` | 小寫 libVLC 狀態字串；啟動初期 `engine_state` 可為 `null`。 |
| `path` | 目前媒體路徑／URL，或 `null`。 |
| `position_ms`、`duration_ms` | 毫秒整數或 `null`。 |
| `seekable` | 布林值；來源是否可定位。 |
| `volume` | libVLC 軟體音量整數；無法取得時可能為負值。 |
| `muted` | 布林值或 `null`（輸出不適用／未知）。 |
| `audio_device` | 目前輸出裝置 ID，或 `null`。 |
| `audio_track`、`audio_track_count` | 音軌 ID／數量；`-1` 表示未知或目前無有效輸入。 |
| `audio_health` | `unverified` 或 `suspected_stall`；只依 libVLC 統計推測。 |
| `audio_output_verified` | 固定為 `false`；API 無法確認實際喇叭聲音。 |
| `media_stats` | 無統計時 `null`；有統計時含 `read_bytes`、`input_bitrate_bytes_per_second`、`decoded_video_frames`、`displayed_video_frames`、`played_audio_buffers`、`lost_audio_buffers`。速率欄為 libVLC 原始統計轉出，未以實際網路量測校正。 |

`get_audio_state` 包含上述 `volume`、`muted`、`audio_device`、`audio_track`、`audio_track_count`、`audio_health`、`audio_output_verified`。`get_buffer_state` 包含 `state`、`last_buffering_percent:number\|null`、`last_buffering_at:string\|null`、`network_caching_ms:int`，以及固定為 `null` 的 `buffered_seconds`、`buffered_bytes`。

## 5. Error Code 與事件

| JSON-RPC `error.code` | `error.data.error_code` | 情境 |
|---:|---|---|
| `-32700` | 無 | JSON 解析失敗；`id:null`。 |
| `-32600` | 無 | 請求格式不符或超過 1 MiB。 |
| `-32601` | `METHOD_NOT_FOUND` | 方法未公開或不存在。 |
| `-32602` | `INVALID_ARGUMENT` | 參數型別、範圍或請求 `id` 不合法。 |
| `-32603` | `INTERNAL_ERROR` | 未預期的核心執行錯誤。 |
| `-32001` | `QUEUE_FULL` | 背景工作佇列已滿。 |
| `-32002` | `ENGINE_TIMEOUT` 或無 | 核心啟動／命令等待逾時；命令結果可能未定。 |
| `-32010` | `NO_MEDIA` | 尚未載入媒體。 |
| `-32011` | `MEDIA_LOAD_FAILED` | libVLC 無法建立媒體物件。 |
| `-32012` | `PLAY_FAILED` | libVLC 立即拒絕播放。 |
| `-32013` | `UNSUPPORTED` | 例如來源不可定位。 |
| `-32014` | `AUDIO_COMMAND_FAILED` | libVLC 拒絕設定音量。 |
| `-32015` | `RECOVERY_FAILED` | 重建播放鏈時發生同步錯誤。 |

事件為 JSON Lines 物件，至少有 `seq:int`、`timestamp:UTC ISO 8601`、`event:string`。主要事件如下：

| 事件 | 資料與意義 |
|---|---|
| `application.started`、`application.stopped` | 程式生命週期；啟動事件含版本與引擎。 |
| `media.loaded` | 已建立 libVLC media；含 `path`，不代表來源可播。 |
| `playback.state_changed` | `previous`、`current`；由約 200 毫秒輪詢觀察，短暫狀態可能被略過。 |
| `playback.buffering` | `percent`；libVLC buffering 事件值。 |
| `playback.error` | `error_code:"VLC_PLAYBACK_ERROR"`；非同步播放錯誤。 |
| `playback.seek_requested` | `position_ms`；只表示已發出定位要求。 |
| `audio.volume_requested`、`audio.mute_requested`、`audio.device_requested`、`audio.output_event` | 音訊設定要求與 libVLC 音訊通知。 |
| `audio.output_stall_suspected` | `error_code:"AUDIO_STALL_SUSPECTED"`；影片畫格持續增加，但已播放音訊 buffer 約 5 秒未增加。不能當成實際無聲的確證。 |
| `audio.recovery_started`、`audio.recovery_restarted`、`audio.recovery_seek_restored`、`audio.recovery_output_restored`、`audio.recovery_failed` | 音訊恢復階段；以 `recovery_id` 關聯。`audio.recovery_failed` 可能含 `RECOVERY_FAILED` 或 `AUDIO_RESTORE_FAILED`。 |
| `command.error`、`playback.poll_error` | 背景命令及輪詢錯誤；含 `error_code` 與 `message`。 |

## 6. 播放器狀態轉換

下圖表示**預期的主要路徑**，不是嚴格有限狀態機。真實狀態由 libVLC 回報，依來源和時序可能跳過 `opening`、`buffering`，也可能從多個狀態直接進入 `error`。`load_media` 本身不等於 `play`。

```mermaid
stateDiagram-v2
    [*] --> starting
    starting --> nothingspecial: 引擎初始化
    nothingspecial --> opening: load_media 後 play
    stopped --> opening: play
    ended --> opening: play
    opening --> buffering: 等待來源資料
    opening --> playing: 可直接播放
    buffering --> playing: 緩衝完成
    playing --> buffering: 資料不足
    playing --> paused: pause
    paused --> playing: play
    playing --> stopped: stop
    paused --> stopped: stop
    playing --> ended: 播畢
    opening --> error: 來源或解碼失敗
    buffering --> error: 來源或解碼失敗
    playing --> error: 播放失敗
    error --> opening: 更換媒體後 play / recover_audio
```

`state` 定義：`starting` 為核心啟動期間；`nothingspecial` 為 libVLC 未播放；`opening` 為開啟來源；`buffering` 為引擎緩衝；`playing` 為引擎播放；`paused` 為暫停；`stopped` 為停止；`ended` 為媒體結束；`error` 為引擎錯誤。`playing` 只代表 libVLC 狀態，不能證明畫面或聲音已到達裝置。

## 7. API 使用範例

載入 NAS 路徑後需另送 `play`；以下為兩筆**獨立請求**：

```json
{"jsonrpc":"2.0","id":10,"method":"load_media","params":{"path":"\\\\nas\\videos\\sample.mkv"}}
{"jsonrpc":"2.0","id":11,"method":"play","params":{}}
```

查詢位置與近期事件：

```json
{"jsonrpc":"2.0","id":12,"method":"get_playback_position","params":{}}
{"jsonrpc":"2.0","id":13,"method":"get_events","params":{"since_seq":0}}
```

外部 Python 程式可用標準函式庫發送單筆請求，無需導入 Application 的任何模組：

```python
import json
import socket

request = {"jsonrpc": "2.0", "id": 1, "method": "get_version", "params": {}}
with socket.create_connection(("127.0.0.1", 8765), timeout=5) as connection:
    connection.sendall((json.dumps(request) + "\n").encode("utf-8"))
    response = json.loads(connection.makefile("r", encoding="utf-8").readline())
print(response)
```

這是協定使用示例，不是 System Test Case 或測試框架。

## 8. Log 位置與格式

每次啟動建立 `Application/logs/YYYYMMDD_HHMMSS_ffffff.jsonl`；從 ZIP 解壓後啟動則寫在解壓目錄的 `logs/`。每行為一筆 UTF-8 JSON 事件，含單次程序內遞增的 `seq`、UTC 時間戳記與事件名稱；例如：

```json
{"seq":4,"timestamp":"2026-12-27T10:00:00.000+00:00","event":"playback.state_changed","previous":"opening","current":"playing"}
```

`get_events` 只回傳記憶體中最近 2000 筆；JSONL 檔保留完整本次執行事件。路徑、裝置 ID 與錯誤內容可能出現在 Log，避免將密碼或 Token 放入影片 URL。Log 目前不自動輪替或清除，需由執行環境管理磁碟空間。

## 9. Known Issues 與未驗證範圍

1. **未提交或 dirty 的建置不能視為純 Git 封存。** 若 ZIP 的 `BUILD_INFO.json` 顯示 `git_commit_id:null` 或 `working_tree_dirty:true`，須另保存工作樹內容；乾淨建置才可直接對應 Git Commit ID。
2. **未驗證 NAS 弱網與實際影片畫面。** 開發端只以本機短音訊與離屏 GUI 做 Smoke Test；不能宣稱 NAS 順播或所有格式相容。
3. **無法直接驗證喇叭是否有聲。** `playing`、音量、音訊 buffer 計數及裝置 ID 均非實際聲音量測。舊版「畫面仍播但後續影片都無聲」問題尚未重現；現版提供診斷事件與手動恢復，但是否有效須實測。
4. **音訊裝置切換無確認回傳。** libVLC 的裝置設定 API 忽略錯誤；`verified:false` 是設計上的明確限制。列舉出的空 ID「預設裝置」目前無法透過 `select_audio_device` 指定。
5. **緩衝量不可精確讀取。** `network_caching_ms` 是設定值；`last_buffering_percent` 不是可播放秒數。持續頻寬低於影片碼率時，增加快取不能保證不中斷。
6. **恢復為非同步且盡力還原。** `recover_audio` 的 `accepted` 不代表恢復完成；若新媒體無法進入 `playing` 或來源不能 seek，可能無法還原音量／位置。請以恢復事件及實際輸出判定。
7. **API 僅限可信本機。** 目前沒有認證、加密或跨機存取。發行包是需 Python/VLC 的 ZIP，尚非免安裝 exe。
8. **輸入速率欄位尚未校正。** `media_stats.input_bitrate_bytes_per_second` 直接轉出 libVLC 的 `f_input_bitrate`，目前未確認該值與實際 bytes/s 的比例；請勿用此欄位作定量頻寬判定。

## 10. Release Package 交付

交付檔位於 Application 的 `dist/`：`NASVideoPlayer-0.1.1.zip` 與 `NASVideoPlayer-0.1.1.zip.sha256`。ZIP 含正式程式、固定依賴、`run.ps1`、`VERSION`、`BUILD_INFO.json`、Changelog、本文件及 Test Control API 規格；**不含** `.venv`、Git 資料、Log、NAS 影片或 SystemTest 程式。

驗證 ZIP：

```powershell
Get-FileHash .\Application\dist\NASVideoPlayer-0.1.1.zip -Algorithm SHA256
Get-Content .\Application\dist\NASVideoPlayer-0.1.1.zip.sha256
```

兩者雜湊應相同。System Test Engineer 可複製這兩個檔案到獨立測試環境，解壓並依第 2 節啟動。交付時應同時核對 ZIP 內 `BUILD_INFO.json` 的 Commit ID、dirty 狀態與本文件末尾的建置識別。
