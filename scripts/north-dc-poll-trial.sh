#!/usr/bin/env bash
# Explicitly opt one installed NORTH exercise instance into the DC polling trial.
set -euo pipefail
umask 077
cd "$(dirname "$0")/.."
root=$PWD
if [[ $# != 2 || ! $1 =~ ^[0-9a-f]{6}-north-vmware$ || ! $2 =~ ^(cycle|pair-cycle|pair|converge-cycle|converge|overlap-cycle|overlap|apply|cold|warm|baseline|restore)$ ]]; then
    echo "Usage: bash $0 <instance> cycle|pair-cycle|pair|converge-cycle|converge|overlap-cycle|overlap|apply|cold|warm|baseline|restore" >&2
    exit 2
fi
instance=$1
action=$2
provider="$root/workspace/$instance/provider"
base="$HOME/Kingdoms-evidence"
if [[ ! -f $provider/.goad-nomad-mode || $(<"$provider/.goad-nomad-mode") != exercise ||
      -L $provider || -L $base || ! -x $HOME/.goad/.venv/bin/python ]]; then
    echo "Expected an installed NORTH exercise instance and existing GOAD venv." >&2
    exit 2
fi
mkdir -p "$base"
exec 9>"$base/.$instance-poll.lock"
flock -n 9 || { echo "Another trial is running for this instance." >&2; exit 2; }
run=$(mktemp -d "$base/north-poll-XXXXXXXX")
printf 'instance=%s\naction=%s\ncommit=%s\n' "$instance" "$action" "$(git rev-parse HEAD)" > "$run/summary.txt"
# Keep boot evidence separate from time spent in the trial. No persistent host ID.
if [[ -r /proc/stat ]]; then
    boot_epoch=$(awk '$1 == "btime" {print $2; exit}' /proc/stat)
    if [[ $boot_epoch =~ ^[0-9]+$ ]]; then
        date -u -d "@$boot_epoch" '+host_boot_utc=%FT%TZ' >> "$run/summary.txt"
    fi
fi
echo "Trial logs: $run"
export NORTH_POLL_INSTANCE="$instance" PYTHONUNBUFFERED=1
collector=
capture=
finish() {
    rc=$?
    trap - EXIT
    set +e
    if [[ -n $collector ]]; then
        kill -TERM "$collector" 2>/dev/null
        wait "$collector" 2>/dev/null
    fi
    if [[ -n $capture && -d $capture ]]; then
        mkdir "$run/samples"
        # Exclude the transient Ansible playbook and unrelated files.
        cp -- "$capture"/*.txt "$run/samples/" || rc=1
    fi
    echo "trial_rc=$rc" >> "$run/summary.txt"
    tar -C "$base" -czf "$run.tar.gz" "$(basename "$run")" && echo "Evidence: $run.tar.gz" || rc=1
    if (( rc != 0 )); then
        echo 'Trial incomplete. If settings were applied, use restore on this branch before switching.'
    fi
    exit "$rc"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
sudo -v
readiness_rows() {
    # The console can wrap after the DC name and inside any key or value.
    # Reassemble only adjacent pieces of the compact readiness payload.
    # Never carry a DC name past another event or into a pending record.
    awk '
    function emit() {
        if (dc && data ~ /^KINGDOMS_DC_TIME_READY[|]/) print dc " " data
        dc = data = ""
    }
    {
        sub(/[[:space:]]+$/, "")
        sub(/^[[:space:]]+/, "")
        if ($0 ~ /^(\[\+\] NORTH: )?GOAD-DC0[12]( |$)/) {
            emit()
            sub(/^\[\+\] NORTH: /, "")
            dc = $1
            sub(/^GOAD-DC0[12][[:space:]]*/, "")
            if (!length($0)) next
        }
        if (dc && $0 ~ /^[[:alnum:]_.,|=+-]+$/) data = data $0
        else emit()
    }
    END { emit() }
    ' "$1"
}
lifecycle() {
    local mode=$1 task=$2 log="$run/$1-$2.log" started=$SECONDS result=0
    echo "[$(date -u +%FT%TZ)] $mode $task" | tee -a "$run/summary.txt"
    NORTH_POLL_TRIAL="$mode" bash ./goad.sh -l NORTH -p vmware -i "$instance" -t "$task" 2>&1 | tee "$log" || result=$?
    echo "$mode $task rc=$result elapsed_s=$((SECONDS-started))" | tee -a "$run/summary.txt"
    if (( result != 0 )); then
        # Preserve timing, wait and cleanup evidence even if the start
        # stopped before producing both controller readiness records.
        grep -E 'NORTH_ROOT_|NORTH_POLL_TIMING|NORTH_WINRM|NORTH_MEMBER|NORTH_EXERCISE|did not converge|failed-start isolation|start failed after' "$log" >> "$run/summary.txt" || true
        return "$result"
    fi
    if [[ $task == start ]]; then
        for dc in KINGSLANDING WINTERFELL; do
            grep -Fq "NORTH_POLL_VERIFIED|$dc|$mode|" "$log" || { echo "Missing proof from $dc"; return 1; }
        done
        grep -Fq 'segmented lab started and readiness verified' "$log" || return 1
        readiness_rows "$log" > "$run/$mode-ready.txt"
        cat "$run/$mode-ready.txt" >> "$run/summary.txt"
        grep -E 'NORTH_ROOT_|NORTH_POLL_TIMING|NORTH_WINRM|NORTH_MEMBER|NORTH_EXERCISE|more for convergence|segmented lab started' "$log" >> "$run/summary.txt"
        if [[ $mode == pair || $mode == converge || $mode == overlap ]] && ! grep -Fq 'NORTH_ROOT_PAIR|' "$log"; then
            echo 'Missing proof of two distinct KINGSLANDING syncs.'
            return 1
        fi
        if [[ $mode == converge || $mode == overlap ]] && ! LC_ALL=C awk -F '[|]' '
            /NORTH_ROOT_CONVERGED[|]/ {
                rows++
                if (NF == 3 && $2 ~ /^dispersion_s=[0-9]+([.][0-9]+)?$/ &&
                    $3 ~ /^limit_s=6[.]0[[:space:]]*$/) {
                    sub(/^dispersion_s=/, "", $2)
                    if ($2+0 <= 6) valid++
                }
            }
            END { exit !(rows == 1 && valid == 1) }
        ' "$log"; then
            echo 'Missing or invalid KINGSLANDING dispersion proof.'
            return 1
        fi
        if [[ $mode == overlap ]] && ! awk '
            /NORTH_POLL_VERIFIED[|]WINTERFELL[|]overlap[|]/ { dc=NR }
            /NORTH_MEMBER_OVERLAP[|]/ { launch=NR; launches++ }
            /NORTH_POLL_TIMING[|]GOAD-SRV02[|]/ { server=NR }
            /NORTH_POLL_TIMING[|]GOAD-WS01[|]/ { client=NR }
            /NORTH_MEMBERS_READY[|]/ { ready=NR }
            /NORTH_EXERCISE[|]stage=complete[|]/ { isolated=NR }
            END { exit !(launches == 1 && dc && dc < launch && launch < server &&
                         server < client && client < ready && ready < isolated) }
        ' "$log"; then
            echo 'Missing or out-of-order member boot and isolation evidence.'
            return 1
        fi
    fi
}
if [[ $action == pair-cycle || $action == converge-cycle || $action == overlap-cycle ]]; then
    echo "Checking the existing 64s trial, then stopping NORTH once for a ${action%-cycle} cold start."
    lifecycle warm start
    lifecycle warm stop
    action=${action%-cycle}
