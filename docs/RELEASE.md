# Release Package

目前發行包格式：`dist/NASVideoPlayer-0.1.1.zip`，附 `dist/NASVideoPlayer-0.1.1.zip.sha256`。由 `release.ps1` 從 Application 原始檔與規格文件建立；不包含 `.venv`、Git 資料、測試程式、Log 或 NAS 影片。

## 包含內容

- `main.py`、`videoplayer/`：正式應用程式。
- `requirements.txt`：精確 Python 依賴版本。
- `run.ps1`：使用發行包目錄的 `.venv` 執行程式。
- `README.md`、`CHANGELOG.md`、`docs/TEST_CONTROL_API.md`、`docs/ENGINE_EVALUATION.md`：使用、版本與 API 規格。
- `VERSION`：發行版本。
- `BUILD_INFO.json`：版本、Git Commit ID 與建置時工作樹狀態；尚無 commit 時 ID 為 `null`。
- `docs/SYSTEM_TEST_DELIVERY.md`：正式 System Test 交付文件；打包時附上該 ZIP 的 Git Commit ID 與 dirty 狀態。

## 執行環境

Windows x64、Python 3.13 x64、VLC 3.0.x x64。先在解壓目錄建立 `.venv` 並用 `requirements.txt` 安裝相依套件，再執行 `run.ps1`。這是需已安裝 Python 與 VLC 的 ZIP 發行包，**不是獨立 exe**；若正式交付需免安裝執行檔，需另行評估打包與 VLC 授權、DLL 部署。

## 驗證建議

使用 `Get-FileHash -Algorithm SHA256` 比對 `.sha256`。再從發行包啟動應用程式，用 `get_version` 確認版本，並依 Test Control API Specification 做 Black-box Testing。NAS 播放、音訊可聽性及弱網表現由 System Test Engineer 執行與回報。
