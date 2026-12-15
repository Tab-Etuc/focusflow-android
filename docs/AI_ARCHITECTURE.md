# AI 架構決策（ADR-001）

狀態：2026-12-03 已以 cmu_aitcm 的 LLM 與 Embedding 設定完成合成教材連線驗證；Embedding 維度 4096（兩筆批次 480 ms），JSON Schema LLM 回答 402 ms（LEFT JOIN 保留左表）。數字為單次實測，不是壓測或完整 RAG 評測。
需求追溯：FR-08–17、FR-20–22、NFR-01/04/05/06/08/11/12；原手冊第 7 章 pp.136–141、第 10 章 pp.256–261。

## 選型
- Android 只負責原生 UI、影音播放、引用跳轉與呈現進度；模型與金鑰留在伺服器。
- FastAPI + httpx + SQLite(WAL/外鍵) + NumPy；直接呼叫既有 LLM、Embedding API，優先採其實際 OpenAI-compatible 契約。不要引入 LangChain、LlamaIndex、agent framework、Redis 或獨立向量資料庫作為必要依賴。
- 獨立影片 worker：FFmpeg + faster-whisper（多語 small 起步，比較 large-v3-turbo）；如安裝體積或平台相容性有問題，另測 whisper.cpp。實測中文混英文術語的字錯率、時間戳、速度與 RAM/VRAM，再選模型。API 程序不載入 STT 權重。
- Provider 環境設定：LLM_BASE_URL、LLM_MODEL、LLM_API_KEY、EMBEDDING_BASE_URL、EMBEDDING_MODEL、EMBEDDING_API_KEY、EMBEDDING_DIM；只在伺服器存放秘密。維度必須由實際回應確認；不硬編碼 3072。確認健康狀態、輸出契約、超時、併發及資料使用授權；未取得設定時標記未就緒。禁止暴露模型服務或公司資源給未授權使用者。

## 離線影片索引
1. 有授權的影片/字幕 → FFmpeg 音訊 → STT（VAD、原始時間碼）→ 正規化、術語修正（保留原文/時間碼）。
2. 以句子作最小證據單位，先採手冊 220 字/6 句/45 秒上限；保存相鄰段落與 parent 章節 ID，測試語意切段是否有益。
3. 批次呼叫 Embedding；儲存模型/維度/正規化/版本、float32 向量、來源及內容 hash。相同 hash + 契約可重用；失敗可續跑，原子切換已完成版本。字幕合法可用時優先利用。
4. 可選 OCR：投影片畫面變化時擷取關鍵幀，OCR 文字與起訖時間同樣進索引；若實際 LLM 支援視覺，再測圖像理解。禁止宣稱文字 STT 能辨識畫面上的公式或程式碼。
5. LLM 離線生成有來源的章節摘要、概念/術語、先備概念、測驗；每個知識項都必須引用有效片段，教材與模型輸出視為不可信資料，檢查結構、引用及長度。

## 問答
1. 驗證學生、active enrollment、published course、配額。只查該課程授權影片。沒有可檢索片段時省略 Embedding。
2. 多輪省略問題必要時才重寫，保留原始問題，限制對話長度；一般問答以一次 embedding + 一次生成為目標。
3. 向量 cosine 精確搜尋 + 中文 bigram/英文詞及程式術語的 BM25（預先 token 化後使用 SQLite FTS5）；RRF 融合排名。兩字中文不能只靠 FTS5 trigram。先取 15 個候選作手冊基線，使用 Dev 驗證 top-k、相鄰段落擴展、去重及融合。
4. 可選 rerank 僅在必要且經評測改善時啟用；先用既有模型，避免每次詢問都執行多輪 agent。
5. LLM 以檢索證據回答，回傳 answer/status/cited_ids；後端驗證 ID、課程權限、片段起訖與版本，再將真實影片/時間碼回給 App。證據不足時，可補充相關的通用概念並標示「一般知識補充」，不附教材引用，也不寫入 FAQ。需要確認教材、教師或課程具體資訊時，仍依證據回答或說明無法確認。provider 故障與資料不足分開。引用 ID 合法不等於回答內容忠實，仍做人工評測。
6. 無歷史對話才可 FAQ；完全相同或 cosine >=0.95，額外比對否定、數字及術語以防錯誤快取；成功回答才存，同課程/教材版本/模型契約隔離，教材異動失效。
7. 已實作 provider SSE → App NDJSON 串流，僅展示 answer 欄位並標記草稿；完成事件重新驗證引用、課程版本與 session。斷線後以原 request ID 查回持久化結果，不重複消耗額度；不支援 SSE 的 provider 保留原非串流契約。真實合成題以 `scripts.live_stream` 驗證。

## Neo4j 決策
先不引入 Neo4j。原手冊 938 個片段、3072 維 float32 僅約 11 MiB 原始向量；實際維度依自有 API。精確搜尋只掃描授權課程，批量載入向量或有界快取，避免逐列 HTTP/DB 呼叫。
如需可互動的學習地圖，先用 SQLite 的 concepts、concept_edges、concept_evidence：
- concept: course_id, id, canonical_name, aliases
- edge: course_id, from_id, to_id, type (PREREQUISITE/EXAMPLE_OF/PART_OF/RELATED_TO), provenance_segment_id, status, extraction_version
- evidence: course_id, concept_id, segment_id
每一條邊有證據；無支持的關係不發布。課程內 1–2 hop 有界擴展、去重、防循環、版本更新及刪除失效。候選取回實際原文再送 LLM，圖譜本身不是正解。
評測三條路徑：A cosine；B cosine+BM25+RRF；C B+圖譜擴展。以相同固定題庫、生成模型、token 預算比較 evidence recall@k、回答忠實性/正確性、時間定位、拒答 F1、P50/P95、模型呼叫數、索引建置成本與 RSS。只有圖譜確實改善跨章節多跳問題且 SQL traversal 成為瓶頸，才考慮 Neo4j；保持 SQLite 為業務資料唯一真實來源。圖譜擴展可重建，無跨課程無授權連線。

## 原生展示亮點
課程觀念地圖（節點→影片秒數）、AI 問答引用、同步逐字稿、AI 測驗與錯題回看。優先完成核心 RAG，再加圖譜；短影音腳本依真實提問統計及凍結證據產生，沿用版本與審核流程。知識地圖/測驗屬原手冊外擴充，另立驗收項目。

## 驗收
- Provider：真實合成測試文字的生成/embedding、維度一致性、逾時、429/5xx、憑證及授權，不使用真實學生資料測試。
- STT：授權短影片、中文字錯率、混合英文術語、時間偏差、實際轉錄時間、資源。
- 檢索：固定 50 題（事實、跨片段、不可答）與人工證據 ID；禁止跨課程命中；逐項檢查引用跳轉。新增多跳題與反例；切分 Dev/Test；原手冊 4.68/5 不視為本案已達成。
- 交付：各功能獨立 commit，原生 UI、SQLite/HTTP、外部真實整合分層記錄；量測結果存 evidence/，不提交模型、秘密與教材。

參考：
- https://neo4j.com/labs/genai-ecosystem/graphrag/
- https://neo4j.com/developer/genai-ecosystem/hybrid-search/
- https://www.sqlite.org/fts5.html
- https://www.sqlite.org/vec1doc.html
- https://github.com/SYSTRAN/faster-whisper
- https://github.com/ggml-org/whisper.cpp
