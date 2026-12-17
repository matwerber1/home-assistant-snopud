# Meter data and accounting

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

[Documentation index](overview.md)
