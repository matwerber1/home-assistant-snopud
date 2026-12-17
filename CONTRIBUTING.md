# Contributing

See the [documentation index](docs/overview.md), [code map and tests](docs/architecture.md)
and [README ownership policy](AGENTS.md#readme-ownership).

Use synthetic fixtures only. Keep portal requests out of automated tests.
Run `bash tests/check.sh` and describe any manual Home Assistant checks in the PR.
For sensitive reports, contact the maintainer privately and omit personal data.

## Release checklist

- Confirm licensing and ownership before making the repository public.
- Check the repository URL, issue tracker and code owner in the manifest.
- Add a GitHub description and topics such as home-assistant, hacs and snopud.
- Update the manifest and pyproject versions together, refresh uv.lock and
  document changes in CHANGELOG.md.
- Run offline checks, Hassfest and HACS validation. Verify a fresh installation
  and an upgrade in a test instance. Confirm existing grid imports are preserved.
- Tag the verified commit. Run `uv run --locked python scripts/package.py`
  from that commit and attach the versioned ZIP and SHA256SUMS from `dist/`
  to the matching release. The script reads HEAD and excludes local edits.
- HACS validation runs on public repositories. Check it again before announcing
  the integration. This project uses the [MIT license](LICENSE).
