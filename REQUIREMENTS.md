# FocusFlow Android — 功能與驗收清單

來源：115413 組 FocusFlow AI 系統手冊（2026-10-13），第 5 章 pp.41–72、第 7 章 pp.136–141、第 10 章 pp.256–261、第 11 章 pp.262–267、第 12 章 pp.268–300。以下為獨立實作，保留原需求編號；React 網頁與 Capacitor Android 共用介面。勾選代表需求的完整驗收狀態（含適用的外部服務與裝置操作），並非是否存在程式實作。各需求對應的實際功能、原始碼與測試參見 [功能追溯矩陣](docs/FEATURES.md)。

## 交付規則
- 每項 FR 各自實作、測試、review、修正、重跑後勾選，記錄測試命令、結果、環境、日期及 commit；一項功能一個 commit（fix: 中文）。
- 每項至少測正常、輸入錯誤、未登入、越權、依賴失敗及適用的重試/併發；測試真實 SQLite、HTTP、Android UI；外部服務實測另列。
- 無 Critical/High 未處理缺陷；跨課程越權與引用為零。禁止 mock 冒充正式驗收。
- 公開 GitHub 只放自己原始碼、匿名測試資料與設定範例；秘密、使用者資料、教材、原手冊、模型、建置產物不入 Git。

## v0.3.0 驗收範圍（2026-12-04）

- 本輪已實作並驗證模型真實串流與斷線恢復、加密離線教材、批次歷史、中文合成語音時間戳、觀看進度及回報處理、原生語意控制、隔離備份還原與 HTTP 併發測試。
- 後端 65 passed；Android 13 個代表性情境分次通過，其中測驗作答/批改使用明確標記的已生成合成測驗，新模型生成穩定性尚待複驗。
- FR-03/07/08/11/13/17/20/22 等包含 LINE、YouTube OAuth、SMTP 的外部服務需求依使用者指示延後正式串接，保留 adapter 與權限測試。FR-10 已驗證本機處理及真實合成語音，仍待真人中文與完整 UI 操作；FR-21 已有真實模型腳本產生/審核 API 證據，仍待完整教師 UI 操作。
- 本地效能、Android 無障礙語意與正式部署證據已列於審核紀錄；實體手機/TalkBack/字體縮放、正式第三方服務及同題人工評分保留待驗收。完整離線期間撤銷存取的最長延遲為一小時。

