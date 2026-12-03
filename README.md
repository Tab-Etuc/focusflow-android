# FocusFlow Android

獨立實作的原生 Android 課程影片 AI 助教。功能規格、測試與驗收限制見 [REQUIREMENTS.md](REQUIREMENTS.md)，部署與運維見 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

## 架構

Kotlin / Jetpack Compose / Media3；FastAPI / SQLite / FTS5；獨立 FFmpeg / faster-whisper worker；可配置的 LLM 與 Embedding API。中文 BM25 + 向量 + RRF、課程權限隔離、真實來源時間戳、FAQ 快取、互動測驗、加密離線筆記。

## 本地執行

```bash
uv sync --locked --python 3.12 --extra worker --no-install-project
export FOCUSFLOW_AI_CONFIG=/path/to/private-model.env
.venv/bin/python -m backend.manage create-admin --email admin@example.com --name Admin
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

另一終端機以相同 AI 與資料設定執行：

```bash
.venv/bin/python -m backend.worker
```

模型設定應由使用者自行配置。LINE、YouTube OAuth、SMTP 需要專屬合法憑證。使用外部教材前須確認授權。

## Android

JDK 21、Android SDK 35，在 android/ 執行：
```bash
./gradlew :app:assembleDebug :app:lintDebug :app:assembleRelease
```
正式 APK 由獨立 release key 簽署，部署腳本可預先填入 HTTPS API 網址。公開安裝頁提供 APK 與 QR。

## 驗證（2026-12-03）

- 後端：46 項 pytest 通過，含真實 SQLite、HTTP、FFmpeg、媒體 Range、權限、問答、測驗及外部 adapter 隔離測試。
- AI：真實英文合成語音 Whisper→Embedding→LLM→引用、短影音腳本與測驗批改通過；固定合成 SQL 題庫 50/50 自動檢查，P50 1126 ms / P95 2724 ms。不是原手冊同題人工評分。
- Android 15 模擬器：6/6 真實 UI 整合測試；Debug / Release / Lint 通過。v0.2.0 Release APK 2,134,804 bytes，v2/v3 簽章通過。
- 正式 HTTPS：API、Worker、安裝頁、QR、APK、登入、課程指派、RAG 與 Range 實測通過。
- 待驗收：LINE、YouTube OAuth、SMTP 真實帳號；中文自然語音、完整 UI/NFR、實體外網手機；模型 token 串流與受保護教材的離線快取尚未實作。

憑證、私有資料庫、真實教材、簽章私鑰與建置產物不得提交至 Git。
