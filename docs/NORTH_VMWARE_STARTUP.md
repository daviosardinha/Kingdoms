# NORTH VMware cold starts

The installed NORTH instance can keep KINGSLANDING on a 16-second poll and WINTERFELL on a 64-second poll. Enrollment is explicit. Normal starts read the saved configuration and verify the actual intervals. They never write the DC polling policy. This setting persists across shutdowns until you roll it back.

## Enable on an installed instance

Use the repository root on the VMware host. Replace the sample ID with the installed NORTH ID. Start with all five guests running in exercise mode. Save guest work before stopping the instance.

```bash
instance=cd34fb-north-vmware
```

If both DCs are already enrolled at 64s, including after a successful 16s experiment with verified rollback, skip the next command. For a previously unenrolled installation with local 6/10 limits, run it once. It sets fixed 64s polling on both controllers and records their original limits.

```bash
bash scripts/north-dc-polling.sh "$instance" enroll64
```

Enable the persistent profile once. This verifies 64s on both DCs and checks both members before staging DC01 for its next boot. Wait for successful completion and `NORTH_ROOT_ENABLED|next_boot_s=16`. DC02 stays at 64s.

```bash
bash scripts/north-dc-polling.sh "$instance" enable
```

## Verify with an ordinary stop and start

```bash
bash ./goad.sh -l NORTH -p vmware -i "$instance" -t stop &&
bash ./goad.sh -l NORTH -p vmware -i "$instance" -t start
```

For subsequent starts, use the standard start command alone. No trial environment or timing script is needed. The 16s profile requires two distinct, fresh DC01 router syncs and root dispersion at most 6s before DC02 starts. The 900s dependency budget still applies. Only fresh time samples showing progress qualify for additional wait time.

Check the cold start log in order.

1. `NORTH_ROOT_CONVERGED` and `NORTH_ROOT_PAIR` report the two root syncs.
2. `NORTH_POLL_VERIFIED|KINGSLANDING|fixed16|min=4|max=4` and `NORTH_POLL_VERIFIED|WINTERFELL|fixed64|min=6|max=6` confirm the effective settings. The numbers are base-two exponents. The provider also verifies actual status intervals of 16s and 64s.
3. `NORTH_MEMBER_OVERLAP` follows both controller checks. SRV02 and WS01 boot together on a full cold start with the standard addresses. VMware commands and readiness checks remain serialized. A partial retry verifies the controllers before starting missing guests and keeps the remaining boots sequential.
4. Confirm `NORTH_MEMBERS_READY`, all four Windows NAT adapters disconnected with persistent state off, protected routes removed, deny-by-default forwarding and final exercise readiness. Include isolation in the measured start time.

Instances without enrollment keep adaptive polling. A 64s sample alone does not establish ownership. Previously enrolled 64s/64s instances keep that profile until explicitly upgraded. Provisioning, individual VM starts and other labs do not opt in.

## Recovery

Stop on any unconfirmed result and inspect the configuration log printed by the command. Do not retry enrollment blindly. A legacy temporary root marker cannot opt in to persistent polling. The following action returns an owned root profile or interrupted root change to 64s and verifies both DCs. Recovery can start stopped guests.

```bash
bash scripts/north-dc-polling.sh "$instance" root64
```

After successful recovery, both DCs remain enrolled at 64s. To remove the entire enrollment, restore the original 6/10 limits. This also handles partially completed 64s enrollments. Check the original instance, policy and markers if an unexpected setting or Group Policy blocks recovery.

```bash
bash scripts/north-dc-polling.sh "$instance" restore
```

## Measurement history

The prior experimental build at `82e5616` completed seven cold starts with readiness and isolation. Six took under five minutes. Median elapsed time was 4m 25s. Two post-host-reboot measurements took 5m 36s and 4m 24s. These timings cover the experiment, including its cold isolation step. They exclude setup and rollback. Validate the integrated start separately before release.