elif [[ $action == cycle ]]; then
    echo "This will apply the trial, stop NORTH, then perform one cold start."
    lifecycle apply start
    lifecycle apply stop
    action=cold
fi
if [[ $action == cold || $action == pair || $action == converge || $action == overlap || $action == baseline ]]; then
    sudo -v
    : > "$run/collector.log"
    bash scripts/north-dc-time-startup-evidence.sh "$instance" 1200 > "$run/collector.log" 2>&1 &
    collector=$!
    for attempt in {1..100}; do
        capture=$(sed -n 's/^\[EVIDENCE\] //p' "$run/collector.log" | head -1)
        [[ -n $capture && -s $capture/00-host-before.txt ]] && break
        if (( attempt > 2 )) && ! kill -0 "$collector" 2>/dev/null; then break; fi
        sleep 0.2
    done
    if [[ ${capture%/*} != "$base" || ! ${capture##*/} =~ ^north-dc-time-startup-[[:alnum:]]+$ ||
          -L $capture || ! -s $capture/00-host-before.txt ]]; then
        capture=
        cat "$run/collector.log"
        exit 1
    fi
fi
lifecycle "$action" start
if [[ -n $collector ]]; then
    status=0
    if ! grep -Fq '[SAMPLE ' "$run/collector.log"; then
        echo 'Collector missed the provisioning window.'
        exit 1
    fi
    wait "$collector" || status=$?
    collector=
    tail -4 "$run/collector.log" | tee -a "$run/summary.txt"
    if (( status != 0 )); then exit "$status"; fi
fi
if [[ $action == cold || $action == pair || $action == converge || $action == overlap || $action == warm ]]; then
    for dc in GOAD-DC01 GOAD-DC02; do
        if ! awk -F '[|]' -v dc="$dc" '
            $1 == dc " KINGDOMS_DC_TIME_READY" {
                rows++
                for (i=2; i<=NF; i++) if ($i ~ /^poll_s=/) {
                    fields++
                    if ($i == "poll_s=64") valid++
                }
            }
            END { exit !(rows == 1 && fields == 1 && valid == 1) }
        ' "$run/$action-ready.txt"; then
            echo "Inconclusive: $dc did not prove 64s polling at readiness." | tee -a "$run/summary.txt"
            exit 1
        fi
    done
    echo "Both DCs reported 64s polling at readiness." | tee -a "$run/summary.txt"
fi
