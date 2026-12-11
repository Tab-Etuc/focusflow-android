"""Run the classroom UI against real HTTP, isolated SQLite, and the configured model."""
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

import httpx


def main():
    root = Path(__file__).resolve().parents[1]
    (root / "data/releases").mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="focusflow-classroom-") as directory:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        url = f"http://127.0.0.1:{port}"
        env = {**os.environ, "FOCUSFLOW_DATA_DIR": directory,
               "FOCUSFLOW_WEB_URL": url, "FOCUSFLOW_CLASSROOM_LIVE": "1"}
        server = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "backend.main:app", "--host", "127.0.0.1", "--port", str(port)],
            cwd=root, env=env,
        )
        try:
            for _ in range(50):
                try:
                    response = httpx.get(url + "/health", timeout=1)
                    if response.status_code == 200:
                        if not response.json()["ai_configured"]["llm"]:
                            raise RuntimeError("Configure an LLM before the live smoke test")
                        break
                except httpx.HTTPError:
                    pass
                time.sleep(.2)
            else:
                raise RuntimeError("Classroom API did not start")
            subprocess.run(["npm", "run", "test:e2e", "--", "classroom.spec.ts"],
                           cwd=root / "web", env=env, check=True, timeout=300)
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait()


if __name__ == "__main__":
    main()
