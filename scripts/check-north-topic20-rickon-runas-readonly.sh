#!/usr/bin/env bash
# Read-only diagnostic of Ansible Windows runas and Rickon's Medium token from Kali.
# No script modification, no service start, no scheduled task. Secret is not echoed or logged.
set -Eeuo pipefail
umask 077
[[ $# -eq 0 ]] || { echo 'No arguments accepted' >&2; exit 2; }
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH='feature/north-topic20-interactive-system-20261206'
[[ "$(git branch --show-current)" == "$BRANCH" ]] || { echo 'Wrong branch' >&2; exit 1; }
git diff --quiet && git diff --cached --quiet || exit 1
[[ -z "$(git ls-files --others --exclude-standard)" ]] || exit 1
git fetch origin "$BRANCH"
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || { echo 'Source is not at remote head' >&2; exit 1; }
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" ]] || { echo 'GOAD Ansible virtualenv not found' >&2; exit 1; }
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")
command -v flock >/dev/null
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || { echo 'Symlinked evidence path refused' >&2; exit 1; }
mkdir -p -m 700 "$E_ROOT"
exec 9>"$E_ROOT/.north-t20-interactive.lock"
flock -n 9 || { echo 'Topic 20 runner already active' >&2; exit 1; }
E="$(mktemp -d "$E_ROOT/north-t20-runas-diag-XXXXXXXX")"
chmod 700 "$E"
finish() {
  code=$?
  trap - EXIT
  unset NORTH_RICKON_PASSWORD
  if (( code == 0 )); then status=PASS; else status=FAIL; fi
  printf 'NORTH_TOPIC20_READONLY_RUNAS=%s\nGIT_HEAD=%s\nEVIDENCE=%s\n' \
    "$status" "$(git rev-parse HEAD)" "$E" | tee "$E/summary.txt"
  exit "$code"
}
trap finish EXIT
"$A" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-rickon-runas-readonly.yml" >"$E/syntax.log" 2>&1 || {
  tail -n 35 "$E/syntax.log" >&2; exit 1;
}
if [[ -z "${NORTH_RICKON_PASSWORD:-}" ]]; then
  read -r -s -p 'NORTH Rickon domain password (Kali only): ' NORTH_RICKON_PASSWORD
  printf '\n'
fi
[[ -n "$NORTH_RICKON_PASSWORD" ]] || { echo 'Rickon password missing' >&2; exit 1; }
export NORTH_RICKON_PASSWORD
if "$A" "${INV[@]}" "$ROOT/ansible/north-topic20-rickon-runas-readonly.yml" \
  -e '{"north_t20_readonly_runas_execute":true}' >"$E/diagnostics.log" 2>&1 &&
  grep -Fq 'NORTH_TOPIC20_DIAG_RICKON_RUNAS=PASS' "$E/diagnostics.log" &&
  grep -Eq 'unreachable=0[[:space:]]+failed=0' "$E/diagnostics.log"; then
  grep 'NORTH_TOPIC20_DIAG_' "$E/diagnostics.log" | tail -n 18
else
  grep 'NORTH_TOPIC20_DIAG_' "$E/diagnostics.log" | tail -n 18 >&2 || true
  tail -n 17 "$E/diagnostics.log" >&2
  exit 1
fi
