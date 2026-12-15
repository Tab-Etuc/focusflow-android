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
            })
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
