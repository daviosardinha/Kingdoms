#!/usr/bin/env bash
# Read-only Rickon runas token classification from Kali; only safe token metadata is printed.
set -Eeuo pipefail
umask 077
[[ $# -eq 0 ]] || { echo "No arguments accepted" >&2; exit 2; }
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH="feature/north-topic20-interactive-system-20261206"
[[ "$(git branch --show-current)" == "$BRANCH" ]] || { echo "[FAIL] Wrong branch" >&2; exit 1; }
git diff --quiet && git diff --cached --quiet || exit 1
[[ -z "$(git ls-files --others --exclude-standard)" ]] || exit 1
git fetch origin "$BRANCH"
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || { echo "[FAIL] Unsynced branch" >&2; exit 1; }
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" ]] || { echo "[FAIL] Missing Ansible venv" >&2; exit 1; }
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || exit 1
mkdir -p -m 700 "$E_ROOT"
exec 9>"$E_ROOT/.north-t20-interactive.lock"
flock -n 9 || { echo "[FAIL] Another Topic20 runner is active" >&2; exit 1; }
E="$(mktemp -d "$E_ROOT/north-t20-token-profile-XXXXXXXX")"
chmod 700 "$E"
finish() { code=$?; trap - EXIT; unset NORTH_RICKON_PASSWORD; printf "NORTH_TOPIC20_TOKEN_PROFILE=%s\nGIT_HEAD=%s\nEVIDENCE=%s\n" "$([[ "$code" == 0 ]] && echo PASS || echo FAIL)" "$(git rev-parse HEAD)" "$E" | tee "$E/summary.txt"; exit "$code"; }
trap finish EXIT
"$A" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-rickon-token-profile-readonly.yml" >"$E/syntax.log" 2>&1 || { tail -n 40 "$E/syntax.log" >&2; exit 1; }
if [[ -z "${NORTH_RICKON_PASSWORD:-}" ]]; then
  read -r -s -p 'NORTH Rickon domain password (Kali only): ' NORTH_RICKON_PASSWORD
  printf '\n'
fi
[[ -n "$NORTH_RICKON_PASSWORD" ]] || { echo "[FAIL] Password missing" >&2; exit 1; }
export NORTH_RICKON_PASSWORD
if "$A" "${INV[@]}" "$ROOT/ansible/north-topic20-rickon-token-profile-readonly.yml" \
    -e '{"north_t20_token_check_execute":true}' >"$E/token.log" 2>&1 &&
    grep -Fq "NORTH_TOPIC20_RUNAS_TOKEN_PROFILE=PASS" "$E/token.log" &&
    grep -Eq "unreachable=0[[:space:]]+failed=0" "$E/token.log"; then
  grep "NORTH_TOPIC20_RUNAS_" "$E/token.log" | tail -n 12
else
  grep "NORTH_TOPIC20_RUNAS_" "$E/token.log" | tail -n 12 >&2 || true
  tail -n 24 "$E/token.log" >&2
  exit 1
fi
echo "[INFO] Token profile only. No script write, trigger or guest modification."
