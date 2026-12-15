#!/usr/bin/env bash
set -euo pipefail
umask 077

origin=https://tab-focusflow.skylab-tw.com
app="$HOME/app"
config="$HOME/.config/focusflow/model.env"
units=(focusflow-android-api.service focusflow-android-worker.service)
export PATH="$HOME/.local/bin:$PATH"
export XDG_RUNTIME_DIR="/run/user/$(id -u)"
export DBUS_SESSION_BUS_ADDRESS="unix:path=$XDG_RUNTIME_DIR/bus"

exec 9>"$app/deploy.lock"
flock 9
stage=$(mktemp -d "$app/versions/$(git rev-parse --short HEAD).XXXXXX")
git archive HEAD | tar -xf - -C "$stage"
cd "$stage"
uv sync --locked --python 3.12 --extra worker --no-install-project
uv run --no-sync pytest -q
uv run --no-sync python -m scripts.build_release --api-url "$origin" --version "$1"
mkdir -p "$app/data/backups"
ln -s "$app/data/production" data/production
ln -s "$app/data/backups" data/backups

previous=$(readlink "$app/current" || true)
activate() {
    ln -sfn "$1" "$app/.next"
    mv -Tf "$app/.next" "$app/current"
}

rollback() {
    systemctl --user stop "${units[@]}" || true
    if [[ -n "$previous" ]]; then
        activate "$previous"
        systemctl --user start "${units[@]}"
    else
        rm -f "$app/current"
    fi
}
trap rollback ERR
if [[ -n "$previous" ]]; then
    systemctl --user stop "${units[@]}"
fi
activate "$stage"
"$stage/.venv/bin/python" -m scripts.install_services \
    --public-url "$origin" --ai-config "$config" --app-root "$app/current" --data-dir "$app/data/production"
local_url=http://127.0.0.1:8766
curl --fail --silent --show-error --retry 10 --retry-connrefused --max-time 5 "$local_url/health" \
    | "$stage/.venv/bin/python" -c 'import json,sys; response=json.load(sys.stdin); sys.exit(0 if response["status"] == "ok" and all(response["ai_configured"][key] for key in ("llm", "embedding")) else 1)'
curl -fsS "$local_url/app/" >/dev/null
curl -fsS "$local_url/demo" >/dev/null
curl -fsS -r 0-31 "$local_url/demo/video.mp4" | cmp - <(head -c 32 "$stage/backend/assets/focusflow-demo.mp4")
curl -fsS -r 0-3 "$local_url/download.apk" | cmp - <(head -c 4 "$stage/data/releases/focusflow.apk")
systemctl --user is-active "${units[@]}"
trap - ERR
echo "Published $(basename "$stage")"
