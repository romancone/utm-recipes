# Contributing

Contributions are accepted under the [Apache-2.0 license](LICENSE).

## Checks

Run them before you open a pull request. They need Python 3.11 or later, git, Docker Compose and `sh`; no Docker daemon, virtual machine, Mac or secret. One test also runs the script of an application page with `node` and is skipped without it.

```bash
python3 catalog/test_catalog.py
python3 catalog/catalog.py check --against origin/main
```

`check` validates the source pins, the base and application folders, the recipes and the test records. `--against` adds [revision integrity](#revision-integrity) against the branch your commits are going into.

`cloud-init schema --config-file <file>` checks a cloud-init document on any Linux system with cloud-init. The same checks run on Ubuntu for every pull request; there is no other CI. `python3 catalog/catalog.py site <new folder>` writes the catalog pages, which are generated on every run and never committed.

## Revision integrity

There are two phases. [`catalog/freeze.toml`](catalog/freeze.toml) says which one applies: `frozen = false` or `frozen = true`. It is the only switch; the workflow reads nothing else.

**Before the first official release: `frozen = false`.** Every base and application recipe, revision and source record is a draft. It may be edited, replaced, renamed or removed without a new revision number. Merging into `main` or publishing a development release freezes nothing. `check --against` then only confirms that the branch exists and says that nothing is frozen.

**From the first official release on: `frozen = true`.** The maintainer sets it once, in the commit of that release. From then on, what exists on the target branch may not change:

- Never edit a frozen revision. Copy it to the next `r<N>`, or to a new release folder, and change the copy. This applies to urgent fixes, pins, locks and example values too.
- Adding a file inside a frozen revision is a change, hidden and nested files included. So is deleting or renaming a file or the revision itself.
- An existing record in a `sources` file keeps its key and every value. New records with new keys are welcome.
- A new revision may still change during review. It is frozen once it is on the target branch.
- The application guides, `apps/<platform>/<app>/README.md`, are never frozen. Neither are documentation, results and the page generator.

The freeze holds when the file says so in your commits or on the target branch, so a change cannot lift it for itself.

In both phases every other check is the same: source pins, base and application folders, recipes, release manifests and digests, and which bases an application can run on.

## Add or change a recipe

A recipe is identified by its path and its pins; there is no other index.

- **Source record.** Each guest has one TOML file, `base-image/<os>/sources`, without an extension. One table per base, with the key in quotes so that a dotted release stays one key: `["<release>-arm64-r<N>"]`. It holds exactly `build`, `url` and one digest of the publisher's image: `sha256` for Ubuntu and macOS, `sha512` for Debian. No builder pin and no other key.
- **New Ubuntu serial.** A daily check opens an issue when Canonical publishes one. Add a record with the serial as `build` and a new revision folder. Take the URL and SHA-256 from Canonical.
- **Debian.** `build` is the full build identifier of Debian's `generic` ARM64 cloud image, suffix included, for example `20261217-2695`. Take the URL and the SHA-512 from Debian's `SHA512SUMS`.
- **Linux base.** `base-image/ubuntu/<release>/r<N>/cloud-init.yaml` or `base-image/debian/<release>/r<N>/cloud-init.yaml`, and nothing else in that folder: only what every VM shares, that is GPU support, containers, SSH, utilities and the workspace. No users, keys, host names or application settings.
- **macOS base.** `base-image/macos/<release>/r<N>/build.toml` and nothing else in that folder: the pins of mise, uv and the Metal capability shim and the versions of the workspace, as the builder reads them. The restore image is named in `sources` and never in `build.toml`.
- **Linux application.** `apps/linux/<app>/<upstream release>-r<N>/` with `compose.yaml` and an optional `.env.example`. Ubuntu and Debian share it, so it must not depend on one distribution. Use the upstream image unmodified and pin it by digest. Publish ports on `127.0.0.1` only. No scripts, wrappers or application cloud-init.
- **Interfaces and their checks.** `.env.example` declares each address for clients as `UTM_VAR_<NAME>=[scheme://]{PORT_VARIABLE}/path`. An HTTP or HTTPS interface whose own address does not answer a plain request with success, such as the base address of an API, gets one check beside it: `UTM_CHECK_<NAME>=/path`, for example `UTM_CHECK_API=/models` beside `UTM_VAR_API=http://{PORT}/v1`. utm-cli 0.7.0 or later asks that path under the interface's address with a plain GET and calls the interface verified on a 2xx answer. A check is a path that starts with one `/`: no address, host or port of its own, no script, header or token, and never a request that runs a model. Both kinds of line are metadata: they are no settings, and the command a page writes never carries them. utm-cli leaves them out of the environment it hands to the application: `UTM_VAR_*` always, `UTM_CHECK_*` from 0.7.0 on. An earlier utm-cli, and a recipe run by hand with a copy of `.env.example`, pass a `UTM_CHECK_*` line on as a variable that nothing reads.
- **macOS application.** `apps/macos/<app>/<upstream release>-r<N>/` with `mise.toml`, an optional `.env.example` (required for llama.cpp) and, only where the dependencies cannot be fixed otherwise, one `uv.lock`. A `mise.toml` that points to `.env.example` must come with one. Pin the upstream release of the folder name exactly, with a SHA-256 for a downloaded binary. The `install` and `start` tasks compile nothing and download no model.
  - **A server** (llama.cpp, mlx-lm): `start` listens on `127.0.0.1` only and says which Metal mode it runs in. A recipe that serves a model of the user's requires `MODEL_PATH`; a ready-to-use revision names the model the application fetches itself, and `MODEL_PATH` replaces it.
  - **An environment** (PyTorch): no model, no listener and no `.env.example` interface. `install` creates the environment and registers its notebook kernel. `start` checks the environment, prints what it found and exits with status 0; nothing is left running. That clean exit is the completed start: `utm-cli status` reports it as passed when autostart is on, from utm-cli 0.6.0; utm-cli 0.5.0 reports such an application as not running. The catalog therefore names 0.6.0 as the minimum on an environment's page and in its `parameters.json`. A package taken from an address is a wheel of that package at an `https` address with its SHA-256, and packages need `UV_EXCLUDE_NEWER` or a `uv.lock`.
- **Three files** is the limit for any application revision, hidden and nested ones included. The guide next to the revisions is not one of them.
- **Workspace.** JupyterLab belongs to the base. An application recipe does not install or declare it. Say in the application guide whether notebooks can run in the application's environment and what a kernel needs; [the workspace guide](docs/workspace.md) has the shared steps.
- **Test evidence.** Write what was tested, with the exact versions, to `docs/results/<base>.md`, with one `## <app> <release>-r<N>` section per tested application, and add one record to `docs/results/tested.toml` with the exact inputs of the run. Its `backend` is the GPU path the application ran on: `vulkan-venus` on Linux; on macOS `metal-shim` when it was started through the capability shim and `metal` for stock Metal, PyTorch's MPS included. Never record a run on stock Metal as `metal-shim`. For a build that is published as a download the record also names its `archive_sha256` and `builder_commit`: a record of the inputs alone does not make a published archive tested. Test Ubuntu and Debian each on its own: the shared path of a Linux application shows nothing about a base it did not run on. The catalog marks a combination as tested only while a record names exactly its current files and pins; otherwise it shows a warning. Never copy a record to another base or another revision.

A base needs a real build and test on an Apple Silicon Mac: see [Build a Linux base](docs/build.md), [Build the macOS base](docs/build-macos.md) and, for a published Linux archive, [Release](docs/release.md). A macOS base is never released as a file. Say in the pull request which UTM and macOS versions you used.

## Keep out of the repository

- VM bundles, archives, models and logs.
- Keys, tokens, passwords and real `.env` files.
- Host names, user names, home-folder paths and other details of your machine.
- macOS images and installers.
