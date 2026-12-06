#!/usr/bin/env bash
# NORTH Topic 20 interactive launcher preflight from Kali only. READ-ONLY on WS01.
set -Eeuo pipefail
umask 077
[[ $# -eq 0 ]] || { echo 'No arguments accepted; read-only only' >&2; exit 2; }
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH="feature/north-topic20-interactive-system-20261206"
[[ "$(git branch --show-current)" == "$BRANCH" ]] || { echo "[FAIL] Wrong source branch" >&2; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo "[FAIL] Dirty tracked checkout" >&2; exit 1; }
[[ -z "$(git ls-files --others --exclude-standard)" ]] || { echo "[FAIL] Untracked files" >&2; exit 1; }
git fetch origin "$BRANCH"
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || { echo "[FAIL] HEAD differs from origin" >&2; exit 1; }
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" ]] || { echo "[FAIL] Missing GOAD Ansible" >&2; exit 1; }
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || exit 1
mkdir -p -m 700 "$E_ROOT"
E="$(mktemp -d "$E_ROOT/north-t20-readonly-XXXXXXXX")"
chmod 700 "$E"
echo "[INFO] Git HEAD: $(git rev-parse HEAD)"
echo "[INFO] Evidence: $E"
python3 -m unittest -v tests.test_north_topic20_interactive_source >"$E/source-tests.log" 2>&1 || { tail -n 40 "$E/source-tests.log" >&2; exit 1; }
"$A" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-interactive-readonly.yml" >"$E/syntax.log" 2>&1 || { cat "$E/syntax.log" >&2; exit 1; }
"$A" "${INV[@]}" "$ROOT/ansible/north-topic20-interactive-readonly.yml" >"$E/preflight.log" 2>&1 || { tail -n 60 "$E/preflight.log" >&2; exit 1; }
for marker in NORTH_TOPIC20_READONLY_TARGET=PASS NORTH_TOPIC20_READONLY_SERVICE=PASS NORTH_TOPIC20_READONLY_OWNER=PASS NORTH_TOPIC20_READONLY_RECOVERY=PASS NORTH_TOPIC20_READONLY_SCRIPT=PASS NORTH_TOPIC20_READONLY_SCRIPT_ACL=PASS NORTH_TOPIC20_READONLY_COLLISION=PASS NORTH_TOPIC20_RDP_SESSION=PASS NORTH_TOPIC20_READONLY_PREFLIGHT=PASS; do
  grep -Fq "$marker" "$E/preflight.log" || { echo "[FAIL] Missing: $marker" >&2; tail -n 50 "$E/preflight.log" >&2; exit 1; }
done
grep -Eq "unreachable=0[[:space:]]+failed=0" "$E/preflight.log" || { tail -n 50 "$E/preflight.log" >&2; exit 1; }
echo "NORTH_TOPIC20_KALI_READONLY=PASS"
echo "[INFO] Inspect RDP session observation in $E/preflight.log"
echo "[INFO] No installation, recovery trigger, or guest modification performed."
