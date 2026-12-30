# Build a Linux base

Build the Ubuntu or the Debian base on your own Mac from the published recipe, with the installed `utm-cli`. No account, no key and no checkout of any repository is needed.

You need an Apple Silicon Mac, stock UTM 5.0.9 or later in `/Applications`, [utm-cli](https://github.com/romancone/utm-cli#install) 0.5.0 or later, `qemu-img` (for example `brew install qemu`) and about 4 GB of free disk space. The first run asks to let the terminal control UTM.

| Base | Source image | Checked against |
| --- | --- | --- |
| `ubuntu-26.04-arm64-r1` | Canonical's Ubuntu 26.04 ARM64 cloud image, by its serial | SHA-256 |
| `debian-13-arm64-r1` | Debian's generic ARM64 cloud image of Debian 13, by its full build identifier | SHA-512 |

Both bases hold Docker Engine, Compose, OpenSSH, common tools, Vulkan through the virtual GPU, and JupyterLab, which is off until you enable it. The Debian base runs the ARM64 kernel from `trixie-backports`; the build restarts the machine and checks that it runs that kernel.

## 1. Build from the catalog

The [catalog](https://romancone.github.io/utm-recipes/) writes this command for each base under Build yourself, with the exact catalog commit:

```bash
utm-cli build --base ubuntu-26.04-arm64-r1 --catalog-commit <commit> --output ~/utm-bases/ubuntu-26.04-arm64-r1
```

For Debian, name `debian-13-arm64-r1` instead. `utm-cli` reads the base's record in [`base-image/ubuntu/sources`](../base-image/ubuntu/sources) or [`base-image/debian/sources`](../base-image/debian/sources) and its `cloud-init.yaml` from that commit. It needs no release tag, so it works before a release exists.

The build downloads the source image once and requires its digest to equal the pinned one before anything boots. It takes a few minutes. The output folder then holds:

| File | Content |
| --- | --- |
| `<tag>.utm` | The sealed bundle, read-only. |
| `<tag>-utm.zip` | The archive that UTM imports. |
| `<tag>.build.json` | The full report of this build. It stays on your Mac. |
| `<tag>.manifest.json` | The public manifest with its ten values. Written only when the build ran from recorded, clean commits. |

`<tag>` is the name of the base, for example `debian-13-arm64-r1`.

## 2. Or build from explicit values

The same build without a catalog. Download the base's `cloud-init.yaml` and give every value yourself:

```bash
utm-cli build ubuntu \
  --source-url https://cloud-images.ubuntu.com/releases/resolute/release-20261212/ubuntu-26.04-server-cloudimg-arm64.img \
  --build 20261212 --sha256 <SHA-256 from base-image/ubuntu/sources> \
  --input cloud-init.yaml --revision r1 --output ~/utm-bases/ubuntu-26.04-arm64-r1
```

```bash
utm-cli build debian \
  --source-url https://cloud.debian.org/images/cloud/trixie/20261217-2695/debian-13-generic-arm64-20261217-2695.qcow2 \
  --build 20261217-2695 --sha512 <SHA-512 from base-image/debian/sources> \
  --input cloud-init.yaml --revision r1 --output ~/utm-bases/debian-13-arm64-r1
```

Ubuntu takes `--sha256` and Debian takes `--sha512`, as their publishers list them. The `sources` files are the place to read the values from; this page is not.

## 3. Check the build

```bash
cd ~/utm-bases/debian-13-arm64-r1
utm-cli verify linux --archive debian-13-arm64-r1-utm.zip --manifest debian-13-arm64-r1.manifest.json --sealed debian-13-arm64-r1.utm
```

It checks the archive before extraction, keeps one template that never starts, and tests clones of it with fresh identities and first-boot data, one after another. Add `--base debian-13-arm64-r1 --catalog-commit <commit>` to compare the manifest with the catalog's pins as well.

## 4. Make a VM from your build

Name the bundle of your build as the base:

```bash
utm-cli create my-vm --base ~/utm-bases/debian-13-arm64-r1/debian-13-arm64-r1.utm
utm-cli start my-vm
utm-cli ssh my-vm
```

Add `--app <app>/<revision> --catalog-commit <commit>` for an application; the page of each application revision writes that command. A new VM's account is `vmuser`, an administrator, reached with the VM's own key.

To use the build by hand with stock UTM instead, do not import the `.utm` bundle: it is sealed read-only as the record of the build, and UTM could neither clone nor delete a VM imported from it. Unpack the ZIP into a new folder and import the copy:

```bash
mkdir ~/my-import
unzip ~/utm-bases/debian-13-arm64-r1/debian-13-arm64-r1-utm.zip -d ~/my-import
open ~/my-import/debian-13-arm64-r1.utm
```

Then continue with [the walkthrough](walkthrough.md#1-import-the-image-and-keep-it-as-a-template).

## Good to know

- **Your digest differs.** Your ZIP has another SHA-256 than a published one. The source image is pinned, but packages are installed from the distribution's archive on the day of the build, and UTM gives each VM new identifiers. `<tag>.build.json` lists the installed versions, so you can compare two builds.
- **An earlier recipe.** The installed `utm-cli` builds an earlier recipe when it supports everything that recipe needs. It checks that before the build starts and says what is missing otherwise. `--check-inputs` runs only that check.
- **A build with exact provenance.** `utm-cli version` prints the commit the program was built from, and every build records it. To build `utm-cli` itself from a checkout so that this record is exact, keep the build folder outside the checkout: `swift build -c release --scratch-path <folder outside the checkout> --manifest-cache none`.
