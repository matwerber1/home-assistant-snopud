# SnoPUD for Home Assistant

Import 15-minute electricity usage and cost from MySnoPUD into the
[Home Assistant Energy dashboard](https://www.home-assistant.io/docs/energy/).
This unofficial community integration is independent of Snohomish County PUD.

**Scope** — Choose a billing account after signing in. No meter numbers or
rate setup are required. One Home Assistant entry tracks each selected account.
This version is experimental. Check a complete day against the utility before
using it for cost or solar reporting.

The portal must offer 15-minute readings with usage in kWh. Prices in
dollars are optional. Signed readings and
credits reduce the corresponding totals. For example, a row with 0.25 kWh
and -$0.02 adds usage and subtracts two cents. Parentheses indicate a negative
amount. Values must resolve to whole Wh and cents.

These are net figures in the existing grid consumption and cost series.
A negative reading could be a correction. The integration does not infer
a separate grid return or compensation series. Signed formats have been
tested with synthetic data only. Verify totals against your portal export.
The portal publishes readings with a delay. Power represents an interval average.

## Recommended read-only login

Create an email address just for this integration. In MySnoPUD, open
**User Profile → Connect User** and [add it as a secondary user](https://www.snopud.com/account/my-account/mysnopud-info/mysnopud-granting-secondary-access/)
for the accounts you want to import. Enable only **Usage Data** and
**Financial Information**. Leave **Make Payments** and **Edit Account Information**
off. Choose an access duration and finish setup using the email from SnoPUD.
Use that secondary login in Home Assistant. Existing users can switch with
**Reconfigure** on the same entry.

MySnoPUD controls permissions. The integration cannot restrict a primary login
or renew an expired access grant. Check the grant if account access changes.

## Install

Download the versioned ZIP and SHA256SUMS from the
[latest release](https://github.com/matwerber1/home-assistant-snopud/releases/latest).
Verify with `shasum -a 256 -c SHA256SUMS` in the download folder and extract
the ZIP locally. Private releases require GitHub access. Use the manual steps
below while the repository is private.

For updates, back up your configuration and SnoPUD archive, then replace only
`custom_components/snopud` with the extracted folder and restart Home Assistant.
Keep your existing entry and database. Check **Sync status** and the Energy
dashboard after startup. To roll back, restore the matching backup.

1. Back up Home Assistant. Test this release in a separate
   instance before upgrading an existing installation.
2. Copy the entire [snopud directory](custom_components/snopud) into your
   configuration directory so the manifest is at
   `/config/custom_components/snopud/manifest.json`. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration → SnoPUD**.
   Sign in and choose a masked account. A single available choice is preselected.
   Pick a distinct name such as Home and the first Pacific date to import.
   The default includes 30 days. The display name is visible in Home Assistant.
4. Check **Sync status** and **Last interval end** on the SnoPUD device.
   Current means the download succeeded. The utility may still be posting data.
5. Repeat setup for each additional account. Allow at least 60 seconds between
   login attempts. Each entry has its own credentials, session and archive.
   Requests are paced across all entries, so a rate limit can delay other accounts.

## SnoPUD Explorer

After restarting Home Assistant, open **SnoPUD Explorer** in the sidebar
as an administrator. Refresh the browser if the sidebar has not updated.
The panel queries the local archive without contacting MySnoPUD. To exclude
an account, turn off **Show this account in SnoPUD Explorer** in its options.

- **Device → Diagnostics** shows **Account ID** and **Meter IDs** with masked
  suffixes. Expand **Meter IDs** for dates, channels and latest observations.
  Each device represents one selected account or a legacy meter entry.
- **Show IDs** reveals the selected account and matched meters to admins.
  A meter can be matched using a saved legacy ID or the current portal
  inventory. After a restart, wait for the next successful portal sync.
  An older meter stored only as a hash and suffix may stay masked. An
  unrelated meter listed by the portal is never added to the report.
- Choose an account total or individual meter. The latter includes the
  meter’s own samples, even if excluded from account totals. A replacement
  can have empty slots before its first observation or after its last.
- Select up to 366 inclusive Pacific dates. Presets end yesterday. Compare
  with the preceding equal number of calendar days. Charts pair buckets by
  position. Clock changes and partial months can change bucket counts.
- Choose 15 minutes, hour, day or month. The table preserves UTC offsets for
  repeated hours. Missing counts include unreported slots. Usage totals
  sum recorded intervals. Incomplete prices leave the bucket cost blank.
- Click a column heading to sort. Filter for gaps, estimates or negative
  readings. CSV exports every matching row in the **current** period in
  sort order, without identifiers. Filters do not change charts or totals.
  Treat downloaded files as private.

## Discovery and meter replacements

- Setup checks the last seven Pacific dates and, if meters remain unmatched,
  the previous 23. Only accounts with identifiable CSV rows can be offered.
  An empty or inactive account can be missing. The setup count shows which
  meters have a confirmed account association. Selecting **Sync now** requests
  fresh meter discovery at the next eligible update. Normal discovery runs on
  login and once per Pacific day.
- The portal may return several accounts in a single electric consumption CSV.
  Only rows matching the selected account and a listed meter are stored.
  Other accounts are filtered in memory. Green Button XML is excluded because
  two separately labeled streams returned identical intervals in testing.
- A replacement with a new ID continues the same account series when it appears
  in the CSV. Retired readings remain available locally. The importer cannot
  recover history the portal no longer offers. A changed account number
  requires a new entry.
- Open **Observed meters** to see masked identifiers, channel classification,
  first and last interval starts and which meters reported at the latest
  timestamp. This indicates recent reporting, not confirmed installation status.
  Only meters with accepted rows appear. A portal label alone does not establish
  ownership or activity.

## Accounting limits

The importer assumes numeric meter IDs in the Consumption CSV are additive
unless the rate description indicates another channel. It retains unclassified
channels separately, including alphanumeric IDs and recognizable production,
reverse-flow and net-metering labels. There is no verified universal direction
field. A mislabeled production meter or nested meter can still distort totals.

For each UTC day, matching timestamp and Wh sequences with at least four
intervals and some nonzero use count once. Conflicting prices on duplicate
profiles yield an unknown price. Both originals are retained. Repairs flags
duplicates and held channels for review. Partial overlaps can escape detection
and genuinely identical loads can be undercounted. Check any account with
parallel meters, generation or a recent replacement before enabling Energy.

## Energy and upgrades

- **Add this account to Energy** defaults to off. Only enable it for independent
  imports. To remove a source, disable the option and remove it in Energy.
- Keep existing entries and back up before upgrading. A single legacy entry for
  an account follows new meters automatically. Existing statistics, entity IDs
  and the archive stay attached to the original entry. Existing history seeds
  the per-meter archive. Use reimport to collect older available meters beyond
  the correction window.
- Multiple legacy entries on one account retain separate meter filters. Their
  histories are never merged automatically. Duplicate account setup is blocked.
  Avoid rolling back an aggregated archive into a single-meter importer.
- The local database stores a hash and masked suffix per meter plus normalized
  interval data. Protect the database and its backups as private data.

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

## Privacy

Home Assistant stores the email and password in the config entry and reuses
them after restarts. Session cookies stay in memory. When a session expires,
the integration signs in again and retries the download once. A rejected login
or interactive challenge can still require your help. Protect the configuration
directory and backups. The integration contacts [MySnoPUD](https://my.snopud.com/)
over HTTPS and parses account exports locally. It stores interval history
in `/config/snopud-<entry>.db` and hourly statistics in Recorder.
Usage history can reveal household activity. Keep it private.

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
- The optional [health automation](examples/snopud-health.yaml) uses local
  notifications. Copy it once per entry, updating entity IDs, automation ID,
  notification ID and title for each copy.
- To pause downloads, disable the entry. See the upgrade caution below before rollback.

## Development

Install [uv](https://docs.astral.sh/uv/) and run `bash tests/check.sh` from
the repository root. This runs Ruff, ty and pytest with locked dependencies.
Tests use synthetic data. Home Assistant supplies runtime imports that are
excluded from offline import checks. Verify setup, reload and Energy statistics
in a test instance before releasing changes.

For the additional Core smoke test, run this from the repository root.

```sh
uv run --no-project --python 3.13 --with homeassistant==2026.2.3 python -m tests.core_smoke
```

The test uses temporary configuration, synthetic exports, a stubbed Energy
manager and mocked Recorder calls. It never connects to an existing instance.

**Upgrade caution** — Version 0.4.0 can store null prices. Back up before
upgrading. Older versions expect numeric prices and may fail on the new rows.
Test any rollback with a matching pre-upgrade archive in an isolated instance.

Report problems with Core and component versions, the sync status and
redacted reproduction steps. Never attach credentials, cookies, portal HTML,
exports, meter identifiers, databases or backups. Review diagnostics before sharing.
