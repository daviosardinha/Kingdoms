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
play() {
  "$A" "${INV[@]}" "$ROOT/ansible/$1" -e "$2"
}
run() {
  STAGE="$1"
  marker="$2"
  shift 2
  echo "[RUN] $STAGE"
  if "$@" >"$E/$STAGE.log" 2>&1 &&
     grep -Fq "$marker" "$E/$STAGE.log" &&
     grep -Eq 'unreachable=0[[:space:]]+failed=0' "$E/$STAGE.log"; then
    echo "[PASS] $STAGE"
  else
    tail -n 45 "$E/$STAGE.log" >&2
    return 1
  fi
}
for p in north-topic20-autonomous.yml north-topic20-interactive-pilot.yml north-topic20-recovery-pilot.yml north-topic20-rickon-session-write.yml north-topic20-failed-arm-readonly.yml; do
  "$A" "${INV[@]}" --syntax-check "$ROOT/ansible/$p" >"$E/syntax-$p.log" 2>&1 || {
    cat "$E/syntax-$p.log" >&2
    exit 1
  }
done
python3 -m unittest -v tests.test_north_topic20_autonomous_source >"$E/source-tests.log" 2>&1 || {
  tail -n 45 "$E/source-tests.log" >&2
  exit 1
}
echo '[PASS] Source checks and Ansible syntax'
run auto-before NORTH_TOPIC20_AUTO_READY=PASS play north-topic20-autonomous.yml '{"north_t20_auto_action":"validate"}'
run helper-before NORTH_TOPIC20_INTERACTIVE_HELPER_VALID=PASS play north-topic20-interactive-pilot.yml '{"north_t20_interactive_action":"validate"}'
run preflight NORTH_TOPIC20_STATE_INSPECTION=PASS play north-topic20-failed-arm-readonly.yml '{}'
for marker in 'NORTH_TOPIC20_STATE_SCRIPT=ORIGINAL_TWO_LINE' 'NORTH_TOPIC20_STATE_TRIGGER=ABSENT' 'NORTH_TOPIC20_STATE_SHELL_PROOF=False'; do
  grep -Fq "$marker" "$E/preflight.log" || { echo "[FAIL] preflight missing: $marker" >&2; exit 1; }
done
run rickon-medium-write NORTH_TOPIC20_RICKON_WRITE=PASS play north-topic20-rickon-session-write.yml '{}'
grep -Fq 'NORTH_TOPIC20_RICKON_SESSION_MEDIUM=PASS' "$E/rickon-medium-write.log"
STAGE=autonomous-observe
proved=false
# Poll Windows evidence. Do not manually arm any one-time task.
for attempt in $(seq 1 50); do
  if play north-topic20-interactive-pilot.yml '{"north_t20_interactive_action":"observe-auto"}' >"$E/$STAGE.log" 2>&1 &&
     grep -Fq 'NORTH_TOPIC20_INTERACTIVE_SYSTEM=PASS' "$E/$STAGE.log" &&
     grep -Eq 'unreachable=0[[:space:]]+failed=0' "$E/$STAGE.log"; then
    proved=true
    break
  fi
  sleep 5
done
[[ "$proved" == true ]] || {
  tail -n 40 "$E/$STAGE.log" >&2
  echo '[FAIL] Autonomous maintenance did not produce the interactive SYSTEM process' >&2
  exit 1
}
echo '[PASS] Automatic recovery produced a SYSTEM process inside Rickon RDP session'
# Freeze the recurring task during cleanup. Never risk another service failure
# while the exact shell process and script are being restored.
run auto-pause NORTH_TOPIC20_AUTO_TASK_STATE=DISABLED play north-topic20-autonomous.yml '{"north_t20_auto_action":"pause","north_t20_auto_confirm":true}'
run scoped-restore NORTH_TOPIC20_INTERACTIVE_RESTORED=PASS play north-topic20-interactive-pilot.yml '{"north_t20_interactive_action":"restore","north_t20_interactive_execute":true}'
if grep -Fq 'ABORTED_NO_SHELL_PROOF' "$E/scoped-restore.log"; then
  echo '[FAIL] Aborted without verified SYSTEM shell' >&2
  exit 1
fi
run auto-resume NORTH_TOPIC20_AUTO_TASK_STATE=ENABLED play north-topic20-autonomous.yml '{"north_t20_auto_action":"resume","north_t20_auto_confirm":true}'
run final-state NORTH_TOPIC20_STATE_INSPECTION=PASS play north-topic20-failed-arm-readonly.yml '{}'
for marker in 'NORTH_TOPIC20_STATE_SCRIPT=ORIGINAL_TWO_LINE' 'NORTH_TOPIC20_STATE_TRIGGER=ABSENT' 'NORTH_TOPIC20_STATE_SHELL_PROOF=False'; do
  grep -Fq "$marker" "$E/final-state.log" || { echo "[FAIL] final state missing: $marker" >&2; exit 1; }
done
run auto-final NORTH_TOPIC20_AUTO_READY=PASS play north-topic20-autonomous.yml '{"north_t20_auto_action":"validate"}'
echo 'NORTH_TOPIC20_AUTONOMOUS_SYSTEM_CMD=PASS'
echo 'NORTH_TOPIC20_AUTONOMOUS_CLEANUP=PASS'
