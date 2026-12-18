# NORTH VMware DC polling trial

## Installed NORTH cold starts

A normal full VMware start in exercise mode now recognizes the existing 64-second polling enrollment. With both controllers enrolled and all Windows guests off, it requires two advancing KINGSLANDING syncs, a latest root dispersion of at most 6 seconds, and the same verified WINTERFELL time source as the convergence trial. It verifies both effective polling configurations before starting members. The normal start never enrolls a controller or edits its W32Time configuration.

The default adaptive policy remains available. With both markers absent the original time checks apply, even if an individual status reports a 64-second poll. If ownership cannot be read, a token is invalid, or the two enrollments disagree, startup stops. Check the controller identity and use the explicit restore action below for a partially applied trial. Warm, single-guest, provisioning and other lab starts retain their existing behavior.

For the standard four Windows guests and their installed addresses, an enrolled full cold start now powers on SRV02 and WS01 together after both DCs pass. VMware operations, route changes and guest readiness checks still run one at a time. A partial retry with DC01 already running keeps the sequential order. Use the usual start command with the Windows guests off.

```bash
sudo -v && bash ./goad.sh -l NORTH -p vmware -i cd34fb-north-vmware -t start
```

### 18 December 2026 concurrent boot results

Five distinct cold starts on `8850283` passed both DC and member checks and finished in exercise mode with Windows NAT off, the temporary route removed and deny-by-default forwarding. The runner's cold time includes isolation. The member interval runs from WINTERFELL readiness through WS01 readiness.

| Run | Cold start | Extra root polls | KINGSLANDING wait | Member interval | Isolation |
|---|---:|---:|---:|---:|---:|
| 1 | 6m13s | 1 | 118.3s | 43.8s | 49s |
| 2 | 4m56s | 0 | 63.0s | 41.9s | 47s |
| 3 | 6m04s | 1 | 124.0s | 44.2s | 46s |
| 4 | 7m02s | 2 | 184.7s | 42.7s | 46s |
| 5 | 5m59s | 1 | 124.1s | 43.0s | 47s |

Compared with the five sequential controls, median member time fell from 94.9s to 43.0s. Mean cold time fell from 379.8s to 362.8s, while median cold time rose from 345s to 364s. Four concurrent runs needed extra root polls. Only one met the five-minute target. None used the extended root wait. These measurements used the explicit overlap mode. A live ordinary start still needs verification.

## Measure one cold start with a 16-second DC01 poll

This opt-in experiment tests whether KINGSLANDING can reach the same dispersion limit sooner. The measured 64-second runs needed two to four syncs. The effect of a shorter poll on W32Time and total boot time still needs a live measurement. The normal start keeps the existing polling settings.

Start with all five enrolled NORTH guests running in exercise mode. Save your work. The runner stops this instance once, measures its cold start, and performs a separate warm check to return DC01 to 64 seconds. Let the runner finish and print the archive path.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware root16-cycle
```

| Phase in summary.txt | Required evidence |
|---|---|
| `prepare16` | Both enrolled DCs report 64 seconds, guest checks pass and `NORTH_ROOT_STAGED` confirms the next boot setting. |
| `root16` | DC01 reports 16 seconds and DC02 reports 64 seconds. Two advancing router syncs, dispersion at most 6 seconds, authenticated child time, both members and exercise isolation must pass. |
| `finish16` | `NORTH_ROOT_RESTORED`, a 64-second status on each DC and successful exercise readiness. The complete trial ends with `trial_rc=0`. |

Use the `root16 start` elapsed time for comparison with the five concurrent runs. Setup, shutdown and the final warm check are timed separately. The experiment keeps the 900-second dependency budget. The maximum extra wait after 300 seconds is three actual polls plus 15 seconds, subject to the same progress and remaining time checks. Repeated timestamps do not advance readiness.

Only DC01's local MinPollInterval and MaxPollInterval change from 6/6 to 4/4 for the reboot. Windows uses [base-two polling exponents](https://learn.microsoft.com/en-us/windows-server/networking/windows-time-service/configuring-systems-for-high-accuracy). The 16-second setting is a NORTH experiment. The existing peer, DC02 configuration and time quality thresholds stay unchanged. A separate `NorthRoot16` registry value identifies the staged settings. The runner checks the actual reported poll periods in addition to the configuration values. It never forces a DC resync.

### Recover from an interrupted 16-second trial

The staged settings persist until restored. On a controller readiness failure the provider attempts to return DC01 to 64 seconds before closing the management route. The automatic warm check requires all five VMs running. An interruption, a partial boot or a lost connection can leave the trial active. If restoration is unconfirmed, use the following command on this revision before other tests or changing checkouts. It can start stopped guests.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware root64
```

Check for `NORTH_ROOT_RESTORED`, 64-second readings on both DCs and `trial_rc=0`. Recovery accepts only the recorded DC01 transition states or an already restored 6/6 enrollment. The older `restore` command removes the entire 64-second enrollment and should only be used for that purpose after recovery.

