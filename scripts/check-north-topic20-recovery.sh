#!/usr/bin/env bash
# NORTH Topic 20 service recovery feasibility only. This tool is READ-ONLY.
# Deliberately offers no --apply, --reset or other guest-mutation mode.
set -euo pipefail

MODE="${1:---check}"
BRANCH="feature/north-topic20-service-recovery-pilot-20261206"
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd -P)"
cd "$ROOT"
case "$MODE" in
  --check|--audit) ;;
  *) echo "Only --check and --audit are available; provisioning is NOT implemented" >&2; exit 2 ;;
esac
test "$(git branch --show-current)" = "$BRANCH" || {
  echo "Wrong branch; expected $BRANCH" >&2
  exit 1
}
git diff --quiet && git diff --cached --quiet || {
  echo "Tracked files changed; refusing" >&2
  exit 1
}
test -z "$(git ls-files --others --exclude-standard)" || {
  echo "Untracked files; refusing" >&2
  exit 1
}
test "$(git rev-parse HEAD)" = "$(git rev-parse "refs/remotes/origin/$BRANCH")" || {
  echo "Checkout is not origin-synced; pull --ff-only first" >&2
  exit 1
}
test -f "$ROOT/ansible/ansible.cfg" || {
  echo "Missing Ansible configuration" >&2
  exit 1
}
PLAYBOOK="$HOME/.goad/.venv/bin/ansible-playbook"
test -x "$PLAYBOOK" || {
  echo "Missing GOAD Ansible virtualenv" >&2
  exit 1
}
test -f "$ROOT/ad/GOAD/data/inventory" &&
test -f "$ROOT/ad/GOAD/providers/vmware/inventory" || {
  echo "NORTH inventory missing" >&2
  exit 1
}
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
if test -f "$ROOT/globalsettings.ini"; then INV+=(-i "$ROOT/globalsettings.ini"); fi
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"

python3 -m unittest -v tests.test_north_topic20_recovery_source
"$PLAYBOOK" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic20-recovery-readonly-audit.yml"
echo 'NORTH_TOPIC20_RECOVERY_SOURCE=PASS'
if [[ "$MODE" == '--audit' ]]; then
  "$PLAYBOOK" "${INV[@]}" "$ROOT/ansible/north-topic20-recovery-readonly-audit.yml"
fi
