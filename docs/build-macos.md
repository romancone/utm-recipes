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

Applications are in [`apps/macos`](../apps/macos). Each is a `mise.toml` and an `.env.example`; you bring the model. The API listens on the VM's loopback address only and has no authentication.

Copy the recipe and your model into the VM. `copy list` shows the VM's address in its last column; the VM's key is in `~/utm-data/instances/my-mac`:

```bash
vm=$(utm-cli/.build/release/utm-cli copy list | awk -F'\t' '$1 == "my-mac" {print $5}')
to_vm() { scp -r -i ~/utm-data/instances/my-mac/key -o IdentitiesOnly=yes -o UserKnownHostsFile=~/utm-data/instances/my-mac/known_hosts "$@"; }
utm-cli/.build/release/utm-cli copy ssh my-mac 'mkdir -p ~/models'
to_vm utm-recipes/apps/macos/llama.cpp/b13526-r1 "vmuser@${vm}:llama.cpp"
to_vm ~/Downloads/model.gguf "vmuser@${vm}:models/"
```

In the VM (`utm-cli copy ssh my-mac`), write your settings and select the application:

```bash
cp ~/llama.cpp/.env.example ~/llama.cpp.env
nano ~/llama.cpp.env        # set MODEL_PATH; change only the lines you need
utm-app-select ~/llama.cpp --env-file ~/llama.cpp.env
tail -f ~/Library/Logs/utm-base-app.log
```

`utm-app-select` installs the pinned application, starts it and starts it again at every login of the VM. To change a setting, edit that line of your file and run `utm-app-select` again; the other values stay as they are. Then, in the VM:

```bash
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"What is the capital of France?"}],"max_tokens":40}'
```

| Application | Model | Notes |
| --- | --- | --- |
| [llama.cpp b13526-r1](../apps/macos/llama.cpp/b13526-r1) | `MODEL_PATH` is a GGUF file in the VM | Runs through the base's Metal capability shim. The log says `utm-metal-shim: on for …llama-server` once the shim is active; if the shim is missing or its probe fails the launcher says so and the server does not start. Nothing falls back to another mode. `METAL_SHIM=off` selects stock Metal for diagnostics. `LOG_VERBOSITY=4` logs the GPU device and the layers it runs |
| [mlx-lm 0.32.2-r1](../apps/macos/mlx-lm/0.32.2-r1) | `MODEL_PATH` is an MLX model folder in the VM | Runs on stock Metal; it does not need the shim. `METAL_SHIM=on` runs it through the shim all the same. The first selection downloads Python and the packages from PyPI |

Only one application runs in a VM at a time. What was tested, and with which versions, is in [the results](results/macos-27-arm64-r1.md).
