#!/usr/bin/env bash
# NORTH Topic 19: one-shot post-cycle acceptance; never reset/apply any scenario.
# Stored RunAs validation temporarily grants/restores SeBatchLogonRight.
set -Eeuo pipefail
umask 077
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$ROOT"
BRANCH=feature/north-topic19-neutral-fixture-20261205
die() { echo "[BLOCKED] $*" >&2; exit 1; }
[[ $# -eq 1 && "$1" == --confirm-transient-right ]] ||
  die 'Usage: bash scripts/check-north-topic19-postcycle.sh --confirm-transient-right'
[[ "$(git branch --show-current)" == "$BRANCH" ]] || die 'Wrong Git branch'
git diff --quiet && git diff --cached --quiet || die 'Dirty tracked source'
[[ -z "$(git ls-files --others --exclude-standard)" ]] || die 'Untracked source files'
[[ "$(git rev-parse HEAD)" == "$(git rev-parse "refs/remotes/origin/$BRANCH")" ]] ||
  die 'Source differs from origin branch; pull first'
A="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$A" && -f ansible/ansible.cfg ]] || die 'Missing Ansible environment'
INV=(-i "$ROOT/ad/GOAD/data/inventory" -i "$ROOT/ad/GOAD/providers/vmware/inventory")
for f in "$ROOT/ad/GOAD/data/inventory" "$ROOT/ad/GOAD/providers/vmware/inventory"; do
  [[ -f "$f" ]] || die "Missing inventory $f"
