# NORTH VMware DC polling trial

This opt-in experiment compares the 17 December cold start on PR #131 (10m39s, 357s from WINTERFELL's first reading to its first passing reading) with fixed 64-second polling. A 16.097s root dispersion reading does not measure a 16-second clock offset. The hypothesis is that more frequent samples shorten the wait for dispersion to fall. One successful start cannot establish this.

## Run on Kali

Use an installed NORTH exercise instance, including a newly built one after installation. Start it normally first. Save work on the guests. The following command changes polling on both DCs, runs the normal NORTH stop once and starts NORTH again. Do not run another lifecycle command or collector concurrently.

```bash
bash scripts/north-dc-poll-trial.sh cd34fb-north-vmware cycle
```

The runner uses the repository's normal instance selection, WinRM and exercise isolation. No RDP or new routes are needed. It reports the path of a private archive under ~/Kingdoms-evidence with lifecycle logs, the selected commit, per-guest readiness times, host state and the existing read-only DC and router samples. Review logs before sharing. A failed trial can still leave guests running or settings applied on one or both DCs. Check the last lifecycle status.

| Mode | Starting state | Operation |
|---|---|---|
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

The change requires the expected hostname, domain, DC role, provider type and local MinPollInterval=6, MaxPollInterval=10. It changes only the maximum exponent to 6 and records ownership in HKLM\\SOFTWARE\\Kingdoms, value NorthPollTrial. The trial refuses custom or policy-controlled polling settings. No change to time sources, signatures, phase or dispersion limits. No service restart or forced DC resync. W32Time reload is verified. Per-DC changes are sequential and do not form a transaction across guests.

The trial keeps PR #131's 271-second maximum extension observed at a 128-second poll, subject to the same remaining budget, AD proof, signed time progress and actual sample freshness. Standard launches outside the wrapper retain #131's original calculation. Use the wrapper for measurements. The collector cadence is independent of W32Time polling.

Compare the cold start line with baseline, including exercise transition. Check gate_s for each guest, the extension log, actual poll_s at readiness and dispersion in the samples. Exclude apply and stop time. The suggested targets are five successful cold starts including one after host reboot, cold starts below five minutes and warm starts below two. Treat these as goals. A passing script means readiness and measurement checks succeeded. Review timings separately. Keep the experiment opt-in pending live evidence.

[Microsoft W32Time polling settings](https://learn.microsoft.com/en-us/windows-server/networking/windows-time-service/configuring-systems-for-high-accuracy)
