"""Install two isolated systemd user services. Does not modify other services or tunnels."""
import argparse
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import urlsplit


def put(path, text, mode=0o600):
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    path.write_text(text)
    path.chmod(mode)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("--public-url",required=True)
    parser.add_argument("--ai-config",required=True,type=Path)
    parser.add_argument("--port",type=int,default=8766)
    parser.add_argument("--app-root",type=Path)
    parser.add_argument("--data-dir",type=Path)
    args=parser.parse_args()
    url=urlsplit(args.public_url)
    if url.scheme!="https" or not url.hostname or url.path or url.query or url.fragment or url.username or url.password:
        raise SystemExit("Public URL must be a bare HTTPS origin")
    root=args.app_root.absolute() if args.app_root else Path(__file__).resolve().parents[1]
    config=args.ai_config.resolve(strict=True)
    if not config.is_file():
        raise SystemExit("AI config must be a regular file")
    local=Path.home()/".config/focusflow"
    data=args.data_dir.absolute() if args.data_dir else root/"data/production"
    releases=root/"data/releases"
    for path in (local,data,releases):
        path.mkdir(parents=True,exist_ok=True,mode=0o700)
        path.chmod(0o700)
    envfile=local/"server.env"
    desired={
        "FOCUSFLOW_AI_CONFIG":str(config),
        "FOCUSFLOW_DATA_DIR":str(data),
        "FOCUSFLOW_PUBLIC_BASE_URL":args.public_url,
        "FOCUSFLOW_RELEASE_APK":str(releases/"focusflow.apk"),
        "FOCUSFLOW_WHISPER_MODEL":"small",
        "FOCUSFLOW_WHISPER_LANGUAGE":"zh",
        "FOCUSFLOW_WHISPER_DEVICE":"cpu",
        "FOCUSFLOW_WHISPER_COMPUTE":"int8",
        "OMP_NUM_THREADS":"4",
    }
    # Preserve optional credentials and configuration previously provided by the owner.
    lines=envfile.read_text().splitlines() if envfile.exists() else []
    obsolete = {"FOCUSFLOW_SHARED_APK"}
    lines=[line for line in lines if line.split("=",1)[0] not in desired.keys() | obsolete]
    lines.extend(f"{key}={json.dumps(value)}" for key,value in desired.items())
    put(envfile,"\n".join(lines)+"\n")
    units=Path.home()/".config/systemd/user"
    python=root/".venv/bin/python"
    if not python.exists():
        raise SystemExit("Install project dependencies first")
    commands={
        "api":[str(python),"-m","uvicorn","backend.main:app","--host","127.0.0.1","--port",str(args.port),
               "--limit-concurrency","48","--timeout-keep-alive","5","--no-access-log"],
        "worker":[str(python),"-m","backend.worker"],
    }
    names=[]
    for kind,command in commands.items():
        name=f"focusflow-android-{kind}.service"
        names.append(name)
        body=f"""[Unit]
Description=FocusFlow Android {kind}
After=network-online.target

[Service]
Type=simple
WorkingDirectory={root}
EnvironmentFile={envfile}
ExecStart={" ".join(json.dumps(part) for part in command)}
Restart=on-failure
RestartSec=5
UMask=0077
NoNewPrivileges=true
PrivateTmp=true

[Install]
WantedBy=default.target
"""
        put(units/name,body,0o644)
    uid=os.getuid()
    env={**os.environ,"XDG_RUNTIME_DIR":f"/run/user/{uid}","DBUS_SESSION_BUS_ADDRESS":f"unix:path=/run/user/{uid}/bus"}
    subprocess.run(["systemctl","--user","daemon-reload"],env=env,check=True)
    subprocess.run(["systemctl","--user","enable","--now",*names],env=env,check=True)
    subprocess.run(["systemctl","--user","restart",*names],env=env,check=True)
    print("Installed FocusFlow API and worker; private settings:",envfile)


if __name__=="__main__":
    main()
