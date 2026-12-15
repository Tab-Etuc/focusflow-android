"""Verify a real FocusFlow backup in an isolated loopback HTTP server."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

import httpx


def verify_snapshot(source: Path):
    database = source / "focusflow.db"
    if not database.is_file():
        raise ValueError("Backup database is missing")
    with closing(sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)) as conn:
        if conn.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Backup integrity check failed")
        if conn.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Backup foreign key check failed")
        media = conn.execute(
            "SELECT storage_id, source_key FROM videos WHERE source_kind='local'"
        ).fetchall()
        counts = {table: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                  for table in ("users", "courses", "enrollments", "videos", "segments", "messages")}
    for storage, source_key in media:
        if not storage or Path(storage).name != storage:
            raise ValueError("Invalid media storage ID")
        with (source / "uploads" / storage).open("rb") as stream:
            if "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest() != source_key:
                raise ValueError("Backup media checksum failed")
    return counts, len(media)


def drill(source: Path, accounts: dict):
    source = source.resolve(strict=True)
    started = time.monotonic()
    counts, media_count = verify_snapshot(source)
    root = Path(__file__).resolve().parents[1]
    with TemporaryDirectory(prefix="focusflow-restore-") as temporary:
        directory = Path(temporary) / "restored"
        shutil.copytree(source, directory)
        if verify_snapshot(directory) != (counts, media_count):
            raise RuntimeError("Restored snapshot differs from backup")
        with socket.socket() as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        # Do not load the production env or start the worker/external integrations.
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("FOCUSFLOW_", "LLM_", "EMBEDDING_", "LINE_", "YOUTUBE_", "SMTP_"))}
        env["FOCUSFLOW_DATA_DIR"] = str(directory)
        env["PYTHONPATH"] = str(root)
        process = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=temporary, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        try:
            with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=10) as client:
                for _ in range(100):
                    if process.poll() is not None:
                        raise RuntimeError("Restored API exited")
                    try:
                        if client.get("/health").status_code == 200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(.1)
                else:
                    raise RuntimeError("Restored API did not start")
                def login(role):
                    data = {key: accounts[role][key] for key in ("email", "password")}
                    response = client.post("/auth/admin/login" if role == "admin" else "/auth/login",
                                           json={**data, "role": role})
                    response.raise_for_status()
                    return {"Authorization": "Bearer " + response.json()["access_token"]}
                teacher, student, admin = (login(role) for role in ("teacher", "student", "admin"))
                for headers in (teacher, student, admin):
                    client.get("/dashboard", headers=headers).raise_for_status()
                courses = client.get("/courses", headers=student)
                courses.raise_for_status()
                if not courses.json()["items"]:
                    raise RuntimeError("No restored enrolled course")
                # Confirm archived Q&A and byte-range media on a restored authorized lesson.
                checked = 0
                answered = 0
                media_path = None
                for course in courses.json()["items"]:
                    path = f"/courses/{course['id']}"
                    result = client.get(path + "/videos", headers=student)
                    result.raise_for_status()
                    for video in result.json()["items"]:
                        if video["source_kind"] != "local" or video["status"] != "completed":
                            continue
                        endpoint = path + f"/videos/{video['id']}"
                        transcript = client.get(endpoint + "/transcript", headers=student)
                        transcript.raise_for_status()
                        if not transcript.json()["items"]:
                            raise RuntimeError("Restored transcript missing")
                        response = client.get(endpoint + "/media", headers={**student, "Range": "bytes=0-31"})
                        if response.status_code != 206 or len(response.content) != 32:
                            raise RuntimeError("Restored range playback failed")
                        if client.get(endpoint + "/media").status_code != 401:
                            raise RuntimeError("Restored media allows anonymous access")
                        checked += 1
                        media_path = endpoint + "/media"
                    history = client.get(path + "/conversations", headers=student)
                    history.raise_for_status()
                    for conversation in history.json()["items"]:
                        messages = client.get(path + f"/conversations/{conversation['id']}/messages", headers=student)
                        messages.raise_for_status()
                        for message in messages.json()["items"]:
                            if message["status"] == "answered":
                                if not message["citations"]:
                                    raise RuntimeError("Restored answer lost citations")
                                answered += 1
                if not checked:
                    raise RuntimeError("No completed restored local video exercised")
                outsider = client.post("/auth/register", json={
                    "name": "Restore drill", "email": secrets.token_hex(8) + "@example.test",
                    "password": secrets.token_hex(16),
                })
                outsider.raise_for_status()
                headers = {"Authorization": "Bearer " + outsider.json()["access_token"]}
                response = client.get("/courses", headers=headers)
                response.raise_for_status()
                if response.json()["items"]:
                    raise RuntimeError("Unenrolled restored account sees courses")
                if client.get(media_path, headers=headers).status_code not in (403, 404):
                    raise RuntimeError("Unenrolled account can access restored media")
                if counts["messages"] and not answered:
                    raise RuntimeError("No archived answer exercised")
        finally:
            process.terminate()
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
    return {"snapshot_counts": counts, "media_checksums": media_count,
            "range_playback_checks": checked, "archived_answers": answered, "roles_verified": 3,
            "restore_seconds": round(time.monotonic()-started, 3)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--backup", type=Path, required=True)
    parser.add_argument("--accounts", type=Path, default=Path.home()/".config/focusflow/demo-credentials.json")
    args = parser.parse_args()
    print(json.dumps(drill(args.backup, json.loads(args.accounts.read_text())), ensure_ascii=False))


if __name__ == "__main__":
    main()
