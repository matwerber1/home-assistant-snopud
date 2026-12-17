# Troubleshooting and diagnostics

## Sync and troubleshooting

- History downloads in 30-day batches. Normal polling runs every 30 minutes
  with a daily review of recent history. After failures, allow time for retries.
  Portal changes or interactive login challenges can interrupt downloads.
- Resolve challenges directly in MySnoPUD and use Home Assistant's
  reauthentication prompt. Use **Reconfigure** to extend history.
  Keep the same entry to preserve statistic IDs.
- Only complete hours contribute to Energy statistics. Missing readings and
  ambiguous Pacific fall-back times can leave gaps. Estimated readings may
  change. Utility costs may differ from bills due to fees, taxes or rounding.
- The optional [health automation](../examples/snopud-health.yaml) uses local
  notifications. Copy it once per entry, updating entity IDs, automation ID,
  notification ID and title for each copy.
- To pause downloads, disable the entry. See the [upgrade caution](installation.md#energy-and-upgrades) before rollback.

## Diagnostics and Repairs

Import progress tracks the initial date cursor. Completeness measures observed
intervals between the earliest and latest reading. The next eligible sync
reflects the account's local timer. Shared throttling can delay actual downloads.
Enable optional diagnostic entities on the device for coverage, oldest reading,
estimates, threshold, failure count and last verification. Rate limiting and
queued work have binary sensors.

Check **Settings → Repairs** for sign-in, persistent meter or export problems,
unreadable archives and statistics mismatches. Full repairs stop when Recorder
contains hours missing locally. Preserve the database and investigate before
restoring it. A successful full comparison clears the statistics issue.

Report problems with Core and component versions, the sync status and
redacted reproduction steps. Never attach credentials, cookies, portal HTML,
exports, meter identifiers, databases or backups. Review diagnostics before sharing.

[Documentation index](overview.md)
