#!/usr/bin/env bash
# Explicitly authorized one-shot NORTH Topic 20 SCM recovery mechanics pilot.
# Never modifies the existing seimpersonate_privilege or the 20-topic catalog.
set -Eeuo pipefail
umask 077

MODE="$1"
AUTH=""
if [[ $# -ge 2 ]]; then AUTH="$2"; fi
BRANCH="feature/north-topic20-service-recovery-pilot-20261206"
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
case "$MODE" in
  --check|--audit)
    [[ $# -eq 1 ]] || { echo "Unexpected arguments" >&2; exit 2; }
    ;;
  --pilot-cycle|--repair-script-acl)
    [[ $# -eq 2 && "$AUTH" == "--execute" ]] || {
      echo "Pilot changes require --pilot-cycle --execute or --repair-script-acl --execute and a recovery snapshot" >&2
      exit 2
    }
    ;;
  *)
    echo "Usage: $0 --check|--audit|--pilot-cycle --execute|--repair-script-acl --execute" >&2
    exit 2
    ;;
esac
[[ "$(git branch --show-current)" == "$BRANCH" ]] || {
  echo "Wrong branch" >&2; exit 1;
}
git diff --quiet && git diff --cached --quiet || {
  echo "Dirty tracked checkout; refusing" >&2; exit 1;
}
[[ -z "$(git ls-files --others --exclude-standard)" ]] || {
  echo "Untracked files; refusing" >&2; exit 1;
}
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || {
  echo "Checkout not synced to origin; pull --ff-only first" >&2; exit 1;
}
ANSIBLE="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$ANSIBLE" ]] || { echo "GOAD Ansible virtualenv not found" >&2; exit 1; }
[[ -f "$ROOT/ad/GOAD/data/inventory" ]] &&
[[ -f "$ROOT/ad/GOAD/providers/vmware/inventory" ]] || {
  echo "NORTH inventory missing" >&2; exit 1;
}
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")

python3 -m unittest -v \
  tests.test_north_topic20_recovery_source \
  tests.test_north_topic20_recovery_candidate_source
"$ANSIBLE" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-recovery-readonly-audit.yml"
"$ANSIBLE" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-recovery-pilot.yml"
echo 'NORTH_TOPIC20_PILOT_SOURCE=PASS'
if [[ "$MODE" == '--check' ]]; then exit 0; fi

if [[ "$MODE" == '--audit' ]]; then
  exec "$ANSIBLE" "${INV[@]}" "$ROOT/ansible/north-topic20-recovery-readonly-audit.yml"
fi

E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || { echo "Evidence root symlink blocked" >&2; exit 1; }
mkdir -p -m 700 "$E_ROOT"
command -v flock >/dev/null || { echo "flock missing" >&2; exit 1; }
exec 9>"$E_ROOT/.north-topic20-pilot.lock"
flock -n 9 || { echo "Another Topic20 pilot is running" >&2; exit 1; }
E="$(mktemp -d "$E_ROOT/north-t20-recovery-XXXXXXXX")"
chmod 700 "$E"
STEP="preflight"
STATUS="FAIL"
finalize() {
  local rc=$?
  trap - EXIT
  if [[ "$rc" -eq 0 ]]; then STATUS="PASS"; fi
  printf 'NORTH_TOPIC20_PILOT=%s\nLAST_STAGE=%s\nCOMMIT=%s\nEVIDENCE=%s\n' \
    "$STATUS" "$STEP" "$(git rev-parse HEAD)" "$E" | tee "$E/summary.txt"
  exit "$rc"
}
trap finalize EXIT
run() {
  STEP="$1"
  shift
  echo "[RUN] $STEP"
  if "$@" > "$E/$STEP.log" 2>&1; then
    echo "[PASS] $STEP"
    printf '%s\tPASS\n' "$STEP" >> "$E/stages.tsv"
  else
    printf '%s\tFAIL\n' "$STEP" >> "$E/stages.tsv"
    tail -n 35 "$E/$STEP.log" >&2
    echo "[FAIL] $STEP, evidence: $E" >&2
    return 1
  fi
}
pilot() {
  local mode="$1" opt=false
  case "$mode" in
    stage|probe|reset) opt=true ;;
    validate|clean) ;;
    *) echo "Invalid pilot mode" >&2; return 2 ;;
  esac
  "$ANSIBLE" "${INV[@]}" "$ROOT/ansible/north-topic20-recovery-pilot.yml" \
    -e "{\"north_topic20_action\":\"$mode\",\"north_topic20_allow_changes\":$opt}"
}
if [[ "$MODE" == '--repair-script-acl' ]]; then
  # Candidate already installed. No resets, new triggers or replans.
  run repair-acl "$ANSIBLE" "${INV[@]}" "$ROOT/ansible/north-topic20-recovery-pilot.yml" \
    -e '{"north_topic20_action":"repair-script-acl","north_topic20_allow_changes":true}'
  grep -Fq 'NORTH_TOPIC20_SCRIPT_ACL_REPAIR=PASS' "$E/repair-acl.log" || {
    echo "Repair marker missing; refusing success" >&2; exit 1;
  }
  run verify-repair "$ANSIBLE" "${INV[@]}" "$ROOT/ansible/north-topic20-recovery-pilot.yml" \
    -e '{"north_topic20_action":"validate"}'
  grep -Fq 'NORTH_TOPIC20_RECOVERY_SCRIPT_WRITABLE=PASS' "$E/verify-repair.log" || {
    echo "Write ACL marker missing" >&2; exit 1;
  }
  echo "NORTH_TOPIC20_SCRIPT_ONLY_WRITE_REPAIR=PASS"
  echo "NORTH_TOPIC20_INTERACTIVE_SYSTEM_CMD=NOT_YET_PROVEN"
  exit 0
fi

run readonly-audit "$ANSIBLE" "${INV[@]}" "$ROOT/ansible/north-topic20-recovery-readonly-audit.yml"
run clean-before pilot clean
run stage-first pilot stage
run validate-first pilot validate
run scm-identity-probe pilot probe
run owned-reset pilot reset
run clean-after pilot clean
run stage-final pilot stage
run validate-final pilot validate
echo 'NORTH_TOPIC20_RECOVERY_MECHANICS=SCM_SYSTEM_BASELINE_PROVEN'
echo 'NORTH_TOPIC20_LEARNER_INTERACTIVE_SYSTEM=NOT_YET_VALIDATED'
