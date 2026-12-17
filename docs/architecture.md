# Architecture and development

## From the portal to Energy

All paths below are relative to [the integration](../custom_components/snopud).

1. `config_flow.py` handles account setup. Start with `discovery.py` if an
   account or meter is missing from the choices.
2. In `__init__.py`, each entry's `Importer` calls `History.sync` on an
   executor under the shared portal lock. Check `portal.py` for session
   handling and `history.py` for the date range requested.
3. Check `intervals.py` for CSV parsing and `ledger.py` for per-meter
   storage and aggregation. Review the [accounting limits](data-integrity.md)
   before changing how overlapping readings contribute to totals.
4. `statistics.py` compares complete hours and cumulative sums against
   Recorder. The importer defers verification until Core is running so
   Recorder can process queued writes. Preserve pending changes across startup.
   A full audit stops if Recorder contains hours missing from the archive.

For Explorer issues, trace the panel registration in `panel.py`, report
logic in `explorer.py` and browser assets in `www/`. Check `device.py` for
the shortcut from the account device.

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

[Documentation index](overview.md)
