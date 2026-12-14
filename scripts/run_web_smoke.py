"""Run a real browser against an isolated FocusFlow backend and its actual worker."""
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import uuid

import httpx

from backend.db import Database


def main():
    root = Path(__file__).resolve().parents[1]
    release = root / "data/releases"
    release.mkdir(parents=True, exist_ok=True)
    tutorial = release / "focusflow-tutorial.mp4"
    if not tutorial.is_file():
        subprocess.run([sys.executable, "-m", "scripts.render_tutorial_sample"], cwd=root, check=True, timeout=120)
    with tempfile.TemporaryDirectory(prefix="focusflow-web-smoke-") as directory:
        directory = Path(directory)
        seed = directory / "focusflow-ui-web"
        media = directory / "tutorial.mp4"
        shutil.copyfile(tutorial, media)
        env = {**os.environ, "FOCUSFLOW_DATA_DIR": str(seed),
               "FOCUSFLOW_UI_PASSWORD": uuid.uuid4().hex, "FOCUSFLOW_DEMO_MEDIA": str(media),
               "FOCUSFLOW_UI_LIVE_QUIZ": os.getenv("FOCUSFLOW_UI_LIVE_QUIZ", "0")}
        env.pop("FOCUSFLOW_NATIVE_SMOKE", None)
        subprocess.run([sys.executable, "-m", "scripts.seed_smoke"], cwd=root, env=env, check=True, timeout=150)
        db = Database(seed)
        with db.transaction() as conn:
            row = conn.execute("SELECT * FROM short_versions ORDER BY script_id LIMIT 1").fetchone()
            course = conn.execute("SELECT * FROM short_scripts WHERE id=?", (row["script_id"],)).fetchone()
            topic = "第二支 SQL 教學"
            identifier = conn.execute(
                "INSERT INTO short_scripts(course_id,owner_id,topic,status,current_version,created_at) VALUES(?,?,?,'approved',1,?)",
                (course["course_id"], course["owner_id"], topic, int(time.time())),
            ).lastrowid
            script = json.loads(row["content"])
            script["title"] = topic
            conn.execute(
                "INSERT INTO short_versions(script_id,version,revision,evidence,content,feedback,actor_id,created_at) VALUES(?,1,?,?,?,?,?,?)",
                (identifier,row["revision"],row["evidence"],json.dumps(script,ensure_ascii=False),"",course["owner_id"],int(time.time())),
            )
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        env["FOCUSFLOW_WEB_URL"] = url
        with (release/"web-smoke-server.log").open("w") as server_log, (release/"web-smoke-worker.log").open("w") as worker_log:
            server = subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port",str(port),"--no-access-log"],
                                      cwd=root,env=env,stdout=server_log,stderr=subprocess.STDOUT)
            worker = None
            try:
                for _ in range(60):
                    try:
                        if httpx.get(url+"/health", timeout=1).status_code==200:
                            break
                    except httpx.HTTPError:
                        pass
                    time.sleep(.5)
                else:
                    raise RuntimeError("Web smoke API did not start")
                worker = subprocess.Popen([sys.executable,"-m","backend.worker"],cwd=root,env=env,stdout=worker_log,stderr=subprocess.STDOUT)
                specs = sys.argv[1:] or ["demo.spec.ts" if env.get("FOCUSFLOW_DEMO_OUTPUT") else "live.spec.ts"]
                # Playwright clears its output directory at startup; concurrent
                # smoke runs must not share it.
                output = release / "web-smoke-results" / directory.name
                command = ["npm", "run", "test:e2e", "--", *specs, "--output", str(output)]
                subprocess.run(command, cwd=root/"web", env=env, check=True, timeout=650)
            finally:
                for process in (worker,server):
                    if process is not None:
                        process.terminate()
                        try:
                            process.wait(timeout=15)
                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait()


if __name__ == "__main__":
    main()
