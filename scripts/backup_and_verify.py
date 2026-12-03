"""Make a private consistent backup during a short FocusFlow-only maintenance window."""
from datetime import datetime, timezone
import hashlib
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import time

import httpx


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def main():
    root=Path(__file__).resolve().parents[1]
    source=root/"data/production"
    if not (source/"focusflow.db").is_file():
        raise SystemExit("Production database missing")
    destination=root/"data/backups"/datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    destination.mkdir(parents=True,exist_ok=False,mode=0o700)
    uid=os.getuid()
    env={**os.environ,"XDG_RUNTIME_DIR":f"/run/user/{uid}","DBUS_SESSION_BUS_ADDRESS":f"unix:path=/run/user/{uid}/bus"}
    units=["focusflow-android-api.service","focusflow-android-worker.service"]
    def service(action):
        subprocess.run(["systemctl","--user",action,*units],env=env,check=True,timeout=30)
    try:
        service("stop")
        with sqlite3.connect(source/"focusflow.db") as original, sqlite3.connect(destination/"focusflow.db") as backup:
            original.backup(backup)
            assert backup.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert not backup.execute("PRAGMA foreign_key_check").fetchall()
            media=backup.execute("SELECT storage_id,source_key FROM videos WHERE source_kind='local'").fetchall()
        if (source/"uploads").exists():
            shutil.copytree(source/"uploads",destination/"uploads")
        for storage,source_key in media:
            if digest(destination/"uploads"/storage)!=source_key.removeprefix("sha256:"):
                raise RuntimeError("Media checksum mismatch")
        (destination/"focusflow.db").chmod(0o600)
        print("Backup verified:",destination,"media files",len(media))
    finally:
        service("start")
    for _ in range(30):
        try:
            if httpx.get("http://127.0.0.1:8766/health",timeout=2).status_code==200:
                print("API restored and healthy")
                return
        except httpx.HTTPError:
            time.sleep(.2)
    raise RuntimeError("API failed post-backup health check")


if __name__=="__main__":
    main()
