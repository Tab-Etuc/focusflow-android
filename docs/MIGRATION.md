# 新環境重建與遷移

## 取得原始碼

使用有權限的 GitHub 帳號登入私人 Repository。

```bash
git clone https://github.com/Tab-Etuc/focusflow-android.git
cd focusflow-android
git switch main
uv sync --locked --python 3.12 --extra worker --no-install-project
uv run --extra worker pytest -q
cd web
npm ci
npm run android:sync
cd android
./gradlew :app:assembleDebug :app:lintDebug
```

需要 Git、uv、Node 22+、JDK 21、Android SDK 35。Python 虛擬環境、SDK、快取、模型與建置目錄重新安裝或產生。第一次使用 faster-whisper 時下載語音模型。

## 私有資料與設定遷移

先停止本專案 API 與 Worker，複製完整資料及私人設定至安全備份位置，保留原檔案權限。

```bash
systemctl --user stop focusflow-android-api.service focusflow-android-worker.service
```

| 路徑 | 用途 |
| --- | --- |
| `data/production/` | SQLite、課程、媒體與所有執行資料 |
| `data/backups/` | 完整備份與隔離還原 |
| `~/.config/focusflow/` | 私人設定、示範帳號 |
| `~/.config/focusflow-shared-signing/` | 現行 APK 的簽章私鑰與口令 |
| 模型設定檔 | `FOCUSFLOW_AI_CONFIG` 所指私人模型設定 |

新機依原結構恢復資料及簽章私鑰，更新設定的實際路徑、模型端點及公開 HTTPS 網址，再執行 [部署指引](DEPLOYMENT.md)。新環境使用既有正式簽章，保留套件識別 `tw.focusflow.shared`，依 Android 規則提高 versionCode。現行建置腳本自動由三段 release version 計算 versionCode。

既有資料庫若仍使用舊版媒體資料結構，先停止 API/Worker，再執行 `uv run python -m scripts.migrate_local_media data/production/focusflow.db`。遷移自動建立私人備份並檢查資料列數與外鍵完整性；新資料庫直接使用現行 schema。

如為全新資料庫，參考 [config.example](config.example) 建立私人設定，再使用 `backend.manage create-admin`。

## 驗收

- 全套 pytest、Playwright、Android WebView smoke。
- 正式 /health、worker、模型、公開網頁及 APK。
- 驗證簽章一致、APK 與 Web 資產一致、真實授權教材 Range 及問答引用。
- 已有資料檢查帳號、課程、影片、逐字稿及歷史資料。

原機與新機避免同時對同一份可寫入的 SQLite 檔案提供服務。
