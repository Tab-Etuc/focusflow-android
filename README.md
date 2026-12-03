# FocusFlow Android

獨立實作的原生 Android 課程影片 AI 助教。功能規格、測試與驗收限制見 [REQUIREMENTS.md](REQUIREMENTS.md)。

## 架構

Kotlin / Jetpack Compose / Media3；FastAPI / SQLite / FTS5；獨立 FFmpeg / faster-whisper worker；可配置的 LLM 與 Embedding API。課程權限隔離、中文 BM25 + 向量 + RRF 檢索，以及來源時間戳與 FAQ 快取。

## 本地執行

在專案根目錄執行：

```bash
uv sync --python 3.12 --extra worker --no-install-project
export FOCUSFLOW_AI_CONFIG=../cmu_aitcm/.env
.venv/bin/python -m backend.manage create-admin --email admin@example.com --name Admin
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

另開終端機，使用相同設定啟動 worker：

```bash
export FOCUSFLOW_AI_CONFIG=../cmu_aitcm/.env
.venv/bin/python -m backend.worker
```

模型設定路徑為本地使用範例，部署時依環境設定。LINE、YouTube OAuth 與 SMTP 需獨立配置合法憑證。使用外部教材前須確認授權。

## Android

JDK 21、Android SDK 35；在 android/ 執行：

```bash
./gradlew :app:assembleDebug :app:lintDebug :app:assembleRelease
```

正式 APK 以獨立 release key 簽署，首次使用於登入頁設定 HTTPS API 網址。正式環境應以 HTTPS tunnel 或反向代理提供後端。

## 驗證（2026-12-03）

- 後端：40 項 pytest 全數通過，涵蓋真實 SQLite、HTTP、FFmpeg、媒體 Range、權限、問答及外部 adapter 的隔離測試。
- 自有 AI：真實 Embedding 4096 維與 LLM，合成教材問答、引用、拒答及快取 smoke 通過。
- Android 15 模擬器：3 項真實後端 UI 整合測試通過；Debug / Release 建置與 Lint 通過。
- R8 Release APK 約 2.1 MiB，v2/v3 簽章驗證及模擬器安裝、啟動成功。
- 23 項需求已有對應實作；仍需完成實際語音轉錄、LINE / YouTube / SMTP 外部服務驗收、完整 UI/NFR 與 50 題評測、公開 HTTPS 及實體手機驗收。

憑證、私有資料庫、真實教材、簽章私鑰與建置產物不得提交至 Git。
