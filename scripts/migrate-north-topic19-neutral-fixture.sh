#!/usr/bin/env bash
# Explicitly migrate only the separately owned NORTH WS01 Topic 19 pilot.
# Old fixture is reset with the old verified branch before new code is applied.
set -Eeuo pipefail
umask 077

OLD_BRANCH=feature/north-topic19-ifeo-pilot-20261205
NEW_BRANCH=feature/north-topic19-neutral-fixture-20261205
OLD="$HOME/kingdoms-topic19-ifeo-pilot"
NEW="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
BRANCH_CHECK="$NEW_BRANCH"

die() { printf '[BLOCKED] %s\n' "$*" >&2; exit 1; }
[[ $# == 1 && "$1" == '--execute-neutral-migration' ]] ||
  die 'Requires --execute-neutral-migration (scoped WS01 Topic 19 reset/reapply)'
[[ -d "$OLD/.git" && -d "$NEW/.git" && "$OLD" != "$NEW" ]] ||
  die 'Expected separate original and renamed Kingdoms Git checkouts'

check_checkout() {
  local root="$1" branch="$2" current upstream
  current="$(git -C "$root" branch --show-current)"
  [[ "$current" == "$branch" ]] || die "Unexpected branch in $root: $current"
  git -C "$root" diff --quiet && git -C "$root" diff --cached --quiet ||
    die "Dirty tracked checkout: $root"
  [[ -z "$(git -C "$root" ls-files --others --exclude-standard)" ]] ||
    die "Untracked checkout files: $root"
  upstream="$(git -C "$root" rev-parse "refs/remotes/origin/$branch")" ||
    die "Missing origin/$branch in $root"
  [[ "$(git -C "$root" rev-parse HEAD)" == "$upstream" ]] ||
    die "Local checkout differs from origin/$branch; pull --ff-only first"
  local remote
  remote="$(git -C "$root" remote get-url origin)"
  [[ "$remote" == *daviosardinha/Kingdoms* ]] ||
    die "Unexpected Git origin in $root"
}
check_checkout "$OLD" "$OLD_BRANCH"
check_checkout "$NEW" "$NEW_BRANCH"
command -v flock >/dev/null || die 'Missing flock'
[[ -x "$HOME/.goad/.venv/bin/ansible-playbook" ]] ||
  die 'Missing GOAD Ansible virtualenv'

OUTROOT="$HOME/Kingdoms-evidence"
[[ ! -L "$OUTROOT" ]] || die 'Evidence root symlink not supported'
mkdir -p -m 700 "$OUTROOT"
exec 9>"$OUTROOT/.north-topic19-neutral-migration.lock"
flock -n 9 || die 'Another Topic 19 migration is in progress'
LOGDIR="$(mktemp -d "$OUTROOT/north-topic19-neutral-XXXXXXXX")"
chmod 700 "$LOGDIR"
printf 'step\tresult\tlog\n' > "$LOGDIR/stages.tsv"
LAST=preflight
on_exit() {
  local rc=$? status=FAIL
  trap - EXIT
  [[ "$rc" == 0 ]] && status=PASS
  {
    printf 'NORTH_TOPIC19_NEUTRAL_MIGRATION=%s\n' "$status"
    printf 'LAST_STAGE=%s\n' "$LAST"
    printf 'OLD_COMMIT=%s\n' "$(git -C "$OLD" rev-parse HEAD)"
    printf 'NEW_COMMIT=%s\n' "$(git -C "$NEW" rev-parse HEAD)"
    printf 'EVIDENCE=%s\n' "$LOGDIR"
  } | tee "$LOGDIR/summary.txt"
  exit "$rc"
}
trap on_exit EXIT

step() {
  local label="$1"
  shift
  LAST="$label"
  printf '[RUN] %s\n' "$label"
  if "$@" > "$LOGDIR/$label.log" 2>&1; then
    printf '%s\tPASS\t%s\n' "$label" "$label.log" >> "$LOGDIR/stages.tsv"
    printf '[PASS] %s\n' "$label"
  else
    printf '%s\tFAIL\t%s\n' "$label" "$label.log" >> "$LOGDIR/stages.tsv"
    tail -n 32 "$LOGDIR/$label.log" >&2
    printf '[FAIL] %s: inspect %s\n' "$label" "$LOGDIR/$label.log" >&2
    return 1
  fi
}

# Preflight both source trees before touching the guest.
step new-source bash "$NEW/scripts/check-north-topic19-ifeo.sh" --check
step old-source bash "$OLD/scripts/check-north-topic19-ifeo.sh" --check
# The new fixture must not already exist. Read-only validation.
step new-clean-before bash "$NEW/scripts/check-north-topic19-ifeo.sh" --clean
step old-vulnerable bash "$OLD/scripts/check-north-topic19-ifeo.sh" --validate
# The old role knows the old ownership marker and refuses unowned deletion.
# It will also stop rather than terminate a live SYSTEM CMD.
step old-scoped-reset bash "$OLD/scripts/check-north-topic19-ifeo.sh" --reset
step old-clean bash "$OLD/scripts/check-north-topic19-ifeo.sh" --clean
# New audit refuses retired SeRestore and any old IFEO key/task/root residue.
step old-residue-audit bash "$NEW/scripts/check-north-topic19-ifeo.sh" --audit
step new-apply bash "$NEW/scripts/check-north-topic19-ifeo.sh" --apply
step new-validate bash "$NEW/scripts/check-north-topic19-ifeo.sh" --validate
step new-postcycle bash "$NEW/scripts/check-north-topic19-postcycle.sh" --confirm-transient-right
echo 'NORTH_TOPIC19_NEUTRAL_FIXTURE=APPLIED_VULNERABLE'
echo 'NORTH_TOPIC19_INTERACTIVE_SHELL=REQUIRES_NEW_OPERATOR_PROOF'
