# 自動短影音與 30 秒展示影片

## 教學影片

教師在 AI 短影音核准腳本後，勾選 AI 揭露與語音服務同意，按「AI 自動生成影片」。Worker 原子領取工作，生成中文旁白、動態字幕、原創背景音樂、1080×1920 H.264/AAC MP4。成品直接進入教師審核，發布後在學生短影音牆播放。

- 中文：Edge TTS `zh-TW-HsiaoChenNeural`，可由 FOCUSFLOW_TTS_VOICE 調整。
- 渲染：Pillow + FFmpeg，30 fps，最多 90 秒；超長腳本須縮短並重新核准。
- 授權：僅傳送經教師同意的核准旁白至語音服務，媒體與帳號資料留在本機。
- 同版工作防重、失敗重試、課程更新後捨棄失效成品。
- 手動上傳 MP4 亦可本地預覽審核，YouTube 上傳需 OAuth。
- 使用具授權、可靠的語音服務進行正式大量生成。

```bash
uv sync --locked --python 3.12 --extra worker --no-install-project
```

Linux 安裝 Noto Sans CJK 字型，或設定 FOCUSFLOW_VIDEO_FONT 為已安裝的中文字型。生成主機須可連線至 TTS。

## 30 秒展示影片

以 Playwright 實際操作共用網頁/App 介面，錄製桌面版學習流程，再剪輯為 1920×1080 寬版影片，附中文旁白、字幕及原創背景音樂。使用隔離 SQLite、HTTP API、真實 LLM 問答與合成教材；教材測驗使用已生成的合成驗收題，互動教室使用預設 SQL 實驗。

| 時間 | 畫面 |
|---|---|
| 0–4 秒 | 課程影片、同步逐字稿與時間戳跳轉 |
| 4–9 秒 | AI 助教回答、教材引用與播放定位 |
| 9–12 秒 | 教材測驗及即時批改 |
| 12–15 秒 | AI 教學短影音 |
| 15–22 秒 | AI 互動教室與 JOIN 即時白板 |
| 22–30 秒 | 實際錯答、關鍵資料高亮、重新作答 |

互動教室內的「30 秒展示」仍為可獨立操作的課堂導覽；這份影片則整合原有功能與特色功能。

```bash
cd web
npm ci
npm run build
npx playwright install chromium
cd ..
uv run --extra worker python -m scripts.demo_video
```

產物：

- `data/releases/focusflow-demo-30s.mp4`：1920×1080、30 fps、30 秒。
- `data/releases/demo-web/`：真實瀏覽器分鏡錄影及截圖。
- `data/releases/focusflow-tutorial.mp4`：SQL LEFT JOIN 教學範例。

重用已驗收的錄影：`uv run --extra worker python -m scripts.demo_video --recordings data/releases/demo-web`。單獨生成教學影片：`uv run --extra worker python -m scripts.render_tutorial_sample`。

若自行指定分鏡，可執行 `python -m scripts.compose_demo <manifest.json>`，將真實錄影或截圖、標題、旁白與秒數組合為 30 秒影片。

影片、測試資料及錄影保留在 Git 忽略的 data 目錄。
