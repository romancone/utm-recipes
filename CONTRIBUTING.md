# Contributing

Contributions are accepted under the [Apache-2.0 license](LICENSE).

## Checks

Run them before you open a pull request. They need Python 3.9 or later, git and Docker Compose; no Docker daemon, virtual machine or secret.

```bash
python3 catalog/test_catalog.py
python3 catalog/catalog.py check
```

`cloud-init schema --config-file <file>` checks a cloud-init document on any Linux system with cloud-init. The same checks run on Ubuntu for every pull request; there is no other CI. `python3 catalog/catalog.py site <new folder>` writes the download page, which is generated on every run and never committed.

## Add or change a recipe

A recipe is identified by its path and its pins; there is no other index.

- **Never edit an existing revision.** Copy it to the next `r<N>`, or to a new release folder, and change the copy. This applies to urgent fixes too. Files in a release tag are compared with that tag.
- **New Ubuntu serial.** A daily check opens an issue when Canonical publishes one. Add a line `<release>-<arch>-<revision>=<serial> <Canonical URL> sha256:<digest>` to `base-image/ubuntu/sources` and a new revision folder. Take the URL and SHA-256 from Canonical.
- **Base.** `base-image/ubuntu/<release>/r<N>/cloud-init.yaml` and nothing else: only what every VM shares, that is GPU support, containers, SSH and utilities. No users, keys, host names or application settings.
- **Application.** `apps/ubuntu/<app>/<upstream release>-r<N>/` with `compose.yaml` and an optional `.env.example`; three files is the limit for any future kind of recipe, hidden and nested ones included. Use the upstream image unmodified and pin it by digest. Publish ports on `127.0.0.1` only. Require the model as a path; download nothing. No scripts, wrappers or application cloud-init.
- **Test evidence.** Write what was tested, with the exact versions, to `docs/results/<base>.md`, with one `## <app> <release>-r<N>` section per tested application. The download page links it and says "not tested" otherwise.

A base needs a real build and test on an Apple Silicon Mac: see [Release](docs/release.md). Say in the pull request which UTM and macOS versions you used.

## Keep out of the repository

- VM bundles, archives, models and logs.
- Keys, tokens, passwords and real `.env` files.
- Host names, user names, home-folder paths and other details of your machine.
- macOS images and installers.
