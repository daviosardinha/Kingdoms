#!/usr/bin/env bash
# Explicit, isolated Topic20 interactive pilot. Never called by default NORTH lifecycle.
set -Eeuo pipefail
umask 077
[[ $# -ge 1 ]] || { echo "Missing action" >&2; exit 2; }
ACTION="$1"
case "$ACTION" in
  status|preflight|validate|observe) [[ $# == 1 ]] || exit 2; OPT=false ;;
  install|arm|disarm|restore|remove) [[ "$*" == "$ACTION --execute" ]] || { echo "--execute required" >&2; exit 2; }; OPT=true ;;
  *) echo "Actions: status preflight validate observe, or install/arm/disarm/restore/remove --execute" >&2; exit 2 ;;
esac
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH="feature/north-topic20-interactive-system-20261206"
[[ "$(git branch --show-current)" == "$BRANCH" ]] || { echo "Wrong branch" >&2; exit 1; }
git diff --quiet && git diff --cached --quiet || exit 1
[[ -z "$(git ls-files --others --exclude-standard)" ]] || exit 1
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || { echo "Unsynced checkout" >&2; exit 1; }
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" ]] || { echo "GOAD venv not installed" >&2; exit 1; }
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")
"$A" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-interactive-pilot.yml"
python3 -m unittest -v tests.test_north_topic20_interactive_source
command -v flock >/dev/null
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || exit 1
mkdir -p -m 700 "$E_ROOT"
exec 9>"$E_ROOT/.north-t20-interactive.lock"
flock -n 9 || exit 1
E="$(mktemp -d "$E_ROOT/north-t20-interactive-XXXXXXXX")"
chmod 700 "$E"
echo "NORTH_TOPIC20_ACTION=$ACTION GIT=$(git rev-parse HEAD) EVIDENCE=$E"
if "$A" "${INV[@]}" "$ROOT/ansible/north-topic20-interactive-pilot.yml" \
    -e "{\"north_t20_interactive_action\":\"$ACTION\",\"north_t20_interactive_execute\":$OPT}" >"$E/$ACTION.log" 2>&1 &&
    grep -Eq "unreachable=0[[:space:]]+failed=0" "$E/$ACTION.log"; then
  tail -n 25 "$E/$ACTION.log"
  echo "NORTH_TOPIC20_PILOT_STAGE=PASS" | tee "$E/summary.txt"
else
  tail -n 45 "$E/$ACTION.log" >&2
  echo "NORTH_TOPIC20_PILOT_STAGE=FAIL" | tee "$E/summary.txt"
  exit 1
fi
