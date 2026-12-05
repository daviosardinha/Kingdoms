# NORTH Topic 19 — Neutral fixture-name pilot

**Status (2026-12-05): source refactor under review.** This new branch has not
been deployed or qualified on real NORTH WS01. It is not a replacement for the
already-proven local SYSTEM CMD result in parent PR #120.

## What changes

The vulnerability mechanism stays the same: a dedicated IFEO Registry value
with BUILTIN\\Users SetValue permission controls the launch of an executable
started by a separate SYSTEM scheduled task. Only the student-visible fixture
identifiers change:

| Component | Previously live on WS01 | Neutral pilot |
| --- | --- | --- |
| Scheduled task | `KingdomIfeoHeartbeat` | `KingdomInventoryHeartbeat` |
| Task executable | `KingdomIfeoTarget.exe` | `KingdomInventoryAgent.exe` |
| Directory | `C:\Kingdom LPE\IFEO Hijacking` | `C:\Kingdom LPE\Workstation Inventory` |
| Dedicated console launcher | `KingdomIfeoProof.exe` | `KingdomSessionHelper.exe` |
| Historical optional proof filename | `KingdomIfeoProof.txt` | `KingdomSessionProof.txt` |

Internal implementation markers remain labeled IFEO for maintainers. No changes
to native Windows binaries, other 19 implemented vulnerabilities, UAC, Defender,
Firewall, domain objects, networking or the shared KingdomShell are intended.

## Source and deployment boundaries

The old version is already present in the existing NORTH workstation. Do not
try to apply the new branch over the old `state.json` or silently rename files
inside Windows. Those are different ownership contracts and are meant to be
reversible.

Before migration, close any Topic 19 SYSTEM console and complete learner
cleanup of the old `Debugger` value if it was modified.

The pilot assumes the old, verified source remains available in
`~/kingdoms-topic19-ifeo-pilot`. Clone this *new branch* independently on
Kali and run its source-only tests.

~~~bash
git clone --branch feature/north-topic19-neutral-fixture-20261205 --single-branch \
  https://github.com/daviosardinha/Kingdoms.git \
  "$HOME/kingdoms-topic19-neutral-pilot"
cd "$HOME/kingdoms-topic19-neutral-pilot"
bash scripts/check-north-topic19-ifeo.sh --check
~~~

Only after the new GitHub CI and source checks pass, and on an approved
disposable NORTH WS01 VM with a recovery snapshot, the scoped migration may
be explicitly authorized:

~~~bash
bash scripts/migrate-north-topic19-neutral-fixture.sh --execute-neutral-migration
~~~

The migration validates both origin-synced, clean checkouts; validates that
the new fixture is absent; validates the old one; performs the old branch's
ownership-checked Topic 19 reset; checks the old state is clean; refuses any
old residue; applies the new candidate; validates it; and checks the other 19
existing fixtures plus NORTH AD and WS01 security through the same post-cycle
validator used by PR #120.

The migration **does modify WS01**. If it stops halfway, retain its private
evidence under `~/Kingdoms-evidence/north-topic19-neutral-*/` and diagnose the
precise stage; do not blindly rerun it or delete old files.

## Live acceptance still required

- [ ] Updated source passes GitHub CI on this branch.
- [ ] Old fixture's scoped reset and clean validation succeeds.
- [ ] New fixture deploys and validates as vulnerable on real WS01.
- [ ] Rickon's real Medium-integrity RDP enumeration shows the neutral task,
      executable and folder.
- [ ] Rickon modifies only the new IFEO Registry key and obtains a new visible
      SYSTEM CMD. Capture typed commands and independently verify the process.
- [ ] New fixture reset, clean validation, reapply and final vulnerable validation
      succeed, preserving the 19 other fixtures and NORTH security.
- [ ] Refresh Topic 19 Notion walkthrough commands and screenshots to match the
      *new* identifiers. Keep historical prior-branch evidence labeled as prior.

Do not mark this candidate as Implemented, update the main learner walkthrough,
or merge PR #121 until the new runtime and cleanup gates pass.
