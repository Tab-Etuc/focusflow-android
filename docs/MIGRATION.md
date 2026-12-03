# 新環境重建與遷移

## 1. 從 GitHub 取得完整原始碼

此專案為私人 Repository，新電腦須先使用有權限的 GitHub 帳號登入（例如 `gh auth login` 並設定 Git 認證）。

```bash
git clone https://github.com/Tab-Etuc/focusflow-android.git
cd focusflow-android
git switch main
git pull --ff-only
```

原始碼、資料庫 schema、測試、評測結果、Gradle Wrapper、Python 鎖定依賴、部署及驗收腳本均隨 Git 取得。Python 虛擬環境、Android SDK、Gradle 快取、模型權重和建置目錄由工具重新安裝或產生。

## 2. 重建開發環境

以下指令適用 Linux / WSL Ubuntu。先安裝 Git、uv、JDK 21 和 Android SDK 35（含 build-tools 35.0.0、platform-tools）。Android SDK/JDK 路徑請使用新環境的實際安裝位置。

```bash
uv sync --locked --python 3.12 --extra worker --no-install-project
.venv/bin/python -m pytest -q
export JAVA_HOME=/usr/lib/jvm/java-21-openjdk-amd64
export ANDROID_HOME="$HOME/Android/Sdk"
(cd android && ./gradlew :app:assembleDebug :app:lintDebug --console=plain)
```

首次安裝會下載依賴。語音模型由 faster-whisper 首次使用時取得；CPU/GPU 設定可依新主機調整。

複製 [config.example](config.example) 到私人設定檔：

```bash
mkdir -p "$HOME/.config/focusflow"
install -m 600 docs/config.example "$HOME/.config/focusflow/local.env"
set -a
. "$HOME/.config/focusflow/local.env"
set +a
.venv/bin/python -m backend.manage create-admin --email admin@example.com --name Admin
.venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

另開終端機，載入同一私人設定後執行 `.venv/bin/python -m backend.worker`。首次使用管理指令需輸入新密碼；若恢復既有資料庫，沿用原帳號。開發時 API 可以在未設定模型的狀態啟動。要使用 AI，請在私人設定中依 backend/config.py 填入自己的 OpenAI-compatible LLM 與 Embedding 端點、模型名稱與憑證；亦可指定 FOCUSFLOW_AI_CONFIG 指向私人模型設定檔，該檔案的對應變數使用 AI_ 前綴。LINE、YouTube OAuth、SMTP 依需要另外配置。

## 3. 保留原機資料及正式 APK 更新資格

如需保留既有課程、帳號、問答、教材及同一 APK 的更新資格，在清除舊系統前，必須把下列資料轉移至自己控制且有存取保護的備份位置。這些資料由 Git 的忽略規則或私人設定目錄保護。

| 原機位置 | 用途 |
| --- | --- |
| `<repo>/data/production/` | 完整 SQLite 與所有教材等執行資料 |
| `<repo>/data/backups/` | 既有備份及還原演練來源 |
| `~/.config/focusflow/` | server.env、示範帳號資料及私人設定 |
| `~/.config/focusflow-signing/` | 正式 APK 簽章私鑰與口令 |
| 私人模型設定檔 | server.env 的 FOCUSFLOW_AI_CONFIG 所指檔案（原機配置位於另一個專案，須有使用授權） |

遷移資料前先停止本專案的 API 與 Worker：

```bash
systemctl --user stop focusflow-android-api.service focusflow-android-worker.service
```

待服務停止後複製整個 production 目錄和上述私有設定目錄至安全備份，避免只複製 SQLite 主檔而遺漏 WAL 或媒體。保留原始檔案權限、簽章及口令；不要將私有備份放入 Git。若舊機仍需服務，完成一致性複製後可重新啟動原服務。

新機把 production 資料放回新 repo 的 data/production，私人目錄放回自己的 home。確認私人模型設定檔中的端點仍可連線，並更新路徑。使用 [部署指引](DEPLOYMENT.md) 中的 install_services 指令重建 systemd units；它會依新的 repo 路徑更新部署設定。先確認新機 Tailscale Funnel 權限與 8443 port，再部署。新主機的 HTTPS 網址可能改變，使用原簽章重新建置 APK 或在 App 內變更伺服器網址。

已有 v0.3.0 簽章 APK 可由私人 GitHub Release 取得：

```bash
mkdir -p data/releases
gh release download v0.3.0 --repo Tab-Etuc/focusflow-android --pattern focusflow.apk --dir data/releases
sha256sum data/releases/focusflow.apk
```

v0.3.0 預期 SHA-256：

`4a015ca9173719bbaaef7fe8b7243c88ab2be86ce20b13b0ae4c7f5c897aba50`

原 APK 預設連線至原主機。要發布新環境的更新版本，請保留原 release.jks 及 passphrase，並使用新的 HTTPS 網址重新簽章建置；發布新版前同步提高 Android versionCode/versionName。若遺失原簽章金鑰，已安裝的 App 無法直接接受不同簽章的更新。

## 4. 驗收

- 全套 pytest、Android Debug/Lint。
- 確認 API /health、Worker、授權媒體播放、模型端點與公開安裝頁。
- 如恢復既有資料，檢查帳號、課程、影片、逐字稿、歷史答案與引用；可以使用 restore_drill 對示範備份執行隔離演練。
- 確認新 APK 的簽章與舊版一致，並從實體裝置驗證公開 HTTPS。

原機與新機勿同時對同一份可寫入的 SQLite 檔案提供服務。
