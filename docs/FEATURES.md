# 功能追溯與選用服務

依據《FocusFlow AI 系統手冊》第 5 章（FR-01～FR-23、NFR-01～NFR-12）。React 網頁與 Capacitor Android 共用功能；FastAPI、SQLite、FFmpeg／Whisper 與模型服務構成實際後端。以下列出實作入口；完整驗收與歷史測試結果以 [REQUIREMENTS.md](../REQUIREMENTS.md) 為準。

## 功能追溯

| 需求 | 實作內容 | 後端模組 | 前端入口 |
|---|---|---|---|
| FR-01 | 學生註冊、輸入驗證、唯一 Email、密碼雜湊 | auth.py | main.tsx |
| FR-02 | 角色登入、失敗鎖定、Session | session.py | main.tsx |
| FR-03 | 個人資料、頭像、密碼重設與 SMTP 驗證碼 | profile.py、mail.py | account.tsx |
| FR-04 | 三角色入口、登入恢復、登出、RBAC | auth.py、session.py | main.tsx |
| FR-05 | 課程 CRUD、草稿／發布／封存 | courses.py | teacher.tsx |
| FR-06 | 修課指派、撤銷、CSV 匯入、一次性帳號啟用 | enrollment.py、schema.sql | teacher_extra.tsx |
| FR-07 | 有效修課與課程發布雙重授權 | courses.py、videos.py、qa.py、line.py、short_assets.py | student.tsx |
| FR-08 | 本機分段上傳、YouTube URL 匯入、選用不公開自動上傳 | videos.py、lecture_youtube.py、youtube.py、worker.py | teacher.tsx、teacher_extra.tsx |
| FR-09 | 多支影片、批次歷史與部分失敗 | videos.py、video_manage.py | teacher_extra.tsx |
| FR-10 | 影片佇列、重試、轉錄、切片、向量、通知 | processing.py、worker.py | teacher.tsx、teacher_extra.tsx |
| FR-11 | 掛載、解除掛載、刪除、快取與自有 YouTube 清理 | video_manage.py、schema.sql、short_assets.py | teacher_extra.tsx |
| FR-12 | 本機影片觀看區間與 80% 進度、逐字稿同步；YouTube 嵌入與時間碼跳轉 | progress.py、videos.py | media.tsx、student.tsx |
| FR-13 | 多輪問答、歷史、串流、重試及 Web／LINE 共用額度 | qa.py、answer_stream.py、line.py | student.tsx |
| FR-14 | 檢索證據、引用及跨影片時間碼跳轉 | retrieval.py、qa.py、line.py | student.tsx、main.tsx |
| FR-15 | 越權、拒答、額度與外部服務錯誤；一般知識補充明確標示 | qa.py、retrieval.py、line.py | student.tsx |
| FR-16 | FAQ 精確／語意快取與版本失效 | qa.py、schema.sql | teacher.tsx |
| FR-17 | 一次性 LINE 綁定碼、QR Code、驗簽、課程選擇、改綁／解綁、問答 | line.py、schema.sql | account.tsx、student.tsx |
| FR-18 | 通知、未讀數、已讀、公告及深層連結 | notifications.py | main.tsx、account.tsx |
| FR-19 | 三角色儀表板、帳號維運、統計與服務狀態 | admin.py | main.tsx |
| FR-20 | 短影音牆、課程授權、游標分頁、本機／YouTube 播放 | short_assets.py | student.tsx、media.tsx |
| FR-21 | 提問選題、凍結引用、腳本版本生成與審核 | short_scripts.py | teacher.tsx |
| FR-22 | 成品上傳／AI 渲染、預覽、核准／退回、YouTube 隱私清理 | short_assets.py、short_render_jobs.py、short_render.py、youtube.py | teacher.tsx |
| FR-23 | 問題回報、私有附件、管理員狀態處理 | reports.py、images.py | account.tsx |

其他功能：AI 互動教室、SQL 互動實驗、AI 反轉教室、AI 測驗、離線加密教材及筆記、教學短影音自動配音／字幕／渲染、30 秒展示頁。

