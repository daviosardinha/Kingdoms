#!/usr/bin/env bash
# Resume Topic20 automatic maintenance after verified helper installation
# when the upgrade wrapper stopped on an evidence-marker mismatch.
# No helper reinstall, no exploitation and no one-time trigger arming.
set -Eeuo pipefail
umask 077
[[ $# == 3 && "$1" == "--evidence" && "$3" == "--execute" ]] || {
  echo "Usage: $0 --evidence <north-t20-helper-upgrade-evidence-dir> --execute" >&2; exit 2
}
PRIOR="$(realpath -e "$2")"
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH=feature/north-topic20-interactive-system-20261206
[[ "$(git branch --show-current)" == "$BRANCH" ]] || { echo '[FAIL] Wrong source branch' >&2; exit 2; }
git diff --quiet && git diff --cached --quiet && [[ -z "$(git ls-files --others --exclude-standard)" ]] || {
  echo '[FAIL] Dirty source tree' >&2; exit 2
}
git fetch origin "$BRANCH"
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || {
  echo '[FAIL] Branch not current' >&2; exit 2
}
E_ROOT="$HOME/Kingdoms-evidence"
[[ -d "$E_ROOT" && ! -L "$E_ROOT" && -d "$PRIOR" && ! -L "$PRIOR" ]] || exit 2
[[ "$PRIOR" == "$E_ROOT"/north-t20-helper-upgrade-* ]] || {
  echo '[FAIL] Evidence path is not a Topic20 upgrade directory' >&2; exit 2
}
for log in auto-pause.log old-shell-restore.log baseline-before-upgrade.log \
           old-helper-remove.log new-helper-install.log; do
  [[ -f "$PRIOR/$log" && ! -L "$PRIOR/$log" ]] || { echo "[FAIL] Missing $log" >&2; exit 2; }
done
grep -Fq 'NORTH_TOPIC20_AUTO_TASK_STATE=DISABLED' "$PRIOR/auto-pause.log"
grep -Fq 'NORTH_TOPIC20_INTERACTIVE_RESTORED=PASS' "$PRIOR/old-shell-restore.log"
grep -Fq 'NORTH_TOPIC20_STATE_SCRIPT=ORIGINAL_TWO_LINE' "$PRIOR/baseline-before-upgrade.log"
grep -Fq 'NORTH_TOPIC20_INTERACTIVE_HELPER_REMOVED=PASS' "$PRIOR/old-helper-remove.log"
grep -Fq 'NORTH_TOPIC20_PILOT_STAGE=PASS' "$PRIOR/new-helper-install.log"
grep -Fq 'NORTH_TOPIC20_INTERACTIVE_HELPER_VALID=PASS' "$PRIOR/new-helper-install.log"
INSTALLED_REV="$(sed -n 's/^NORTH_TOPIC20_ACTION=install GIT=\([0-9a-f]\{40\}\).*/\1/p' "$PRIOR/new-helper-install.log" | head -n 1)"
[[ "$INSTALLED_REV" =~ ^[0-9a-f]{40}$ ]] || { echo '[FAIL] Installed source provenance unavailable' >&2; exit 2; }
git merge-base --is-ancestor "$INSTALLED_REV" HEAD || { echo '[FAIL] Installed revision outside current history' >&2; exit 2; }
git diff --quiet "$INSTALLED_REV" HEAD -- assets/north-topic20/KingdomMetricsSessionShell.cs || {
  echo '[FAIL] Helper source changed since successful installation' >&2; exit 2
}
A="$HOME/.goad/.venv/bin/ansible-playbook"
I1="$ROOT/ad/GOAD/data/inventory"
I2="$ROOT/ad/GOAD/providers/vmware/inventory"
[[ -x "$A" && -f "$I1" && -f "$I2" && ! -L "$I1" && ! -L "$I2" ]] || exit 2
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
exec 9>"$E_ROOT/.north-t20-helper-upgrade.lock"
flock -n 9 || { echo '[FAIL] Topic20 helper upgrade lock occupied' >&2; exit 2; }
E="$(mktemp -d "$E_ROOT/north-t20-replay-resume-XXXXXXXX")"
chmod 700 "$E"
STAGE=source
finish() {
  result=$?
  trap - EXIT
  if [[ "$result" == 0 ]]; then state=PASS; else state=FAIL; fi
  printf 'NORTH_TOPIC20_REPLAY_RESUME=%s\nLAST_STAGE=%s\nEVIDENCE=%s\n' "$state" "$STAGE" "$E" | tee "$E/summary.txt"
  if [[ "$result" != 0 ]]; then
    echo '[STOP] Preserve logs; do not blindly reinstall or resume the task.' >&2
  fi
  exit "$result"
}
trap finish EXIT
run() {
  STAGE="$1"; MARKER="$2"; shift 2
  echo "[RUN] $STAGE"
  if "$@" >"$E/$STAGE.log" 2>&1 && grep -Fq "$MARKER" "$E/$STAGE.log" &&
    { [[ "$STAGE" == source ]] || grep -Eq 'unreachable=0[[:space:]]+failed=0' "$E/$STAGE.log"; }; then
    echo "[PASS] $STAGE"
  else
    tail -n 40 "$E/$STAGE.log" >&2
    echo "[FAIL] $STAGE" >&2
    return 1
  fi
}
play() { "$A" -i "$I1" -i "$I2" "$ROOT/ansible/$1" -e "$2"; }
require_marker() {
  grep -Fq "$2" "$E/$1.log" || { echo "[FAIL] Missing $2 in $1" >&2; exit 1; }
}
run source NORTH_TOPIC20_AUTONOMOUS_SOURCE_GATE=PASS \
    bash scripts/check-north-topic20-autonomous-source.sh
run disabled-task NORTH_TOPIC20_AUTO_SNAPSHOT=PASS \
    play north-topic20-autonomous-readonly.yml '{}'
for marker in 'NORTH_TOPIC20_AUTO_SNAPSHOT_TASK=Disabled' \
              'NORTH_TOPIC20_AUTO_SNAPSHOT_DACL_PROTECTED=True' \
              'NORTH_TOPIC20_AUTO_SNAPSHOT_ACE_COUNT=3'; do
  require_marker disabled-task "$marker"
done
run baseline NORTH_TOPIC20_STATE_INSPECTION=PASS \
    play north-topic20-failed-arm-readonly.yml '{}'
for marker in 'NORTH_TOPIC20_STATE_SCRIPT=ORIGINAL_TWO_LINE' \
              'NORTH_TOPIC20_STATE_TRIGGER=ABSENT' \
              'NORTH_TOPIC20_STATE_SHELL_PROOF=False' \
              'NORTH_TOPIC20_STATE_RECOVERY_PROOF=False'; do
  require_marker baseline "$marker"
done
run helper NORTH_TOPIC20_INTERACTIVE_HELPER_VALID=PASS \
    play north-topic20-interactive-pilot.yml '{"north_t20_interactive_action":"validate"}'
run resume NORTH_TOPIC20_AUTO_TASK_STATE=ENABLED \
    play north-topic20-autonomous.yml '{"north_t20_auto_action":"resume","north_t20_auto_confirm":true}'
require_marker resume 'NORTH_TOPIC20_AUTO_READY=PASS'
run final NORTH_TOPIC20_AUTO_READY=PASS \
    play north-topic20-autonomous.yml '{"north_t20_auto_action":"validate"}'
require_marker final 'NORTH_TOPIC20_AUTO_TASK_STATE=ENABLED'
echo 'NORTH_TOPIC20_REPLAY_READY=PASS'