### 18 December 2026 cold start and retry

The first `overlap-cycle` at `f0fb1f1` passed the warm check in 64 seconds. The cold start failed after 390 seconds, including cleanup. KINGSLANDING reported five successful router syncs at 64-second intervals. All five reported 8.007239 seconds of root dispersion. The last observed phase offset was 0.0163981 seconds. The 300-second readiness window closed before a sixth sync was observed. Cleanup removed the owned route and restored exercise isolation. WINTERFELL and both members stayed off, so this run gives no member boot timing.

On enrolled starts and `overlap`, a pair of qualifying syncs blocked only by dispersion can now use spare time after 300 seconds. The extra wait is capped at three 64-second polls plus 15 seconds, with 360 seconds set aside for the remaining guests when allocating spare time. The 900-second dependency budget and 6-second dispersion limit are unchanged. The historical `pair` and `converge` controls keep the 300-second limit.

Only a new sync advances the progress check. Stale readings, a regressing clock, loss of AD or transport proof, or a missed progress deadline end the extra wait. The hard deadline never moves. No W32Time settings change. A normal full start with only the router and KINGSLANDING running checks enrollment again and requires two qualifying syncs since the retry began.

For a **cold measurement after a partial start**, save any guest work and stop this instance first. The stop command verifies that all its VMs are off. Then run the cold measurement directly.

```bash
sudo -v && bash ./goad.sh -l NORTH -p vmware -i cd34fb-north-vmware -t stop && bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware overlap
```

In `summary.txt`, check `NORTH_ROOT_GRACE` for the extra seconds available and the overall root wait limit. Failed starts also retain the wait and cleanup lines. A passing run still needs both controller proofs, member readiness and final isolation. The first live result with the extra wait is pending.

### 17 December 2026 measurements

All five full cold starts at `434b16f` reached exercise mode with verified 64-second polling. Times come from the runner and include exercise isolation. The fifth archive records zero running VMs at entry. It does not record Kali's boot time.

| Run | Cold start | Extra root polls | KINGSLANDING wait | WINTERFELL wait | SRV02 wait | WS01 wait |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 5m38s | 0 | 64.2s | 1.9s | 20.1s | 20.5s |
| 2 | 5m24s | 0 | 57.7s | 1.6s | 19.6s | 20.4s |
| 3 | 6m58s | 1 | 124.6s | 2.0s | 37.4s | 20.1s |
| 4 | 5m45s | 0 | 58.4s | 1.4s | 37.1s | 22.6s |
| 5 | 7m54s | 2 | 184.3s | 1.7s | 37.9s | 20.5s |

The median was 5m45s. None met the five-minute target. These runs validate the explicit convergence mode. The automatic enrollment detection still needs a normal cold start on VMware. Root dispersion measures uncertainty. The reported phase offset is a separate measurement.

## Measure concurrent member boots

For the next measurement, save work on the five running NORTH VMs in exercise mode. Use the existing enrolled worktree. The runner checks the 64-second configuration, performs one normal shutdown and measures one cold boot.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware overlap-cycle
```

If all five VMs are already stopped, substitute `overlap`. Do not launch a separate collector. Both modes use the installed enrollment check and require positive proof on both DCs. The `converge` control keeps the sequential member order.

After WINTERFELL passes, the provider powers on SRV02 and then WS01 without waiting for SRV02's Windows startup to finish. VMware commands and route checks still run one at a time. Both guests must pass their individual management, domain and time checks. The original exercise-mode isolation procedure still runs in full. A failure can leave both members powered on, so inspect the last state in the log before retrying.

Read `summary.txt` from the archive printed by the runner. Compare the time from WINTERFELL readiness through WS01 readiness with the sequential runs (about 78–97 seconds). Check the number of extra root polls separately. A slow parent can mask a faster member boot.

| Evidence | Meaning |
|---|---|
| `host_boot_utc` | Kali boot time from Linux boot statistics when available |
| `NORTH_MEMBER_OVERLAP` | Both member power-on and route checks have succeeded |
| `NORTH_WINRM` | Time spent waiting for that guest's management endpoint when checked |
| `NORTH_MEMBERS_READY` | Both members and the final route check passed |
| `NORTH_EXERCISE` | Cumulative seconds since exercise transition began, recorded after preflight, routing, each guest and final state verification |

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

`converge` requires the same two fresh, advancing router syncs as `pair`. When the second reading exceeds 6 seconds, it becomes the first reading of the next pair. Repeated timestamps cannot release WINTERFELL. Invalid samples, time regression and failed checks break the sequence. The 300-second root deadline stays fixed. If it expires, the start fails before WINTERFELL powers on. The child checks, time sources and 900-second overall dependency budget remain unchanged.

Offline replay of the captured KINGSLANDING statuses with simulated AD readiness and clock selected sync 2 in runs 1 and 2. In run 3, syncs 2 and 3 still reported 8.184s. Sync 4 reported 0.857s, 128 seconds after sync 2. The five subsequent live boots are listed above.

Check `converge-start.log` for any `NORTH_ROOT_WAIT` lines and for both `NORTH_ROOT_CONVERGED` and `NORTH_ROOT_PAIR` before WINTERFELL powers on. Compare total cold start, time spent waiting on each DC, the first WINTERFELL dispersion and any child extension. A shorter wait on WINTERFELL only helps if it outweighs the extra wait on KINGSLANDING.

## Repeat the two-sync control on Kali

The fixed-poll trials took 4m34s and 10m51s. In the slower run WINTERFELL first synchronized roughly two seconds before KINGSLANDING's next update. In the faster run it synchronized about five seconds after. The ordering is a hypothesis. The slower run also started with higher root dispersion.

With the existing 64-second trial applied and all five VMs running in exercise mode, save guest work and run the following command.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware pair-cycle
```