架構差異：使用 SQLite 交易與 FTS5 + 向量混合檢索取代原手冊的 MongoDB 技術選型；CSV 新帳號使用一次性邀請碼。影片處理在同一受控資料庫的 worker 執行，不依賴對外回報 API。一般知識補充會明確標記無教材引用。YouTube 匯入可由教師提供字幕，或在確認取得授權後啟用下載處理；本機原始影片維持授權播放，YouTube 發布提供不公開影片連結。YouTube IFrame API 與本機播放器均支援時間碼跳轉、逐字稿同步與播放區間累計；上傳到 YouTube 的本機影片仍保留授權本機播放備援。

## 外部服務設定

各服務為選用整合，未設定時提供明確未設定／待配置狀態。本機可使用專案根目錄的私人 `.env`，正式服務可使用執行帳號的 `~/.config/focusflow/integrations.env`。亦可透過 `FOCUSFLOW_INTEGRATIONS_CONFIG` 指定私人檔案；程序環境變數優先。請將下列變數名稱填入私人設定檔，使用各服務核發的值；缺少憑證即停用對應服務。不要將私人設定檔提交 Git。

| 服務 | 環境變數 | 說明 |
|---|---|---|
| LINE | `LINE_CHANNEL_SECRET` | Messaging API channel secret，HMAC 驗簽 |
| LINE | `LINE_CHANNEL_ACCESS_TOKEN` | Channel access token，發送 Bot 回覆 |
| LINE | `LINE_BOT_ID` | 官方帳號基本 ID（含 @），產生綁定連結與 QR |
| LINE 深層連結 | `FOCUSFLOW_PUBLIC_BASE_URL` | 系統公開 HTTPS origin，LINE 來源可連回授權課程及時間碼 |
| YouTube | `YOUTUBE_CLIENT_ID`、`YOUTUBE_CLIENT_SECRET`、`YOUTUBE_REFRESH_TOKEN` | OAuth 憑證；上傳及隱私更新需有對應頻道授權 |
| YouTube | `FOCUSFLOW_ALLOW_YOUTUBE_DOWNLOAD` | 預設 0；確認教材取得下載授權後才設定 1 |
| SMTP | `FOCUSFLOW_SMTP_HOST`、`FOCUSFLOW_SMTP_PORT` | 郵件主機與連接埠，預設 587 |
| SMTP | `FOCUSFLOW_SMTP_USER`、`FOCUSFLOW_SMTP_PASSWORD`、`FOCUSFLOW_SMTP_FROM` | 寄件帳號、憑證及寄件地址 |
| SMTP | `FOCUSFLOW_RESET_HMAC` | 密碼重設碼的伺服器 HMAC 金鑰，至少 32 字元 |

LINE：在 LINE Developers 啟用 webhook，網址為系統公開 HTTPS origin 加上 `/line/webhook`。學生登入後在 LINE 助教或單門課程頁產生綁定碼，透過 QR 或傳送綁定訊息完成帳號綁定。切換課程後即可與 Web 共用問答、引用及額度。共用 Demo 帳號禁止綁定個人 LINE。

YouTube：在教師新增單支或批次本機影片時，明確選擇是否於索引完成後自動上傳不公開影片；選擇後由 worker 排隊執行，未配置 OAuth 時保留待處理。亦可於已完成的教材管理頁手動上傳，或從課程短影音成品審核頁上傳。刪除自有影片及退回外部成品會排程轉私人；保留本機上傳與審核流程。

SMTP：啟用 TLS 郵件服務，登入頁「忘記密碼」會產生 6 位驗證碼、10 分鐘有效、錯誤次數上限 5 次，成功後撤銷既有 Session。

## 原版 GitHub 功能差異補強（2026-12-15）

對照 Hao-weii/focusflow 原版的 2026-10-13 手冊版本與 2026-12-02 主分支，以獨立實作補齊差異。

