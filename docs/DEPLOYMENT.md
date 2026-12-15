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
- LINE / YouTube / SMTP 為選用服務，使用獨立合法服務憑證。可於專案本機 .env、程序環境變數或服務帳號的 ~/.config/focusflow/integrations.env 配置；也可透過 FOCUSFLOW_INTEGRATIONS_CONFIG 指向私有設定檔。設定名稱、Webhook 與驗收流程見 [FEATURES.md](FEATURES.md)。未設定時保留核心功能並呈現明確未設定狀態。
- API 有全站請求大小及登入限流、課程權限、短效媒體授權及 SQLite 交易。
- 備份：`uv run --extra worker python -m scripts.backup_and_verify`，短暫停止本專案 API/Worker、SQLite 快照及媒體完整性檢查後重新啟動。
- 隔離還原：`uv run --extra worker python -m scripts.restore_drill --backup data/backups/<timestamp>`。
- 本次部署：2026-12-11，正式 HTTPS /app/、/download.apk、QR、匿名拒絕及 Android CORS 實測通過。新版 APK 3,036,832 bytes，正式 v2/v3 簽章、Web 資產逐檔一致。詳見 [CROSS_PLATFORM.md](CROSS_PLATFORM.md)。

## SkyLab 正式環境

SkyLab VM107 以專用的 `focusflow` 帳號執行 API、Worker 和 repository 專用的 GitHub Actions runner。API 監聽 `127.0.0.1:8766`。正式網址為 `https://tab-focusflow.skylab-tw.com`。SkyLab 的網址發布提供 HTTPS，並將請求轉發到 `192.168.60.5:80`。VM 上的 nginx 使用 `/etc/nginx/sites-available/focusflow-skylab`，將該主機名稱的請求轉發到本機 API。

- `~/app/current` 指向本次部署的程式、Web 資產和簽章 APK。SQLite 與教材集中在 `~/app/data/production`。
- 模型設定於 `~/.config/focusflow/model.env`，Android 簽章位於 `~/.config/focusflow-shared-signing/`。備份包含資料目錄和這兩份私人設定。
- `main` 的 CI 通過後，部署工作在標籤為 `skylab-focusflow` 的 runner 上建置、簽署並切換版本。切換後檢查 API、網頁、APK Range 和 Worker 狀態。若檢查失敗，服務回到前一版程式並沿用既有資料目錄。
- 完成公開入口切換後，使用正式網址驗證網頁、APK 下載和 Android 登入。舊環境上的資料寫入須於最終切換時停止，以免兩份 SQLite 資料各自更新。

- 登入頁的「Demo 試用」使用獨立的共用學生帳號，可操作一般學生功能。以正式服務帳號和資料目錄執行 `python -m backend.manage create-demo-student --course-id <已發布的示範課程 ID>` 建立帳號並加入指定課程。
