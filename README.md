# FocusFlow

課程影片 AI 助教，使用 React + TypeScript + Vite + Capacitor 共用網頁與 Android APK。FastAPI / SQLite / FTS5 後端，FFmpeg 與 faster-whisper worker，可配置 LLM、Embedding、TTS。

## 功能

三角色工作台、課程影片與逐字稿、中文 BM25 + 向量 + RRF、教材引用與時間戳跳轉、串流問答、FAQ 快取、測驗、加密離線教材及筆記、AI 教學短影音生成與審核發布。

**AI 互動教室（學生）**：預設 SQL JOIN 實驗可直接操作，老師與虛擬同學分幕講解；答錯後自動回到對應白板。任意主題可透過既有 LLM 生成三幕概念圖解與單選題（每人每日三次生成）。語音使用裝置提供的 Web Speech API；自由主題為生成式教材，需自行確認內容。範例及快速導覽不需模型請求。「30 秒展示」會自動呈現老師講解、同學提問、JOIN 切換、模擬錯答補救及再次答對；可隨時停止或手動操作。

- [功能規格與驗收](REQUIREMENTS.md)
- [前端與 APK 建置](docs/CROSS_PLATFORM.md)
- [部署與操作](docs/DEPLOYMENT.md)
- [新環境遷移](docs/MIGRATION.md)
- [自動短影音與 30 秒 Demo](docs/VIDEO.md)

## 本機開發

需要 Python 3.12、uv、Node 22+；APK 另需 JDK 21、Android SDK 35。

```bash
uv sync --locked --python 3.12 --extra worker --no-install-project
cd web
npm ci
npm run build
cd ..
export FOCUSFLOW_AI_CONFIG=/path/to/private-model.env
uv run python -m backend.manage create-admin --email admin@example.com --name Admin
uv run python -m uvicorn backend.main:app --host 127.0.0.1 --port 8766
```

另一個終端機以相同資料目錄與模型設定執行 `uv run --extra worker python -m backend.worker`。

- 網頁：`http://127.0.0.1:8766/app/`
- APK：`web/android` 由 Capacitor 包裝 `web/dist`
- 正式部署：同一 HTTPS 網址下的 `/app/` 與 `/download.apk`

私有憑證、資料庫、教材、簽章私鑰及建置產物禁止提交 Git。

## 驗收

```bash
uv run --extra worker pytest -q
uv run --extra worker python -m scripts.run_web_smoke
uv run --extra worker python -m scripts.run_classroom_smoke
uv run --extra worker python -m scripts.run_android_smoke
```

瀏覽器測試使用隔離資料庫、真實 AI 端點及影片生成；Android 測試在專用 API 35 模擬器內驗證 WebView、HTTPS、Keystore 及離線資料。實際結果與限制見功能規格。
