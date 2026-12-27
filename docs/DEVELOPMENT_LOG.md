## 快速開始

- 最後更新：2026-12-27
- 目前狀態：Application 0.1.1 已有本機 commit；交付包建置識別校正中。
- 下一步行動：核對 ZIP 與目前 HEAD，另詢問 push；NAS／音訊系統測試由 Bruce 執行。
- 關鍵檔案：`main.py`、`videoplayer/`、`docs/SYSTEM_TEST_DELIVERY.md`、`release.ps1`。

## 時間軸

### 2026-12-27 — 首版架構決策

- 狀態：✅ 已確認（Confirmed）
- 背景／症狀：需要 NAS 影片播放、背景工作不阻塞 GUI，並讓 System Test Engineer 控制真實應用程式。
- 決策／發現／解法：選 PySide6 GUI、共用播放控制層與 libVLC 首版引擎；localhost JSON-RPC 為外部測試入口。保留引擎介面供 libmpv 評估或替換。
- 證據與結果：本機有 VLC 3.0.21；Qt QThread 與 python-vlc 官方 API 支援所需基礎能力。實際 NAS 與音訊恢復效果尚待測試。
- 長期影響：API 文件須明確區分可測狀態與無法由 libVLC 觀測的實際有聲、預讀秒數。

### 2026-12-27 — 資料夾與環境重整

- 狀態：✅ 已確認（Confirmed）
- 背景／症狀：Bruce 要求 Application 與 SystemTest 各有 Git Repository 與虛擬環境，主目錄不再作為 Git Repository。
- 決策／發現／解法：搬移前根目錄無 `.git`，remote 無 branch／commit；將程式與開發文件移至 Application，新建兩個空 Git Repository 與 VS Code multi-root 工作區。Application `.venv` 在新位置重建，原根目錄 `.venv` 已移除。
- 證據與結果：新虛擬環境可載入 Python 3.13.14、PySide6 6.12.1、python-vlc 3.0.21203、psutil 7.2.2 與 libVLC 3.0.21；搬移後原 `main.py` 曾執行成功。
- 長期影響：應用程式開發限制於 Application；SystemTest 僅由 Bruce 管理。

### 2026-12-27 — 音訊恢復時機修正

- 狀態：✅ 已確認（Confirmed）
- 背景／症狀：初版 Smoke Test 中，重建 libVLC 後立即設定音量會回傳失敗，導致 `recover_audio` 報錯。
- 決策／發現／解法：重建後先啟動媒體，待播放器進入 `playing` 再還原音量、靜音與裝置，記錄恢復事件。
- 證據與結果：3 秒無聲 WAV 實測可播放；修正後收到 `audio.recovery_started`、`audio.recovery_restarted`、`audio.recovery_seek_restored`、`audio.recovery_output_restored`。
- 長期影響：恢復 API 的 `accepted` 不代表喇叭已出聲，仍需系統測試確認。

### 2026-12-27 — 首版發行驗證

- 狀態：✅ 已確認（Confirmed）
- 背景／症狀：System Test Engineer 需要獨立可執行的發行包與正式 Test Control API 規格。
- 決策／發現／解法：提供版本化 ZIP、SHA-256、啟動腳本及 JSON-RPC 規格；ZIP 不包含虛擬環境、Log 或系統測試程式。
- 證據與結果：`compileall`、`pip check`、離屏 GUI／localhost API、無聲 WAV 播放與恢復、API 錯誤回應、ZIP 雜湊及解壓後入口檢查均通過。實際 NAS 影片與喇叭輸出未測。
- 長期影響：發行包是需 Python 3.13 x64 與 VLC 3.0.x x64 的 ZIP，未來若需獨立 exe，應另行處理打包與部署。

### 2026-12-27 — System Test 交付規格補齊

- 狀態：✅ 已確認（Confirmed）
- 背景／症狀：Bruce 要求單一正式交付文件，含版本／Commit ID、完整 API、狀態圖、Known Issues 與發行方式。
- 決策／發現／解法：新增 `docs/SYSTEM_TEST_DELIVERY.md`，版本升為 0.1.1；發行包加入文件與 `BUILD_INFO.json`。尚無 Git commit，誠實記錄 `git_commit_id:null`、dirty 工作樹。
- 證據與結果：18 個公開 Command 均出現在文件，JSON 範例可解析，0.1.1 `get_version` 正常；ZIP 內容與 SHA-256 已核對。
- 長期影響：取得 commit 核准後須重建 Release ZIP，使 `BUILD_INFO.json` 指向實際 Commit ID，並交付新雜湊。

### 2026-12-27 — 發行文件的 Commit ID 同步

- 狀態：✅ 已確認（Confirmed）
- 背景／症狀：首次 commit 後 `BUILD_INFO.json` 有正確 Commit ID，但 ZIP 內的靜態交付文件仍保留提交前的 N/A 敘述。
- 決策／發現／解法：原始碼文件不硬編碼自身 Commit ID；`release.ps1` 建置時把同一 Commit ID 與 dirty 狀態寫入 manifest，並附到 ZIP 內交付文件末尾。
- 證據與結果：待重建乾淨工作樹的 Release ZIP 後核對。
- 長期影響：發行包的文件與 manifest 可同時對應建置時 Git 狀態，避免來源文件中的自我參照雜湊過期。
