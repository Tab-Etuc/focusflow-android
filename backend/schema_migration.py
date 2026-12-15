"""Transactional upgrade from the local-only media schema to optional YouTube."""
import sqlite3


def _columns(conn, table):
    return {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}


def _rebuild(conn, schema, table, additions):
    # Table names and expressions are internal constants, never user input.
    temporary = "_focusflow_upgrade_" + table
    marker = f"CREATE TABLE IF NOT EXISTS {table} ("
    definition = schema.split(marker, 1)[1].split("\n);", 1)[0]
    sequence = conn.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (table,)).fetchone()
    conn.execute(f"CREATE TABLE {temporary} ({definition}\n)")
    existing = _columns(conn, table)
    target = [row["name"] for row in conn.execute(f"PRAGMA table_info({temporary})")]
    names = ",".join(target)
    values = ",".join(name if name in existing else additions[name] for name in target)
    conn.execute(f"INSERT INTO {temporary}({names}) SELECT {values} FROM {table}")
    conn.execute(f"DROP TABLE {table}")
    conn.execute(f"ALTER TABLE {temporary} RENAME TO {table}")
    if sequence:
        current = conn.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (table,)).fetchone()
        if current:
            conn.execute("UPDATE sqlite_sequence SET seq=max(seq,?) WHERE name=?", (sequence[0], table))
        else:
            conn.execute("INSERT INTO sqlite_sequence(name,seq) VALUES(?,?)", (table, sequence[0]))


def _apply_schema(conn, schema):
    statement = ""
    for line in schema.splitlines(keepends=True):
        statement += line
        if sqlite3.complete_statement(statement):
            conn.execute(statement)
            statement = ""
    if statement.strip():
        raise RuntimeError("Incomplete FocusFlow schema")


def initialize_schema(conn, schema):
    # SQLite cannot change CHECK/NOT NULL constraints with ADD COLUMN. Rebuild
    # the two media tables without cascading deletes, preserving IDs and FKs.
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.execute("PRAGMA legacy_alter_table=ON")
    conn.execute("BEGIN IMMEDIATE")
    try:
        videos = _columns(conn, "videos")
        if videos and "source_kind" not in videos:
            _rebuild(conn, schema, "videos", {"source_kind": "'local'", "youtube_id": "NULL"})
        shorts = _columns(conn, "short_assets")
        if shorts and "youtube_id" not in shorts:
            _rebuild(conn, schema, "short_assets", {
                "youtube_id": "NULL",
                "playable": "CASE WHEN status='published' THEN 1 ELSE 0 END",
                "checked_at": "0",
                "archived_at": "NULL",
                "archive_reason": "NULL",
                "production_mode": "'synthetic'",
            })
        messages = _columns(conn, "messages")
        if messages and "source" not in messages:
            conn.execute("ALTER TABLE messages ADD COLUMN source TEXT NOT NULL DEFAULT 'web' CHECK(source IN ('web','line'))")
        faq = _columns(conn, "faq_cache")
        if faq and "hit_count" not in faq:
            conn.execute("ALTER TABLE faq_cache ADD COLUMN hit_count INTEGER NOT NULL DEFAULT 0")
        shorts = _columns(conn, "short_assets")
        if shorts and "archived_at" not in shorts:
            conn.execute("ALTER TABLE short_assets ADD COLUMN archived_at INTEGER")
            conn.execute("ALTER TABLE short_assets ADD COLUMN archive_reason TEXT")
        if shorts and "production_mode" not in shorts:
            conn.execute("ALTER TABLE short_assets ADD COLUMN production_mode TEXT NOT NULL DEFAULT 'synthetic' CHECK(production_mode IN ('synthetic','recut'))")
        renders = _columns(conn,"short_render_jobs")
        if renders and "render_mode" not in renders:
            conn.execute("ALTER TABLE short_render_jobs ADD COLUMN render_mode TEXT NOT NULL DEFAULT 'synthetic' CHECK(render_mode IN ('synthetic','recut'))")
        login_states = _columns(conn, "line_login_states")
        if login_states and "claimed" not in login_states:
            conn.execute("ALTER TABLE line_login_states ADD COLUMN claimed INTEGER NOT NULL DEFAULT 0 CHECK(claimed IN (0,1))")
        multimodal = _columns(conn, "multimodal_jobs")
        if multimodal and "claim_token" not in multimodal:
            conn.execute("ALTER TABLE multimodal_jobs ADD COLUMN claim_token TEXT")
            conn.execute("UPDATE multimodal_jobs SET status='failed',error='index_interrupted' WHERE status='running'")
        _apply_schema(conn, schema)
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("FocusFlow schema upgrade failed foreign-key validation")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.execute("PRAGMA legacy_alter_table=OFF")
        conn.execute("PRAGMA foreign_keys=ON")
