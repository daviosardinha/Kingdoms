#!/usr/bin/env bash
# NORTH Topic20 single Kali-driven lifecycle: Rickon token -> SCM -> SYSTEM console -> cleanup -> regression.
# Do not re-run after a failure without examining the retained journal and guest state.
set -Eeuo pipefail
umask 077
if [[ $# != 2 || "$1" != '--execute' || "$2" != '--confirm-transient-right' ]]; then
  echo 'Usage: validate-north-topic20-interactive-full.sh --execute --confirm-transient-right' >&2
  exit 2
fi
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH='feature/north-topic20-interactive-system-20261206'
[[ "$(git branch --show-current)" == "$BRANCH" ]] || { echo '[FAIL] Incorrect branch' >&2; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo '[FAIL] Tracked checkout dirty' >&2; exit 1; }
[[ -z "$(git ls-files --others --exclude-standard)" ]] || { echo '[FAIL] Untracked files' >&2; exit 1; }
git fetch origin "$BRANCH"
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || { echo '[FAIL] Local source not synced' >&2; exit 1; }
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" ]] || { echo '[FAIL] GOAD Ansible venv absent' >&2; exit 1; }
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")
command -v flock >/dev/null
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || { echo '[FAIL] Symlink evidence root' >&2; exit 1; }
mkdir -p -m 700 "$E_ROOT"
exec 9>"$E_ROOT/.north-t20-interactive.lock"
flock -n 9 || { echo '[FAIL] Another interactive pilot holds the lock' >&2; exit 1; }
E="$(mktemp -d "$E_ROOT/north-t20-full-XXXXXXXX")"
chmod 700 "$E"
STEP=source-validation
finish() {
  rc=$?
  trap - EXIT
  unset NORTH_RICKON_PASSWORD
  if [[ "$rc" == 0 ]]; then RESULT=PASS; else RESULT=FAIL; fi
  printf 'NORTH_TOPIC20_FULL_ACCEPTANCE=%s\nLAST_STAGE=%s\nCOMMIT=%s\nEVIDENCE=%s\n' \
    "$RESULT" "$STEP" "$(git rev-parse HEAD)" "$E" | tee "$E/summary.txt"
  if [[ "$rc" != 0 ]]; then
    echo '[STOP] Do not blindly retry or start cleanup without reviewing the failed journal and WS01 state.' >&2
  fi
  exit "$rc"
}
trap finish EXIT
run() {
  STEP="$1"
  marker="$2"
  shift 2
  echo "[RUN] $STEP"
  if "$@" >"$E/$STEP.log" 2>&1 &&
     grep -Fq "$marker" "$E/$STEP.log" &&
     grep -Eq 'unreachable=0[[:space:]]+failed=0' "$E/$STEP.log"; then
    echo "[PASS] $STEP"
  else
    tail -n 55 "$E/$STEP.log" >&2
    echo "[FAIL] $STEP; evidence=$E" >&2
    return 1
  fi
}
pilot() {
  local action="$1" opt=false
  case "$action" in arm|disarm|restore|remove|install) opt=true ;; esac
  "$A" "${INV[@]}" "$ROOT/ansible/north-topic20-interactive-pilot.yml" \
    -e "{\"north_t20_interactive_action\":\"$action\",\"north_t20_interactive_execute\":$opt}"
}
regress() {
  local file="$1" extra="$2"
  "$A" "${INV[@]}" "$ROOT/ansible/$file" -e "$extra"
}
for playbook in north-topic20-interactive-pilot.yml north-topic20-interactive-learner-write.yml \
  north-topic20-recovery-pilot.yml north-topic20-independent-trigger.yml windows-lpe.yml \
  course1-phase04-foothold.yml north-exercise-health-readonly.yml; do
  "$A" "${INV[@]}" --syntax-check "$ROOT/ansible/$playbook" >"$E/syntax-${playbook}.log" 2>&1 || {
    tail -n 45 "$E/syntax-${playbook}.log" >&2; exit 1;
  }
done
python3 -m unittest -v tests.test_north_topic20_interactive_source >"$E/source-tests.log" 2>&1 || {
  tail -n 50 "$E/source-tests.log" >&2; exit 1;
}
echo '[PASS] Source checks and Ansible syntax'
run helper-before NORTH_TOPIC20_INTERACTIVE_HELPER_VALID=PASS pilot validate
STEP=rickon-secret
if [[ -z "${NORTH_RICKON_PASSWORD:-}" ]]; then
  read -r -s -p 'NORTH Rickon domain password (Kali only): ' NORTH_RICKON_PASSWORD
  printf '\n'
fi
[[ -n "$NORTH_RICKON_PASSWORD" ]] || { echo '[FAIL] Rickon password missing' >&2; exit 1; }
export NORTH_RICKON_PASSWORD
run rickon-medium-write NORTH_TOPIC20_RICKON_WRITE=PASS \
  "$A" "${INV[@]}" "$ROOT/ansible/north-topic20-interactive-learner-write.yml" \
  -e '{"north_t20_learner_write_execute":true}'
unset NORTH_RICKON_PASSWORD
run independent-arm NORTH_TOPIC20_INTERACTIVE_TASK_DACL=PASS pilot arm
if ! grep -Fq 'NORTH_TOPIC20_INTERACTIVE_TRIGGER_ARMED=PASS' "$E/independent-arm.log"; then
  echo '[FAIL] Independent trigger not verified as armed' >&2; exit 1
fi
STEP=independent-system-observe
found=false
for attempt in $(seq 1 36); do
  if pilot observe > "$E/independent-system-observe.log" 2>&1 &&
     grep -Fq 'NORTH_TOPIC20_INTERACTIVE_SYSTEM=PASS' "$E/independent-system-observe.log" &&
     grep -Eq 'unreachable=0[[:space:]]+failed=0' "$E/independent-system-observe.log"; then
    found=true; break
  fi
  sleep 5
done
[[ "$found" == true ]] || {
  tail -n 55 "$E/independent-system-observe.log" >&2
  echo '[FAIL] Independent interactive SYSTEM CMD not independently verified' >&2
  exit 1
}
echo '[PASS] Independent interactive SYSTEM process observed in Rickon RDP session'
run independent-disarm NORTH_TOPIC20_INTERACTIVE_TRIGGER_DISARMED=PASS pilot disarm
run scoped-shell-and-script-restore NORTH_TOPIC20_INTERACTIVE_RESTORED=PASS pilot restore
if grep -Fq 'ABORTED_NO_SHELL_PROOF' "$E/scoped-shell-and-script-restore.log"; then
  echo '[FAIL] Restore was only an aborted operation; SYSTEM shell not proven' >&2; exit 1
fi
run restored-script NORTH_TOPIC20_POSTCYCLE_READY=PASS \
  regress north-topic20-independent-trigger.yml '{"north_t20_trigger_action":"postcycle-ready"}'
run recovery-mechanics NORTH_TOPIC20_SCM_RECOVERY_CONFIG=PASS \
  regress north-topic20-recovery-pilot.yml '{"north_topic20_action":"validate"}'
run existing-19 WINDOWS_LPE_STORED_RUNAS_CREDENTIALS=VULNERABLE \
  regress windows-lpe.yml '{"windows_lpe_action":"validate","windows_lpe_profile":"full-lpe","windows_lpe_validate_state":"vulnerable"}'
run ifeo-19 WINDOWS_LPE_IFEO_HIJACKING=VULNERABLE \
  regress windows-lpe.yml '{"windows_lpe_action":"validate","windows_lpe_validate_state":"vulnerable","windows_lpe_techniques":["ifeo_hijacking"],"windows_lpe_allow_candidate":true}'
run ws01-security PHASE04_WS01_SECURITY_CONTROLS=PASS \
  regress course1-phase04-foothold.yml '{}'
run north-ad-health 'NORTH_EXERCISE_AD_HEALTH=PASS host=WS01' \
  regress north-exercise-health-readonly.yml '{}'
run helper-final NORTH_TOPIC20_INTERACTIVE_HELPER_VALID=PASS pilot validate
echo 'NORTH_TOPIC20_INTERACTIVE_SYSTEM_CMD=PASS'
echo 'NORTH_TOPIC20_OTHER_19_AND_AD=PASS'
echo 'NORTH_TOPIC20_FULL_ACCEPTANCE=PASS'
