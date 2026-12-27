# Changelog

## 0.1.1 — 2026-12-27

- 新增正式 System Test 交付文件，補齊 API 回傳欄位、狀態圖、已知限制與交付方式。
- Release ZIP 納入交付文件及 `BUILD_INFO.json`，記錄 Git Commit ID 與工作樹狀態。
- 播放器功能與 API 規格版本維持不變。

## 0.1.0 — 2026-12-27

- 建立 PySide6 Windows GUI 與 libVLC 播放核心。
- 建立 localhost JSON-RPC Test Control API、事件查詢及 JSON Lines 記錄。
- 提供音訊裝置選擇、音訊停滯疑似事件與手動重建音訊操作。
- 將應用程式移入獨立 `Application/` Git Repository 與虛擬環境。
- 提供版本化 Release Package 建置腳本與 API 規格。
