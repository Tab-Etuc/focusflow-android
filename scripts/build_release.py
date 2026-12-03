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
    args=parser.parse_args()
    url=urlsplit(args.api_url)
    if url.scheme!="https" or not url.hostname or url.username or url.password or url.query or url.fragment or url.path:
        raise SystemExit("HTTPS origin required")
    if not all(part.isdecimal() for part in args.version.split(".")):
        raise SystemExit("Invalid release version")
    root=Path(__file__).resolve().parents[1]
    sdk=Path(os.environ.get("ANDROID_HOME",str(Path.home()/"Android/Sdk")))
    signing=Path.home()/".config/focusflow-signing"
    password=(signing/"passphrase").read_text().strip()
    env={**os.environ,"ANDROID_HOME":str(sdk),"FOCUSFLOW_SIGNING_PASSWORD":password}
    subprocess.run(["./gradlew",":app:assembleRelease",":app:lintDebug",f"-PapiUrl={args.api_url}","--console=plain"],
                   cwd=root/"android",env=env,check=True,timeout=240)
    output=root/"android/app/build/outputs/apk/release"
    apk=output/f"focusflow-v{args.version}.apk"
    signer=str(sdk/"build-tools/35.0.0/apksigner")
    subprocess.run([signer,"sign","--ks",str(signing/"release.jks"),"--ks-key-alias","focusflow",
                    "--ks-pass","env:FOCUSFLOW_SIGNING_PASSWORD","--out",str(apk),str(output/"app-release-unsigned.apk")],
                   env=env,check=True)
    subprocess.run([signer,"verify","--verbose",str(apk)],check=True)
    target=root/"data/releases/focusflow.apk"
    target.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    temp=target.with_suffix(".apk.tmp")
    shutil.copyfile(apk,temp)
    temp.chmod(0o600)
    temp.replace(target)
    with apk.open("rb") as f:
        print("SHA256",hashlib.file_digest(f,"sha256").hexdigest(),"BYTES",apk.stat().st_size)


if __name__=="__main__":
    main()
