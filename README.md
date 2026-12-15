# FocusFlow

課程影片 AI 助教，使用 React + TypeScript + Vite + Capacitor 共用網頁與 Android APK。FastAPI / SQLite / FTS5 後端，FFmpeg 與 faster-whisper worker，可配置 LLM、Embedding、TTS。

## 功能

三角色工作台、課程影片與逐字稿、中文 BM25 + 向量 + RRF、教材引用與時間戳跳轉、串流問答、FAQ 快取、LINE 助教、YouTube 教材匯入與不公開上傳、SMTP 密碼重設、測驗、加密離線教材及筆記、AI 教學短影音生成與審核發布。

**我的課程（學生）**：每門課程內整合課程教材、AI 互動教室、AI 互動實驗室及 AI 反轉教室。生成時依修課權限取得相關逐字稿；一般知識補充需自行確認。

**AI 互動教室**：預設 SQL JOIN 實驗可直接操作，老師與虛擬同學分幕講解；答錯後自動回到對應白板。任意主題可透過 LLM 生成三幕概念圖解與單選題（每人每日三次生成）。老師和同學使用與教學影片共用的 Edge 神經語音服務，須連外；可選擇關閉語音。範例及快速導覽不需 LLM 請求。「30 秒展示」可隨時停止或手動操作。

**AI 反轉教室**：以學生為老師，AI 依課程或選定影片出題，根據實際講解追問、提出假設情境與互動白板，3–5 輪或學生提前結束後提供正確性、完整度、清晰度與推理評量。支援文字及裝置語音辨識。評量僅供自我複習；對話依帳號、課程與版本隔離，最多保留七天有效期。

- [功能規格與驗收（23 項 FR／12 項 NFR）](REQUIREMENTS.md)
- [功能與原始碼對照、選用服務設定](docs/FEATURES.md)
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

私有憑證、資料庫、教材、簽章私鑰及建置產物禁止提交 Git。LINE、YouTube OAuth、SMTP 需配置合法服務憑證。

## 驗收

```bash
uv run --extra worker pytest -q
uv run --extra worker python -m scripts.run_web_smoke
uv run --extra worker python -m scripts.run_classroom_smoke
uv run --extra worker python -m scripts.run_android_smoke
```

瀏覽器測試使用隔離資料庫、真實 AI 端點及影片生成；Android 測試在專用 API 35 模擬器內驗證 WebView、HTTPS、Keystore 及離線資料。實際結果與限制見功能規格。
