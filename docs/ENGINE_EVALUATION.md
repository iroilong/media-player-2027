# 播放引擎評估

評估日期：2026-12-27。首版採 libVLC 3.0.21，保留 `PlaybackEngine` 介面，以便後續根據 System Test Engineer 的測試結果替換引擎。

| 評估面向 | libVLC / python-vlc | libmpv / python-mpv |
|---|---|---|
| Windows GUI 嵌入 | `MediaPlayer.set_hwnd()` 可指定 Windows 視窗控制代碼；本機已安裝 VLC 3.0.21。 | libmpv 可嵌入，但需另行部署 DLL 與輸出整合。 |
| NAS 與格式 | VLC 支援多種格式／串流協定；3.0.x 對一般 Windows UNC、映射磁碟與 SMB 路徑會選擇 `network-caching`。 | mpv 同樣支援廣泛格式；預讀與緩衝控制較明確。 |
| 弱網調整 | 可設定 `network-caching` 毫秒值；無可靠 API 取得精確可播放的剩餘秒數。 | 可設定 `cache`、`cache-secs`、`demuxer-max-bytes`、`cache-pause-initial`、`cache-pause-wait`，適合對照實測。 |
| 音訊診斷／恢復 | 可讀音量、靜音、裝置 ID、音軌及 media stats；無法確認實際可聽。首版提供重建 libVLC 實例的手動恢復。 | 也不能單靠播放器內部統計證明喇叭有聲；需要實機與音訊輸出測試。 |

**決策：** 先用本機已有的 libVLC 建立可測版本。它的 Windows 嵌入 API 與版本相容條件已確認，避免首版額外部署 libmpv DLL。是否足以處理實際 NAS 弱網及「畫面繼續、全程無聲」故障，仍需系統測試。若 libVLC 的緩衝或音訊恢復不達標，應用同一批影片、網路條件及音訊裝置對照 libmpv；不能僅憑功能表推定勝負。

參考來源：[python-vlc API](https://python-vlc.readthedocs.io/en/latest/api/vlc/MediaPlayer.html)、[python-vlc 版本說明](https://python-vlc.readthedocs.io/en/latest/)、[VLC 3.0.x 網路路徑判斷](https://github.com/videolan/vlc/blob/3.0.x/modules/access/file.c#L1493-L1504)、[VLC 3.0.x SMB2](https://github.com/videolan/vlc/blob/3.0.x/modules/access/smb2.c#L2814-L2819)、[Microsoft PathIsNetworkPathW](https://learn.microsoft.com/en-us/windows/win32/api/shlwapi/nf-shlwapi-pathisnetworkpathw)、[mpv 快取手冊](https://mpv.io/manual/stable/)、[python-mpv 專案說明](https://github.com/jaseg/python-mpv)。
