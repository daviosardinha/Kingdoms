#!/usr/bin/env bash
# Observe NORTH's DC time quality during the normal installed startup.
# Read-only management queries; never start guests or change routes/time settings.
set -uo pipefail
umask 077

ROOT="$(cd "$(dirname "$0")/.." && pwd -P)" || exit 2
cd "$ROOT" || exit 2
if [[ $# -lt 1 || $# -gt 2 || ! "$1" =~ ^[a-f0-9]{6}-north-vmware$ ]]; then
    echo "Usage: bash scripts/north-dc-time-startup-evidence.sh <NORTH-instance-id> [watch-seconds]" >&2
    exit 2
fi
INSTANCE="$1"
WATCH_SECONDS="${2:-900}"
if [[ ! "$WATCH_SECONDS" =~ ^[0-9]{2,4}$ ]] || (( 10#$WATCH_SECONDS < 60 || 10#$WATCH_SECONDS > 1800 )); then
    echo '[BLOCKED] Watch duration must be 60–1800 seconds.' >&2
    exit 2
fi
WATCH_SECONDS=$((10#$WATCH_SECONDS))
PROVIDER="$ROOT/workspace/$INSTANCE/provider"
DATA_INVENTORY="$ROOT/ad/NORTH/data/inventory"
INSTANCE_INVENTORY="$ROOT/workspace/$INSTANCE/inventory"
if [[ ! -d "$PROVIDER" || -L "$PROVIDER" || ! -f "$DATA_INVENTORY" || ! -f "$INSTANCE_INVENTORY" ]]; then
    echo '[BLOCKED] Installed NORTH provider or inventory missing.' >&2
    exit 2
fi
if [[ ! -f "$PROVIDER/.goad-nomad-mode" ]]; then
    echo '[BLOCKED] Missing installed provider mode marker.' >&2
    exit 2
fi
for tool in sudo ip timeout date grep mktemp; do
    command -v "$tool" >/dev/null || { echo "[BLOCKED] Missing dependency: $tool" >&2; exit 2; }
done
ANSIBLE_PLAYBOOK="$HOME/.goad/.venv/bin/ansible-playbook"
if [[ ! -x "$ANSIBLE_PLAYBOOK" ]]; then
    ANSIBLE_PLAYBOOK="$(command -v ansible-playbook)" || {
        echo '[BLOCKED] ansible-playbook is unavailable.' >&2; exit 2;
    }
fi
if [[ -L "$HOME/Kingdoms-evidence" ]]; then
    echo '[BLOCKED] Evidence directory is a symlink.' >&2; exit 2
fi
mkdir -p -m 700 "$HOME/Kingdoms-evidence" || exit 2
EVIDENCE="$(mktemp -d "$HOME/Kingdoms-evidence/north-dc-time-startup-XXXXXXXX")" || exit 2
PLAYBOOK="$(mktemp "$EVIDENCE/.snapshot-XXXXXXXX.yml")" || exit 2
trap 'rm -f -- "$PLAYBOOK"' EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
MANIFEST="$EVIDENCE/manifest.txt"
printf 'INSTANCE=%s\nBEGIN_UTC=%s\nWATCH_SECONDS=%s\n' "$INSTANCE" "$(date -u +%FT%TZ)" "$WATCH_SECONDS" > "$MANIFEST"

cat > "$PLAYBOOK" <<'YAML'
---
- name: Observe the two installed NORTH domain controllers
  hosts: dc01:dc02
  gather_facts: false
  strategy: free
  vars:
    north_dc_endpoints:
      dc01: 10.4.20.10
      dc02: 10.4.10.11
    north_dc_names:
      dc01: KINGSLANDING
      dc02: WINTERFELL
  tasks:
    - name: Confirm that the selected inventory points to the expected lab endpoint
      ansible.builtin.assert:
        that:
          - inventory_hostname in north_dc_endpoints
          - hostvars[inventory_hostname].ansible_host | default('') == north_dc_endpoints[inventory_hostname]
          - hostvars[inventory_hostname].ansible_port | default(5986) | int == 5986
          - hostvars[inventory_hostname].ansible_connection | default('') == 'winrm'
        fail_msg: "Unexpected NORTH management endpoint; no remote query attempted."
      delegate_to: localhost
      changed_when: false

    - name: Collect native Windows Time evidence
      ansible.windows.win_powershell:
        parameters:
          ExpectedName: "{{ north_dc_names[inventory_hostname] }}"
        script: |
          param([string]$ExpectedName)
          $Ansible.Changed = $false
          $ErrorActionPreference = 'Continue'
          $script:queryFailed = $false
          if ($env:COMPUTERNAME -ine $ExpectedName) {
              throw "Unexpected guest identity; time query blocked."
          }
          Write-Output ("HOST|NAME={0}|UTC={1:o}" -f $env:COMPUTERNAME,[datetime]::UtcNow)
          function Read-TimeQuery {
              param([string]$Label,[string[]]$Arguments)
              Write-Output ("BEGIN|{0}" -f $Label)
              & w32tm.exe @Arguments 2>&1 | ForEach-Object { Write-Output "$_" }
              if ($LASTEXITCODE -ne 0) { $script:queryFailed = $true }
              Write-Output ("END|{0}|RC={1}" -f $Label,$LASTEXITCODE)
          }
          Read-TimeQuery -Label 'STATUS' -Arguments @('/query','/status','/verbose')
          Read-TimeQuery -Label 'SOURCE' -Arguments @('/query','/source')
          Read-TimeQuery -Label 'PEERS' -Arguments @('/query','/peers')
          Read-TimeQuery -Label 'CONFIGURATION' -Arguments @('/query','/configuration')
          Get-WinEvent -FilterHashtable @{
              LogName='System'
              ProviderName='Microsoft-Windows-Time-Service'
              StartTime=(Get-Date).AddHours(-2)
          } -MaxEvents 15 -ErrorAction SilentlyContinue |
              ForEach-Object {
                  $message = $_.Message -replace '\r?\n',' '
                  Write-Output ("TIME_EVENT|UTC={0:o}|ID={1}|MESSAGE={2}" -f $_.TimeCreated.ToUniversalTime(),$_.Id,$message)
              }
          if ($script:queryFailed) {
              Write-Output ("NORTH_DC_TIME_SNAPSHOT_PARTIAL|HOST={0}" -f $env:COMPUTERNAME)
              return
          }
          Write-Output ("NORTH_DC_TIME_SNAPSHOT_COMPLETE|HOST={0}" -f $env:COMPUTERNAME)
      register: snapshot
      changed_when: false

    - name: Emit the captured time evidence
      ansible.builtin.debug:
        var: snapshot.output
      changed_when: false
YAML

# The normal lifecycle owns creation and removal of the temporary route.
# Query the actual ownership record before any parent-DC management connection.
if ! sudo -v; then
    echo '[BLOCKED] sudo authentication is required to read route ownership.' >&2
    exit 2
fi
echo "[EVIDENCE] $EVIDENCE"
echo '[INFO] Start NORTH normally in another terminal. Leave this collector running.'
echo '[INFO] The collector waits for the normal instance-owned provisioning route.'
echo '[INFO] No repair, time resync, power operation, or route change is performed.'

snapshot_host() {
    {
        date -u +%FT%TZ
        if command -v timedatectl >/dev/null; then
            timedatectl show -p NTPSynchronized -p NTP -p TimeUSec
        fi
        if command -v vmrun >/dev/null; then
            timeout 8 vmrun -T ws list
        fi
        ip -4 -o addr show dev vmnet10
        ip -4 -o addr show dev vmnet99
        ip -4 route show table main 10.4.20.0/24
    } > "$1" 2>&1
}

snapshot_router() {
    GOAD_PROVIDER_DIR="$PROVIDER" timeout --kill-after=3 15 \
        bash "$ROOT/scripts/router-ssh.sh" \
        'date -u +%FT%TZ && sudo -n env LC_ALL=C chronyc tracking && sudo -n env LC_ALL=C chronyc -n sources' > "$1" 2>&1
}

owned_route() {
    sudo -n -v >/dev/null 2>&1 || return 1
    sudo -n timeout 12 bash "$ROOT/scripts/provisioning-routes.sh" --north status \
        --provider-dir "$PROVIDER" > "$EVIDENCE/route-latest.txt" 2>&1 || return 1
    grep -Fxq '[PASS] OWNED' "$EVIDENCE/route-latest.txt"
}

snapshot_host "$EVIDENCE/00-host-before.txt"
snapshot_router "$EVIDENCE/00-router-before.txt" || true
# Stop waiting 15 minutes by default, with bounded individual commands.
deadline=$((SECONDS + WATCH_SECONDS))
sample=0
complete_samples=0
saw_route=0
while (( SECONDS < deadline )); do
    if ! owned_route; then
        if (( saw_route )); then
            echo '[INFO] Provisioning route is no longer owned; ending observation.'
            break
        fi
        sleep 5
        continue
    fi
    saw_route=1
    sample=$((sample+1))
    printf -v prefix '%03d' "$sample"
    echo "[SAMPLE $prefix] $(date -u +%FT%TZ)"
    snapshot_host "$EVIDENCE/$prefix-host.txt"
    snapshot_router "$EVIDENCE/$prefix-router.txt" &
    router_pid=$!
    rc=0
    # Re-check after starting router collection. Never bring up or repair
    # the route if it disappears before the management query.
    if owned_route; then
        ANSIBLE_CONFIG="$ROOT/ansible/ansible.cfg" \
            timeout --kill-after=5 45 "$ANSIBLE_PLAYBOOK" \
            -i "$DATA_INVENTORY" -i "$INSTANCE_INVENTORY" \
            --limit 'dc01:dc02' --forks 2 "$PLAYBOOK" \
            > "$EVIDENCE/$prefix-dcs.txt" 2>&1 || rc=$?
    else
        printf 'Provisioning route no longer owned; DC query skipped.\n' > "$EVIDENCE/$prefix-dcs.txt"
        rc=2
    fi
    router_rc=0
    wait "$router_pid" || router_rc=$?
    printf 'SAMPLE=%s UTC=%s ANSIBLE_RC=%s ROUTER_RC=%s\n' \
        "$prefix" "$(date -u +%FT%TZ)" "$rc" "$router_rc" | tee -a "$MANIFEST"
    # A cold boot can produce partial samples. Require at least one matched
    # pair of successful DC queries and router evidence in the same round.
    if (( rc == 0 && router_rc == 0 )) &&
       grep -Fq 'NORTH_DC_TIME_SNAPSHOT_COMPLETE|HOST=KINGSLANDING' "$EVIDENCE/$prefix-dcs.txt" &&
       grep -Fq 'NORTH_DC_TIME_SNAPSHOT_COMPLETE|HOST=WINTERFELL' "$EVIDENCE/$prefix-dcs.txt" &&
       grep -q '^Leap status' "$EVIDENCE/$prefix-router.txt"; then
        complete_samples=$((complete_samples+1))
    fi
    sleep 12
done

snapshot_host "$EVIDENCE/99-host-after.txt"
snapshot_router "$EVIDENCE/99-router-after.txt" || true
printf 'END_UTC=%s\nSAMPLES=%s\n' "$(date -u +%FT%TZ)" "$sample" >> "$MANIFEST"
printf 'COMPLETE_SAMPLES=%s\n' "$complete_samples" | tee -a "$MANIFEST"
echo "[EVIDENCE] $EVIDENCE"
if (( sample == 0 )); then
    echo '[INCOMPLETE] The normal provisioning route was never observed.'
    exit 1
fi
if (( complete_samples == 0 )); then
    echo '[INCOMPLETE] No round captured both DCs and router chrony. Inspect the per-sample logs.'
    exit 1
fi
echo '[CAPTURED] Both DCs and router chrony returned evidence together.'
