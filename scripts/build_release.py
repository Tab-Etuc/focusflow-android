"""Build, sign, verify and atomically publish an APK to the configured local download directory."""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import urlsplit


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--api-url",required=True)
    parser.add_argument("--version",required=True)
    parser.add_argument("--shared", action="store_true", help="Build the shared React/Capacitor APK")
    args=parser.parse_args()
    url=urlsplit(args.api_url)
    if url.scheme!="https" or not url.hostname or url.username or url.password or url.query or url.fragment or url.path:
        raise SystemExit("HTTPS origin required")
    if not all(part.isdecimal() for part in args.version.split(".")):
        raise SystemExit("Invalid release version")
    root=Path(__file__).resolve().parents[1]
    sdk=Path(os.environ.get("ANDROID_HOME",str(Path.home()/"Android/Sdk")))
    signing=Path.home()/(".config/focusflow-shared-signing" if args.shared else ".config/focusflow-signing")
    password=(signing/"passphrase").read_text().strip()
    env={**os.environ,"ANDROID_HOME":str(sdk),"FOCUSFLOW_SIGNING_PASSWORD":password}
    if args.shared:
        web = root / "web"
        env["VITE_API_BASE"] = args.api_url
        subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=web, env=env, check=True, timeout=180)
        subprocess.run(["npm", "run", "android:sync"], cwd=web, env=env, check=True, timeout=180)
        android = web / "android"
        options = []
    else:
        android = root / "android"
        options = [f"-PapiUrl={args.api_url}"]
    subprocess.run(["./gradlew",":app:assembleRelease",":app:lintDebug",*options,"--console=plain"],
                   cwd=android,env=env,check=True,timeout=240)
    output=android/"app/build/outputs/apk/release"
    stem = "focusflow-shared" if args.shared else "focusflow"
    apk=output/f"{stem}-v{args.version}.apk"
    signer=str(sdk/"build-tools/35.0.0/apksigner")
    subprocess.run([signer,"sign","--ks",str(signing/"release.jks"),"--ks-key-alias","focusflow",
                    "--ks-pass","env:FOCUSFLOW_SIGNING_PASSWORD","--out",str(apk),str(output/"app-release-unsigned.apk")],
                   env=env,check=True)
    subprocess.run([signer,"verify","--verbose",str(apk)],check=True)
    target=root/"data/releases"/f"{stem}.apk"
    target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    temp=target.with_suffix(".apk.tmp")
    shutil.copyfile(apk,temp)
    temp.chmod(0o600)
    temp.replace(target)
    with apk.open("rb") as f:
        print("SHA256",hashlib.file_digest(f,"sha256").hexdigest(),"BYTES",apk.stat().st_size)


if __name__=="__main__":
    main()
