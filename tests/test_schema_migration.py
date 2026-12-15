import sqlite3
from pathlib import Path

from backend.db import Database


def test_upgrade_local_media_keeps_existing_rows_and_foreign_keys(tmp_path):
    schema = (Path(__file__).parents[1] / "backend" / "schema.sql").read_text()
    # Recreate the previous local-only definitions while keeping the rest of
    # the current schema, including foreign keys from the worker and progress.
    legacy = schema.replace(
        "    source_kind TEXT NOT NULL DEFAULT 'local' CHECK(source_kind IN ('local','youtube')),\n", ""
    ).replace("    youtube_id TEXT,\n", "").replace(
        "    status TEXT NOT NULL CHECK(status IN ('queued','uploading','uploaded','upload_failed','upload_unknown','published','rejected')),",
        "    status TEXT NOT NULL CHECK(status IN ('queued','uploaded','published','rejected')),"
    ).replace("    youtube_id TEXT UNIQUE,\n    playable INTEGER NOT NULL DEFAULT 0 CHECK(playable IN (0,1)),\n", "").replace(
        "    checked_at INTEGER NOT NULL DEFAULT 0,\n", ""
    ).replace("short_assets(status,playable,published_at DESC,id DESC)", "short_assets(status,published_at DESC,id DESC)").replace(
        "    INSERT OR IGNORE INTO youtube_cleanup(youtube_id) SELECT old.youtube_id WHERE old.youtube_id IS NOT NULL;\n", ""
    )
    with sqlite3.connect(tmp_path / "focusflow.db") as conn:
        conn.executescript(legacy)
        conn.execute("INSERT INTO users(id,name,email,password,role,created_at) VALUES(1,'Teacher','teacher@example.test','hash','teacher',1)")
        conn.execute("INSERT INTO courses(id,owner_id,name,status,created_at,updated_at) VALUES(1,1,'SQL','published',1,1)")
        conn.execute("INSERT INTO videos(id,owner_id,title,source_key,storage_id,status,created_at,updated_at) VALUES(7,1,'Lesson','local:demo','media','completed',1,1)")
        conn.execute("INSERT INTO course_videos(course_id,video_id) VALUES(1,7)")
        conn.execute("INSERT INTO video_captions(video_id,content,duration_ms,updated_at) VALUES(7,'captions',2000,1)")
        conn.execute("INSERT INTO short_scripts(id,course_id,owner_id,topic,status,current_version,created_at) VALUES(1,1,1,'JOIN','approved',1,1)")
        conn.execute("INSERT INTO short_versions(script_id,version,revision,evidence,content,feedback,actor_id,created_at) VALUES(1,1,1,'[]','{}','',1,1)")
        conn.execute("INSERT INTO short_assets(id,course_id,script_id,script_version,owner_id,storage_id,title,status,review_version,published_at,created_at,updated_at) VALUES(9,1,1,1,1,'short','Short','published',1,1,1,1)")
        conn.execute("INSERT INTO short_render_jobs(course_id,script_id,script_version,owner_id,asset_id,status,created_at,updated_at) VALUES(1,1,1,1,9,'completed',1,1)")
        conn.execute("UPDATE sqlite_sequence SET seq=30 WHERE name='videos'")

    for _ in range(2):
        db = Database(tmp_path)
        with db.snapshot() as conn:
            assert tuple(conn.execute("SELECT source_kind,storage_id,youtube_id FROM videos WHERE id=7").fetchone()) == ("local","media",None)
            assert conn.execute("SELECT video_id FROM course_videos").fetchone()[0] == 7
            assert conn.execute("SELECT video_id FROM video_captions").fetchone()[0] == 7
            assert tuple(conn.execute("SELECT status,playable,youtube_id FROM short_assets WHERE id=9").fetchone()) == ("published",1,None)
            assert conn.execute("SELECT asset_id FROM short_render_jobs").fetchone()[0] == 9
            assert conn.execute("SELECT seq FROM sqlite_sequence WHERE name='videos'").fetchone()[0] == 30
            assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    with db.transaction() as conn:
        cursor = conn.execute("INSERT INTO videos(owner_id,title,source_kind,source_key,youtube_id,created_at,updated_at) VALUES(1,'YouTube','youtube','youtube:abcdefghijk','abcdefghijk',1,1)")
        assert cursor.lastrowid == 31
        conn.execute("UPDATE short_assets SET status='uploading' WHERE id=9")
