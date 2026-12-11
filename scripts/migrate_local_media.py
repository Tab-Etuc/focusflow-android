"""One-time SQLite schema migration to first-party media, with a verified private backup."""
import argparse
from pathlib import Path
import re
import sqlite3
import time

REMOVED_TABLES = ("line_bind_codes", "line_bindings", "line_events", "password_resets",
                  "lecture_youtube", "youtube_cleanup")
REMOVED_TRIGGERS = ("line_scope_revoked", "line_scope_unpublished", "line_account_disabled",
                    "lecture_youtube_cleanup")


def migrate(path: Path):
    if not path.is_file():
        raise FileNotFoundError(path)
    schema = (Path(__file__).resolve().parents[1] / "backend/schema.sql").read_text()
    with sqlite3.connect(path, timeout=10, isolation_level=None) as conn:
        columns = {row[1] for row in conn.execute("PRAGMA table_info(videos)")}
        if "source_kind" not in columns:
            print("Database already uses local media schema")
            return
        # Refuse to discard any real external content. This installation has only local media.
        if conn.execute("SELECT 1 FROM videos WHERE source_kind!='local' OR storage_id IS NULL LIMIT 1").fetchone():
            raise RuntimeError("Cannot migrate external-only videos without their original files")
        if conn.execute("SELECT 1 FROM short_assets WHERE youtube_id IS NOT NULL OR status NOT IN ('queued','uploaded','published','rejected') LIMIT 1").fetchone():
            raise RuntimeError("Cannot migrate external-only short assets without review")
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok" or conn.execute("PRAGMA foreign_key_check").fetchone():
            raise RuntimeError("Existing database failed integrity check")
        folder = path.parent.parent / "backups"
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        backup_path = folder / ("local-media-" + str(time.time_ns()) + ".db")
        with sqlite3.connect(backup_path) as backup:
            conn.backup(backup)
            assert backup.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        backup_path.chmod(0o600)
        counts = {table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                  for table in ("users", "courses", "videos", "short_assets", "segments", "messages",
                                "course_videos", "short_render_jobs", "short_scripts", "enrollments")}
        conn.execute("PRAGMA foreign_keys=OFF")
        conn.execute("BEGIN EXCLUSIVE")
        try:
            for trigger in (*REMOVED_TRIGGERS, "short_asset_cleanup", "cleanup_deleted_video"):
                conn.execute(f"DROP TRIGGER IF EXISTS {trigger}")
            for table in REMOVED_TABLES:
                conn.execute(f"DROP TABLE IF EXISTS {table}")
            for table in ("videos", "short_assets"):
                definition = re.search(rf"CREATE TABLE IF NOT EXISTS {table} \(.*?\n\);", schema, re.S).group()
                conn.execute(definition.replace(f"EXISTS {table} (", f"EXISTS new_{table} (", 1))
                fields = ",".join(row[1] for row in conn.execute(f"PRAGMA table_info(new_{table})"))
                conn.execute(f"INSERT INTO new_{table} ({fields}) SELECT {fields} FROM {table}")
                old_seq = conn.execute("SELECT seq FROM sqlite_sequence WHERE name=?", (table,)).fetchone()
                conn.execute(f"DROP TABLE {table}")
                conn.execute(f"ALTER TABLE new_{table} RENAME TO {table}")
                if old_seq:
                    conn.execute("UPDATE sqlite_sequence SET seq=max(seq,?) WHERE name=?", (old_seq[0], table))
            # Recreate the original indexes and triggers without an implicit transaction commit.
            statement = ""
            for line in schema.splitlines(keepends=True):
                statement += line
                if sqlite3.complete_statement(statement):
                    conn.execute(statement)
                    statement = ""
            assert not statement.strip()
            if conn.execute("PRAGMA foreign_key_check").fetchone():
                raise RuntimeError("Migration failed foreign-key validation")
            for table, count in counts.items():
                assert conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == count, table
            assert conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
            conn.commit()
        except BaseException:
            conn.rollback()
            raise
        finally:
            conn.execute("PRAGMA foreign_keys=ON")
    print("Local media migration verified; preserved", counts, "backup:", backup_path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path)
    migrate(parser.parse_args().database.resolve())
