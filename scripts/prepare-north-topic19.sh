#!/usr/bin/env bash
# NORTH Climb the Keep Topic 19 SeRestorePrivilege source qualification and
# opt-in provisioning. Never runs the learner payload or starts scheduled tasks.
set -Eeuo pipefail

ACTION="${1:---check}"
if [[ "$ACTION" != "--check" && "$ACTION" != "--apply" ]]; then
  printf 'Usage: %s [--check|--apply]\n' "$0" >&2
  exit 2
fi

FIX="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
ROOT="$HOME/kingdoms-north-release-gate"
INSTANCE="b2aeec-north-vmware"
ANSIBLE="$HOME/.goad/.venv/bin/ansible-playbook"
export ANSIBLE_CONFIG="$FIX/ansible/ansible.cfg"

[[ -x "$ANSIBLE" ]] || { echo "[FAIL] Ansible executable missing: $ANSIBLE"; exit 1; }
[[ -f "$ROOT/ad/GOAD/data/inventory" ]] || { echo "[FAIL] NORTH lab inventory absent"; exit 1; }
[[ -f "$ROOT/workspace/$INSTANCE/inventory" ]] || { echo "[FAIL] Instance inventory absent"; exit 1; }
[[ -f "$ROOT/globalsettings.ini" ]] || { echo "[FAIL] Global inventory absent"; exit 1; }
[[ -f "$FIX/ansible/roles/windows_lpe/files/KingdomRestoreWrite.cs" ]] || { echo "[FAIL] New restore writer source absent"; exit 1; }

runplay() {
  "$ANSIBLE" \
    -i "$ROOT/ad/GOAD/data/inventory" \
    -i "$ROOT/workspace/$INSTANCE/inventory" \
    -i "$ROOT/globalsettings.ini" \
    "$@"
}

echo '=== NORTH Topic 19: source regression ==='
(
  cd "$FIX"
  python3 -m unittest discover -s tests -p 'test_north_serestore_source.py'
  python3 -m unittest discover -s tests -p 'test_north_kingdom_shell_pilot.py'
)

echo '=== NORTH Topic 19: syntax gates ==='
runplay "$FIX/ansible/windows-lpe.yml" --syntax-check
runplay "$FIX/ansible/north-kingdom-shell-pilot.yml" --syntax-check
runplay "$FIX/ansible/north-topic19-retire-sebackup.yml" --syntax-check

if [[ "$ACTION" == "--check" ]]; then
  echo '[PASS] Source and syntax gates completed. No Windows changes requested.'
  exit 0
fi

echo '=== NORTH Topic 19: stage updated interactive shell WITHOUT execution ==='
runplay "$FIX/ansible/north-kingdom-shell-pilot.yml"

echo '=== NORTH Topic 19: apply ONLY SeRestorePrivilege candidate and benign task ==='
runplay "$FIX/ansible/windows-lpe.yml" \
  -e '{"windows_lpe_action":"apply","windows_lpe_allow_candidate":true,"windows_lpe_techniques":["serestore_privilege"]}'

echo '=== NORTH Topic 19: validate protected target and privilege assignment ==='
runplay "$FIX/ansible/windows-lpe.yml" \
  -e '{"windows_lpe_action":"validate","windows_lpe_validate_state":"vulnerable","windows_lpe_allow_candidate":true,"windows_lpe_techniques":["serestore_privilege"]}'

echo '[PASS] NORTH Topic 19 provisioning and validation completed.'
echo '[INFO] No task started, no restore writer executed and no SYSTEM shell claimed.'
echo '[INFO] New Rickon logon required before privilege appears in the learner token.'
