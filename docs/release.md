# Release a base image

A release publishes one VM archive for one base revision. The archive is built and tested on an Apple Silicon Mac by a person logged in to it. GitHub Actions repeats the portable checks and can do the last step, but nothing here depends on it.

Do not register the build Mac as a self-hosted runner: this repository is public, and a pull request could then run code on it. Build only reviewed commits.

**Each of these needs the maintainer's explicit approval: push, merge, tag, upload, publish.** Never move a release tag, and never replace an asset. Changed bytes get a new revision.

```bash
TAG=ubuntu-26.04-arm64-r1
OUT=~/utm-data/images/$TAG-release
```

## 1. Build from clean checkouts

Clone this repository and the pinned builder into new folders and build as in [Build the image](build.md), with `--output "$OUT"`. Build from the commit with the reviewed recipe. The manifest records that commit; it must stay in the history, so merge with a merge commit, not a squash or rebase.

Run the builder's offline tests first: `utm-cli/Tests/builder/run`.

## 2. Verify

Identity of two clones of an unbooted template, with the pinned verifier unchanged:

```bash
utm-cli/builder/ubuntu/verify --clone \
  --archive "$OUT/$TAG-utm.zip" --manifest "$OUT/$TAG.manifest.json" --sealed "$OUT/$TAG.utm"
```

This does not run Compose or inference. For those, follow [the walkthrough](walkthrough.md) on one more fresh clone, with the recipe from this checkout. Save the log and check it on the Mac:

```bash
python3 docs/catalog/catalog.py gpu llama.log
```

It passes only if llama.cpp uses `Virtio-GPU Venus` and every layer is offloaded. A useful answer is required too.

## 3. Record

1. In `docs/catalog/records.json`, add the artifact digests from the manifest, the runtime and the result, and write the evidence to `docs/results/<tag>.md`.
2. Update the links and SHA-256 in `README.md` and `docs/index.html`.
3. Run `catalog.py generate` and commit.
4. Put the four assets in one new folder and check them against the commit that will be tagged, in a clean checkout:

```bash
mkdir "$OUT/assets"
cp "$OUT/$TAG-utm.zip" "$OUT/$TAG.manifest.json" "$OUT/SHA256SUMS" docs/catalog/catalog.json "$OUT/assets/"
python3 docs/catalog/test_catalog.py
python3 docs/catalog/catalog.py release --tag "$TAG" --dir "$OUT/assets" --planned
```

## 4. Tag and publish

After approval and merge, in a clean checkout of the merge commit. `gh auth status` must show the account that owns the release.

```bash
git tag "$TAG" && git push origin "refs/tags/$TAG"
python3 docs/catalog/catalog.py release --tag "$TAG" --dir "$OUT/assets"
gh release create "$TAG" --repo romancone/utm-recipes --verify-tag --draft --title "$TAG" \
  --notes "Ubuntu 26.04 ARM64 r1 for stock UTM. Start with the README." "$OUT/assets/"*
```

A draft is not public. Download it again, compare it with the local digests, and then publish:

```bash
gh release download "$TAG" --repo romancone/utm-recipes --dir "$OUT/downloaded"
python3 docs/catalog/catalog.py release --tag "$TAG" --dir "$OUT/downloaded"
gh release edit "$TAG" --repo romancone/utm-recipes --draft=false
```

Instead of the last block, the maintainer can run the `publish` workflow by hand with the tag. It does the same three steps, in the `release` environment. Set that environment up first, with the maintainer as required reviewer: GitHub creates a missing environment without any protection.

## 5. Check the public release

Signed out of GitHub, on the Mac that built the image, test Download, Open in UTM and Build yourself from the [README](../README.md). Use only published files, one VM at a time.

## Withdraw a release

Set the state of the base to `withdrawn` in `records.json`, remove its links from `README.md` and `docs/index.html`, generate and commit. Its channels are cleared or move on, and it can no longer be selected. Keep the tag and assets, and say in the release notes that it is withdrawn and why. Publish the fix as a new revision.
