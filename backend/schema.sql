CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE COLLATE NOCASE,
    password TEXT NOT NULL,
    role TEXT NOT NULL CHECK(role IN ('student','teacher','admin')),
    active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS demo_student (
    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);
CREATE TABLE IF NOT EXISTS web_media_grants (
    token_hash TEXT PRIMARY KEY,
    session_hash TEXT NOT NULL REFERENCES sessions(token_hash) ON DELETE CASCADE,
    path TEXT NOT NULL,
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS web_media_grants_session ON web_media_grants(session_hash,expires);
CREATE INDEX IF NOT EXISTS web_media_grants_expiry ON web_media_grants(expires);
CREATE TABLE IF NOT EXISTS login_failures (
    email TEXT PRIMARY KEY,
    count INTEGER NOT NULL,
    first_at INTEGER NOT NULL,
    locked_until INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS audit (
    id INTEGER PRIMARY KEY,
    actor_id INTEGER REFERENCES users(id) ON DELETE SET NULL,
    action TEXT NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS courses (
    id INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    name TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK(status IN ('draft','published','archived')),
    revision INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS courses_owner ON courses(owner_id,id);
CREATE TABLE IF NOT EXISTS course_offline_policy (
    course_id INTEGER PRIMARY KEY REFERENCES courses(id) ON DELETE CASCADE,
    enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
    version INTEGER NOT NULL CHECK(version>0)
);
CREATE TABLE IF NOT EXISTS enrollments (
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    active INTEGER NOT NULL CHECK(active IN (0,1)),
    joined_at INTEGER NOT NULL,
    changed_at INTEGER NOT NULL,
    PRIMARY KEY(course_id,user_id)
);
CREATE INDEX IF NOT EXISTS enrollment_student ON enrollments(user_id,active,course_id);
CREATE TABLE IF NOT EXISTS account_invites (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    digest TEXT NOT NULL UNIQUE,
    expires INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS uploads (
    id TEXT PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    filename TEXT NOT NULL,
    expected INTEGER NOT NULL CHECK(expected>0 AND expected<=524288000),
    received INTEGER NOT NULL DEFAULT 0,
    digest TEXT,
    claimed INTEGER NOT NULL DEFAULT 0 CHECK(claimed IN (0,1)),
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS videos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    title TEXT NOT NULL,
    source_kind TEXT NOT NULL DEFAULT 'local' CHECK(source_kind IN ('local','youtube')),
    source_key TEXT NOT NULL,
    storage_id TEXT,
    youtube_id TEXT,
    status TEXT NOT NULL DEFAULT 'queued' CHECK(status IN ('queued','processing','completed','failed')),
    attempt INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    duration_ms INTEGER,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    UNIQUE(owner_id,source_key)
);
CREATE TABLE IF NOT EXISTS course_videos (
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    PRIMARY KEY(course_id,video_id)
);
CREATE INDEX IF NOT EXISTS video_courses ON course_videos(video_id,course_id);
CREATE TABLE IF NOT EXISTS video_batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS video_batches_course ON video_batches(course_id,id);
CREATE TABLE IF NOT EXISTS video_batch_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id INTEGER NOT NULL REFERENCES video_batches(id) ON DELETE CASCADE,
    video_id INTEGER REFERENCES videos(id) ON DELETE SET NULL,
    title TEXT NOT NULL,
    error TEXT
);
CREATE INDEX IF NOT EXISTS batch_items_batch ON video_batch_items(batch_id,id);
CREATE INDEX IF NOT EXISTS videos_queue ON videos(status,id);
CREATE TABLE IF NOT EXISTS video_captions (
    video_id INTEGER PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
    content TEXT NOT NULL,
    duration_ms INTEGER NOT NULL CHECK(duration_ms>0),
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS transcript_checkpoints (
    video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    source_key TEXT NOT NULL,
    profile TEXT NOT NULL,
    block_index INTEGER NOT NULL,
    spans TEXT NOT NULL,
    PRIMARY KEY(video_id,source_key,profile,block_index)
);
CREATE TABLE IF NOT EXISTS segments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    start_ms INTEGER NOT NULL CHECK(start_ms>=0),
    end_ms INTEGER NOT NULL CHECK(end_ms>start_ms),
    text TEXT NOT NULL,
    terms TEXT NOT NULL,
    vector BLOB NOT NULL,
    model TEXT NOT NULL,
    dimension INTEGER NOT NULL CHECK(dimension>0)
);
CREATE INDEX IF NOT EXISTS segments_video ON segments(video_id,start_ms,id);
CREATE TABLE IF NOT EXISTS segment_parents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    start_ms INTEGER NOT NULL,end_ms INTEGER NOT NULL,
    vector BLOB NOT NULL,model TEXT NOT NULL,dimension INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS parent_video ON segment_parents(video_id);
CREATE TABLE IF NOT EXISTS segment_parent_children (
    parent_id INTEGER NOT NULL REFERENCES segment_parents(id) ON DELETE CASCADE,
    segment_id INTEGER NOT NULL REFERENCES segments(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    PRIMARY KEY(parent_id,segment_id)
);
CREATE INDEX IF NOT EXISTS parent_child_segment ON segment_parent_children(segment_id);
CREATE TABLE IF NOT EXISTS multimodal_jobs (
    video_id INTEGER PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    actor_id INTEGER NOT NULL REFERENCES users(id),
    revision INTEGER NOT NULL,status TEXT NOT NULL CHECK(status IN ('pending','running','completed','failed')),
    claim_token TEXT,
    error TEXT,updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS multimodal_vectors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    segment_id INTEGER NOT NULL REFERENCES segments(id) ON DELETE CASCADE,
    modality TEXT NOT NULL CHECK(modality IN ('audio','video')),
    start_ms INTEGER NOT NULL,end_ms INTEGER NOT NULL,model TEXT NOT NULL,dimension INTEGER NOT NULL,vector BLOB NOT NULL,
    UNIQUE(segment_id,modality)
);
CREATE INDEX IF NOT EXISTS multimodal_video ON multimodal_vectors(video_id,model);
CREATE TABLE IF NOT EXISTS multimodal_usage (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL,count INTEGER NOT NULL,
    PRIMARY KEY(user_id,day)
);
CREATE TABLE IF NOT EXISTS hierarchy_indexed (
    video_id INTEGER PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE
);
CREATE VIRTUAL TABLE IF NOT EXISTS segments_fts USING fts5(terms,content='segments',content_rowid='id');
CREATE TRIGGER IF NOT EXISTS segments_insert AFTER INSERT ON segments BEGIN
    INSERT INTO segments_fts(rowid,terms) VALUES(new.id,new.terms);
END;
CREATE TRIGGER IF NOT EXISTS segments_delete AFTER DELETE ON segments BEGIN
    INSERT INTO segments_fts(segments_fts,rowid,terms) VALUES('delete',old.id,old.terms);
END;
CREATE TABLE IF NOT EXISTS notifications (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    body TEXT NOT NULL,
    kind TEXT NOT NULL,
    target_id INTEGER,
    created_at INTEGER NOT NULL,
    read_at INTEGER
);
CREATE INDEX IF NOT EXISTS notifications_user ON notifications(user_id,id);
CREATE UNIQUE INDEX IF NOT EXISTS video_ready_notice ON notifications(user_id,course_id,kind,target_id) WHERE kind='video_ready';
CREATE TABLE IF NOT EXISTS media_cleanup (
    storage_id TEXT PRIMARY KEY,
    created_at INTEGER NOT NULL DEFAULT (unixepoch())
);
CREATE TRIGGER IF NOT EXISTS cleanup_unclaimed_upload AFTER DELETE ON uploads WHEN old.claimed=0 BEGIN
    INSERT OR IGNORE INTO media_cleanup(storage_id) VALUES(old.id);
END;
CREATE TRIGGER IF NOT EXISTS cleanup_deleted_video AFTER DELETE ON videos WHEN old.storage_id IS NOT NULL BEGIN
    INSERT OR IGNORE INTO media_cleanup(storage_id) VALUES(old.storage_id);
END;

CREATE TABLE IF NOT EXISTS conversations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS conversations_user ON conversations(user_id,course_id,id);
CREATE INDEX IF NOT EXISTS conversations_course ON conversations(course_id,user_id,id);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    request_id TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'web' CHECK(source IN ('web','line')),
    question TEXT NOT NULL,
    answer TEXT,
    status TEXT NOT NULL CHECK(status IN ('pending','answered','partial','refused','failed')),
    citation_ids TEXT NOT NULL DEFAULT '[]',
    error TEXT,
    revision INTEGER NOT NULL,
    attempt INTEGER NOT NULL DEFAULT 1,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    UNIQUE(conversation_id,request_id)
);
CREATE INDEX IF NOT EXISTS messages_conversation ON messages(conversation_id,id);
CREATE TABLE IF NOT EXISTS question_usage (
    message_id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL,
    month TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS usage_user_day ON question_usage(user_id,day);
CREATE INDEX IF NOT EXISTS usage_user_month ON question_usage(user_id,month);
CREATE INDEX IF NOT EXISTS usage_month ON question_usage(month);
CREATE TABLE IF NOT EXISTS faq_cache (
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    question TEXT NOT NULL,
    vector BLOB NOT NULL,
    dimension INTEGER NOT NULL,
    embedding_model TEXT NOT NULL,
    llm_model TEXT NOT NULL,
    answer TEXT NOT NULL,
    citation_ids TEXT NOT NULL,
    created_at INTEGER NOT NULL,
    hit_count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(course_id,revision,question,embedding_model,llm_model)
);
CREATE TABLE IF NOT EXISTS learning_resources (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    title TEXT NOT NULL,
    url TEXT NOT NULL,
    keywords TEXT NOT NULL,
    UNIQUE(course_id,url)
);
CREATE TABLE IF NOT EXISTS ai_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    provider TEXT NOT NULL,
    model TEXT NOT NULL,
    prompt_tokens INTEGER,
    completion_tokens INTEGER,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS ai_usage_time ON ai_usage(created_at,provider,model);
CREATE TRIGGER IF NOT EXISTS course_invalidate_faq AFTER UPDATE OF revision ON courses WHEN old.revision!=new.revision BEGIN
    DELETE FROM faq_cache WHERE course_id=new.id;
END;

CREATE TABLE IF NOT EXISTS watch_progress (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    watched_ms INTEGER NOT NULL DEFAULT 0,
    first_open_at INTEGER NOT NULL,
    last_open_at INTEGER NOT NULL,
    completed_at INTEGER,
    PRIMARY KEY(user_id,course_id,video_id)
);
CREATE TABLE IF NOT EXISTS avatars (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    content BLOB NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS reports (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    severity TEXT NOT NULL CHECK(severity IN ('low','medium','high','critical')),
    description TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'open' CHECK(status IN ('open','processing','resolved','closed')),
    note TEXT NOT NULL DEFAULT '',
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS reports_user ON reports(user_id,id);
CREATE INDEX IF NOT EXISTS reports_status ON reports(status,id);
CREATE TABLE IF NOT EXISTS report_images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    report_id INTEGER NOT NULL REFERENCES reports(id) ON DELETE CASCADE,
    content BLOB NOT NULL
);
CREATE INDEX IF NOT EXISTS report_images_report ON report_images(report_id,id);
CREATE TABLE IF NOT EXISTS line_bind_codes (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    digest TEXT NOT NULL UNIQUE,
    course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS line_bindings (
    line_id TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
    conversation_id INTEGER REFERENCES conversations(id) ON DELETE SET NULL,
    selecting INTEGER NOT NULL DEFAULT 0 CHECK(selecting IN (0,1)),
    linked_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS line_login_states (
    state_hash TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    session_hash TEXT NOT NULL REFERENCES sessions(token_hash) ON DELETE CASCADE,
    course_id INTEGER REFERENCES courses(id) ON DELETE CASCADE,
    nonce TEXT NOT NULL, verifier TEXT NOT NULL,
    replace_existing INTEGER NOT NULL CHECK(replace_existing IN (0,1)),
    claimed INTEGER NOT NULL DEFAULT 0 CHECK(claimed IN (0,1)),
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS line_login_expiry ON line_login_states(expires);
CREATE TABLE IF NOT EXISTS line_menu_jobs (
    line_id TEXT PRIMARY KEY,
    generation INTEGER NOT NULL DEFAULT 1,
    next_attempt INTEGER NOT NULL DEFAULT 0
);
CREATE TRIGGER IF NOT EXISTS line_menu_linked AFTER INSERT ON line_bindings BEGIN
    INSERT INTO line_menu_jobs(line_id) VALUES(new.line_id) ON CONFLICT(line_id) DO UPDATE SET generation=generation+1,next_attempt=0;
END;
CREATE TRIGGER IF NOT EXISTS line_menu_unlinked AFTER DELETE ON line_bindings BEGIN
    INSERT INTO line_menu_jobs(line_id) VALUES(old.line_id) ON CONFLICT(line_id) DO UPDATE SET generation=generation+1,next_attempt=0;
END;
CREATE TABLE IF NOT EXISTS line_events (
    event_id TEXT PRIMARY KEY,
    state TEXT NOT NULL CHECK(state IN ('processing','ready','done')),
    result TEXT,
    updated_at INTEGER NOT NULL
);
CREATE TRIGGER IF NOT EXISTS line_scope_revoked AFTER UPDATE OF active ON enrollments WHEN new.active=0 BEGIN
    UPDATE line_bindings SET course_id=NULL,conversation_id=NULL,selecting=0 WHERE user_id=new.user_id AND course_id=new.course_id;
END;
CREATE TRIGGER IF NOT EXISTS line_scope_unpublished AFTER UPDATE OF status ON courses WHEN new.status!='published' BEGIN
    UPDATE line_bindings SET course_id=NULL,conversation_id=NULL,selecting=0 WHERE course_id=new.id;
END;
CREATE TRIGGER IF NOT EXISTS line_account_disabled AFTER UPDATE OF active,role ON users WHEN new.active=0 OR new.role!='student' BEGIN
    DELETE FROM line_bindings WHERE user_id=new.id;
    DELETE FROM line_bind_codes WHERE user_id=new.id;
END;
CREATE TABLE IF NOT EXISTS password_resets (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    digest TEXT NOT NULL,
    expires INTEGER NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS watch_ranges (
    user_id INTEGER NOT NULL,
    course_id INTEGER NOT NULL,
    video_id INTEGER NOT NULL,
    start_ms INTEGER NOT NULL,
    end_ms INTEGER NOT NULL CHECK(end_ms>start_ms),
    PRIMARY KEY(user_id,course_id,video_id,start_ms),
    FOREIGN KEY(user_id,course_id,video_id) REFERENCES watch_progress(user_id,course_id,video_id) ON DELETE CASCADE
);


CREATE TABLE IF NOT EXISTS short_scripts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    topic TEXT NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('draft','approved','abandoned')),
    current_version INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS short_scripts_course ON short_scripts(course_id,id);
CREATE TABLE IF NOT EXISTS short_versions (
    script_id INTEGER NOT NULL REFERENCES short_scripts(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    revision INTEGER NOT NULL,
    evidence TEXT NOT NULL,
    content TEXT NOT NULL,
    feedback TEXT NOT NULL,
    actor_id INTEGER NOT NULL REFERENCES users(id),
    created_at INTEGER NOT NULL,
    PRIMARY KEY(script_id,version)
);
CREATE TABLE IF NOT EXISTS short_reviews (
    id INTEGER PRIMARY KEY,
    script_id INTEGER NOT NULL REFERENCES short_scripts(id) ON DELETE CASCADE,
    version INTEGER NOT NULL,
    action TEXT NOT NULL,
    feedback TEXT NOT NULL,
    actor_id INTEGER NOT NULL REFERENCES users(id),
    created_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS youtube_cleanup (
    youtube_id TEXT PRIMARY KEY,
    attempted_at INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS media_consents (
    course_id INTEGER PRIMARY KEY REFERENCES courses(id) ON DELETE CASCADE,
    terms_version INTEGER NOT NULL,granted INTEGER NOT NULL CHECK(granted IN (0,1)),
    actor_id INTEGER NOT NULL REFERENCES users(id),updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS short_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    script_id INTEGER NOT NULL REFERENCES short_scripts(id) ON DELETE CASCADE,
    script_version INTEGER NOT NULL,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    storage_id TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    production_mode TEXT NOT NULL DEFAULT 'synthetic' CHECK(production_mode IN ('synthetic','recut')),
    status TEXT NOT NULL CHECK(status IN ('queued','uploading','uploaded','upload_failed','upload_unknown','published','rejected')),
    youtube_id TEXT UNIQUE,
    playable INTEGER NOT NULL DEFAULT 0 CHECK(playable IN (0,1)),
    review_version INTEGER NOT NULL,
    reason TEXT,
    error TEXT,
    published_at INTEGER,
    archived_at INTEGER,
    archive_reason TEXT,
    checked_at INTEGER NOT NULL DEFAULT 0,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    FOREIGN KEY(script_id,script_version) REFERENCES short_versions(script_id,version)
);
CREATE INDEX IF NOT EXISTS short_assets_wall ON short_assets(status,playable,published_at DESC,id DESC);
CREATE TRIGGER IF NOT EXISTS short_asset_cleanup AFTER DELETE ON short_assets BEGIN
    INSERT OR IGNORE INTO media_cleanup(storage_id) VALUES(old.storage_id);
    DELETE FROM uploads WHERE id=old.storage_id;
    INSERT OR IGNORE INTO youtube_cleanup(youtube_id) SELECT old.youtube_id WHERE old.youtube_id IS NOT NULL;
END;

CREATE TABLE IF NOT EXISTS short_generation_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    topic TEXT NOT NULL, revision INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','running','completed','failed','cancelled')),
    script_id INTEGER REFERENCES short_scripts(id) ON DELETE SET NULL,
    error TEXT, created_at INTEGER NOT NULL, updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS short_generation_queue ON short_generation_jobs(status,id);
CREATE TABLE IF NOT EXISTS short_render_jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    script_id INTEGER NOT NULL REFERENCES short_scripts(id) ON DELETE CASCADE,
    script_version INTEGER NOT NULL,
    owner_id INTEGER NOT NULL REFERENCES users(id),
    asset_id INTEGER REFERENCES short_assets(id) ON DELETE SET NULL,
    render_mode TEXT NOT NULL DEFAULT 'synthetic' CHECK(render_mode IN ('synthetic','recut')),
    status TEXT NOT NULL CHECK(status IN ('pending','rendering','completed','failed')),
    attempt INTEGER NOT NULL DEFAULT 0,
    error TEXT,
    created_at INTEGER NOT NULL,
    updated_at INTEGER NOT NULL,
    UNIQUE(script_id,script_version),
    FOREIGN KEY(script_id,script_version) REFERENCES short_versions(script_id,version)
);
CREATE INDEX IF NOT EXISTS short_render_pending ON short_render_jobs(status,id);

CREATE TABLE IF NOT EXISTS quizzes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    video_id INTEGER NOT NULL REFERENCES videos(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    status TEXT NOT NULL CHECK(status IN ('pending','ready','failed')),
    content TEXT,
    attempt INTEGER NOT NULL DEFAULT 1,
    updated_at INTEGER NOT NULL,
    UNIQUE(course_id,video_id,revision)
);
CREATE TABLE IF NOT EXISTS quiz_usage (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS quiz_usage_day ON quiz_usage(day,user_id);
CREATE TABLE IF NOT EXISTS classroom_usage (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS classroom_usage_day ON classroom_usage(day,user_id);
CREATE TABLE IF NOT EXISTS lab_usage (
    id INTEGER PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    day TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS lab_usage_day ON lab_usage(day,user_id);
CREATE TABLE IF NOT EXISTS study_materials (
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    scope TEXT NOT NULL CHECK(scope IN ('message','video')),
    scope_id INTEGER NOT NULL,
    mode TEXT NOT NULL,
    content TEXT NOT NULL,
    PRIMARY KEY(course_id,revision,scope,scope_id,mode)
);
CREATE TRIGGER IF NOT EXISTS course_invalidate_study AFTER UPDATE OF revision ON courses WHEN old.revision!=new.revision BEGIN
    DELETE FROM study_materials WHERE course_id=new.id;
END;
CREATE TRIGGER IF NOT EXISTS message_delete_study AFTER DELETE ON messages BEGIN
    DELETE FROM study_materials WHERE scope='message' AND scope_id=old.id;
END;
CREATE TABLE IF NOT EXISTS reverse_classroom_sessions (
    id TEXT PRIMARY KEY,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    evidence_ids TEXT NOT NULL,
    content TEXT NOT NULL,
    updated_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS reverse_classroom_expiry ON reverse_classroom_sessions(updated_at);

CREATE TABLE IF NOT EXISTS quiz_attempts (
    id INTEGER PRIMARY KEY,
    quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    score INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS lecture_youtube (
    video_id INTEGER PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK(status IN ('uploading','uploaded','upload_failed','upload_unknown')),
    youtube_id TEXT UNIQUE,
    error TEXT,
    updated_at INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS lecture_youtube_jobs (
    video_id INTEGER PRIMARY KEY REFERENCES videos(id) ON DELETE CASCADE,
    course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    actor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    ai_disclosed INTEGER NOT NULL CHECK(ai_disclosed IN (0,1)),
    created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS lecture_youtube_jobs_created ON lecture_youtube_jobs(created_at,video_id);
CREATE TRIGGER IF NOT EXISTS lecture_youtube_cleanup AFTER DELETE ON lecture_youtube
WHEN old.youtube_id IS NOT NULL BEGIN
    INSERT OR IGNORE INTO youtube_cleanup(youtube_id) VALUES(old.youtube_id);
END;
