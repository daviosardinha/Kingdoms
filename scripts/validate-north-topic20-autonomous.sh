#!/usr/bin/env bash
# NORTH installed automatic Topic20 end-to-end acceptance.
# No RDP login from Kali, password, or manual one-time arm.
set -Eeuo pipefail
umask 077
[[ $# == 2 && "$1" =~ ^[a-f0-9]{6}-north-vmware$ && "$2" == --execute ]] || {
  echo "Usage: $0 <six-hex>-north-vmware --execute" >&2
  exit 2
}
ID="$1"
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
[[ "$(git branch --show-current)" == feature/north-topic20-interactive-system-20261206 ]] || exit 2
git diff --quiet && git diff --cached --quiet && [[ -z "$(git ls-files --others --exclude-standard)" ]] || exit 2
git fetch origin "$(git branch --show-current)"
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$(git branch --show-current)")" ]] || exit 2
A="$HOME/.goad/.venv/bin/ansible-playbook"
INV=(-i "$ROOT/ad/NORTH/data/inventory" -i "$ROOT/workspace/$ID/inventory" -i "$ROOT/globalsettings.ini")
MODE="$ROOT/workspace/$ID/provider/.goad-nomad-mode"
[[ -x "$A" && -f "$MODE" && ! -L "$MODE" && "$(cat "$MODE")" == exercise ]] || exit 2
for f in "$ROOT/ad/NORTH/data/inventory" "$ROOT/workspace/$ID/inventory" "$ROOT/globalsettings.ini"; do
  [[ -f "$f" && ! -L "$f" ]] || exit 2
done
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || exit 2
mkdir -p -m 700 "$E_ROOT"
exec 9>"$E_ROOT/.north-t20-autonomous.lock"
flock -n 9 || exit 2
E="$(mktemp -d "$E_ROOT/north-t20-auto-$ID-XXXXXXXX")"
chmod 700 "$E"
STAGE=source
finish() {
  result=$?
  trap - EXIT
  if [[ "$result" == 0 ]]; then state=PASS; else state=FAIL; fi
  printf 'NORTH_TOPIC20_AUTONOMOUS_ACCEPTANCE=%s\nLAST_STAGE=%s\nEVIDENCE=%s\n' "$state" "$STAGE" "$E" | tee "$E/summary.txt"
  if [[ "$result" != 0 ]]; then echo '[STOP] Inspect retained evidence and WS01 state before cleanup/retry.' >&2; fi
  exit "$result"
}
trap finish EXIT
