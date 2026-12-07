#!/usr/bin/env bash
# NORTH Topic20 read-only staged runas diagnostic. Runs from Kali and logs no credentials.
set -Eeuo pipefail
umask 077
[[ $# -eq 0 ]] || { echo "No arguments accepted" >&2; exit 2; }
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH="feature/north-topic20-interactive-system-20261206"
[[ "$(git branch --show-current)" == "$BRANCH" ]] || { echo "[FAIL] Incorrect branch" >&2; exit 1; }
git diff --quiet && git diff --cached --quiet || exit 1
[[ -z "$(git ls-files --others --exclude-standard)" ]] || exit 1
git fetch origin "$BRANCH"
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || { echo "[FAIL] Not synced" >&2; exit 1; }
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" ]] || { echo "[FAIL] GOAD Ansible unavailable" >&2; exit 1; }
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || exit 1
mkdir -p -m 700 "$E_ROOT"
exec 9>"$E_ROOT/.north-t20-interactive.lock"
flock -n 9 || { echo "[FAIL] Topic20 validation already running" >&2; exit 1; }
E="$(mktemp -d "$E_ROOT/north-t20-staged-runas-XXXXXXXX")"
chmod 700 "$E"
finish() { code=$?; trap - EXIT; unset NORTH_RICKON_PASSWORD; printf "NORTH_TOPIC20_RUNAS_STAGED=%s\nGIT_HEAD=%s\nEVIDENCE=%s\n" "$([[ "$code" == 0 ]] && echo PASS || echo FAIL)" "$(git rev-parse HEAD)" "$E" | tee "$E/summary.txt"; exit "$code"; }
trap finish EXIT
"$A" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-rickon-staged-runas-readonly.yml" >"$E/syntax.log" 2>&1 || { tail -n 30 "$E/syntax.log" >&2; exit 1; }
if [[ -z "${NORTH_RICKON_PASSWORD:-}" ]]; then
  read -r -s -p 'NORTH Rickon domain password (Kali only): ' NORTH_RICKON_PASSWORD
  printf '\n'
fi
[[ -n "$NORTH_RICKON_PASSWORD" ]] || { echo "[FAIL] Password missing" >&2; exit 1; }
export NORTH_RICKON_PASSWORD
if "$A" "${INV[@]}" "$ROOT/ansible/north-topic20-rickon-staged-runas-readonly.yml" \
    -e '{"north_t20_probe_execute":true}' >"$E/diagnostics.log" 2>&1 &&
    grep -Fq "NORTH_TOPIC20_RUNAS_STAGE1=PASS" "$E/diagnostics.log" &&
    grep -Fq "NORTH_TOPIC20_RUNAS_STAGE2=PASS" "$E/diagnostics.log" &&
    grep -Eq "unreachable=0[[:space:]]+failed=0" "$E/diagnostics.log"; then
  grep "NORTH_TOPIC20_RUNAS_STAGE" "$E/diagnostics.log" | tail -n 10
else
  grep "NORTH_TOPIC20_RUNAS_STAGE" "$E/diagnostics.log" | tail -n 12 >&2 || true
  tail -n 25 "$E/diagnostics.log" >&2
  exit 1
fi
echo "[INFO] No recovery script changes or trigger activation performed."