The runner checks the current trial configuration on the running guests, stops NORTH once and measures a cold start. It leaves the existing DC polling policy in place. If the VMs are already stopped with the trial applied, use `pair` directly. Neither mode requests a DC resync.

Before powering on WINTERFELL, the paired cold start requires two different and increasing KINGSLANDING last-success timestamps from the expected router. Each must pass the existing AD and time checks, report a 64-second poll and be no older than either one poll or the elapsed time since power-on. Repeated reads do not count. A failed check, lost connection or regressing timestamp clears the first observation. The original 300-second root deadline and 900-second overall dependency budget still apply. Unenrolled starts and the original single-sample controls use one observation.

In the archive, check `pair-start.log` for `NORTH_ROOT_PAIR` before WINTERFELL power-on. Both timestamps use the guest's local time. Compare total time to exercise mode, both DC gate durations, WINTERFELL's first root dispersion and any child extension. The extra root wait can make a fast boot longer. Measure total startup even when the child becomes ready immediately.

## Run the original polling experiment

Use an installed NORTH exercise instance, including a newly built one after installation. Start it normally first. Save work on the guests. The following command changes polling on both DCs, runs the normal NORTH stop once and starts NORTH again. Do not run another lifecycle command or collector concurrently.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware cycle
```

The runner uses the repository's normal instance selection, WinRM and exercise isolation. No RDP or new routes are needed. It reports the path of a private archive under ~/Kingdoms-evidence with lifecycle logs, the selected commit, per-guest readiness times, host state and the existing read-only DC and router samples. Review logs before sharing. A failed trial can still leave guests running or settings applied on one or both DCs. Check the last lifecycle status.

| Mode | Starting state | Operation |
|---|---|---|
| root16-cycle | All five running after apply | Test DC01 at 16 seconds once, then return to the enrolled 64-second setting |
| root64 | Installed enrolled exercise instance | Recover DC01 after an interrupted 16-second trial and verify the lab |
| overlap-cycle | All five running after apply | Verify, stop once and measure overlapping member boots |
| overlap | All stopped after apply | Measure overlapping member boots from a cold start |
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

**The registry change persists across boots and Git checkouts.** Restore before switching to a revision without support for this enrollment, including after a partial application. The restore action starts NORTH if stopped. Check for both restore proofs with min=6 and max=10. If either is missing, keep the logs and resolve the reported error before retrying.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware restore
```

## Scope and evaluation

The original 64-second enrollment requires the expected hostname, domain, DC role, provider type and local MinPollInterval=6, MaxPollInterval=10. It changes only the maximum exponent to 6 and records ownership in HKLM\\SOFTWARE\\Kingdoms, value NorthPollTrial. The trial refuses custom or policy-controlled polling settings. The additional dispersion ceiling applies only to the host's startup decision. Windows time sources, signature checks and time quality settings remain unchanged. No service restart or forced DC resync. W32Time reload is verified. Per-DC changes are sequential and do not form a transaction across guests.

The trial keeps PR #131's 271-second maximum extension observed at a 128-second poll, subject to the same remaining budget, AD proof, signed time progress and actual sample freshness. Unenrolled launches retain #131's original calculation. Use the wrapper for measurements. The collector cadence is independent of W32Time polling.

Compare the cold start line with baseline, including exercise transition. Check gate_s for each guest, the extension log, actual poll_s at readiness and dispersion in the samples. Exclude apply and stop time. The suggested targets are five successful cold starts including one after host reboot, cold starts below five minutes and warm starts below two. Treat these as goals. A passing script means readiness and measurement checks succeeded. Review timings separately. Enrollment remains opt-in.

[Microsoft W32Time polling settings](https://learn.microsoft.com/en-us/windows-server/networking/windows-time-service/configuring-systems-for-high-accuracy)
