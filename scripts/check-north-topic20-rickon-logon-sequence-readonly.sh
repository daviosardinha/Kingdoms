#!/usr/bin/env bash
# NORTH Topic20 read-only 4624/4648/4625 timeline from Kali. No credentials.
set -Eeuo pipefail
umask 077
[[ $# -eq 0 ]] || { echo "No arguments accepted" >&2; exit 2; }
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH="feature/north-topic20-interactive-system-20261206"
[[ "$(git branch --show-current)" == "$BRANCH" ]] || { echo "Wrong branch" >&2; exit 1; }
git diff --quiet && git diff --cached --quiet || exit 1
[[ -z "$(git ls-files --others --exclude-standard)" ]] || exit 1
git fetch origin "$BRANCH"
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || { echo "Local branch not synced" >&2; exit 1; }
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" ]] || { echo "Missing GOAD Ansible" >&2; exit 1; }
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || exit 1
mkdir -p -m 700 "$E_ROOT"
E="$(mktemp -d "$E_ROOT/north-t20-logon-sequence-XXXXXXXX")"
chmod 700 "$E"
"$A" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-rickon-logon-sequence-readonly.yml" >"$E/syntax.log" 2>&1 || { tail -n 40 "$E/syntax.log" >&2; exit 1; }
"$A" "${INV[@]}" "$ROOT/ansible/north-topic20-rickon-logon-sequence-readonly.yml" >"$E/events.log" 2>&1 || { tail -n 50 "$E/events.log" >&2; exit 1; }
grep -Eq "unreachable=0[[:space:]]+failed=0" "$E/events.log" || { tail -n 40 "$E/events.log" >&2; exit 1; }
grep -E "NORTH_TOPIC20_LOGON_SEQUENCE" "$E/events.log" | tail -n 25 || true
echo "NORTH_TOPIC20_LOGON_SEQUENCE_READONLY=PASS"
echo "EVIDENCE=$E"
