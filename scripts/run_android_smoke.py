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
                # Test emulator only; normal UI tests remove a potentially differently signed release APK.
                if not os.getenv("FOCUSFLOW_DEMO_OUTPUT"):
                    subprocess.run(adb+["uninstall","tw.focusflow.android"],capture_output=True)
                selected=os.environ.get("FOCUSFLOW_UI_TEST")
                selection=[f"-Pandroid.testInstrumentationRunnerArguments.class={selected}"] if selected else []
                if os.getenv("FOCUSFLOW_DEMO_OUTPUT"):
                    subprocess.run(["./gradlew",":app:assembleDebug",":app:assembleDebugAndroidTest","--console=plain"],
                                   cwd=root/"android",env=env,check=True,timeout=180)
                    build=root/"android/app/build/outputs/apk"
                    for apk in (build/"debug/app-debug.apk",build/"androidTest/debug/app-debug-androidTest.apk"):
                        install=subprocess.run(adb+["install","-r","-t",str(apk)],capture_output=True,text=True,timeout=180)
                        if install.returncode and "UPDATE_INCOMPATIBLE" in install.stderr:
                            for package in ("tw.focusflow.android.test","tw.focusflow.android"):
                                subprocess.run(adb+["uninstall",package],capture_output=True,timeout=60)
                            subprocess.run(adb+["install","-r","-t",str(apk)],check=True,timeout=180)
                        else:
                            install.check_returncode()
                    # AOT is optional; normal accelerated emulators do not require it.
                    if os.getenv("FOCUSFLOW_DEMO_AOT")=="1":
                        for package in ("tw.focusflow.android","tw.focusflow.android.test"):
                            subprocess.run(adb+["shell","cmd","package","compile","-m","speed",package],
                                           check=True,timeout=240)
                    result=subprocess.run(adb+["shell","am","instrument","-w","-r",
                                               "-e","class",selected,
                                               "-e","endpoint",f"http://127.0.0.1:{port}",
                                               "-e","smoke_password",password,
                                               "-e","demo_stills",os.getenv("FOCUSFLOW_DEMO_STILLS","0"),
                                               "tw.focusflow.android.test/androidx.test.runner.AndroidJUnitRunner"],
                                          capture_output=True,text=True,timeout=480)
                    print(result.stdout)
                    if result.returncode or "OK (1 test)" not in result.stdout:
                        raise RuntimeError("Android demo instrumentation failed")
                else:
                    result=subprocess.run(["./gradlew",":app:connectedDebugAndroidTest",*selection,
                                           f"-Pandroid.testInstrumentationRunnerArguments.endpoint=http://127.0.0.1:{port}",
                                           f"-Pandroid.testInstrumentationRunnerArguments.smoke_password={password}",
                                           "--console=plain"],cwd=root/"android",env=env,timeout=480)
                if result.returncode:
                    log.seek(0)
                    print(log.read()[-8000:])
                    raise SystemExit(result.returncode)
                if output:=os.getenv("FOCUSFLOW_DEMO_OUTPUT"):
                    folder=Path(output)
                    folder.mkdir(parents=True,exist_ok=True)
                    for scene in ("home","course","qa","quiz","shorts"):
                        if os.getenv("FOCUSFLOW_DEMO_STILLS")!="1":
                            remote=f"/sdcard/focusflow-demo-{scene}.mp4"
                            target=folder/f"{scene}.mp4"
                            subprocess.run(adb+["pull",remote,str(target)],check=True,timeout=60)
                            if target.stat().st_size<1024:
                                raise RuntimeError(f"Empty recording: {scene}")
                            subprocess.run(adb+["shell","rm","-f",remote],check=True,timeout=10)
                        for stage in ("before","after"):
                            name=f"focusflow-demo-{scene}-{stage}.png"
                            remote=f"/sdcard/Android/data/tw.focusflow.android/files/{name}"
                            subprocess.run(adb+["pull",remote,str(folder/f"{scene}-{stage}.png")],check=True,timeout=60)
                            subprocess.run(adb+["shell","rm","-f",remote],check=True,timeout=10)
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