## 功能需求（23 項）
- [x] FR-01 學生自助註冊：姓名、唯一有效 Email、密碼 >=8 字元；成功登入；教師/管理員禁止公開註冊。
- [x] FR-02 角色登入：Email/密碼/角色、停用及角色不符拒絕；15 分鐘內 5 次密碼錯誤鎖定 15 分鐘、提示剩餘次數、密碼正確清除失敗紀錄；登入稽核。
- [ ] FR-03 個人資料：姓名、Email、密碼；改 Email/密碼驗證舊密碼，拒絕相同新密碼；本人私有頭像 JPEG/PNG/WebP <=1 MiB 驗實際格式；SMTP 6 位碼、10 分鐘、錯 5 次失效、一次性重設。
- [x] FR-04 角色入口：學生/教師一般入口、管理員獨立入口；後端驗證角色；管理員不自助註冊；登出、session 恢復。
- [x] FR-05 課程 CRUD：教師限自己、管理員跨課程；名稱、說明、草稿/已發布/封存、刪除。
- [x] FR-06 修課名單：依完整 Email 指派啟用學生、重啟已撤銷資格；CSV <=200 筆（姓名/Email/學號），逐列略過與原因、無帳號建立（原手冊學號初始密碼；實作採首次強制變更或一次性邀請，待驗收註明差異）；撤銷保留歷史並清除 LINE scope。
- [ ] FR-07 授權：active enrollment ∩ published course；每次存取影片/問答/通知/短影音/LINE 重新驗證；學生不自行選課；空範圍禁止全庫 fallback。
- [ ] FR-08 影片加入：本機 <=500 MB（分段上傳以相容 tunnel）、合法 YouTube URL、同課程防重、實際檔案驗證與 hash；可選 YouTube OAuth unlisted 上傳。
- [x] FR-09 批次：1–10 支、穩定 batch/item/video ID、各項與總狀態、部分失敗不中斷成功項、可重試失敗項、重啟仍可追蹤。
- [ ] FR-10 處理狀態：queued→processing→completed/failed；僅 failed 可重排、來源遺失提示重傳、attempt/version 防舊回報、回報認證、片段寫入成功後才完成；通知修課生。
- [ ] FR-11 掛載/解除掛載：既有影片與可管理課程；解除不刪影片；刪除移除片段與 FAQ，清除失敗回滾；自有 YouTube 影片轉 private，外部失敗留下可追蹤修復狀態。
- [x] FR-12 播放與進度：播放權限及 open 事件、實際觀看達 80% 標完成一次、顯示修課進度；授權媒體 Range 支援。
- [ ] FR-13 多輪問答：課程對話建立/續用/歷史/失敗重試；問題非空 <=50 字；每日 5 次（Asia/Taipei，App+LINE 共用）、個人與全站每月額度、併發原子保護。
- [x] FR-14 回答引用：真實命中片段 ID、影片 ID、逐字稿、起訖秒數、回答狀態；點擊跨影片跳轉指定時間；引用只允許候選片段。
- [x] FR-15 引用與補充：越權、額度及 provider 失敗各自分流；缺乏教材支持時可補充相關通用知識，清楚標示且不附引用。詢問課程具體內容或時間點時，依教材證據回答或說明無法確認。
- [x] FR-16 FAQ：無歷史對話、同課程文字相同或 cosine >=0.95 命中；拒答及一般知識補充不快取；刪除/重處理/掛載/解除/課程刪除清除；教師管理員手動清除；版本防競態。
- [ ] FR-17 LINE：一次性綁定碼 10 分鐘、課程 QR、Webhook HMAC 驗簽、改綁/解綁、切換課程最多 4 門、選定前確認有影片及權限；撤銷清 scope/history、近期對話、共用 QA/額度、訊息重送冪等。
- [x] FR-18 通知：列表/未讀數/單筆全部已讀/深層連結；影片完成通知、短影音退回通知；管理員公告給啟用學生。
- [x] FR-19 儀表板：學生/教師/管理員統計；管理員使用者姓名、角色、啟用狀態維護（含建立教師等管理帳號）；近期事件、全站統計及服務狀態。
- [ ] FR-20 短影音牆：有效修課且已發布、成品 published 且有發布時間，支援 YouTube 或本機媒體播放，直式播放、依發布時間排序、游標分頁、空狀態、無效游標錯誤。
- [ ] FR-21 腳本：feature flag、課程問題彙整候選主題、證據凍結、生成版本只引用證據、格式驗證/有限重試、核准/要求修改（檢索或敘事）/放棄；回饋及歷史可追溯。
- [ ] FR-22 成品：外部製作影片上傳或 AI 自動渲染、AI 揭露與同意、本機或 YouTube unlisted 預覽；教師/管理員審核、防 stale version；核准+上傳完成才發布；退回原因必填、通知且轉 private（YouTube）；不確定上傳結果不可盲重試。
- [x] FR-23 回報：學生/教師類別、影響程度、非空描述、<=3 張 JPEG/PNG/WebP 截圖每張 <=10 MiB；管理員列表/篩選/備註/待處理→處理中→已解決/已關閉。

