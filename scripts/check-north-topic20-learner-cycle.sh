#!/usr/bin/env bash
# One-shot Kali acceptance of bounded learner-controlled SCM recovery execution.
# Requires prior proof-line append from Rickon's genuine medium-integrity RDP.
# Not an interactive SYSTEM CMD qualification.
set -Eeuo pipefail
umask 077
MODE=execute
if [[ $# -eq 1 && "$1" == "--execute" ]]; then
  :
elif [[ $# -eq 2 && "$1" == "--resume-armed" && "$2" == "--execute" ]]; then
  MODE=resume
else
  echo "Usage: $0 --execute | --resume-armed --execute" >&2
  exit 2
fi
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH=feature/north-topic20-service-recovery-pilot-20261206
[[ "$(git branch --show-current)" == "$BRANCH" ]] || exit 1
git diff --quiet && git diff --cached --quiet || exit 1
[[ -z "$(git ls-files --others --exclude-standard)" ]] || exit 1
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || exit 1
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" ]] || exit 1
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")
python3 -m unittest -v tests.test_north_topic20_independent_source
"$A" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-independent-trigger.yml"
echo 'NORTH_TOPIC20_BOUNDED_SOURCE=PASS'
command -v flock >/dev/null || exit 1
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || exit 1
mkdir -p -m 700 "$E_ROOT"
exec 9>"$E_ROOT/.north-t20-independent.lock"
flock -n 9 || exit 1
E="$(mktemp -d "$E_ROOT/north-t20-independent-XXXXXXXX")"
chmod 700 "$E"
STEP=preflight
on_exit() {
  local rc=$? status=FAIL
  trap - EXIT
  [[ "$rc" == 0 ]] && status=PASS
  printf 'NORTH_TOPIC20_BOUNDED_CYCLE=%s\nLAST_STAGE=%s\nCOMMIT=%s\nEVIDENCE=%s\n' \
    "$status" "$STEP" "$(git rev-parse HEAD)" "$E" | tee "$E/summary.txt"
  exit "$rc"
}
trap on_exit EXIT
run() {
  STEP="$1"
  local marker="$2"
  shift 2
  echo "[RUN] $STEP"
  if "$@" > "$E/$STEP.log" 2>&1 &&
      grep -Fq "$marker" "$E/$STEP.log" &&
      grep -Eq 'unreachable=0[[:space:]]+failed=0' "$E/$STEP.log"; then
    echo "[PASS] $STEP"
  else
    tail -n 35 "$E/$STEP.log" >&2
    echo "[FAIL] $STEP; evidence=$E" >&2
    return 1
  fi
}
pilot() {
  local action="$1" opt=false
  case "$action" in stage|reset|probe) opt=true;; esac
  "$A" "${INV[@]}" "$ROOT/ansible/north-topic20-recovery-pilot.yml" \
    -e "{\"north_topic20_action\":\"$action\",\"north_topic20_allow_changes\":$opt}"
}
trigger() {
  local action="$1" opt=false
  case "$action" in arm|disarm|restore) opt=true;; esac
  "$A" "${INV[@]}" "$ROOT/ansible/north-topic20-independent-trigger.yml" \
    -e "{\"north_t20_trigger_action\":\"$action\",\"north_t20_trigger_allow_changes\":$opt}"
}
run candidate-precheck NORTH_TOPIC20_SCM_RECOVERY_CONFIG=PASS pilot validate
if [[ "$MODE" == "resume" ]]; then
  # The earlier run *created* the scheduled task but failed its output-marker check.
  # Never arm a second trigger. Require exact existing task + ownership + script hash.
  run existing-arm NORTH_TOPIC20_EXISTING_TRIGGER=OWNED trigger inspect-armed
else
  run independent-arm NORTH_TOPIC20_INDEPENDENT_TRIGGER=ARMED trigger arm
fi
STEP=independent-observe
echo '[RUN] independent-observe'
ok=false
for attempt in $(seq 1 36); do
  if trigger observe > "$E/$STEP.log" 2>&1 &&
      grep -Fq 'NORTH_TOPIC20_RICKON_SCRIPT_MARKER_EXECUTED=PASS' "$E/$STEP.log" &&
      grep -Fq 'NORTH_TOPIC20_INDEPENDENT_SCM_SYSTEM=PASS' "$E/$STEP.log"; then
    ok=true; break
  fi
  sleep 5
done
[[ "$ok" == true ]] || { tail -n 35 "$E/$STEP.log" >&2; exit 1; }
echo '[PASS] independent-observe'
run independent-disarm NORTH_TOPIC20_INDEPENDENT_TRIGGER=DISARMED trigger disarm
run bounded-restore NORTH_TOPIC20_SCRIPT_BASELINE_RESTORED=PASS trigger restore
run candidate-restored NORTH_TOPIC20_SCM_RECOVERY_CONFIG=PASS pilot validate
run candidate-reset NORTH_TOPIC20_RECOVERY_CANDIDATE=CLEAN pilot reset
run candidate-clean NORTH_TOPIC20_RECOVERY_CANDIDATE=CLEAN pilot clean
run candidate-reapply NORTH_TOPIC20_RECOVERY_STAGE=PASS pilot stage
run candidate-final NORTH_TOPIC20_SCM_RECOVERY_CONFIG=PASS pilot validate
run existing-19 WINDOWS_LPE_STORED_RUNAS_CREDENTIALS=VULNERABLE \
  "$A" "${INV[@]}" "$ROOT/ansible/windows-lpe.yml" \
  -e '{"windows_lpe_action":"validate","windows_lpe_profile":"full-lpe","windows_lpe_validate_state":"vulnerable"}'
run ifeo-19 WINDOWS_LPE_IFEO_HIJACKING=VULNERABLE \
  "$A" "${INV[@]}" "$ROOT/ansible/windows-lpe.yml" \
  -e '{"windows_lpe_action":"validate","windows_lpe_validate_state":"vulnerable","windows_lpe_techniques":["ifeo_hijacking"],"windows_lpe_allow_candidate":true}'
run ws01-security PHASE04_WS01_SECURITY_CONTROLS=PASS \
  "$A" "${INV[@]}" "$ROOT/ansible/course1-phase04-foothold.yml"
run north-ad 'NORTH_EXERCISE_AD_HEALTH=PASS host=WS01' \
  "$A" "${INV[@]}" "$ROOT/ansible/north-exercise-health-readonly.yml"
echo 'NORTH_TOPIC20_BOUNDED_INDEPENDENT_RECOVERY=PASS'
echo 'NORTH_TOPIC20_RDP_WRITE_PROVENANCE=REVIEW_USER_EVIDENCE'
echo 'NORTH_TOPIC20_INTERACTIVE_SYSTEM_CMD=NOT_YET_PROVEN'
