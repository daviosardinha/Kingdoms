#!/usr/bin/env bash
# Explicit, scoped upgrade of the NORTH Topic20 interactive helper.
# Performs no exploitation; preserves recurring task and original service.
set -Eeuo pipefail
umask 077
[[ $# == 1 && "$1" == --execute ]] || {
  echo "Usage: $0 --execute" >&2
  exit 2
}
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH=feature/north-topic20-interactive-system-20261206
[[ "$(git branch --show-current)" == "$BRANCH" ]] || {
  echo "[FAIL] Unexpected branch" >&2; exit 2
}
git diff --quiet && git diff --cached --quiet && [[ -z "$(git ls-files --others --exclude-standard)" ]] || {
  echo "[FAIL] Source working tree is not clean" >&2; exit 2
}
git fetch origin "$BRANCH"
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || {
  echo "[FAIL] Local branch differs from origin" >&2; exit 2
}
A="$HOME/.goad/.venv/bin/ansible-playbook"
I1="$ROOT/ad/GOAD/data/inventory"
I2="$ROOT/ad/GOAD/providers/vmware/inventory"
[[ -x "$A" && -f "$I1" && -f "$I2" && ! -L "$I1" && ! -L "$I2" ]] || {
  echo "[FAIL] Missing exact NORTH GOAD runtime inventory" >&2; exit 2
}
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || { echo "[FAIL] Evidence path is a symlink" >&2; exit 2; }
mkdir -p -m 700 "$E_ROOT"
exec 9>"$E_ROOT/.north-t20-helper-upgrade.lock"
flock -n 9 || { echo "[FAIL] Another helper upgrade is active" >&2; exit 2; }
E="$(mktemp -d "$E_ROOT/north-t20-helper-upgrade-XXXXXXXX")"
chmod 700 "$E"
STAGE=source
finish() {
  result=$?
  trap - EXIT
  if [[ "$result" == 0 ]]; then state=PASS; else state=FAIL; fi
  printf 'NORTH_TOPIC20_REPLAY_HELPER_UPGRADE=%s\nLAST_STAGE=%s\nEVIDENCE=%s\n' "$state" "$STAGE" "$E" | tee "$E/summary.txt"
  if [[ "$result" != 0 ]]; then
    echo "[STOP] Preserve logs. The recurring task might remain paused; do not retry blindly." >&2
  fi
  exit "$result"
}
trap finish EXIT
run() {
  STAGE="$1"
  marker="$2"
  shift 2
  echo "[RUN] $STAGE"
  if "$@" >"$E/$STAGE.log" 2>&1 && grep -Fq "$marker" "$E/$STAGE.log"; then
    echo "[PASS] $STAGE"
  else
    tail -n 50 "$E/$STAGE.log" >&2
    echo "[FAIL] $STAGE; see $E/$STAGE.log" >&2
    return 1
  fi
}
play() { "$A" -i "$I1" -i "$I2" "$ROOT/ansible/$1" -e "$2"; }
pilot() { bash "$ROOT/scripts/run-north-topic20-interactive-pilot.sh" "$1" --execute; }
run source NORTH_TOPIC20_AUTONOMOUS_SOURCE_GATE=PASS \
  bash "$ROOT/scripts/check-north-topic20-autonomous-source.sh"
run task-before NORTH_TOPIC20_AUTO_TASK_STATE=ENABLED \
  play north-topic20-autonomous.yml '{"north_t20_auto_action":"validate"}'
run state-before NORTH_TOPIC20_STATE_INSPECTION=PASS \
  "$A" -i "$I1" -i "$I2" "$ROOT/ansible/north-topic20-failed-arm-readonly.yml"
for marker in 'NORTH_TOPIC20_STATE_SCRIPT=THREE_LINE_EXACT' \
              'NORTH_TOPIC20_STATE_TRIGGER=ABSENT' \
              'NORTH_TOPIC20_STATE_SHELL_PROOF=True'; do
  grep -Fq "$marker" "$E/state-before.log" || {
    echo "[FAIL] Expected prior attempted run, missing: $marker" >&2; exit 1
  }
done
# Pause recurring maintenance before touching owned shell proof or binary.
run auto-pause NORTH_TOPIC20_AUTO_TASK_STATE=DISABLED \
  play north-topic20-autonomous.yml '{"north_t20_auto_action":"pause","north_t20_auto_confirm":true}'
# The existing proven cleanup checks the old proof PID and exact recovery chain.
run old-shell-restore NORTH_TOPIC20_INTERACTIVE_RESTORED=PASS pilot restore
run baseline-before-upgrade NORTH_TOPIC20_STATE_INSPECTION=PASS \
  "$A" -i "$I1" -i "$I2" "$ROOT/ansible/north-topic20-failed-arm-readonly.yml"
for marker in 'NORTH_TOPIC20_STATE_SCRIPT=ORIGINAL_TWO_LINE' \
              'NORTH_TOPIC20_STATE_TRIGGER=ABSENT' \
              'NORTH_TOPIC20_STATE_SHELL_PROOF=False'; do
  grep -Fq "$marker" "$E/baseline-before-upgrade.log" || {
    echo "[FAIL] Not back at exact baseline: $marker" >&2; exit 1
  }
done
# Only the already-owned, fully-restored helper may be removed.
run old-helper-remove NORTH_TOPIC20_INTERACTIVE_HELPER_REMOVED=PASS pilot remove
run new-helper-install NORTH_TOPIC20_INTERACTIVE_HELPER_INSTALLED=PASS pilot install
run new-helper-validate NORTH_TOPIC20_INTERACTIVE_HELPER_VALID=PASS \
  play north-topic20-interactive-pilot.yml '{"north_t20_interactive_action":"validate"}'
run auto-resume NORTH_TOPIC20_AUTO_TASK_STATE=ENABLED \
  play north-topic20-autonomous.yml '{"north_t20_auto_action":"resume","north_t20_auto_confirm":true}'
run auto-final NORTH_TOPIC20_AUTO_READY=PASS \
  play north-topic20-autonomous.yml '{"north_t20_auto_action":"validate"}'
echo 'NORTH_TOPIC20_REPLAY_READY=PASS'
