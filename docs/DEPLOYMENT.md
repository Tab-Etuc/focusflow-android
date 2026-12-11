# 部署與操作

FocusFlow 由獨立 API 與 Worker systemd user services 提供服務，API 僅聽 127.0.0.1:8766。Tailscale Funnel 使用獨立 HTTPS 8443。網頁與 APK 均使用同一套 React/Capacitor 介面。

## 建置與部署

```bash
uv sync --locked --python 3.12 --extra worker --no-install-project
uv run --extra worker pytest -q
uv run --extra worker python -m scripts.init_shared_signing
uv run --extra worker python -m scripts.build_release --api-url https://YOUR-HOST:8443 --version 1.0.1
uv run --extra worker python -m scripts.install_services --public-url https://YOUR-HOST:8443 --ai-config /path/to/private-model.env
tailscale funnel --bg --https=8443 --yes http://127.0.0.1:8766
```

建置需要 Node 22+、JDK 21、Android SDK 35。建置腳本逐檔驗證 Web 資產與 APK 內容，完成簽章後原子發布至 `data/releases/focusflow.apk`。簽章私鑰與口令位於 `~/.config/focusflow-shared-signing/`，須安全備份並沿用。

需事先確認 Tailnet Funnel 權限與既有 serve/funnel 設定；使用獨立 port 避免影響其他服務。正式服務保持正常 HTTPS 信任鏈。使用者可依主機權限設定 linger。

初始空資料庫可執行 `scripts.bootstrap_demo`；既有資料庫可執行 `scripts.prepare_shared_demo` 建立隔離的示範課程及帳號。帳號密碼由私人設定檔保存，不提交 Git。

## 運維

```bash
systemctl --user status focusflow-android-api.service focusflow-android-worker.service
systemctl --user restart focusflow-android-api.service focusflow-android-worker.service
journalctl --user -u focusflow-android-api.service -u focusflow-android-worker.service
tailscale funnel status
```

- 停止公開服務：`tailscale funnel --https=8443 off`，只停止此 port。
- 私有設定：`~/.config/focusflow/server.env`；資料：`data/production`；APK：`data/releases/focusflow.apk`。
- LINE / YouTube / SMTP 使用獨立合法服務憑證，保留於私有 env。
- API 有全站請求大小及登入限流、課程權限、短效媒體授權及 SQLite 交易。
- 備份：`uv run --extra worker python -m scripts.backup_and_verify`，短暫停止本專案 API/Worker、SQLite 快照及媒體完整性檢查後重新啟動。
- 隔離還原：`uv run --extra worker python -m scripts.restore_drill --backup data/backups/<timestamp>`。
- 本次部署：2026-12-11，正式 HTTPS /app/、/download.apk、QR、匿名拒絕及 Android CORS 實測通過。新版 APK 3,049,120 bytes，正式 v2/v3 簽章、Web 資產逐檔一致。詳見 [CROSS_PLATFORM.md](CROSS_PLATFORM.md)。
