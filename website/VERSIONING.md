# Documentation versioning

The Docusaurus docs plugin keeps the newest docs in `docs/` and older snapshots in `versioned_docs/`. `versions.json` lists archived versions from newest to oldest. Each snapshot also has a matching sidebar in `versioned_sidebars/`.

The current `docs/` content is labeled **1.4.0** and remains at `/docs`. Archived documentation is available under `/docs/<version>/`. The version dropdown is provided by Docusaurus in the navbar.

## Archive a release

After the documentation for a release is ready, create its snapshot from the website directory:

```sh
npm run docusaurus -- docs:version 1.2.1
```

The command copies the current `docs/` and sidebar into the versioned directories and adds the release to `versions.json`. Review the generated files and the build output. Then update `website/docusaurus.config.ts`:

- Set `lastVersion` to the new archived version, such as `1.2.1`, so it stays at `/docs`.
- Set the `current` version label to `Next` and its path to `next`, so ongoing docs work is available at `/docs/next`.

For later releases, repeat the command with the new version number. Keep `versions.json` ordered newest to oldest. Do not overwrite an existing snapshot. Use the release tag as the source of historical docs when adding versions that predate Docusaurus versioning.

## Snapshot sources

- `1.0.0`: Git tag `v1.0.0`
- `1.0.1`: Git tag `v1.0.1`
- `1.1.0`: Git tag `v1.1.0`
- `1.2.0`: local release-preparation commit `fcafe66` (`chore: prepare v1.2.0 release`)
- `1.2.1`: release-preparation commit `c8f7f6f`
- `1.3.0`: release-preparation commit `445512d`

