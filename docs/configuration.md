# Account settings and actions

## Configure an account

Open **Settings → Devices & services → SnoPUD → Configure** on the entry.
Saving reloads that account without requiring a password. **Reconfigure** changes
the login or history start date. Existing readings remain in the archive.

| Preference | Default | Effect |
| --- | --- | --- |
| Account name | SnoPUD | Choose a distinct name per entry |
| Add to Energy | Off | Add an independent grid import when readings arrive |
| Import cost | On | Turn off to omit cost sensors and new cost statistics |
| Missing cost | energy | Keep usage, or select `skip` to skip the interval |
| Include estimates | On | Turn off to ignore incoming estimated readings |
| Correction window | 30 days | Review 7–90 prior days plus today in batches |
| Stale detection | automatic | Choose automatic, custom or disabled |
| Custom threshold | 24 hours | Flag a delay beyond 1–168 hours in custom mode |
| Persistent gap age | 48 hours | Treat gaps older than 12–168 hours as actionable |
| Automatic recovery | On | Queue at most one affected date per day |

Prices and estimates are filtered on ingestion. Changing preferences leaves
previously imported rows and Energy sources in place. Use reimport to collect
newly available values. A missing price never becomes a zero charge. An existing
price is retained if a later export omits it. Only hours with all four prices
publish cost statistics. A later correction recalculates cumulative totals.
Review the cost source in Energy when switching cost tracking on or off.

Automatic staleness uses a rolling 28-day sample history. It needs 14 days of
elapsed observations with samples on at least 10 distinct UTC days during the
first two weeks. Until then the sensor is unknown. The automatic threshold
is 1.5 times the 99th percentile delay plus one hour, with a three-hour minimum.

## Actions and reports

**Sync now**, **Check for missing readings** and **Verify statistics** are
device buttons. Use **Developer tools → Actions** as an administrator for
response data, queue changes and repairs. Select **Account** (`config_entry_id`)
when multiple entries exist, including disabled ones. The target must be loaded.

| Action | Behavior |
| --- | --- |
| `snopud.sync` | Request a refresh. Normal syncs have a one-minute minimum. Backoff still applies. |
| `snopud.check_gaps` | Count missing, persistent, estimated and recorded intervals locally |
| `snopud.recover_gaps` | Queue dates with persistent interior gaps, one date per download |
| `snopud.cancel_reimport` | Cancel queued work after the current batch. Keep completed imports. |
| `snopud.reimport` | Queue an inclusive date range within configured history |
| `snopud.verify_statistics` | Report differing hours and Recorder-only hours without writing statistics |
| `snopud.rebuild_statistics` | Repair statistics from the archive. Back up first. Optional `start_date` limits repair. |
| `snopud.get_usage` | Return local consumption, cost and coverage for inclusive Pacific dates |

For example, use this action in a single-account automation or script.

```yaml
- action: snopud.get_usage
  data:
    start_date: "2025-01-01"
    end_date: "2025-01-31"
  response_variable: january
```

Read `january.energy_kwh`, `january.cost_usd` and `january.missing_intervals`.
Totals cover stored intervals only. Check coverage before comparing bills.
Cost is null when disabled, empty or missing a price for any stored interval.
Expected coverage includes full calendar days, including today's future hours
and daylight-saving transitions. No portal request is made.

Recovery considers gaps between observed readings within configured history.
Ambiguous fall-back intervals are counted but excluded from retries. Automatic
recovery retries the same date at most weekly. The separate daily correction
review can still cover it. Manual recovery shares the reimport queue. Scheduled
work runs at the next eligible refresh. Cancel a queued range before replacing it.

[Documentation index](overview.md)
