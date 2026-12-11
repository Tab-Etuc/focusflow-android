"""Build, sign, verify and atomically publish the FocusFlow Android APK."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
from urllib.parse import urlsplit
import zipfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-url", required=True)
    parser.add_argument("--version", default="1.0.2")
    args = parser.parse_args()
    url = urlsplit(args.api_url)
    if url.scheme != "https" or not url.hostname or url.username or url.password or url.query or url.fragment or url.path:
        raise SystemExit("HTTPS origin required")
    if not re.fullmatch(r"[1-9][0-9]{0,3}\.[0-9]{1,3}\.[0-9]{1,3}", args.version):
        raise SystemExit("Release version must be major.minor.patch")
    major, minor, patch = map(int, args.version.split("."))
    version_code = major * 1000000 + minor * 1000 + patch
    if version_code > 2100000000:
        raise SystemExit("Release versionCode exceeds Android limit")
    root = Path(__file__).resolve().parents[1]
    sdk = Path(os.environ.get("ANDROID_HOME", str(Path.home() / "Android/Sdk")))
    # Keep the already-distributed application's signing identity for in-place updates.
    signing = Path.home() / ".config/focusflow-shared-signing"
    password = (signing / "passphrase").read_text().strip()
    env = {**os.environ, "ANDROID_HOME": str(sdk), "FOCUSFLOW_SIGNING_PASSWORD": password,
           "VITE_API_BASE": args.api_url}
    web = root / "web"
    android = web / "android"
    subprocess.run(["npm", "ci", "--no-audit", "--no-fund"], cwd=web, env=env, check=True, timeout=180)
    subprocess.run(["npm", "run", "android:sync"], cwd=web, env=env, check=True, timeout=180)
    subprocess.run(["./gradlew", ":app:assembleRelease", ":app:lintDebug",
                    f"-PreleaseCode={version_code}", f"-PreleaseName={args.version}", "--console=plain"],
                   cwd=android, env=env, check=True, timeout=240)
    output = android / "app/build/outputs/apk/release"
    apk = output / "focusflow-signed.apk"
    signer = str(sdk / "build-tools/35.0.0/apksigner")
    subprocess.run([signer, "sign", "--ks", str(signing / "release.jks"), "--ks-key-alias", "focusflow",
                    "--ks-pass", "env:FOCUSFLOW_SIGNING_PASSWORD", "--out", str(apk),
                    str(output / "app-release-unsigned.apk")], env=env, check=True)
    subprocess.run([signer, "verify", "--verbose", str(apk)], check=True)
    dist = web / "dist"
    assets = [file for file in dist.rglob("*") if file.is_file()]
    with zipfile.ZipFile(apk) as package:
        for asset in assets:
            assert package.read("assets/public/" + asset.relative_to(dist).as_posix()) == asset.read_bytes()
    target = root / "data/releases/focusflow.apk"
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    temp = target.with_suffix(".apk.tmp")
    shutil.copyfile(apk, temp)
    temp.chmod(0o600)
    temp.replace(target)
    with apk.open("rb") as file:
        print("SHA256", hashlib.file_digest(file, "sha256").hexdigest(), "BYTES", apk.stat().st_size,
              "VERSION", args.version, "CODE", version_code, "WEB_ASSETS", len(assets))


if __name__ == "__main__":
    main()
