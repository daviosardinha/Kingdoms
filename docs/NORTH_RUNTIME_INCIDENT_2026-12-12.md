# NORTH runtime incident — 2026-12-12

Scope: existing cd34fb-north-vmware instance. Operator-supplied runtime output. Times UTC unless stated otherwise. No release certification.

## Observations

- Initial WINTERFELL/WS01 clock discrepancy was approximately 38,973 seconds; normal W32Time rediscovery restored alignment. First observed replication errors were 1398 and 1256. All four observed inbound naming contexts subsequently recovered. The original clock discontinuity mechanism is unknown; do not conflate this with October member convergence or December 2 subsecond Hold readiness.
- Two subsequent clean stop/start cycles passed the direct management startup checks but failed during temporary NAT/Vagrant WinRM exercise-mode readiness, first on CASTELBLACK and then on KINGSLANDING. The second failure occurred with PURPLE stopped. Failed-start isolation cleanup reported success. Diagnostic changes 8d6e5d2 and predecessor passed operator-reported Bash syntax and 16 source tests.
- Third cold start completed exercise transition in 5m56s, with all four Windows NAT adapters reported persistent OFF and disconnected, provisioning routes removed and exercise router policy applied. This is one successful cycle, not reliability certification.
- Post-start replication diagnostic found three naming contexts with last attempt 14:10:47 and error 1908. Parent-domain naming context succeeded at 14:14:14. KDC discovery for both domains subsequently succeeded. Normal administrator-requested replication of the three outstanding contexts succeeded at 14:20:02; KCC reported no active failures.
- Remote validator reported all four expected inbound naming contexts successful, zero active failure records, zero bad metadata relationships, but repadmin exit 234 and DCDIAG DsBindWithSpnEx error 5 against KINGSLANDING. The remaining cached failure had FailureCount=0. Local elevated console DCDIAG /test:Replications /v then passed connectivity, replication and latency checks; repadmin /showrepl localhost confirmed all four successful and /failcache localhost showed no failures. The remote failure is context-dependent in the observed run, but exact identity/credential delegation cause is not proven. Do not enable delegation or broaden permissions merely to satisfy the validator.

## Status and follow-up

Current observed WINTERFELL inbound replication: recovered; independent local check passed. Automated strict preflight: not passed. Forest-wide outbound health and long-term reliability not independently certified by this evidence.

- Separate remote diagnostic authorization/transport errors from actual replication status in reports; preserve strict acceptance and require independent authorized evidence when a check is inconclusive.
- Investigate original clock discontinuity using Windows time-change events, VMware logs/effective time settings and host clock/resume events. Source review found no independent absolute guest UTC comparison in the installed-start AD readiness function. Avoid claiming periodic time settings prove one-time synchronization behavior.
- Review startup convergence and intermittent exercise-mode communicator failures. Do not relax time thresholds, network isolation or authentication requirements without evidence. Use separate controlled acceptance cycles before production certification.
- Preserve current running instance; no further repair or restart required solely for the recovered inbound replication evidence. No changes to other labs or main.

Related sources: docs/NORTH_DC_HOLD_READINESS_2026-12-02.md, goad/course1_dc_time_readiness.py, goad/provider/vagrant/vmware_kingdoms.py, scripts/lab-mode.sh, ansible/north-ad-health-preflight.yml.