## 非功能需求（12 項）
- [ ] NFR-01 後端統一 RBAC、資源/課程所有權與狀態，包含影片、附件、通知、頭像。
- [ ] NFR-02 密碼雜湊、具效期可撤銷憑證、LINE 驗簽、worker 回報密鑰，秘密不進程式碼/回應。
- [ ] NFR-03 私有頭像、隱私欄位、禁止越權洩漏；敏感 log 遮罩。
- [ ] NFR-04 SQLite 交易/唯一索引/版本與冪等，處理併發及重送。
- [ ] NFR-05 真實引用、操作者/時間/版本及狀態稽核。
- [ ] NFR-06 明確錯誤碼、外部服務 degraded、可重試條件。
- [ ] NFR-07 原生 UI loading/empty/error/retry、session 與批次重啟復原；暫時斷線不清 session。
- [ ] NFR-08 容量/配額、限制上傳及串流記憶體、避免 N+1、量測 P50/P95/RSS/APK 大小。
- [ ] NFR-09 Android TalkBack、語意標籤、鍵盤/焦點、字體縮放、主流 Android 裝置相容性（取代 Web 瀏覽器要求）。
- [ ] NFR-10 精簡模組化、API/資料契約同步、可重現依賴及 migration；避免不必要抽象。
- [ ] NFR-11 資料授權、保留/刪除政策、暫存清理、備份及私有媒體、YouTube 清理。
- [ ] NFR-12 HTTPS、真實 AI/LINE/YouTube/SMTP/SQLite、正式 smoke、備份/還原、監控、回滾、GitHub Releases APK、QR Code、外網手機實測。

## AI pipeline（手冊第 7 章）
- [ ] FFmpeg 16 kHz；faster-whisper timestamp、VAD、術語正規化；預設 small/CPU int8/beam 5、中文可設定。
- [ ] 相鄰句切段，220 字/6 句/45 秒（單句不拆），可調重疊；checkpoint、批次、失敗復原。
- [ ] 文本 embedding 同一模型與版本、維度、前置說明及 L2 正規化；手冊基準 gemini-embedding-2 3072 維，實際 provider 可配置、版本不相容拒絕查詢。
- [ ] 授權課程內 cosine Top-15，候選 ID 受控，回答只使用候選，拒答/部分回答、FAQ 0.95。
- [ ] 階層式 parent/leaf 檢索可選，影像/音訊向量屬手冊實驗功能，獨立驗收，不冒稱已能理解影片畫面。
- [ ] 固定 50 題（事實、跨片段、教材無答案），人工評正確性/忠實性/完整性/引用時間/清晰度/拒答；與手冊 4.68/5 僅在同題同設定時比較。

## UC 追溯
UC-01 FR-01/02/04；UC-02 FR-05/06/07；UC-03 FR-08–11；UC-04 FR-07/12–16；UC-05 FR-07/14/15/17；UC-06 FR-03/18/23；UC-07 FR-07/20；UC-08 FR-21/22；UC-09 FR-04–06/18/19/23。

## 原生介面
首頁、角色登入/註冊/忘記密碼、三角色 dashboard；學生課程列表/播放器+對話+引用/LINE 綁定/短影音；教師課程/修課/掛載/上傳與批次追蹤/腳本與成品/審核；管理員帳號/課程/影片/回報/統計/公告；共用個人資料/頭像/通知/登出。

## 額外原生功能（手冊外，核心通過後）
- [ ] 串流回答、逐字稿同步高亮、原生播放（自有影片 Media3）、PiP（自有影片）、語音提問、離線筆記/快取、AI 測驗。
- AI 互動教室（手冊外擴充）：SQL JOIN 互動實驗、三幕老師與虛擬同學、答錯返回相應白板、任意主題生成概念圖及自我測驗；改用影片共用的神經語音服務。
- 課程學習空間：教材、互動教室、互動實驗室、反轉教室整合於各門課程；生成請求僅能取得授權課程的逐字稿。
- AI 反轉教室：課程或影片出題、開放式講解、依對話追問、概念/SQL JOIN 白板、最多五輪、提前結束及四維度形成性評量；課程/使用者/教材版本隔離、失敗可重試、版本防重送、七天有效期。

