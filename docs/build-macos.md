# Build the macOS image

Build the macOS 27 ARM64 base on your own Mac from Apple's restore image, make a working VM from it, and optionally run an application in it. No account or key is needed.

There is no download of this VM and no Open in UTM link: Apple's licence does not allow a macOS image to be passed on. Keep the restore image and every VM you build on your Mac.

You need an Apple Silicon Mac with macOS 27, stock UTM 5.0.9 or later in `/Applications`, the Command Line Tools (`xcode-select --install`), about 65 GB of free disk space and one minute at the Mac during the build. The [builder's guide](https://github.com/romancone/utm-cli/blob/52786ea08f57c7ccd033ceca11d1064a44101781/docs/macos-image-builder.md) describes every step and option. The first run asks to let the terminal control UTM.

## 1. Get the recipe and the builder

```bash
git clone https://github.com/romancone/utm-recipes.git
git clone https://github.com/romancone/utm-cli.git
```

Then check out the recipe. The [download page](https://romancone.github.io/utm-recipes/) gives the command with the exact commit under Build yourself, for example `git -C utm-recipes checkout --detach <commit>`. Without it you build the recipe as it is on `main`.

[`base-image/macos/sources`](../base-image/macos/sources) names Apple's restore image and the builder commit that this base was tested with. Read them, check out that builder and build it:

```bash
pin() { awk -F'"' -v key="$1" '/^\[/ {on = ($0 == "[27-arm64-r1]")} on && $1 == key " = " {print $2}' utm-recipes/base-image/macos/sources; }
git -C utm-cli checkout --detach "$(pin builder_commit)"
(cd utm-cli && swift build -c release)
```

## 2. Build the base

```bash
utm-cli/.build/release/utm-cli build macos \
  --restore-url "$(pin url)" --build "$(pin build)" --sha256 "$(pin sha256)" \
  --config utm-recipes/base-image/macos/27/r1/build.toml \
  --no-publisher-check \
  --revision r1 --output ~/utm-data/images/macos-27-arm64/r1
```

The builder downloads the restore image from Apple (26 GB, once) and refuses it unless its SHA-256 is the pinned one. `--no-publisher-check` is needed because Apple's restore catalog lists only its newest build; leave it out while the catalog still lists this build and the builder also compares the image with the catalog. [`build.toml`](../base-image/macos/27/r1/build.toml) pins what the builder adds to macOS: mise, uv and the source of the Metal capability shim. The builder reads nothing else from this repository.

About five minutes in, the build pauses once and asks you to switch Screen Sharing on in the build machine's window, so that every VM you make later can show its screen without anyone at its console. The builder prints the steps. Then it seals the image and writes `macos-27-arm64-r1.utm` and a manifest to the output folder. Never import that bundle into UTM.

## 3. Make a VM and start it

```bash
utm-cli/.build/release/utm-cli copy create ~/utm-data/images/macos-27-arm64/r1/macos-27-arm64-r1.utm my-mac
utm-cli/.build/release/utm-cli copy start my-mac
utm-cli/.build/release/utm-cli copy ssh my-mac
```

Each VM is a clone with its own identity, SSH key and password. It needs no application: it has the macOS desktop, key-only SSH, `mise`, `uv` and the Metal capability shim. `vmuser` is its administrator; `copy credential my-mac` prints its password. `copy screen my-mac` switches Screen Sharing on over SSH and opens it, `copy screen my-mac --off` switches it off, and `copy stop my-mac` and `copy remove my-mac` stop and delete the VM.

## 4. Optional: an application

Each application has its own guide with the model, the settings, how to connect and how to check that the GPU is used:

- [llama.cpp on macOS](../apps/macos/llama.cpp/README.md)
- [MLX LM on macOS](../apps/macos/mlx-lm/README.md)

With utm-cli, `create --app` and `start` set the application up; the [catalog](https://romancone.github.io/utm-recipes/) writes the command.

Only one application runs in a VM at a time. What was tested, and with which versions, is in [the results](results/macos-27-arm64-r1.md).
