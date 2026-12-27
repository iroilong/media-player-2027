# 開發計畫

## 目標

建立 Windows 桌面影片播放器，讓 GUI 與 localhost JSON-RPC 共用實際播放控制層，支援 NAS 影片與可追蹤的音訊恢復。

## 步驟

1. 將原始檔、文件移至 `Application/`，建立 `SystemTest/` 獨立 Git Repository 與根目錄 multi-root 工作區。
2. 於 `Application/` 重新建立 `.venv`，確認原始程式、Python 與套件來源。
3. 以 `PySide6` 建立 GUI，定義與 GUI 無關的播放引擎介面。
4. 接上已安裝的 libVLC，提供媒體、音量、裝置、狀態與恢復操作。
5. 建立僅綁定 localhost 的 JSON-RPC 控制入口、事件查詢與 JSON Lines 紀錄。
6. 撰寫繁體中文 API 規格、引擎評估、版本及 Changelog，建立 Release Package。
7. 執行編譯與基本 Smoke Test；系統測試交由 System Test Engineer。

## 驗證與風險

- 檢查 GUI 與 API 走同一個控制層，API 不直接呼叫 libVLC。
- 以本機媒體做基本播放測試；NAS 弱網、音訊實際可聽性與裝置切換須由系統測試確認。
- libVLC 沒有可驗證實際有聲的 API，也不提供精確的已預讀秒數；相關欄位回傳 `null` 與原因。
- 若音訊失效，可用恢復操作重建 libVLC 實例並重載目前影片；原影片位置與播放狀態盡力還原。

## 復原

搬移前根目錄沒有 Git；遠端 Repository 也沒有 branch 或 commit。若需回復資料夾配置，先停止程式，保留 Application 與 SystemTest 的 `.git` 和未提交檔案備份，再逆向搬移；虛擬環境應在目標路徑重建，不直接搬移。
