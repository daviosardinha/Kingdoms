#!/usr/bin/env bash
set -euo pipefail

# Run from the existing NORTH review checkout. Pilot inventory must be independently configured.
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd -P)"
cd "$root"
pilot="${1:-}"
if [[ -z "$pilot" ]]; then
  read -r -p "Independent NORTH pilot checkout path: " pilot
fi
[[ -n "$pilot" && -d "$pilot" ]] || { echo "BLOCKED: independent pilot checkout not found." >&2; exit 1; }
pilot="$(cd -- "$pilot" && pwd -P)"
[[ "$pilot" != "$root" ]] || { echo "BLOCKED: pilot and existing checkout are identical." >&2; exit 1; }
playbook="$HOME/.goad/.venv/bin/ansible-playbook"
[[ -x "$playbook" ]] || { echo "BLOCKED: Ansible executable missing." >&2; exit 1; }
export ANSIBLE_CONFIG="$root/ansible/ansible.cfg"
identity="$root/ansible/north-pilot-identity.yml"
example="$root/ansible/north-gmsa-secure-example-pilot.yml"
existing_inv=(-i "$root/ad/NORTH/data/inventory" -i "$root/ad/NORTH/providers/vmware/inventory")
pilot_inv=(-i "$pilot/ad/NORTH/data/inventory" -i "$pilot/ad/NORTH/providers/vmware/inventory")
for f in "$root/ad/NORTH/data/inventory" "$root/ad/NORTH/providers/vmware/inventory" "$pilot/ad/NORTH/data/inventory" "$pilot/ad/NORTH/providers/vmware/inventory"; do
  [[ -f "$f" ]] || { echo "BLOCKED: missing inventory: $f" >&2; exit 1; }
done
work="$(mktemp -d /tmp/north-gmsa.XXXXXXXX)"
trap 'rm -f -- "$work/existing.sid" "$work/pilot.sid"; rmdir -- "$work"' EXIT
echo "=== Syntax checks ==="
"$playbook" "${existing_inv[@]}" "$identity" --syntax-check
"$playbook" "${pilot_inv[@]}" "$example" --syntax-check
echo "=== Read existing domain identity ==="
"$playbook" "${existing_inv[@]}" "$identity" --limit dc02 -e "north_identity_output=$work/existing.sid"
echo "=== Read independent pilot domain identity ==="
"$playbook" "${pilot_inv[@]}" "$identity" --limit dc02 -e "north_identity_output=$work/pilot.sid"
[[ -s "$work/existing.sid" && -s "$work/pilot.sid" ]] || { echo "BLOCKED: identity collection incomplete." >&2; exit 1; }
existing_sid="$(cat "$work/existing.sid")"
pilot_sid="$(cat "$work/pilot.sid")"
sid_pattern="^S-1-5-21-[0-9]+-[0-9]+-[0-9]+$"
[[ "$existing_sid" =~ $sid_pattern && "$pilot_sid" =~ $sid_pattern && "$existing_sid" != "$pilot_sid" ]] || { echo "BLOCKED: invalid or identical domain identities." >&2; exit 1; }
echo "PASS: distinct domain identities confirmed. This is not proof of network isolation."
echo "Pilot checkout: $pilot"
echo "Confirm that pilot networking is isolated and a recovery plan exists. Only the disabled demonstration object and its dedicated group will be created."
read -r -p "Type INDEPENDENT-NORTH-PILOT to authorize the pilot write: " confirmation
[[ "$confirmation" == INDEPENDENT-NORTH-PILOT ]] || { echo "CANCELLED: no directory writes performed."; exit 1; }
echo "=== Stage and validate disabled gMSA on pilot ==="
"$playbook" "${pilot_inv[@]}" "$example" --limit dc02 -e "north_pilot_confirmation=$confirmation" -e "north_existing_domain_sid=$existing_sid" -e "north_pilot_domain_sid=$pilot_sid"
echo "PASS: disabled demonstration object staged and read back. Service authentication not tested."