## 審核紀錄
- 2026-12-15 選用外部整合恢復：後端 pytest 92/92，React TypeScript／Vite production build 通過，依賴鎖定檢查通過；`scripts.run_web_smoke integrations.spec.ts` 1/1（真實 Uvicorn、SQLite、影片、Embedding 及瀏覽器，LINE 來源深層連結實際跳至 2 秒、課程綁定入口、未配置狀態）。LINE 簽章、綁定碼到期與重用、課程撤銷及額度，SMTP 重設及 YouTube 手動／自動排程上傳、審核與清理使用隔離測試 adapter；正式第三方憑證尚未配置。舊資料庫升級以本地既有資料庫的唯讀快照驗證：users、courses、videos、segments、short_assets、messages、short_render_jobs 七表筆數保留，integrity_check 及 foreign_key_check 通過。
- 2026-12-15 課程學習空間與反轉教室：pytest 83/83；React production build 通過；`scripts.run_web_smoke reverse.spec.ts` 真實 HTTP、SQLite、LLM、Embedding、Edge TTS 通過，學生錯誤解釋後收到新反例追問、修正解釋後完成四項評量，老師/同學 MP3 回應與瀏覽器實際播放通過，390px 版面無橫向溢位；`classroom.spec.ts` 3/3（實際生成、30 秒展示、手機）。審查修正包含過期會話、空強項、錄音時停止當輪語音、二分搜尋排序鍵與比較方向。AI 評量及自由生成教材須保留形成性回饋定位；實體 Android 麥克風待驗。
- 2026-12-11 AI 互動教室：pytest 69/69，`scripts.run_classroom_smoke` 2/2（隔離 SQLite、真實 HTTP、LLM 生成二分搜尋、桌面與手機寬度、JOIN 計算及錯題重看）。人工檢查初次模型索引計算錯誤後，限制自由主題生成概念流程與比較，避免未驗證精確運算；再跑成功。React 建置、Android Release/Lint、APK v2/v3 簽章、Web/ APK 四資產逐檔一致。正式 SQLite 備份及完整性檢查通過，新 API 與公開 HTTPS 下載驗證通過；APK 1.0.3，3,040,928 bytes，SHA-256 ef8f639b651c22595d647627bcb7671512c33c2c9be5dd964993a3038119444f。自由生成教材仍需確認內容；裝置實際中文語音未驗。
- 2026-12-04 原生 UI 改版：統一墨綠/暖白色系、字級、圖示及操作元件；三角色儀表板顯示實際 API 統計、新增底部分頁、課程卡片、學習進度、播放器區、同步逐字稿及問答來源卡片。小螢幕與大字體採單欄自適應。Debug/Release/AndroidTest APK 與 Lint 建置通過；新增底部分頁操作測試。新 WSL 未具 KVM 權限，軟體模擬啟動失敗，故本輪裝置 UI 操作與截圖驗收仍待完成。
- 2026-12-04 v0.3.0：R8 Release APK 2,183,956 bytes，SHA-256 4a015ca9173719bbaaef7fe8b7243c88ab2be86ce20b13b0ae4c7f5c897aba50，v2/v3 簽章、Debug/Release/Lint、HTTPS 安裝頁/QR/APK 雜湊、API health、匿名課程與離線授權 401、API/Worker active；正式簽章 APK 在 Android 15 模擬器以公開 HTTPS 學生登入、課程列表通過（改善驗收腳本焦點與字元輸入穩定性）。正式資料再次備份與媒體完整性檢查通過。實體外網手機仍待。
- 2026-12-04 FR-12/23：Media3 實際播放 20 秒 MP4，由手機回報區間至真實 API，資料庫達 80% 完成門檻；縮短進度同步間隔至 4 秒並保留暫停/結束尾段。管理員實際處理學生回報、狀態篩選與備註驗證通過。Compose 測試時鐘與真實播放器時鐘獨立，測試需同步推進測試時鐘。
- 2026-12-04 HTTP 效能：`scripts.benchmark_http` 以隔離合成 SQLite（500 課程、100 修課、100 影片、5000 片段）啟動真實 Uvicorn，20 併發 500 次請求、零錯誤、388.09 req/s，各 API P95 58.05–59.26 ms，RSS/峰值 84.25 MiB；未登入及未修課拒絕通過。模型、影音傳輸、外部網路不納入此數值。完整數據見 `evidence/http-synthetic-load.json`。後端全套 65 passed。
- 2026-12-04 Android 三角色 UI：真實 API/SQLite、Android 15；全套 11 項第一次 10 項通過（含真實模型問答與引用、註冊重開登出、修課撤銷重新指派、公告已讀、批次復原、離線教材、個資與回報、帳號管理、語意化核取方塊），測驗新生成 HTTP 503。改進錯誤處理後，以明確標記的合成已生成測驗資料，單獨 UI 作答與實際 SQLite 批改通過；真實測驗生成重新驗收仍待。可設 `FOCUSFLOW_UI_LIVE_QUIZ=1` 獨立測試真實生成。語意標題、按鈕角色、具標籤核取方塊及操作結果 live region 已補齊；TalkBack 實體操作待驗。
- 2026-12-04 問答/測驗安全性審查：同一對話禁止併發重試，測驗取得、完成及批改交易內重新驗證學生角色；模型逾時/限流保留明確錯誤，避免立即重複等待相同逾時，允許使用者重試。7 項 QA/quiz 測試通過。
- 2026-12-04 中文 STT：本機 eSpeak NG 3 段中文合成語音（54 字）→ FFmpeg MP4 → faster-whisper small CPU int8；實測 19.667 秒音訊，2.449 秒處理（RTF 0.125），CER 18.52%。啟用 word timestamps 後，三段起訖最大絕對誤差由 1094 ms 降為 407 ms，CER 持平。完整輸出與前後比較見 `evidence/stt-zh-synthetic.json`。自然真人語音尚待測，合成語音錯字率顯示仍需教師字幕修正。
- 2026-12-04 FR-09：批次歷史伺服器游標分頁、單一聚合查詢、重新啟動可恢復、處理中自動輪詢；個別本機上傳失敗記錄於批次並保留其他成功項。3 項影片後端測試及 Android 15 教師重啟查詢真實批次測試通過。
- 2026-12-04 離線教材（02d947d）：教師明確開啟授權、學生有效修課及 session 最長一小時、課程/影片/授權版本重新驗證，僅本機教材。AES-GCM 分塊加密、Keystore 金鑰、SHA-256、加密逐字稿、登出清除、裝置重啟失效；完全離線時撤銷最遲於租約到期生效。62 passed；Android 15 真實 HTTP 下載、跨 1 MiB 邊界解密、篡改拒絕、不同帳號隔離、到期、播放畫面及刪除測試通過。
- 2026-12-04 FR-13–16 原生問答串流：`scripts.live_stream` 真實 TCP + 模型 SSE，42 次草稿更新，首段 65,372 ms、完成 93,936 ms（本次 provider 延遲明顯高於先前非串流評測）；斷線仍完成並可由原 request_id 取得相同歷史答案。回應只送答案草稿，最後重新驗證 session、課程、教材版本及真實引用。新增 14 項測試（含 Unicode、拒答、截斷、provider fallback、越權、撤銷 session、冪等）；後端 60 passed、Android Debug/Lint 成功。Android 串流實際 UI 另行驗收。
- 2026-12-03 NFR-08/12：46 passed；公開登入限流、請求大小限制、API 與 Worker 獨立 systemd user services、8443 Tailscale Funnel、已啟用 linger。實際 HTTPS 安裝頁/QR/APK/health 200，未登入課程 401；APK v0.2.0 2,134,804 bytes，SHA-256 66f232f40abea72fe7ac9160aeab98cc8c3af7ee9247784a720de7358da5f547，v2/v3 簽章通過。正式合成示範資料庫完成三角色登入、課程指派、Worker 索引、RAG、Range 206。正式簽章 APK 另以 Android 15 模擬器直接經公開 HTTPS 完成學生登入及課程列表（`scripts.verify_public_apk`）。備份 `scripts.backup_and_verify` 已執行，SQLite integrity_check/foreign_key_check 與 1 個媒體 SHA-256 驗證通過，重啟服務 health 200；2026-12-04 已以 `scripts.restore_drill --backup data/backups/20261203T102617Z` 在獨立副本啟動真實 API；1.161 秒完成三角色登入、課程/逐字稿/歷史答案與引用、媒體 Range、未登入/未修課拒絕及完整性檢查。LINE/YouTube/SMTP 憑證尚未配置、完整 UI/實體外網手機/模型 token 串流仍待。
- 2026-12-03 擴充：AI 三題四選一測驗、伺服器批改與引用、課程版本及權限保護、生成額度與共用快取；44 passed，真實 `scripts.live_rag` 生成、答題、批改通過。Android 語音輸入使用系統 RecognizerIntent（真實麥克風待測），個人筆記 AES-GCM / Android Keystore、依 endpoint 與使用者隔離；Android 15 模擬器 6/6 真實 UI 測試通過（`scripts.run_android_smoke`），包括測驗、筆記儲存重開、隔離、問答引用、教師課程名單、個資與問題回報、管理員帳號；尚未覆蓋所有原手冊 UI。
- 2026-12-03 FR-13–16 合成 SQL 固定 50 題：30/30 事實、10/10 跨片段（3 題 partial）、10/10 拒答；答案關鍵詞與預期證據 ID 檢查全通過。實際三併發，P50 1126 ms、P95 2724 ms。資料、題目、回答、引用與延遲見 `evidence/rag-synthetic-50.json`；執行 `FOCUSFLOW_AI_CONFIG=../cmu_aitcm/.env .venv/bin/python -m scripts.evaluate_rag --output evidence/rag-synthetic-50.json --workers 3`。此為小規模合成題，已逐一閱讀回應，部分回答有額外技術例子，非同手冊的獨立人工 5 分量表。
- 2026-12-03 FR-10/21 真實語音與腳本：eSpeak 產生英文合成語音、FFmpeg 封裝 MP4、faster-whisper small CPU int8、真實 Embedding/LLM。5.542 秒影片轉錄與索引 2.44 秒，回答正確指出左表，真實腳本產生與核准 2.879 秒。修正 PyAV 19 移除 metadata_errors 造成轉錄失敗，改用 16 kHz PCM ndarray（15 分鐘分塊）；腳本增加證據支持判斷與有限重試。42 passed。Whisper 將 null values 誤辨為 a value，生成畫面仍補充 NULL 示例；教師審核仍必要，中文自然語音與 WER 評測待驗。
每項完成才新增：需求 ID | commit | 測試命令/環境 | 實際結果 | review 修正 | 外部依賴狀態。
- FR-01 後端：2026-12-03，Python 3.12、真實 SQLite、Uvicorn loopback TCP；`.venv/bin/python -m pytest -q`：4 passed。涵蓋公開學生註冊、密碼與 session 雜湊、拒絕角色欄位、重複 Email、輸入錯誤遮罩與真實 HTTP。審查後提高 scrypt 成本。Android UI 待驗收，保留未勾選。
- FR-02/04 後端：2026-12-03，`.venv/bin/python -m pytest -q`：8 passed（含 FR-01 回歸）。涵蓋角色入口、5 次錯誤鎖定、剩餘次數、停用帳號、過期與登出 session。資料庫與 API 已驗收，Android UI 待驗收。
- FR-05/07 課程 CRUD 與存取基礎：2026-12-03，15 passed；教師限自己、管理員跨課程、學生無授權空清單、未登入拒絕、發布/封存、游標分頁及參數檢查。其他資源的授權及 Android UI 待驗收。
- FR-06/07 修課名單與課程授權：17 passed；指派、重複指派、撤銷保留歷史、重新指派、已發布與草稿隔離、CSV 單項跳過及一次性邀請啟用。採 24 小時有效且可重發的一次性隨機啟用碼取代學號初始密碼；教師須安全轉交。LINE scope 清除與 Android UI 待驗收。
- FR-08/09 影片來源與批次基礎：19 passed；8 MiB 分段、500 MiB 上限、offset 防錯、格式初檢、SHA-256、防重、YouTube URL 白名單、部分失敗、批次查詢及學生/教師權限隔離；審查後增加磁碟預留與 507 容量錯誤。YouTube 外部下載/上傳及 Android UI 待驗收。
- FR-10/11：23 passed；真實 FFmpeg 產生 MP4、PyAV 解碼、VTT/SRT 索引、時間戳/FTS5、Worker lease、attempt 防舊回報、重試、掛載、解除與刪除、課程 revision 失效、完成通知與媒體 Range 206；刪除清理佇列與逾期上傳回收已實作。Whisper 真實語音轉錄與 YouTube 外部服務待驗收。
- FR-13–16：26 passed；課程對話、多輪、每日/每月原子額度、request ID 冪等、引用白名單、失敗重試、SQLite FTS5 中文 Bigram BM25 + 4096 維 cosine + RRF、FAQ 精確/語意、課程 revision 清除、跨課程隔離。真實合成影片 + cmu_aitcm API smoke：索引 344 ms、問答 1756 ms、FAQ 3 ms、LEFT JOIN 正確與 0 ms 來源、課外題拒答、媒體 Range 206；此為單一合成案例，50 題評測及 Android UI 待驗收。
- FR-12：27 passed；觀看區間合併、防跳轉/重送灌水、80% 完成一次、進度彙總、逐字稿查詢與權限。原生播放器回報與裝置實測待驗收。
- FR-18：29 passed；通知列表與未讀數、單筆/全部已讀、影片通知在撤銷或解除掛載後隱藏、管理員公告只送啟用學生。App 導向待驗收。
- FR-19：31 passed；三角色 dashboard 統計、管理員使用者建立/篩選/更新、停用與角色異動撤銷憑證、防停用自身管理員及課程擁有權保護、近期事件與服務設定狀態；外部服務即時健康檢查與 Android UI 待驗收。
- FR-03：33 passed；個人資料、舊密碼檢核、變更憑證撤銷舊 session、私有頭像實際影像驗證/縮圖、6 位 HMAC 重設碼、10 分鐘、5 次錯誤、一次性消耗及重發冷卻；審查修正錯誤次數交易回滾及 SMTP 跨交易問題。真實 SMTP 設定、寄送及 App UI 待驗收。
- FR-23：34 passed；學生/教師問題回報、最多三張真實圖片、截圖私有存取、管理員篩選與狀態備註更新、本人回報歷史。Android UI 待驗收。
- FR-17：35 passed；LINE HMAC 驗簽、一次性綁定/解除、課程切換、共用 RAG 及額度、Webhook 重送與撤銷後防重播。真實 LINE 憑證與 App UI 待驗收。
- FR-21：37 passed；課程真實問答主題、凍結引用證據、格式與來源驗證、有限重試、版本化修改、核准/放棄、權限與 feature flag。實際模型腳本與 UI 待驗收。
- FR-20/22：39 passed；成品揭露與同意、分段檔案認領、YouTube resumable upload adapter、版本審核、退回通知與私有化 outbox、不確定上傳禁止重試、學生短影音牆權限/可播狀態與游標。YouTube OAuth 真實上傳與 Android UI 待驗收。
- FR-20/22 補充（2026-12-11）：中文語音、原創配樂、動態字幕、H.264/AAC MP4、本地成品審核發布、重複生成防護、失敗重試及課程修訂失效驗證；後端全套 69 passed。使用實際 Edge TTS 生成 1080×1920 教學短片 21.233 秒；隔離資料庫中完成生成、審核及學生取得 MP4。Android instrumentation 實際登入、問答與引用、測驗、短影音牆通過。軟體模擬器錄影掉幀，正式展示採已驗證的真實畫面與教學影片剪輯，1920×1080、30 fps、30.000 秒。最後 Android Debug / Lint 通過，教師新按鈕真機操作及正式部署待驗收。
- 跨平台前端（2026-12-11）：React/Vite 與 Capacitor 共用同一份 UI 產物；71 項後端測試及 3 項 Playwright 真實 API 瀏覽器測試通過（學生影片、逐字稿、實際模型問答、測驗批改、短影音；教師中文影片生成、預覽、發布；手機寬度管理員）。APK Debug 與 Lint 通過，APK 內 web bundle 與 dist 逐檔內容一致；正式簽章、Android 裝置執行及離線/LINE 等其餘原生功能遷移待驗收。
- FR-08/11 補充：40 passed；教師明確同意後可將本機已處理課程影片以 YouTube unlisted 上傳；保留權限控制原始影片，刪除時私有化佇列；實際 OAuth 待設定。
- Android 整合：2026-12-03，Android 15 / SDK 35 / JDK 21，真實 Uvicorn、SQLite 與自有 AI；3 項 instrumentation 測試通過（學生登入、問答及引用操作；教師新增課程及指派；管理員使用者列表），資料庫寫入已核對。後續一般影片 YouTube 選用上傳介面與登入失效處理已通過重新建置及 Lint，尚未重新執行完整 UI 測試。
- Release：Debug / Release 建置與 Lint 通過；R8 APK 約 2.1 MiB，SHA-256 60fdaa2e275547c07d34e41bbc565a7ce4ee1a62ce46217002584fd4d14141b9，v2/v3 簽章驗證、模擬器安裝與啟動成功。完整 UI、真實外部服務、語音轉錄、NFR、50 題及公開 HTTPS 驗收仍保留未勾選。

