#!/usr/bin/env bash
# Explicit one-time enrollment or rollback. Regular starts use goad.sh directly.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
if [[ $# != 2 || ! $1 =~ ^[0-9a-f]{6}-north-vmware$ || ! $2 =~ ^(enroll64|enable|root64|restore)$ ]]; then
    echo "Usage: bash $0 <instance> enroll64|enable|root64|restore" >&2
    exit 2
fi
instance=$1
action=$2
provider="$PWD/workspace/$instance/provider"
if [[ -L $provider || ! -f $provider/.goad-nomad-mode ||
      $(<"$provider/.goad-nomad-mode") != exercise || -n ${NORTH_POLL_TRIAL:-} ]]; then
    echo 'Use an installed NORTH exercise instance outside any polling trial.' >&2
    exit 2
fi
base="$HOME/Kingdoms-evidence"
[[ ! -L $base ]] || exit 2
mkdir -p "$base"
exec 9>"$base/.$instance-poll.lock"
flock -n 9 || { echo 'Another polling operation is active.' >&2; exit 2; }
log=$(mktemp "$base/north-polling-$action-XXXXXXXX.log")
echo "Configuration log: $log"
sudo -v
NORTH_POLL_INSTANCE="$instance" NORTH_POLL_PROFILE="$action" PYTHONUNBUFFERED=1 \
    bash ./goad.sh -l NORTH -p vmware -i "$instance" -t start 2>&1 | tee "$log"
case "$action" in
    enable) proof='NORTH_ROOT_ENABLED|next_boot_s=16' ;;
    root64) proof='NORTH_ROOT_RESTORED|poll_s=64' ;;
    enroll64|restore) proof="NORTH_POLL_VERIFIED|WINTERFELL|$action|" ;;
esac
if ! grep -Fq "$proof" "$log" || ! grep -Fq 'segmented lab started and readiness verified' "$log"; then
    echo 'Configuration or readiness unconfirmed. Review the log before continuing.' >&2
    exit 1
fi
