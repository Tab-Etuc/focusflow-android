# 部署與操作

## 狀態

2026-12-03：獨立 API 與 Worker 已安裝為 systemd user services，API 僅聽 127.0.0.1:8766；Tailscale Funnel 使用獨立 HTTPS 8443。現有 CodexPro 連線保持原設定。公開安裝頁、QR、APK、健康檢查與授權 HTTP/RAG/Range 已從伺服器經 HTTPS 驗證。2026-12-04：v0.3.0 簽章 APK 2,183,956 bytes，SHA-256 4a015ca9173719bbaaef7fe8b7243c88ab2be86ce20b13b0ae4c7f5c897aba50；公開下載雜湊一致、Android 15 模擬器正式 APK HTTPS 登入及課程列表通過。尚無實體外網手機實測。

## 建置

```bash
uv sync --locked --python 3.12 --extra worker --no-install-project
.venv/bin/python -m pytest -q
```

依自己的 LLM 與 Embedding 設定執行：
```bash
.venv/bin/python -m scripts.install_services --public-url https://YOUR-HOST:8443 --ai-config /path/to/private-model.env
tailscale funnel --bg --https=8443 --yes http://127.0.0.1:8766
```
需事先配置 Tailnet Funnel 權限；啟用獨立 port 前先檢查現有 serve/funnel。正式部署不要使用測試憑證。使用者服務由 systemd 管理，主機須開機且具有效網路與模型連線。使用者可依主機權限設定 linger。

已存在專案簽章時，JDK 21 / SDK 35：
```bash
.venv/bin/python -m scripts.build_release --api-url https://YOUR-HOST:8443 --version 0.3.0
```
簽章檔位於 ~/.config/focusflow-signing/，私鑰與口令須保管及備份。腳本將 APK 原子寫入 data/releases/focusflow.apk，安裝頁直接提供 APK 與 QR。

初始空資料庫可執行 `scripts.bootstrap_demo`，建立三個隨機密碼示範帳號及一門合成課程；此腳本拒絕覆寫非空資料庫。示範帳號密碼存在 ~/.config/focusflow/demo-credentials.json（0600）。只把 student 示範帳號提供給受信任的驗收者，管理員與教師帳號須私下保管或更換密碼。

## 運維

```bash
systemctl --user status focusflow-android-api.service focusflow-android-worker.service
systemctl --user restart focusflow-android-api.service focusflow-android-worker.service
journalctl --user -u focusflow-android-api.service -u focusflow-android-worker.service
tailscale funnel status
```

- 停止公開服務：`tailscale funnel --https=8443 off`；僅停止此 port，不 reset 整台主機的其他服務。
- 私有設定：~/.config/focusflow/server.env；資料：data/production；APK：data/releases。
- 外部服務需使用獨立合法 LINE / YouTube / SMTP 帳號，憑證保留私有 env。未設定時相關功能會顯示服務尚未就緒。
- 正式 HTTPS 已加入全站 request size / 公開登入限流，Uvicorn concurrency 上限；教材只向有課程權限的帳號開放。
- 執行 `.venv/bin/python -m scripts.backup_and_verify`：短暫停止本專案 API/Worker、SQLite 快照、媒體 SHA-256、完整性與外鍵檢查，最後重啟並驗證健康狀態。備份位於 `data/backups/`，首次正式示範資料已驗證成功。獨立還原演練：執行 `.venv/bin/python -m scripts.restore_drill --backup data/backups/<timestamp>`，以隔離副本啟動 loopback HTTP，檢查三角色、既有問答與引用、逐字稿、Range 播放、未登入及未修課隔離。2026-12-04 既有示範備份實測還原與驗證 1.161 秒；原正式資料與服務保持運作。此時間適用目前小型示範資料。


## 2026-12-11 共用前端部署

React/Capacitor 共用前端已部署至原獨立 8443 HTTPS 入口，API/Worker active，原 CodexPro 入口維持原設定。網頁 `/app/` 與新 APK `/download-shared.apk` 的實際 HTTPS 下載通過。正式資料先備份並完成 SQLite 完整性檢查，保留既有帳號及課程。專屬 APK 簽章、建置指令、展示帳號私有檔案位置及實測限制見 [CROSS_PLATFORM.md](CROSS_PLATFORM.md)。
