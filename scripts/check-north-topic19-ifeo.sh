#!/usr/bin/env bash
# NORTH Topic 19 IFEO source and live pilot. Never modifies other techniques.
set -euo pipefail

MODE="${1:---check}"
BRANCH="feature/north-topic19-ifeo-pilot-20261205"
ROOT="$(cd -- "$(dirname -- "$0")/.." && pwd)"
cd "$ROOT"
case "$MODE" in
  --check|--audit|--apply|--validate|--verify-exploit|--reset|--clean|--exercise|--diagnose-token) ;;
  *) echo "Usage: $0 --check|--audit|--apply|--validate|--verify-exploit|--reset|--clean|--exercise|--diagnose-token" >&2; exit 2 ;;
esac
test "$(git branch --show-current)" = "$BRANCH" || { echo "Wrong branch (expected $BRANCH)" >&2; exit 1; }
git diff --quiet && git diff --cached --quiet || { echo "Dirty tracked checkout; refusing" >&2; exit 1; }
test -z "$(git ls-files --others --exclude-standard)" || { echo "Untracked files in checkout; refusing" >&2; exit 1; }
test "$(git rev-parse HEAD)" = "$(git rev-parse "refs/remotes/origin/$BRANCH")" || {
  echo "Source checkout differs from origin/$BRANCH; fetch and fast-forward first" >&2
  exit 1
}
PLAYBOOK="$HOME/.goad/.venv/bin/ansible-playbook"
test -x "$PLAYBOOK" || { echo "Missing GOAD Ansible virtualenv: $PLAYBOOK" >&2; exit 1; }
test -f "$ROOT/ansible/ansible.cfg" || { echo "Missing Ansible configuration" >&2; exit 1; }
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
if test -f "$ROOT/globalsettings.ini"; then INV+=(-i "$ROOT/globalsettings.ini"); fi
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"

source_gate() {
  python3 -m unittest -v tests.test_north_topic19_ifeo_source tests.test_north_topic19_kali_exercise_source
  "$PLAYBOOK" "${INV[@]}" --syntax-check "$ROOT/ansible/windows-lpe.yml"
  "$PLAYBOOK" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic19-ifeo-audit.yml"
  "$PLAYBOOK" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic19-ifeo-kali-proof.yml"
  "$PLAYBOOK" "${INV[@]}" --syntax-check "$ROOT/ansible/north-topic19-token-audit.yml"
  echo "NORTH_TOPIC19_IFEO_SOURCE_GATE=PASS"
}

case "$MODE" in
  --check)
    source_gate
    exit 0
    ;;
  --audit)
    source_gate
    "$PLAYBOOK" "${INV[@]}" "$ROOT/ansible/north-topic19-ifeo-audit.yml"
    ;;
  --diagnose-token)
    source_gate
    if test -z "${NORTH_RICKON_PASSWORD:-}"; then
      if ! test -t 0; then echo "NORTH_RICKON_PASSWORD is required" >&2; exit 1; fi
      read -r -s -p "Password for NORTH\\rickon.stark: " NORTH_RICKON_PASSWORD
      printf '\n'
      export NORTH_RICKON_PASSWORD
    fi
    test -n "$NORTH_RICKON_PASSWORD" || { echo "Empty Rickon password" >&2; exit 1; }
    "$PLAYBOOK" "${INV[@]}" "$ROOT/ansible/north-topic19-token-audit.yml"
    ;;
  --exercise)
    # Starts with an applied candidate and leaves evidence intact on failure.
    source_gate
    if test -z "${NORTH_RICKON_PASSWORD:-}"; then
      if ! test -t 0; then
        echo "NORTH_RICKON_PASSWORD is required for a non-interactive Kali run" >&2
        exit 1
      fi
      read -r -s -p "Password for NORTH\\rickon.stark: " NORTH_RICKON_PASSWORD
      printf '\n'
      export NORTH_RICKON_PASSWORD
    fi
    test -n "$NORTH_RICKON_PASSWORD" || { echo "Empty Rickon password" >&2; exit 1; }
    echo "NORTH_TOPIC19_KALI_EXERCISE=START"
    bash "$ROOT/scripts/check-north-topic19-ifeo.sh" --validate
    "$PLAYBOOK" "${INV[@]}" "$ROOT/ansible/north-topic19-ifeo-kali-proof.yml" -e '{"north_topic19_learner_test":true}'
    for STEP in verify-exploit reset clean apply validate; do
      echo "NORTH_TOPIC19_KALI_GATE=$STEP"
      bash "$ROOT/scripts/check-north-topic19-ifeo.sh" "--$STEP"
    done
    echo "NORTH_TOPIC19_KALI_EXERCISE=PASS"
    ;;
  --apply|--validate|--verify-exploit|--reset|--clean)
    source_gate
    case "$MODE" in
      --apply)
        EXTRA='{"windows_lpe_action":"apply","windows_lpe_techniques":["ifeo_hijacking"],"windows_lpe_allow_candidate":true}'
        ;;
      --validate)
        EXTRA='{"windows_lpe_action":"validate","windows_lpe_validate_state":"vulnerable","windows_lpe_techniques":["ifeo_hijacking"],"windows_lpe_allow_candidate":true}'
        ;;
      --verify-exploit)
        EXTRA='{"windows_lpe_action":"validate","windows_lpe_validate_state":"vulnerable","windows_lpe_ifeo_expect_exploit":true,"windows_lpe_techniques":["ifeo_hijacking"],"windows_lpe_allow_candidate":true}'
        ;;
      --reset)
        EXTRA='{"windows_lpe_action":"reset","windows_lpe_techniques":["ifeo_hijacking"],"windows_lpe_allow_candidate":true}'
        ;;
      --clean)
        EXTRA='{"windows_lpe_action":"validate","windows_lpe_validate_state":"clean","windows_lpe_techniques":["ifeo_hijacking"],"windows_lpe_allow_candidate":true}'
        ;;
    esac
    "$PLAYBOOK" "${INV[@]}" "$ROOT/ansible/windows-lpe.yml" -e "$EXTRA"
    ;;
esac
