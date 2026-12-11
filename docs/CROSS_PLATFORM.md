# FocusFlow 共用前端

`web/src` 是唯一的 UI 原始碼，Vite 產出 `web/dist`，FastAPI 提供 `/app/`，Capacitor 將同一份產物包裝為 Android APK。電腦及手機共用帳號、資料、功能和後端，依螢幕寬度調整排版。

## 建置

Python 3.12、Node 22+、JDK 21、SDK 35。

```bash
uv sync --locked --python 3.12 --extra worker --no-install-project
cd web
npm ci
npm run android:sync
cd android
./gradlew :app:assembleDebug :app:lintDebug
```

Debug APK：`web/android/app/build/outputs/apk/debug/app-debug.apk`。

正式簽章及發布（首次建立專屬私鑰；已有私鑰時初始化腳本直接沿用）：

```bash
uv run --extra worker python -m scripts.init_shared_signing
uv run --extra worker python -m scripts.build_release --api-url https://YOUR-HOST:8443 --version 1.0.1
```

唯一正式 APK：`data/releases/focusflow.apk`；由 `FOCUSFLOW_RELEASE_APK` 配置下載入口 `/download.apk`。原先的 `/download-shared.apk` 網址永久轉址至同一成品。套件識別 `tw.focusflow.shared` 及已發布簽章保持一致，可直接更新已安裝的 React/Capacitor App。更早使用其他套件識別的 App 須另外安裝此 APK；課程和帳號等伺服器資料保留，裝置本機筆記不會自動移轉。

## 驗收

```bash
cd web
npx playwright install chromium
cd ..
uv run --extra worker pytest -q
uv run --extra worker python -m scripts.run_web_smoke
```

Playwright 啟動隔離 Uvicorn、SQLite 與 worker，使用實際 LLM/Embedding 和中文 TTS 驗證三角色。既有合成教學短片透過上傳及審核 API 建立；教師測試另生成新影片。測驗批改使用預先生成的合成驗收題目。

Android WebView 驗收使用專用啟動完成的模擬器：

```bash
export ANDROID_SERIAL=emulator-5556
uv run --extra worker python -m scripts.run_android_smoke
```

測試使用暫時 TLS CA 的 Debug APK、合成已索引影片、真實 HTTP/SQLite，驗證 Android Keystore、登入、離線教材下載和斷線後重開播放。GitHub CI 僅執行後端測試、共用前端建置、APK 編譯與 Lint；裝置測試由本機執行。暫時 CA 僅用於 Debug 測試，正式 APK 維持正常 HTTPS 信任鏈。

## 正式部署

- 網頁：https://codexpro-wsl.tail7c6bb5.ts.net:8443/app/
- APK：https://codexpro-wsl.tail7c6bb5.ts.net:8443/download.apk
- APK 私鑰：`~/.config/focusflow-shared-signing/`（安全備份，禁止提交 Git）。
- 示範課程「資料庫系統｜SQL JOIN 實作」，專用帳號資料保存在 `~/.config/focusflow/shared-demo-credentials.json`。
- 2026-12-11：Release / Lint 及 v2/v3 簽章成功，APK 3,049,120 bytes，SHA-256 `462c1f3c5d068ac9fce48981d91dbc7d6eb1552cbfb8babb1be28be41e255b2c`。公開 HTTPS 四個前端資產與 APK 逐檔相同，API/Worker 正常，匿名教材拒絕、Android CORS 及 QR 通過。
- 歷次整合驗收結果見 REQUIREMENTS.md。裝置語音、PiP、大型離線影片、LINE webhook、YouTube OAuth 與 SMTP 正式憑證串接仍須獨立實測。
