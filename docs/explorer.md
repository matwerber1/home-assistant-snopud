# SnoPUD Explorer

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

[Documentation index](overview.md)
