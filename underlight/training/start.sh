#!/usr/bin/env bash
# bash start.sh         fetches what is missing after a yes, trains, and shows how it goes
# bash start.sh stop    ends it
# bash start.sh again   trains once more from the first step; what lies in result/ is put aside
# TRAINER=/folder       a trainer that is here already     PYTHON=/path  the Python it runs with
set -euo pipefail
cd "$(dirname "$0")"
HERE=$PWD
OUT=$HERE/result
TRAINER=${TRAINER:-$HERE/trainer}
[ ! -d "$TRAINER" ] || TRAINER=$(cd "$TRAINER" && pwd)
PROGRAM=@program@
mkdir -p "$OUT"
cp training.json "$OUT/" 2> /dev/null || true

alive() { [ -s "$OUT/pid" ] && kill -0 "$(cat "$OUT/pid")" 2>/dev/null; }
have() { [ -f "$1" ] && [ "$(wc -c < "$1")" -eq "$2" ]; }
inside() { for one in "$TRAINER" @insides@; do [ -f "$one/$PROGRAM" ] && { echo "$one"; return; }; done; return 1; }
python_of() {
  for one in ${PYTHON:+"$PYTHON"} @pythons@; do [ -x "$one" ] && { echo "$one"; return; }; done
  command -v python3
}

# name, bytes, sha256, addresses
files() {
  cat <<'LIST' | grep . || true
@files@
LIST
}

fetch() {
  local to=$1 bytes=$2 sum=$3; shift 3
  mkdir -p "$(dirname "$to")"
  for address in "$@"; do
    echo "$to  $address"
    curl -fL --retry 3 -C - -o "$to.part" "$address" || continue
    if [ "$sum" = - ] || echo "$sum  $to.part" | sha256sum -c --status; then mv "$to.part" "$to"; return; fi
    rm -f "$to.part"
  done
  echo @failed@" $to" >&2
  exit 1
}

# The host may pack the same files anew, so their contents are compared and not the archive.
same_inside() {
  python3 - "$@" <<'PY'
import hashlib, sys, zipfile
archive, total = zipfile.ZipFile(sys.argv[1]), hashlib.sha256()
inside = [name for name in archive.namelist() if not name.endswith("/")]
# Files of a second folder, or two of one name, would be laid down without having been compared.
if len({name.split("/")[0] for name in inside}) != 1 or len(set(inside)) != len(inside):
    sys.exit(1)
names = {name.split("/", 1)[1]: name for name in inside if "/" in name}
for name in sorted(names):
    each = hashlib.sha256()
    with archive.open(names[name]) as file:
        for piece in iter(lambda: file.read(1 << 20), b""):
            each.update(piece)
    total.update(name.encode() + b"\0" + each.digest())
sys.exit(total.hexdigest() != sys.argv[2])
PY
}

put_together() {
  rm -rf trainer.new trainer.half
  fetch trainer.zip 0 - @source@
  same_inside trainer.zip @digest@ || { rm -f trainer.zip; echo @failed@" trainer.zip" >&2; exit 1; }
  python3 -m zipfile -e trainer.zip trainer.new
  mv trainer.new/*/ trainer.half
  python3 -m venv trainer.half/venv
  pip() { "$HERE/trainer.half/venv/bin/python" -m pip install "$@"; }
  ( cd trainer.half
@installs@
  )
  mv trainer.half "$TRAINER"
  rm -rf trainer.new trainer.zip
}

if [ "${1:-}" = stop ]; then
  if alive; then kill -- "-$(cat "$OUT/pid")" && echo @stopped@; else echo @nothing@; fi
  exit 0
fi

if [ "${1:-}" = go ]; then
  echo $$ > "$OUT/pid"
  TRAINER=$(inside)
  PYTHON=$(python_of)
@environment@
  cd "$TRAINER"
@runs@
  echo "== ready"
  exit 0
fi

kept() { [ -n "$(cd "$OUT" && find . -name '*.safetensors' -not -path './prepared/*' -not -path '*cache*' -print -quit)" ]; }
ready() { [ -f "$OUT/log.txt" ] && [ "$(tail -n 1 "$OUT/log.txt")" = "== ready" ]; }

if ! alive && ready && [ "${1:-}" != again ]; then echo @done@; exit 0; fi
if ! alive && [ "${1:-}" != again ] && [ @goes_on@ = no ] && kept; then echo @kept@; exit 1; fi
if ! alive; then
  lacks=0
  while read -r name bytes _; do have "$name" "$bytes" || lacks=$((lacks + bytes)); done < <(files)
  trainer=here
  inside > /dev/null || trainer=away
  if [ $trainer = away ] && [ @can_fetch@ = no ]; then echo @no_trainer@; exit 1; fi
  if [ $trainer = away ] || [ $lacks -gt 0 ]; then
    [ $trainer = here ] || echo @will_fetch_trainer@
    [ $lacks = 0 ] || echo @will_fetch_models@" $((lacks / 1000000)) MB"
    if [ "${1:-}" != yes ]; then read -r -p @ask@" [y/N] " answer || exit 1; case $answer in [yY]*) ;; *) exit 1 ;; esac; fi
    [ $trainer = here ] || put_together
    while read -r name bytes sum addresses; do
      have "$name" "$bytes" || fetch "$name" "$bytes" "$sum" $addresses
    done < <(files)
  fi
  if [ "${1:-}" = again ]; then
    number=1
    while [ -e "$OUT-$number" ]; do number=$((number + 1)); done
    mv "$OUT" "$OUT-$number"
    mkdir "$OUT"
    cp training.json "$OUT/" 2> /dev/null || true
  fi
  safe() { printf '%s' "$1" | sed 's/[&#\\]/\\&/g'; }
  for file in settings/*; do sed -e "s#\"\./trainer\([/\"]\)#\"$(safe "$(inside)")\1#g" -e "s#\"\./#\"$(safe "$HERE")/#g" "$file" > "$OUT/${file##*/}"; done
  rm -f "$OUT/pid"
  setsid nohup bash "$HERE/start.sh" go > "$OUT/log.txt" 2>&1 < /dev/null &
  until [ -s "$OUT/pid" ]; do sleep 0.2; done
fi
echo @view@
tail -n +1 -f --pid="$(cat "$OUT/pid")" "$OUT/log.txt" || true
if ready; then echo @done@; else echo @broke@; exit 1; fi
