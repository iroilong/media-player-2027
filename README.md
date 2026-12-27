# NAS 影片播放器

目前版本：`0.1.1`。Windows 桌面程式，使用 PySide6 與系統已安裝的 VLC 3.x。GUI 與 Test Control API 共用同一個背景播放核心。

## 執行

先安裝 Python 3.13 x64 與 VLC 3.0.x x64。在 `Application/` 內執行：

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

可用 `--control-port 8765` 指定 localhost API 埠，以 `--network-caching-ms 5000` 指定 VLC 網路快取延遲。允許範圍為 0～120000 毫秒。每次啟動的 JSON Lines 記錄位於 `logs/`。

NAS 檔案可使用 UNC 路徑、映射磁碟路徑或 `smb://` URL；實際可用性仍受 NAS 權限、網路、格式與解碼硬體影響。快取只幫助吸收短暫掉速，無法補足長期低於影片碼率的頻寬。

## 文件

- [Test Control API Specification](docs/TEST_CONTROL_API.md)
- [System Test 交付文件](docs/SYSTEM_TEST_DELIVERY.md)
- [引擎評估](docs/ENGINE_EVALUATION.md)
- [Release Package 說明](docs/RELEASE.md)
- [Changelog](CHANGELOG.md)

## 發行與測試分工

`release.ps1` 產生含版本、API 規格、執行腳本及 SHA-256 的 ZIP 發行包。System Test Engineer 以發行包與 API 做獨立 Black-box Testing；本專案僅包含開發端基本驗證。