done
[[ ! -f "$ROOT/globalsettings.ini" ]] || INV+=(-i "$ROOT/globalsettings.ini")
export ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg"
command -v flock >/dev/null || die 'Missing flock'
# Never use the obsolete Phase 04 runner: its retired SeBackup catalog is stale.
MANIFEST="$(python3 - "$ROOT" <<'PY'
import sys
from pathlib import Path
import yaml
d = yaml.safe_load((Path(sys.argv[1]) / 'ansible/roles/windows_lpe/defaults/main.yml').read_text())
items, candidate = d['windows_lpe_implemented_techniques'], d['windows_lpe_candidate_techniques']
assert len(items) == 19 and len(set(items)) == 19
assert candidate == ['ifeo_hijacking']
assert set(d['windows_lpe_catalog']) == set(items + candidate)
assert d['windows_lpe_profiles']['full-lpe'] == '{{ windows_lpe_implemented_techniques }}'
assert 'sebackup_privilege' not in items
print('\n'.join(items))
PY
)" || die 'Implemented manifest does not match 19+1 contract'
mapfile -t EXPECTED <<< "$MANIFEST"
[[ ${#EXPECTED[@]} -eq 19 ]] || die 'Wrong implemented count'

E_ROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$E_ROOT" ]] || die 'Evidence root symlink rejected'
mkdir -p -m 700 "$E_ROOT"
exec 9>"$E_ROOT/.north-t19-postcycle.lock"
flock -n 9 || die 'Another post-cycle audit is running'
E="$(mktemp -d "$E_ROOT/north-t19-postcycle-XXXXXXXX")"
chmod 700 "$E"
printf 'stage\tstatus\tlog\n' > "$E/stages.tsv"
LAST=preflight
on_exit() {
  local rc=$?
  trap - EXIT
  local outcome=FAIL
  [[ $rc -eq 0 ]] && outcome=PASS
  printf 'NORTH_TOPIC19_POSTCYCLE_ACCEPTANCE=%s\nCOMMIT=%s\nEVIDENCE=%s\n' \
    "$outcome" "$(git rev-parse HEAD)" "$E" | tee "$E/summary.txt"
  printf 'Scope: validate-only (no apply/reset). 19 Implemented + IFEO Candidate.\n' >> "$E/summary.txt"
  printf 'Stored RunAs: transient SeBatchLogonRight granted/restored by Ansible always block.\n' >> "$E/summary.txt"
  printf 'Interactive CMD: not re-exercised by this acceptance audit.\n' >> "$E/summary.txt"
  exit "$rc"
}
trap on_exit EXIT

run_stage() {
  local name="$1" marker="$2" log
  shift 2
  LAST="$name"
  log="$E/$name.log"
  echo "[RUN] $name"
  if ! "$@" > "$log" 2>&1; then
    printf '%s\tFAIL\t%s\n' "$name" "$name.log" >> "$E/stages.tsv"
    tail -n 35 "$log" >&2
    echo "[FAIL] $name (execution); log=$log" >&2
    return 1
  fi
  if ! grep -Fq "$marker" "$log" || { [[ "$name" != source ]] &&
       ! grep -Eq 'unreachable=0[[:space:]]+failed=0' "$log"; }; then
    printf '%s\tFAIL\t%s\n' "$name" "$name.log" >> "$E/stages.tsv"
    tail -n 35 "$log" >&2
    echo "[FAIL] $name (marker/recap); log=$log" >&2
    return 1
  fi
  if [[ "$name" == implemented-19 ]]; then
    local item
    for item in "${EXPECTED[@]}"; do
      if ! grep -Fq "WINDOWS_LPE_${item^^}=VULNERABLE" "$log"; then
        printf '%s\tFAIL\t%s\n' "$name" "$name.log" >> "$E/stages.tsv"
        echo "[FAIL] Missing vulnerable marker: $item" >&2
        return 1
      fi
    done
  fi
  if [[ "$name" == ws01-security ]]; then
    local mark
    for mark in PHASE04_WS01_NORTH_DOMAIN=PASS PHASE04_WS01_RICKON_NONADMIN_RDP=PASS PHASE04_WS01_SECURITY_CONTROLS=PASS; do
      grep -Fq "$mark" "$log" || {
        printf '%s\tFAIL\t%s\n' "$name" "$name.log" >> "$E/stages.tsv"
        echo "[FAIL] Missing WS01 marker: $mark" >&2; return 1;
      }
    done
  fi
  if [[ "$name" == ad-health ]]; then
    local host
    for host in WINTERFELL CASTELBLACK WS01; do
      grep -Fq "NORTH_EXERCISE_AD_HEALTH=PASS host=$host" "$log" || {
        printf '%s\tFAIL\t%s\n' "$name" "$name.log" >> "$E/stages.tsv"
        echo "[FAIL] Missing AD marker: $host" >&2; return 1;
      }
    done
  fi
  printf '%s\tPASS\t%s\n' "$name" "$name.log" >> "$E/stages.tsv"
  echo "[PASS] $name"
}

run_stage source NORTH_TOPIC19_IFEO_SOURCE_GATE=PASS \
  bash "$ROOT/scripts/check-north-topic19-ifeo.sh" --check
# full-lpe includes exactly 19 implemented techniques, no IFEO Candidate.
# Validation of stored_runas_credentials transiently grants/restores a user right.
run_stage implemented-19 WINDOWS_LPE_STORED_RUNAS_CREDENTIALS=VULNERABLE \
  "$A" "${INV[@]}" "$ROOT/ansible/windows-lpe.yml" \
  -e '{"windows_lpe_action":"validate","windows_lpe_profile":"full-lpe","windows_lpe_validate_state":"vulnerable"}'
run_stage ifeo-candidate WINDOWS_LPE_IFEO_HIJACKING=VULNERABLE \
  "$A" "${INV[@]}" "$ROOT/ansible/windows-lpe.yml" \
  -e '{"windows_lpe_action":"validate","windows_lpe_validate_state":"vulnerable","windows_lpe_techniques":["ifeo_hijacking"],"windows_lpe_allow_candidate":true}'
run_stage ws01-security PHASE04_WS01_SECURITY_CONTROLS=PASS \
  "$A" "${INV[@]}" "$ROOT/ansible/course1-phase04-foothold.yml"
run_stage ad-health 'NORTH_EXERCISE_AD_HEALTH=PASS host=WS01' \
  "$A" "${INV[@]}" "$ROOT/ansible/north-exercise-health-readonly.yml"
echo 'NORTH_TOPIC19_IMPLEMENTED_FIXTURES=19/19'
echo 'NORTH_TOPIC19_IFEO_CANDIDATE=VULNERABLE'
echo 'NORTH_TOPIC19_POSTCYCLE_SCOPE=VALIDATE_ONLY'
