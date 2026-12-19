# Contributing

Keep a pull request to one change: a new version folder, or a tool or documentation change.

## Add or change a version

1. Never edit a released version folder. Copy it: `cp -R recipes/<app>/<guest>/<release>-r1 recipes/<app>/<guest>/<release>-r2`, then edit the copy and set `revision` in its `recipe.yaml`.
2. A new upstream release or a new guest OS line starts at `-r1`. Write `release` exactly as the upstream tag.
3. Pin every input: Git commits, download URLs with SHA-256, package sources. Use public sources only.
4. Build the image with the folder's `build.sh`. Test a copy of the package opened through UTM, with a model you supply, and include the output of `llama-verify` (or the recipe's own `verify.sh`) for two starts.
5. Link the new folder from `README.md` and `recipes/<app>/README.md`.
6. Run `python3 tools/catalog.py freeze`, `python3 tools/catalog.py build` and `sh tests/run.sh`. Commit `frozen.lock` and `catalog.json` with the folder.

Changing which version is recommended, legacy or withdrawn is an edit of `lifecycle.json` only, followed by `tools/catalog.py build`.

## Rules the checks enforce

- `recipe.yaml` has exactly the fields of the existing files, and its `id`, `guest`, `release` and `revision` match the path.
- Files of a folder recorded in `frozen.lock` are unchanged, and no recorded folder is missing.
- `catalog.json` is the output of `tools/catalog.py build`.
- Every relative link resolves and every version folder is linked from both README files.
- No private path, address, key or token anywhere in the tree. To have the check also refuse names of your own, such as a private repository or a working name, set `CATALOG_PRIVATE_NAMES` to a `|`-separated list before running it. No name is built in.

## Do not commit

VM packages, disk images, model files, keys, passwords, personal settings or anything specific to your machine or network. Recipe metadata never contains models, application settings, environment variables or start scripts: those belong to the user of an image.

## Dependencies

Upstream updates are chosen one at a time and arrive as a new version folder. Dependabot keeps the GitHub Actions used by the checks current; it cannot update pins inside shell scripts.
