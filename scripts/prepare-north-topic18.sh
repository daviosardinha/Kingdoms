#!/usr/bin/env bash
# NORTH-only Topic 18 reviewed MSI source, staging and teardown gates.
# --stage builds and copies the MSI; it never invokes msiexec or the custom action.
set -Eeuo pipefail

if [[ $# -eq 0 ]]; then set -- --check; fi
ACTION="$1"
if [[ "$ACTION" != "--check" && "$ACTION" != "--stage" &&
      "$ACTION" != "--validate" && "$ACTION" != "--cleanup" ]]; then
  printf 'Usage: %s [--check|--stage|--validate|--cleanup]\n' "$0" >&2
  exit 2
fi
# The CLI uses --validate/--cleanup, while Ansible expects validate/cleanup.
# Normalize only after checking the exact allowed command-line values.
MODE="${ACTION#--}"

FIX="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
ROOT="$HOME/kingdoms-north-release-gate"
INSTANCE="b2aeec-north-vmware"
ANSIBLE="$HOME/.goad/.venv/bin/ansible-playbook"
export ANSIBLE_CONFIG="$FIX/ansible/ansible.cfg"

[[ -x "$ANSIBLE" ]] || { echo "[FAIL] Ansible executable missing: $ANSIBLE"; exit 1; }
[[ -f "$ROOT/ad/GOAD/data/inventory" ]] || { echo "[FAIL] NORTH lab inventory absent"; exit 1; }
[[ -f "$ROOT/workspace/$INSTANCE/inventory" ]] || { echo "[FAIL] Instance inventory absent"; exit 1; }
[[ -f "$ROOT/globalsettings.ini" ]] || { echo "[FAIL] Global inventory absent"; exit 1; }

runplay() {
  "$ANSIBLE" \
    -i "$ROOT/ad/GOAD/data/inventory" \
    -i "$ROOT/workspace/$INSTANCE/inventory" \
    -i "$ROOT/globalsettings.ini" \
    "$@"
}

if [[ "$ACTION" == "--check" || "$ACTION" == "--stage" ]]; then
  echo '=== NORTH Topic 18: source-only regressions ==='
  (cd "$FIX" && python3 -m unittest discover -s tests -p 'test_north_topic18_msi_source.py')
  echo '=== NORTH Topic 18: playbook syntax ==='
  runplay "$FIX/ansible/north-kingdom-shell-pilot.yml" --syntax-check
  runplay "$FIX/ansible/north-topic18-msi-proof.yml" --syntax-check
  runplay "$FIX/ansible/windows-lpe.yml" --syntax-check
fi

if [[ "$ACTION" == "--check" ]]; then
  echo '[PASS] Source and syntax gates completed. No Windows changes requested.'
  exit 0
fi

if [[ "$ACTION" == "--stage" ]]; then
  for binary in wixl msiinfo; do
    command -v "$binary" >/dev/null 2>&1 || {
      echo "[FAIL] Kali needs $binary. Install the wixl and msitools packages." >&2
      exit 1
    }
  done
  echo '=== NORTH Topic 18: prove both policies already configured ==='
  runplay "$FIX/ansible/windows-lpe.yml" -e \
    '{"windows_lpe_action":"validate","windows_lpe_validate_state":"vulnerable","windows_lpe_techniques":["always_install_elevated"]}'
  echo '=== NORTH Topic 18: compile scoped shell WITHOUT execution ==='
  runplay "$FIX/ansible/north-kingdom-shell-pilot.yml"
  echo '=== NORTH Topic 18: build, inspect and stage MSI WITHOUT executing it ==='
  runplay "$FIX/ansible/north-topic18-msi-proof.yml" \
    -e '{"north_topic18_action":"stage","north_topic18_allow_proof":true}'
else
  echo "=== NORTH Topic 18: $ACTION reviewed MSI ==="
  runplay "$FIX/ansible/north-topic18-msi-proof.yml" \
    -e "{\"north_topic18_action\":\"$MODE\",\"north_topic18_allow_proof\":true}"
fi

echo "[PASS] NORTH Topic 18 $ACTION completed."
echo '[INFO] This runner never invokes msiexec or launches a SYSTEM shell.'
