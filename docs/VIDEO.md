# 自動短影音與 30 秒展示影片

## 教學影片

原本的課程短影音腳本核准後，教師可在「短影音成品」選擇腳本，勾選 AI 揭露與語音服務同意，按下「AI 自動生成影片」。後端回傳工作 ID，既有 worker 逐件執行；生成進度可在 App 查看。成功的 MP4 直接成為待審核的本地成品，教師預覽、發布後由既有授權媒體端點提供學生播放。

- 中文：Edge TTS `zh-TW-HsiaoChenNeural`，可用 `FOCUSFLOW_TTS_VOICE` 調整。
- 渲染：Pillow 排版、FFmpeg 動態鏡頭及轉場；1080 × 1920、30 fps、H.264 / AAC。
- 音訊：按照實際配音長度安排分鏡與字幕，合成原創背景音樂。
- 授權：使用者同意後僅傳送已核准的旁白至外部語音服務；教材、引用、帳號及學生資料不傳送。
- 生成工作由 SQLite 原子領取，重複送出同版本不重複生成；失敗可重新送出，課程修訂時捨棄舊結果。
- 輸出預設最長 90 秒，超出長度的腳本須重新縮短並核准。既有手動 MP4 及 YouTube 流程保留。
- Edge TTS 仰賴外部語音服務，可能受連線、服務變動或使用政策影響；大量正式使用前應評估具有服務承諾的授權語音端點。

## 安裝及部署

```bash
uv sync --locked --python 3.12 --extra worker --no-install-project
```

Linux 安裝 Noto Sans CJK 字型（例如 Debian / Ubuntu 的 `fonts-noto-cjk`），或將官方 Noto Sans CJK TC OTF 安裝到 `~/.local/share/fonts/NotoSansCJKtc-Regular.otf`。亦可設定 `FOCUSFLOW_VIDEO_FONT` 為已安裝的中文字型路徑。生成主機必須能連線至語音服務。重新啟動 FocusFlow API 與 worker 後，SQLite 會建立短影音工作表。現有資料保留。

## 自動錄製 30 秒橫式展示

先啟動專用 Android 模擬器 `FocusFlow_UI`（建議啟用 KVM 或主機虛擬化加速）。以下流程建立隔離測試資料庫、啟動真實 HTTP API、安裝測試 APK、執行 Android 自動操作及錄影，再合成旁白、原創配樂與字幕。

```bash
export ANDROID_HOME="$HOME/Android/Sdk"
export ANDROID_SERIAL=emulator-5556
uv run --extra worker python -m scripts.demo_video
```

產物：
- `data/releases/focusflow-demo-30s.mp4`：1920 × 1080，精確 30 秒，實際 App 錄影。
- `data/releases/focusflow-tutorial.mp4`：SQL LEFT JOIN 教學範例。
- `data/releases/demo-recordings/`：五段原始 Android 錄影。

已有五段驗證過的錄影時，可使用 `python -m scripts.demo_video --recordings data/releases/demo-recordings` 重新剪輯。如果無硬體加速而原始錄影掉幀，可加 `--stills`，實際執行同一套操作，使用每個場景前後的真實 Android 截圖進行剪輯（而非連續錄影）。單獨生成教學影片：`uv run --extra worker python -m scripts.render_tutorial_sample`。

若已手動確認畫面品質，可使用 `python -m scripts.compose_demo data/releases/verified-demo.json`，從標題、旁白、實際錄影或截圖與秒數的 JSON 分鏡重新生成 30 秒影片。

媒體和測試資料保留在忽略的 data 目錄，不提交 Git。展示錄影一律使用隔離的合成課程及示範帳號。