| 功能 | 實作位置 |
|---|---|
| YouTube IFrame 觀看進度、逐字稿同步、自動上傳後切換播放來源與本機備援 | web/src/youtube_media.tsx、media.tsx、student.tsx、backend/videos.py |
| FAQ 命中統計、熱門問題、引用片段與課程學習分析 | backend/feature_parity.py、qa.py、web/src/feature_parity.tsx |
| 教師維護延伸資源、學生依問題關鍵字推薦 | backend/feature_parity.py |
| 管理員獨立入口、全站影片搜尋與刪除、事件與模型用量統計 | backend/web_support.py、feature_parity.py、ai.py |
| LINE Login PKCE、一次性狀態與回呼驗證、綁定圖文選單工作 | backend/line_login.py、line.py |
| 短影音縮圖卡片、直式播放器、下架與重發、外部隱私清理 | backend/short_lifecycle.py、short_assets.py、web/src/student.tsx |
| 短影音背景生成、取消、逐幕改稿／AI 重寫、連貫檢查與版本 | backend/short_studio.py、web/src/short_studio.tsx |
| 原片時間碼剪輯、保留原音、字幕與 9:16 直式成品、教材授權撤回 | backend/recut.py、media_consent.py、short_render_jobs.py |
| 逐字稿術語正規化與 15 分鐘轉錄 checkpoint；Parent–Child 向量檢索 | backend/transcript_checkpoint.py、hierarchy.py、retrieval.py、processing.py |
| 選用影像與音訊 Embedding、索引與課程內語意搜尋 | backend/multimodal.py、web/src/feature_parity.tsx |
| 外部服務狀態、模型連線檢查、費率估算與 YouTube 任務復原 | backend/feature_parity.py、web/src/feature_parity.tsx |

### 新增選用環境設定

所有金鑰保持空值或未設定；使用私有環境檔，更新後重啟 API 與 Worker。管理後台僅顯示配置狀態與連線檢查，不提供透過網頁寫入正式金鑰。

- LINE Login：LINE_LOGIN_CHANNEL_ID、LINE_LOGIN_CHANNEL_SECRET、LINE_LOGIN_REDIRECT_URI（公開 HTTPS 網址加上 /app/?line_callback=1）。LINE Login 與 Messaging channel 應屬於相同 provider。Web 可進行 OAuth；Android 保留原一次性綁定碼。LINE_BOUND_RICH_MENU_ID 可填入已建立的 Rich Menu ID。
- 多模態：GEMINI_MULTIMODAL_API_KEY、GEMINI_MULTIMODAL_MODEL。未配置時停用索引及搜尋，明確呈現「API 尚未配置」。由教師同意後，每部影片至多取樣 12 個片段，每個片段最多 15 秒；影像與音訊搜尋結果獨立顯示，不冒充文字問答證據。教師可取消並移除本機索引；已送交外部服務的資料須依該服務的資料處理政策管理。
- 選用費率：FOCUSFLOW_LLM_INPUT_USD_PER_MILLION、FOCUSFLOW_LLM_OUTPUT_USD_PER_MILLION、FOCUSFLOW_EMBEDDING_INPUT_USD_PER_MILLION。僅依模型服務實際回傳的用量估算；沒有費率或用量資料時顯示未設定，非帳單金額。
- 階層檢索：FOCUSFLOW_HIERARCHICAL_RETRIEVAL 預設 1，使用相鄰三個葉片段向量的正規化平均作為 Parent，與既有文字檢索融合，引用仍為實際葉片段。
- YouTube 不確定上傳狀態保留待人工確認；管理端可以檢查已有 ID、重排隱私清理，避免因盲目重傳而產生重複影片。

外部服務完整端到端驗收需配置合法憑證；測試 adapter 僅驗證業務流程與錯誤處理。原片剪輯使用已取得授權且本機可讀取的來源影片，字幕依來源時間區間編排。

## 驗收方式

- 後端：`uv run --no-sync pytest -q`。LINE 簽章、綁定、共用額度、撤銷及重送，YouTube 上傳狀態、審核與隱私清理，SMTP 驗證碼及 Session 撤銷皆可透過隔離資料庫與測試 adapter 驗證。
- 前端：`cd web && npm ci && npm run build`；依部署指南啟動 API、Worker 後使用瀏覽器／Android 操作。
- SQLite 首次啟動會自動以交易升級先前的本機媒體資料表，保留影片、短影音、索引、關聯及 ID，並進行外鍵完整性檢查。
- 第三方正式連線需各自配置真實合法憑證並完成實際 LINE 回覆、YouTube OAuth 上傳和郵件寄送驗收；測試 adapter 不等同第三方正式驗收。
