# Changelog

## 0.6.2 — 2026-12-17

- Look up the device within its config entry on newer Core versions.

## 0.6.1 — 2026-12-17

- Restore the Explorer shortcut on existing devices across platform setup orders.

## 0.6.0 — 2026-12-17

- Explore archived electricity and costs in the admin sidebar. Compare
  periods, review individual meters and export filtered CSV rows.
- Show masked account and meter IDs on the device with an admin reveal
  option in Explorer for known identifiers.
- Renew expired sessions, recommend a limited secondary login and wait
  for Core startup before verifying Recorder writes.

## 0.5.1

- Preserve the chosen account when correcting setup errors.
- Validate configuration and action descriptions with Hassfest. Response support stays in the service registrations.
- Provide a versioned installation ZIP with a SHA-256 checksum.

## 0.5.0 — Local deployment

- Discover accounts using recent electric CSV rows and refresh meter IDs automatically.
- Keep separate source readings across replacements and aggregate by account.
- Expose masked meter inventory and flag duplicate profiles or unknown channels.
- Preserve existing entries and avoid merging parallel legacy configurations.

## 0.4.0 — Local deployment

- Adds per-meter settings, missing price handling and energy-only imports.
- Adds sync, gap checks and recovery, queue cancellation, read-only verification
  and local date-range usage reports.
- Adds coverage and scheduling diagnostics, adaptive stale detection for
  less frequent polling and meter-specific Repairs.
- Supports both nested and flat grid source layouts.

## 0.3.0 — Multi-meter support

- Adds named entries per account and meter with separate archives and sessions.
- Shares request pacing and rate limits and routes maintenance to the selected meter.
- Makes Energy setup opt-in for new entries.

- Preserves signed interval energy and credits in net totals.
- Matches account and meter numbers independently of the rate description.

## 0.2.0 — Original local integration

- Preserves the existing SnoPUD importer, config flow and Energy statistics.
- Includes sync health diagnostics, historical reimport and local statistics repair.
