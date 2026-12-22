# Build the image

Rebuild the base image on your own Mac from the published recipe. No account or key is needed.

You need an Apple Silicon Mac, stock UTM 5.0.9 or later in `/Applications`, `qemu-img` (for example `brew install qemu`) and about 4 GB of free disk space. The [builder's guide](https://github.com/romancone/utm-cli/blob/9deaa09e2c82a221be0b210ec52f213fb94d3c95/docs/ubuntu-image-builder.md) describes every step and option. The first run asks to let the terminal control UTM.

```bash
git clone https://github.com/romancone/utm-recipes.git
git clone https://github.com/romancone/utm-cli.git
git -C utm-cli checkout --detach 9deaa09e2c82a221be0b210ec52f213fb94d3c95
```

Then check out the recipe. The [download page](https://romancone.github.io/utm-recipes/) gives the command with the exact commit under Build yourself, for example `git -C utm-recipes checkout --detach <commit>`. It needs no release tag, so it works before a release exists. Without it you build the recipe as it is on `main`.

Check the builder. The command must print `b9b6628d41687b3de37a41be527e584c14b3402e`:

```bash
git -C utm-cli rev-parse HEAD:builder
```

Build with the pins from [`base-image/ubuntu/sources`](../base-image/ubuntu/sources):

```bash
IFS='= ' read -r _ serial url sha < <(grep '^26.04-arm64-r1=' utm-recipes/base-image/ubuntu/sources)
utm-cli/builder/ubuntu/build \
  --source-url "$url" --serial "$serial" --sha256 "${sha#sha256:}" \
  --cloud-init utm-recipes/base-image/ubuntu/26.04/r1/cloud-init.yaml \
  --revision r1 --output ~/utm-data/images/my-ubuntu-26.04-arm64-r1
```

It takes a few minutes. The output folder then holds the `.utm` bundle, the ZIP, a manifest and `SHA256SUMS`. Import the bundle and continue with [the walkthrough](walkthrough.md#1-import-the-image-and-keep-it-as-a-template).

Your ZIP will have another SHA-256 than the published one. The Ubuntu source image is pinned, but packages are installed from the Ubuntu archive on the day of the build, and UTM gives each VM new identifiers. The manifest lists every installed version, so you can compare two builds.
