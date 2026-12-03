# FocusFlow Android

獨立實作的原生 Android 課程影片 AI 助教。功能與驗收進度見 [REQUIREMENTS.md](REQUIREMENTS.md)。

選型：Kotlin + Jetpack Compose；輕量 FastAPI + SQLite；影片轉錄由獨立 Python worker 執行，AI 模型透過可配置 API，避免 API 進程載入模型。以實測 APK 大小、API P50/P95、RSS 與程式碼行數驗證精簡目標。Android 發布 APK 至 GitHub Releases，HTTPS 後端採獨立 tunnel，與既有 CodexPro 連線分離。

目前為需求基線，功能尚未驗收。不得公開真實教材、個資或憑證。
