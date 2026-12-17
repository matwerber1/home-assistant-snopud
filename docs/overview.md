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

## Documentation

- [Installation and upgrades](installation.md) covers account access, setup,
  Energy enrollment and rollback compatibility.
- [Account settings and actions](configuration.md) lists options and reports.
- [SnoPUD Explorer](explorer.md) explains comparisons, identifiers and exports.
- [Meter data and accounting](data-integrity.md) explains replacements,
  duplicate readings and which channels contribute to totals.
- [Troubleshooting](troubleshooting.md) covers sync delays, gaps and Repairs.
- [Privacy](privacy.md) explains what the integration stores and sends.

## For developers

Start with the [code map and test instructions](architecture.md).
See [Contributing](../CONTRIBUTING.md) for the release checklist,
[project instructions](../AGENTS.md) for README ownership and the
[changelog](../CHANGELOG.md) for version history.
