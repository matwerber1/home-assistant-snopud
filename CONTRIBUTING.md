# Contributing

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
- Tag the verified commit and publish a matching GitHub release.
