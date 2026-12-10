# FocusFlow Android

獨立實作的原生 Android 課程影片 AI 助教。功能規格、測試與驗收限制見 [REQUIREMENTS.md](REQUIREMENTS.md)，部署與運維見 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)。

## 架構

Kotlin / Jetpack Compose / Media3；FastAPI / SQLite / FTS5；獨立 FFmpeg / faster-whisper worker；可配置的 LLM 與 Embedding API。中文 BM25 + 向量 + RRF、課程權限隔離、真實來源時間戳、FAQ 快取、互動測驗、加密離線筆記、真正模型串流及限時授權離線教材。

教學短影音支援自動中文配音、字幕、配樂及影片渲染，並整合教師審核與學生短影音牆。設定與 30 秒展示錄影方式見 [自動短影音](docs/VIDEO.md)。

## 網頁與 Android 共用版

React + Vite + Capacitor 共用同一套畫面，FastAPI 在 `/app/` 提供網頁；跨平台 APK 由 `web/android` 打包。建置與操作見 [跨平台前端](docs/CROSS_PLATFORM.md)。

## 新環境重建

完整 clone、依賴安裝、私有設定、正式資料與 APK 簽章遷移流程見 [新環境遷移指引](docs/MIGRATION.md)；[設定範例](docs/config.example) 隨 Git 取得。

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

## v0.3.0 驗證（2026-12-04）

- 後端：65 項 pytest 通過，含 SQLite、HTTP、FFmpeg、媒體 Range、權限、問答、測驗及外部 adapter 隔離測試。
- Android 15 模擬器：三角色共 13 個代表性情境分次通過；新測驗生成本輪曾遇 provider 503，改進錯誤處理後，以明確標記的預先生成合成測驗驗證作答及真實批改。Debug / Release / Lint 通過。
- Release APK：2,183,956 bytes，v2/v3 簽章通過；公開 HTTPS 安裝、登入、課程列表、QR、下載 SHA-256、匿名教材拒絕及服務健康檢查通過。
- AI：固定合成 SQL 題庫 50/50 自動檢查（先前非串流 P50 1126 ms / P95 2724 ms）；本輪真實 SSE 有 42 次草稿更新、斷線恢復通過，但首段 65.372 秒、完成 93.936 秒，模型延遲仍須觀察。
- 中文合成語音：19.667 秒影片處理 2.449 秒，CER 18.52%，word timestamps 最大起訖誤差 407 ms。
- 本地 HTTP：20 併發、500 次請求零錯誤，388.09 req/s，API P95 58.05–59.26 ms，RSS 84.25 MiB（不含模型或影音傳輸）。
- 離線教材：教師 opt-in、限時一小時、AES-GCM / Android Keystore、SHA-256、離線播放、帳號隔離與篡改拒絕；完整離線撤權最遲在租約到期生效。
- 備份及隔離實際還原：1.161 秒（小型合成示範資料）。

LINE、YouTube OAuth、SMTP 正式串接依需求延後。仍待自然真人中文語音、真實新測驗生成穩定性、實體手機外網及 TalkBack/字體縮放完整實測；原手冊 50 題同題人工評分亦尚未取得。

憑證、私有資料庫、真實教材、簽章私鑰與建置產物不得提交至 Git。
