# NORTH VMware DC polling trial

This opt-in experiment compares the 17 December cold start on PR #131 (10m39s, 357s from WINTERFELL's first reading to its first passing reading) with fixed 64-second polling. A 16.097s root dispersion reading does not measure a 16-second clock offset. The hypothesis is that more frequent samples shorten the wait for dispersion to fall. One successful start cannot establish this.

## Test KINGSLANDING dispersion on Kali

With the existing 64-second trial applied and all five VMs running in exercise mode, save guest work first. This checks the running configuration, stops NORTH once and measures a cold start.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware converge-cycle
```

If all five VMs are already stopped with the trial applied, use `converge`. Both modes leave the existing polling settings in place. Run only one collector or lifecycle command at a time.

The original two-sync trial at `e3f5f33` produced these measurements on 17 December 2026. Cold start includes the transition to exercise mode and uses the wrapper's elapsed time.

| Run | Cold start | KINGSLANDING dispersion at second sync | WINTERFELL first dispersion | WINTERFELL readiness wait |
|---|---:|---:|---:|---:|
| 1 | 5m 31s | 4.007s | 12.043s | 1.9s |
| 2 | 5m 43s | 3.960s | 12.070s | 1.3s |
| 3 | 12m 48s | 8.184s | 16.051s | 442.1s |

WINTERFELL's first reading exceeded the parent reading by about eight seconds in these three runs. The experiment sets a **6-second ceiling** for KINGSLANDING's latest root dispersion, leaving roughly two seconds of margin below the existing 16-second child cutoff if that difference recurs. Three boots do not establish a fixed relationship between the two readings.

`converge` requires the same two fresh, advancing router syncs as `pair`. When the second reading exceeds 6 seconds, it becomes the first reading of the next pair. Repeated timestamps cannot release WINTERFELL. Invalid samples, time regression and failed checks break the sequence. The 300-second root deadline stays fixed. If it expires, the start fails before WINTERFELL powers on. The child checks, time sources, 900-second overall dependency budget and normal startup behavior remain unchanged.

Offline replay of the captured KINGSLANDING statuses with simulated AD readiness and clock selected sync 2 in runs 1 and 2. In run 3, syncs 2 and 3 still reported 8.184s. Sync 4 reported 0.857s, 128 seconds after sync 2. Only a live boot can establish how WINTERFELL responds to the later start.

Check `converge-start.log` for any `NORTH_ROOT_WAIT` lines and for both `NORTH_ROOT_CONVERGED` and `NORTH_ROOT_PAIR` before WINTERFELL powers on. Compare total cold start, time spent waiting on each DC, the first WINTERFELL dispersion and any child extension. A shorter wait on WINTERFELL only helps if it outweighs the extra wait on KINGSLANDING.

## Repeat the two-sync control on Kali

The fixed-poll trials took 4m34s and 10m51s. In the slower run WINTERFELL first synchronized roughly two seconds before KINGSLANDING's next update. In the faster run it synchronized about five seconds after. The ordering is a hypothesis. The slower run also started with higher root dispersion.

With the existing 64-second trial applied and all five VMs running in exercise mode, save guest work and run the following command.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware pair-cycle
```

The runner checks the current trial configuration on the running guests, stops NORTH once and measures a cold start. It leaves the existing DC polling policy in place. If the VMs are already stopped with the trial applied, use `pair` directly. Neither mode requests a DC resync.

Before powering on WINTERFELL, the paired cold start requires two different and increasing KINGSLANDING last-success timestamps from the expected router. Each must pass the existing AD and time checks, report a 64-second poll and be no older than either one poll or the elapsed time since power-on. Repeated reads do not count. A failed check, lost connection or regressing timestamp clears the first observation. The original 300-second root deadline and 900-second overall dependency budget still apply. The normal start and the original control runs use the original single observation.

In the archive, check `pair-start.log` for `NORTH_ROOT_PAIR` before WINTERFELL power-on. Both timestamps use the guest's local time. Compare total time to exercise mode, both DC gate durations, WINTERFELL's first root dispersion and any child extension. The extra root wait can make a fast boot longer. Measure total startup even when the child becomes ready immediately.

## Run the original polling experiment

Use an installed NORTH exercise instance, including a newly built one after installation. Start it normally first. Save work on the guests. The following command changes polling on both DCs, runs the normal NORTH stop once and starts NORTH again. Do not run another lifecycle command or collector concurrently.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware cycle
```

The runner uses the repository's normal instance selection, WinRM and exercise isolation. No RDP or new routes are needed. It reports the path of a private archive under ~/Kingdoms-evidence with lifecycle logs, the selected commit, per-guest readiness times, host state and the existing read-only DC and router samples. Review logs before sharing. A failed trial can still leave guests running or settings applied on one or both DCs. Check the last lifecycle status.

| Mode | Starting state | Operation |
|---|---|---|
| converge-cycle | All five running after apply | Verify, stop once and collect a cold start with the KINGSLANDING dispersion check |
| converge | All stopped after apply | Collect a cold start with the KINGSLANDING dispersion check |
| pair-cycle | All five running after apply | Verify, stop once and collect a two-sync cold start |
| pair | All stopped after apply | Collect a two-sync cold start |
| cycle | All five running | Apply, stop once, collect a cold start |
| apply | All running | Recheck the running instance and enable the trial without stopping |
| cold | All stopped after apply | Collect a cold start, including after a Kali reboot |
| warm | All running after apply | Measure a repeated start |
| restore | Installed exercise instance | Start or recheck and restore owned settings on both DCs |
| baseline | All stopped after restore | Collect an adaptive cold start |

## Rollback

**The registry change persists across boots and Git checkouts.** Restore before leaving the trial branch, including after partial application. The restore action starts NORTH if stopped. Check for both restore proofs with min=6 and max=10. If either is missing, keep the logs and resolve the reported error before retrying.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware restore
```

## Scope and evaluation

The polling change requires the expected hostname, domain, DC role, provider type and local MinPollInterval=6, MaxPollInterval=10. It changes only the maximum exponent to 6 and records ownership in HKLM\\SOFTWARE\\Kingdoms, value NorthPollTrial. The trial refuses custom or policy-controlled polling settings. The additional ceiling in `converge` applies only to the host's startup decision. Windows time sources, signature checks and time quality settings remain unchanged. No service restart or forced DC resync. W32Time reload is verified. Per-DC changes are sequential and do not form a transaction across guests.

The trial keeps PR #131's 271-second maximum extension observed at a 128-second poll, subject to the same remaining budget, AD proof, signed time progress and actual sample freshness. Standard launches outside the wrapper retain #131's original calculation. Use the wrapper for measurements. The collector cadence is independent of W32Time polling.

Compare the cold start line with baseline, including exercise transition. Check gate_s for each guest, the extension log, actual poll_s at readiness and dispersion in the samples. Exclude apply and stop time. The suggested targets are five successful cold starts including one after host reboot, cold starts below five minutes and warm starts below two. Treat these as goals. A passing script means readiness and measurement checks succeeded. Review timings separately. Keep the experiment opt-in pending live evidence.

[Microsoft W32Time polling settings](https://learn.microsoft.com/en-us/windows-server/networking/windows-time-service/configuring-systems-for-high-accuracy)
