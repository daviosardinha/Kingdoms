#!/usr/bin/env bash
# NORTH Topic20 automatic install source and Ansible syntax checks (no guest changes).
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
[[ "$(git branch --show-current)" == feature/north-topic20-interactive-system-20261206 ]] || { echo '[FAIL] wrong branch' >&2; exit 1; }
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" ]] || { echo '[FAIL] GOAD Ansible not installed' >&2; exit 1; }
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
"$HOME/.goad/.venv/bin/python" -m unittest -v tests.test_north_topic20_autonomous_source tests.test_north_topic20_interactive_source tests.test_course1_ansible_manifest
for p in ws01-lpe-install.yml north-topic20-autonomous.yml north-topic20-autonomous-readonly.yml north-topic20-recovery-pilot.yml north-topic20-interactive-pilot.yml; do
  "$A" -i "$ROOT/ad/NORTH/data/inventory" -i "$ROOT/globalsettings.ini" \
    --syntax-check "$ROOT/ansible/$p"
done
for sh in scripts/upgrade-north-topic20-replay-helper.sh scripts/resume-north-topic20-replay-upgrade.sh scripts/validate-north-topic20-autonomous.sh; do
  bash -n "$ROOT/$sh"
done
echo 'NORTH_TOPIC20_AUTONOMOUS_SOURCE_GATE=PASS'
