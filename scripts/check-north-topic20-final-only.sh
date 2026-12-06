#!/usr/bin/env bash
# Post-reapply continuation. Does NOT re-arm, reset, or reinstall Topic20.
# Existing full-lpe validate may temporarily add/remove SeBatchLogonRight.
set -Eeuo pipefail
umask 077
if [[ $# -ne 1 || "$1" != '--confirm-transient-right' ]]; then
  echo 'Usage: $0 --confirm-transient-right' >&2
  exit 2
fi
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
BRANCH='feature/north-topic20-service-recovery-pilot-20261206'
[[ "$(git branch --show-current)" == "$BRANCH" ]] || { echo 'Wrong branch' >&2; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo 'Dirty tracked checkout' >&2; exit 1; }
[[ -z "$(git ls-files --others --exclude-standard)" ]] || { echo 'Untracked files' >&2; exit 1; }
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] || { echo 'Source not synced' >&2; exit 1; }
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" ]] || { echo 'Ansible missing' >&2; exit 1; }
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")
"$A" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-independent-trigger.yml"
"$A" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-recovery-pilot.yml"
command -v flock >/dev/null || exit 1
E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || exit 1
mkdir -p -m 700 "$E_ROOT"
exec 9>"$E_ROOT/.north-t20-postcycle.lock"
flock -n 9 || { echo 'Postcycle verification already running' >&2; exit 1; }
E="$(mktemp -d "$E_ROOT/north-t20-final-XXXXXXXX")"
chmod 700 "$E"
STEP=preflight
finish() {
  local rc=$? status=FAIL
  trap - EXIT
  [[ "$rc" -eq 0 ]] && status=PASS
  printf 'NORTH_TOPIC20_FINAL_CHECK=%s\nLAST_STAGE=%s\nCOMMIT=%s\nEVIDENCE=%s\n' \
    "$status" "$STEP" "$(git rev-parse HEAD)" "$E" | tee "$E/summary.txt"
  exit "$rc"
}
trap finish EXIT
check() {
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
check restored-script NORTH_TOPIC20_POSTCYCLE_READY=PASS \
  "$A" "${INV[@]}" "$ROOT/ansible/north-topic20-independent-trigger.yml" \
  -e '{"north_t20_trigger_action":"postcycle-ready"}'
check candidate-final NORTH_TOPIC20_SCM_RECOVERY_CONFIG=PASS \
  "$A" "${INV[@]}" "$ROOT/ansible/north-topic20-recovery-pilot.yml" \
  -e '{"north_topic20_action":"validate"}'
check implemented-19 WINDOWS_LPE_STORED_RUNAS_CREDENTIALS=VULNERABLE \
  "$A" "${INV[@]}" "$ROOT/ansible/windows-lpe.yml" \
  -e '{"windows_lpe_action":"validate","windows_lpe_profile":"full-lpe","windows_lpe_validate_state":"vulnerable"}'
check ifeo-19 WINDOWS_LPE_IFEO_HIJACKING=VULNERABLE \
  "$A" "${INV[@]}" "$ROOT/ansible/windows-lpe.yml" \
  -e '{"windows_lpe_action":"validate","windows_lpe_validate_state":"vulnerable","windows_lpe_techniques":["ifeo_hijacking"],"windows_lpe_allow_candidate":true}'
check ws01-security PHASE04_WS01_SECURITY_CONTROLS=PASS \
  "$A" "${INV[@]}" "$ROOT/ansible/course1-phase04-foothold.yml"
check north-ad 'NORTH_EXERCISE_AD_HEALTH=PASS host=WS01' \
  "$A" "${INV[@]}" "$ROOT/ansible/north-exercise-health-readonly.yml"
echo 'NORTH_TOPIC20_BOUNDED_POSTCYCLE_ACCEPTANCE=PASS'
echo 'NORTH_TOPIC20_INTERACTIVE_SYSTEM_CMD=NOT_YET_PROVEN'
