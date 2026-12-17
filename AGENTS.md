# Working on SnoPUD

## README ownership

The repository owner is the sole author and maintainer of README.md.
Never create, edit, replace, reformat or generate it unless the owner
explicitly requests that specific change. Exclude it from bulk formatting.
Suggest any needed README updates to the owner in chat.

## Documentation and validation

- Start with the [documentation index](docs/overview.md) and
  [code map](docs/architecture.md). Keep the relevant guides in sync
  with code changes, even when the owner rewrites the README.
- Follow [Contributing](CONTRIBUTING.md) for releases and record user-facing
  changes in the [changelog](CHANGELOG.md).
- Run `bash tests/check.sh` from the project root. Use synthetic fixtures.
  Distinguish offline checks from live Home Assistant verification.
- Review [privacy](docs/privacy.md) before handling diagnostics. Keep
  household deployment details and recovery snapshots out of this project.
