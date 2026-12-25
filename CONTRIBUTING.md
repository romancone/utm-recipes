# Contributing

Contributions are accepted under the [Apache-2.0 license](LICENSE).

## Checks

Run them before you open a pull request. They need Python 3.11 or later, git, Docker Compose and `sh`; no Docker daemon, virtual machine, Mac or secret.

```bash
python3 catalog/test_catalog.py
python3 catalog/catalog.py check --against origin/main
```

`--against` compares your commits with the branch they are going into: a revision that exists there must be byte for byte the same, hidden files included, and so must every pin in a `sources` file.

`cloud-init schema --config-file <file>` checks a cloud-init document on any Linux system with cloud-init. The same checks run on Ubuntu for every pull request; there is no other CI. `python3 catalog/catalog.py site <new folder>` writes the download page, which is generated on every run and never committed.

## Add or change a recipe

A recipe is identified by its path and its pins; there is no other index.

- **Never edit an existing revision.** A revision is frozen once it is on `main`. Copy it to the next `r<N>`, or to a new release folder, and change the copy. This applies to urgent fixes, pins, locks and example values too. Adding, deleting or renaming a file inside a revision is a change. Files in a release tag are also compared with that tag. Documentation, results and the page generator are not part of a revision.
- **New Ubuntu serial.** A daily check opens an issue when Canonical publishes one. Add a line `<release>-<arch>-<revision>=<serial> <Canonical URL> sha256:<digest>` to `base-image/ubuntu/sources` and a new revision folder. Take the URL and SHA-256 from Canonical.
- **Base.** `base-image/ubuntu/<release>/r<N>/cloud-init.yaml` and nothing else: only what every VM shares, that is GPU support, containers, SSH and utilities. No users, keys, host names or application settings.
- **macOS base.** One table `[<release>-arm64-r<N>]` in `base-image/macos/sources` with `build`, `version`, `url`, `sha256` (Apple's restore image), `builder` and `builder_commit` (the exact `utm-cli` commit it was tested with), and `base-image/macos/<release>/r<N>/build.toml` and nothing else: the pins of mise, uv and the Metal capability shim, as the builder reads them. The restore image and the builder are never named in `build.toml`.
- **macOS application.** `apps/macos/<app>/<upstream release>-r<N>/` with `mise.toml`, an optional `.env.example` (required for llama.cpp) and, only where the dependencies cannot be fixed otherwise, one `uv.lock`. A `mise.toml` that points to `.env.example` must come with one. Pin the upstream release of the folder name exactly, with a SHA-256 for a downloaded binary. The `install` and `start` tasks compile nothing and download no model; `start` requires `MODEL_PATH`, listens on `127.0.0.1` and says which Metal mode it runs in.
- **Application.** `apps/ubuntu/<app>/<upstream release>-r<N>/` with `compose.yaml` and an optional `.env.example`; three files is the limit for any future kind of recipe, hidden and nested ones included. Use the upstream image unmodified and pin it by digest. Publish ports on `127.0.0.1` only. Require the model as a path; download nothing. No scripts, wrappers or application cloud-init.
- **Test evidence.** Write what was tested, with the exact versions, to `docs/results/<base>.md`, with one `## <app> <release>-r<N>` section per tested application. The download page links it and says "not tested" otherwise.

A base needs a real build and test on an Apple Silicon Mac: see [Release](docs/release.md) for Ubuntu and [Build the macOS image](docs/build-macos.md) for macOS, which is never released as a file. Say in the pull request which UTM and macOS versions you used.

## Keep out of the repository

- VM bundles, archives, models and logs.
- Keys, tokens, passwords and real `.env` files.
- Host names, user names, home-folder paths and other details of your machine.
- macOS images and installers.
