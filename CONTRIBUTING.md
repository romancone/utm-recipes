# Contributing

Contributions are accepted under the [Apache-2.0 license](LICENSE).

## Checks

Run them before you open a pull request. They need Python 3.9 or later, git and Docker Compose; no Docker daemon, virtual machine or secret.

```bash
python3 docs/catalog/test_catalog.py
python3 docs/catalog/catalog.py generate
python3 docs/catalog/catalog.py check
```

`cloud-init schema --config-file <file>` checks a cloud-init document on any Linux system with cloud-init. The same checks run on every pull request.

## Add or change a recipe

[The catalog contract](docs/catalog.md) has the rules. In short:

- **Never edit an existing revision.** Copy it to the next `r<N>`, or to a new release folder, and change the copy. This applies to urgent fixes too.
- **New Ubuntu serial.** A daily check opens an issue when Canonical publishes one. Add a line to `base-image/ubuntu/sources` and a new revision folder. Take the URL and SHA-256 from Canonical.
- **Base.** Only what every VM shares: GPU support, containers, SSH and utilities. No users, keys, host names or application settings.
- **Application.** A Compose file and an optional `.env.example`. Use the upstream image unmodified and pin it by digest. Publish ports on `127.0.0.1` only. Require the model as a path; download nothing. No scripts, wrappers or application cloud-init.
- **Records.** Add the revision to `docs/catalog/records.json` with the digests of its files. Without test evidence it stays `untested`.

A base needs a real build and test on an Apple Silicon Mac: see [Release](docs/release.md). Say in the pull request which UTM and macOS versions you used.

## Keep out of the repository

- VM bundles, archives, models and logs.
- Keys, tokens, passwords and real `.env` files.
- Host names, user names, home-folder paths and other details of your machine.
- macOS images and installers.