- 跨平台遷移及正式部署（2026-12-11）：71 項後端測試、最終 6/6 真實 HTTP/SQLite/模型/媒體瀏覽器操作測試通過，涵蓋離線重開播放、加密筆記、LINE 綁定碼、回報、CSV/邀請/批次歷史及公告。新增個資安全、教師維護與管理員帳號編輯、Android Keystore/語音/PiP 橋接；正式 Release/Lint、v2/v3 簽章、公開下載雜湊及全部 Web 資產逐檔一致、npm audit 零漏洞。公開 HTTPS 示範課程完成實際登入、Range、RAG 引用及生成短片審核發布。正式 LINE/YouTube/SMTP 憑證、大型離線影片及裝置專屬行為待驗。詳見 docs/CROSS_PLATFORM.md。
- 單一前端切換（2026-12-11）：移除舊 Compose 專案、建置及測試，保留 React/Capacitor 唯一前端；正式 /download.apk 發布 3,049,120 bytes、v2/v3 簽章及公開網頁四個資產逐檔一致；舊下載 URL 轉址至唯一成品。API/Worker active，匿名課程拒絕、QR 及 Android CORS 通過。最後 pytest 71/71，Playwright 真實模型/媒體/教師生成/離線回歸 6/6；另以 Playwright 實際操作五個場景，中文 TTS、字幕及配樂生成 30.000 秒、1920×1080、30 fps、AAC 展示 MP4，已檢查五場景畫面。限制 Gradle/FFmpeg 執行緒與記憶體，測試重用已生成教學短片、教師生成另行驗證。新版 Android instrumentation 已編譯，裝置測試由本機執行。依 2026-12-11 指示，GitHub CI 移除模擬器，保留後端測試、前端建置、APK 編譯及 Lint；歷史 Compose 驗收僅作歷史紀錄。
