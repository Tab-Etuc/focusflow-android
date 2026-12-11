"""Verify the actual Capacitor WebView on a dedicated emulator against isolated HTTPS/SQLite."""
import os
from pathlib import Path
import secrets
import socket
import ssl
import subprocess
import sys
import tempfile
import time

import httpx


def run(args, **kwargs):
    return subprocess.run(args, check=True, timeout=kwargs.pop("timeout", 180), **kwargs)


def certificates(folder):
    ca, ca_key = folder/"ca.pem", folder/"ca.key"
    server, server_key = folder/"server.pem", folder/"server.key"
    csr = folder/"server.csr"
    ext = folder/"server.ext"
    ext.write_text("subjectAltName=IP:10.0.2.2,IP:127.0.0.1\n"
                   "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature,keyEncipherment\n"
                   "extendedKeyUsage=serverAuth\n")
    common = {"stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "2", "-subj",
         "/CN=FocusFlow ephemeral smoke CA", "-addext", "basicConstraints=critical,CA:TRUE",
         "-addext", "keyUsage=critical,keyCertSign,cRLSign", "-keyout", str(ca_key), "-out", str(ca)], **common)
    run(["openssl", "req", "-new", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=10.0.2.2",
         "-keyout", str(server_key), "-out", str(csr)], **common)
    run(["openssl", "x509", "-req", "-in", str(csr), "-CA", str(ca), "-CAkey", str(ca_key),
         "-CAcreateserial", "-days", "2", "-extfile", str(ext), "-out", str(server)], **common)
    resources = folder/"debug"
    raw = resources/"res/raw"
    xml = resources/"res/xml"
    raw.mkdir(parents=True)
    xml.mkdir(parents=True)
    (raw/"focusflow_smoke_ca.pem").write_bytes(ca.read_bytes())
    (xml/"focusflow_smoke_network.xml").write_text(
        '<network-security-config><base-config cleartextTrafficPermitted="false"/>'
        '<debug-overrides><trust-anchors><certificates src="@raw/focusflow_smoke_ca"/>'
        '</trust-anchors></debug-overrides></network-security-config>')
    (resources/"AndroidManifest.xml").write_text(
        '<manifest xmlns:android="http://schemas.android.com/apk/res/android">'
        '<application android:networkSecurityConfig="@xml/focusflow_smoke_network"/></manifest>')
    return resources, ca, server, server_key


def main():
    root = Path(__file__).resolve().parents[1]
    sdk = Path(os.environ.get("ANDROID_HOME", str(Path.home()/"Android/Sdk")))
    adb = str(sdk/"platform-tools/adb")
    devices = run([adb, "devices"], capture_output=True, text=True).stdout.splitlines()
    emulators = [line.split()[0] for line in devices if line.startswith("emulator-") and line.split()[-1]=="device"]
    serial = os.getenv("ANDROID_SERIAL") or (emulators[0] if len(emulators)==1 else "")
    if serial not in emulators:
        raise SystemExit("A dedicated booted emulator is required; physical devices are never cleared")
    adb = [adb, "-s", serial]
    env = {**os.environ, "ANDROID_HOME": str(sdk)}
    with tempfile.TemporaryDirectory(prefix="focusflow-native-") as directory:
        folder = Path(directory)
        resources, ca, server_cert, server_key = certificates(folder)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        password = secrets.token_hex(12)
        env.update({"FOCUSFLOW_DATA_DIR":str(folder/"focusflow-ui-native"),
                    "FOCUSFLOW_UI_PASSWORD":password, "FOCUSFLOW_NATIVE_SMOKE":"1"})
        env.pop("FOCUSFLOW_DEMO_MEDIA",None)
        env.pop("FOCUSFLOW_UI_LIVE_QUIZ",None)
        run([sys.executable, "-m", "scripts.seed_smoke"], cwd=root, env=env)
        web = root/"web"
        if not (web/"node_modules").is_dir():
            run(["npm","ci","--no-audit","--no-fund"],cwd=web,env=env)
        run(["npm","run","android:sync"],cwd=web,env=env)
        android = web/"android"
        run(["./gradlew",":app:assembleDebug",":app:assembleDebugAndroidTest",":app:lintDebug",
             f"-PsmokeResources={resources}","--console=plain"],cwd=android,env=env,timeout=600)
        package = "tw.focusflow.shared"
        run(adb+["install","-r",str(android/"app/build/outputs/apk/debug/app-debug.apk")],timeout=120)
        run(adb+["install","-r",str(android/"app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk")],timeout=120)
        run(adb+["shell","pm","clear",package])
        server = subprocess.Popen([sys.executable,"-m","uvicorn","backend.main:app","--host","127.0.0.1",
                                   "--port",str(port),"--ssl-certfile",str(server_cert),"--ssl-keyfile",str(server_key),
                                   "--no-access-log"], cwd=root,env=env)
        try:
            tls = ssl.create_default_context(cafile=str(ca))
            for _ in range(60):
                try:
                    if httpx.get(f"https://127.0.0.1:{port}/health",verify=tls,timeout=1).status_code==200:
                        break
                except httpx.HTTPError:
                    time.sleep(.5)
            else:
                raise RuntimeError("Isolated HTTPS API failed to start")
            def instrument(method):
                result = run(adb+["shell","am","instrument","-w","-r","-e","class",package+".LiveUiTest#"+method,
                                  "-e","base",f"https://10.0.2.2:{port}","-e","password",password,
                                  package+".test/androidx.test.runner.AndroidJUnitRunner"],
                             capture_output=True,text=True,timeout=240)
                # Do not print any instrumentation arguments or credentials.
                output = result.stdout.replace(password,"[TEST_PASSWORD]")
                print(output)
                if "OK (1 test)" not in output:
                    raise RuntimeError("Android UI smoke failed: "+method)
            instrument("loginDownloadAndSaveNote")
            server.terminate()
            server.wait(timeout=15)
            instrument("restoreWithoutNetwork")
            print("Actual Android WebView, HTTPS login, Android Keystore, multi-chunk offline playback and restart verified.")
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=15)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


if __name__ == "__main__":
    main()
