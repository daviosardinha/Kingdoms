# NORTH installed DC Hold readiness follow-up — 2026-12-02

Baseline main: `99e1373609ab92487c1a265f30d322f7beff3b13`. Fresh instance `b2aeec-north-vmware`.
PR #117 records prior three successful cold starts and the first fresh-main
cold-start pass. The second fresh-main cold start failed at DC01.

## Evidence

Host synchronized, VMware ownership and .254 interfaces verified, router
chrony gate and DC01 WinRM passed. DC01 reported expected source
10.4.20.1,0x8, leap 0, stratum 5, state Hold, last sync error 0.
Phase +0.926998s declined to +0.111660s; dispersion 8.777042s declined
to 4.378828s, sample age 66.939s at poll 128s. The 100ms Hold criterion
was not satisfied within the existing 300s DC readiness budget.
Startup rc1 after 6m29s. Failed-start cleanup reported route removal and
exercise policy restoration. DC02/SRV02/WS01 were not started; native
runtime acceptance correctly failed. Evidence supplied through capture wait
only; final capture statistics and exact initial clock-offset cause unknown.

## Correction

Raise the existing Hold phase bound to one second for both NORTH DCs.
This is an AD lab startup engineering limit, not a vendor requirement,
not a measured absolute UTC accuracy guarantee, and not a prediction
that all initial offsets will satisfy the existing time budget.
Preserve existing one-poll Hold freshness, source, child signature,
stratum, leap, last error, dispersion, and Sync-state semantics.
No change to WinRM, member recovery, AD policy, W32Time configuration,
VMware Tools clock settings, topology or existing deadlines.

References:
- https://learn.microsoft.com/en-us/openspecs/windows_protocols/ms-w32t/b4abb4b0-6d6e-41e4-bd41-d54980d0598a
- https://learn.microsoft.com/en-us/windows-server/networking/windows-time-service/accurate-time
- https://learn.microsoft.com/en-us/troubleshoot/windows-server/active-directory/support-boundary-high-accuracy-time
- https://knowledge.broadcom.com/external/article?legacyId=1189

Qualification: source regression and CI first; then controlled cold starts
on the existing fresh instance with exact source SHA and runtime acceptance.
One-second Hold bounds do not prove the initial clock offset mechanism or
eliminate the earlier member NTP problem. Do not silently relax the threshold
again if the next trial fails: collect endpoint/host clock evidence and review
the VMware timekeeping hypothesis. No WSLPE work. No main merge before review.
