"""Run real Android UI tests on a dedicated emulator and disposable live API."""
from pathlib import Path
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time

import httpx


def main():
    root=Path(__file__).resolve().parents[1]
    sdk=Path(os.environ.get("ANDROID_HOME",str(Path.home()/"Android/Sdk")))
    serial=os.environ.get("ANDROID_SERIAL","emulator-5556")
    if not serial.startswith("emulator-"):
        raise SystemExit("Use a dedicated test emulator, never an everyday device")
    adb=[str(sdk/"platform-tools/adb"),"-s",serial]
    with socket.socket() as probe:
        probe.bind(("127.0.0.1",0))
        port=probe.getsockname()[1]
    with tempfile.TemporaryDirectory(prefix="focusflow-android-smoke-") as tmp:
        password=secrets.token_hex(16)
        env={**os.environ,"FOCUSFLOW_DATA_DIR":str(Path(tmp)/"focusflow-ui-test"),
             "FOCUSFLOW_UI_PASSWORD":password,"ANDROID_HOME":str(sdk),"ANDROID_SERIAL":serial}
        subprocess.run([sys.executable,"-m","scripts.seed_android_smoke"],env=env,cwd=root,check=True,timeout=60)
        with (Path(tmp)/"server.log").open("w+") as log:
            process=subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port",str(port)],
                                     env=env,cwd=root,stdout=log,stderr=log)
            try:
                for _ in range(100):
                    try:
                        if httpx.get(f"http://127.0.0.1:{port}/health",timeout=1).status_code==200:
                            break
                    except httpx.HTTPError:
                        time.sleep(.1)
                else:
                    raise RuntimeError("Test API did not start")
                subprocess.run(adb+["reverse",f"tcp:{port}",f"tcp:{port}"],check=True)
                # Test emulator only; remove a potentially differently signed release APK.
                subprocess.run(adb+["uninstall","tw.focusflow.android"],capture_output=True)
                selected=os.environ.get("FOCUSFLOW_UI_TEST")
                selection=[f"-Pandroid.testInstrumentationRunnerArguments.class={selected}"] if selected else []
                result=subprocess.run(["./gradlew",":app:connectedDebugAndroidTest",*selection,
                                       f"-Pandroid.testInstrumentationRunnerArguments.endpoint=http://127.0.0.1:{port}",
                                       f"-Pandroid.testInstrumentationRunnerArguments.smoke_password={password}",
                                       "--console=plain"],cwd=root/"android",env=env,timeout=480)
                if result.returncode:
                    log.seek(0)
                    print(log.read()[-8000:])
                    raise SystemExit(result.returncode)
            finally:
                subprocess.run(adb+["reverse","--remove",f"tcp:{port}"],capture_output=True)
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()


if __name__=="__main__":
    main()
