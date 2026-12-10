# FocusFlow 跨平台前端

網頁與新的 Android APK 使用同一份 `web/src` React + TypeScript 介面；Vite 產出 `web/dist`，FastAPI 直接提供 `/app/`，Capacitor 將同一份產物打包到 APK。畫面依螢幕寬度調整版面，功能、帳號、課程、資料庫與 AI API 共用。

## 本機上台展示

在專案根目錄（已配置現有 LLM 與 Embedding）：

```bash
uv sync --locked --python 3.12 --extra worker --no-install-project
cd web
npm ci
npm run build
cd ..
FOCUSFLOW_DATA_DIR=./data/production uv run --extra worker python -m uvicorn backend.main:app --host 127.0.0.1 --port 8766 --no-access-log
```

另開終端機啟動同資料目錄的 worker：

```bash
FOCUSFLOW_DATA_DIR=./data/production uv run --extra worker python -m backend.worker
```

電腦瀏覽器開啟 `http://127.0.0.1:8766/app/`，使用既有 FocusFlow 帳號登入。兩個服務應使用相同資料目錄和模型設定；已有 API/Worker 時只需建置 web 並重新啟動服務。

## APK

JDK 21、Android SDK 35、Node 22+、更新過的 Android System WebView：

```bash
cd web
npm ci
npm run android:sync
cd android
./gradlew :app:assembleDebug
```

APK：`web/android/app/build/outputs/apk/debug/app-debug.apk`。可用 `VITE_API_BASE=https://YOUR-HOST:8443 npm run android:sync` 設定預設伺服器；手機端亦可在登入頁填入合法 HTTPS 伺服器位址。

正式簽章及下載頁（使用跨平台 APK 專屬私鑰）：

```bash
uv run --extra worker python -m scripts.init_shared_signing
uv run --extra worker python -m scripts.build_release --shared --api-url https://YOUR-HOST:8443 --version 1.0.0
```

將 `FOCUSFLOW_SHARED_APK` 指向 `data/releases/focusflow-shared.apk`，在正式 API 上提供 `/download-shared.apk`。保留原 `/download.apk` 供既有原生使用者。

## 功能與安全

- 新共用介面：三角色登入與工作台、學生課程、Range 影片、同步逐字稿、串流 AI 問答與引用跳轉、測驗批改、短影音牆；教師課程設定、修課指派、分段教材上傳、生成腳本審核、中文影片生成與成品審核；管理員帳號建立、搜尋、啟停及共用通知、基本個人資料。
- 媒體使用有時效的路徑專用授權，不把登入 token 放入影片網址；每次 Range 仍檢查原有課程權限。登出會撤銷媒體授權。部署時停用 API access log，避免記錄媒體暫時授權。
- Android 使用 Capacitor 固定的 HTTPS 本地 origin；API 僅允許該跨來源請求，仍要求既有 Bearer 驗證。共用版將 session 加密儲存，重開可恢復登入；登出及帳號切換清除離線教材授權。
- 共用版已加入加密離線教材與筆記、LINE 綁定、邀請碼啟用、帳號重設、個資頭像與安全設定、問題回報、教師批次/教材/課程管理、腳本歷史與修改、成品上傳、管理員帳號編輯與公告。Android 橋接 Keystore、裝置時間驗證、語音辨識及 PiP；瀏覽器使用 Web Crypto、IndexedDB 與 Service Worker。原有 Jetpack Compose APK 保留為遷移過渡，跨平台套件名 `tw.focusflow.shared` 可並存。

## 驗收

```bash
cd web
npm ci
npm run build
npx playwright install chromium
cd ..
uv run --extra worker pytest -q
uv run --extra worker python -m scripts.run_web_smoke
```

Playwright 啟動真實隔離 Uvicorn 與 SQLite/worker，使用合成教材、實際 LLM/Embedding 和中文 TTS，驗證桌面學生、教師生成發布及手機寬度的管理員介面。測驗題為明確標記的預先生成合成驗收資料。Android APK 編譯與共用資產比對可在沒有裝置時完成；實際 WebView 操作仍需可用的 Android 真機或具硬體加速的模擬器。


## 2026-12-11 正式部署與驗收

- 網頁：https://codexpro-wsl.tail7c6bb5.ts.net:8443/app/
- 跨平台 APK：https://codexpro-wsl.tail7c6bb5.ts.net:8443/download-shared.apk
- 獨立簽章私鑰：`~/.config/focusflow-shared-signing/`，保留以供後續 APK 更新。既有原生 APK 私鑰不變。
- 示範課程「資料庫系統｜SQL JOIN 實作」及教師、學生專用帳號由 `scripts.prepare_shared_demo` 建立；登入資料保存在 `~/.config/focusflow/shared-demo-credentials.json`（勿提交 Git 或公開）。
- 71 項後端測試通過；最終 Playwright 6/6 通過，包含真實模型問答、引用、中文教學影片生成/審核/發布、離線重開與播放、筆記、LINE 綁定碼、回報、名單匯入、邀請與管理員公告。測驗批改使用已生成的驗收題目。
- Release / Lint 成功、v2/v3 簽章成功、3,049,176 bytes；公開下載與本機 APK 雜湊一致，APK 內全部四個 Web 產物逐檔相同。npm audit 0 vulnerabilities。正式 HTTPS 登入、教材 Range、問答與短影音流程均通過；匿名課程 401、APK CORS 正常。
- 尚待新版 Android 裝置執行、語音/PiP、較大離線影片實測；目前 WSL 無 KVM，軟體模擬器資源不足。瀏覽器離線加密快取已以實際小型影片通過，播放需重組解密 Blob，不能視為 DRM。LINE webhook、YouTube OAuth、SMTP 正式串接仍需合法憑證。既有原生 APK 暫保留。
