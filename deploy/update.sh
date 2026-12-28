#!/bin/bash
set -euo pipefail
BASE=/srv/homecluster
exec 9>"$BASE/deploy.lock"
flock -n 9 || exit 0
cd "$BASE/repository"
git fetch --quiet origin main
REV=$(git rev-parse origin/main)
if [ -L "$BASE/current" ] && [ "$(basename "$(readlink "$BASE/current")")" = "$REV" ]; then exit 0; fi
TARGET="$BASE/releases/$REV"
if [ ! -d "$TARGET" ]; then mkdir -p "$TARGET"; git archive "$REV" | tar -x -C "$TARGET"; fi
python3 -m venv "$TARGET/.venv"
"$TARGET/.venv/bin/python" -m pip install --quiet --only-binary=:all: -r "$TARGET/requirements.txt"
cd "$TARGET"
"$TARGET/.venv/bin/python" -m unittest discover -s tests -q
node --check static/app.js
node --check static/compute.js
OLD=$(readlink "$BASE/current" || true)
ln -sfn "$TARGET" "$BASE/current.next"
mv -Tf "$BASE/current.next" "$BASE/current"
sudo /usr/bin/systemctl restart homecluster-api.service homecluster-bot.service
OK=0
for attempt in $(seq 1 15); do
 if curl -fsS http://127.0.0.1:18881/health >/dev/null; then OK=1; break; fi
 sleep 1
done
if [ "$OK" != 1 ]; then
 if [ -n "$OLD" ]; then ln -sfn "$OLD" "$BASE/current.rollback"; mv -Tf "$BASE/current.rollback" "$BASE/current"; sudo /usr/bin/systemctl restart homecluster-api.service homecluster-bot.service; fi
 exit 1
fi
printf 'Deployed %s\n' "$REV"
# Retain current and previous releases; remove only old source/venv builds, never state.
python3 - "$BASE" "$TARGET" "$OLD" <<'PY'
import sys,shutil
from pathlib import Path
base,current,old=map(Path,sys.argv[1:]);keep={current.resolve(),old.resolve()}
for p in sorted((base/'releases').iterdir(),key=lambda x:x.stat().st_mtime,reverse=True)[3:]:
 if p.is_dir() and not p.is_symlink() and p.resolve() not in keep:shutil.rmtree(p)
PY
