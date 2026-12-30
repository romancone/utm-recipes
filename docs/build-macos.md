# Build the macOS base

Build the macOS 27 ARM64 base on your own Mac from Apple's restore image, with the installed `utm-cli`, make a working VM from it, and optionally run an application in it. No account, no key and no checkout of any repository is needed.

There is no download of this VM and no Open in UTM link: Apple's licence does not allow a macOS image to be passed on. Keep the restore image and every VM you build on your Mac.

You need an Apple Silicon Mac with macOS 27, stock UTM 5.0.9 or later in `/Applications`, [utm-cli](https://github.com/romancone/utm-cli#install) 0.5.0 or later and about 65 GB of free disk space. The first run asks to let the terminal control UTM.

## 1. Build from the catalog

The [catalog](https://romancone.github.io/utm-recipes/) writes this command under Build yourself, with the exact catalog commit:

```bash
utm-cli build --base macos-27-arm64-r1 --catalog-commit <commit> --output ~/utm-bases/macos-27-arm64-r1
```

`utm-cli` reads Apple's restore image, its build and its SHA-256 from [`base-image/macos/sources`](../base-image/macos/sources), and what it adds to macOS from [`build.toml`](../base-image/macos/27/r1/build.toml): mise, uv, the source of the Metal capability shim, and the versions of JupyterLab and its Python. JupyterLab is installed and left off.

The builder downloads the restore image from Apple (26 GB, once) and refuses it unless its SHA-256 is the pinned one. It also compares the image with Apple's restore catalog. That catalog lists only Apple's newest build: once this build is no longer listed, add `--no-publisher-check`.

**The step at the build machine.** About five minutes in, the build needs Screen Sharing switched on in the build machine's System Settings, so that every VM you make later can show its screen without anyone at its console. Choose one:

| Option | What happens |
| --- | --- |
| none | The build pauses and prints the steps. You do them in the build machine's window. |
| `--automate-consent` | Your authorization for `utm-cli` to do that step for you through UTM's own input commands. It stops when it is not sure of what it sees, and the step is then yours as without the option. |
| `--no-screen-sharing` | The step is left out. The base then has no Screen Sharing permission. |

The build seals the image with Screen Sharing off and writes `macos-27-arm64-r1.utm` and `macos-27-arm64-r1.manifest.json` to the output folder. Both stay on your Mac. Never import that bundle into UTM.

## 2. Or build from explicit values

The same build without a catalog. Download `build.toml` and give every value yourself:

```bash
utm-cli build macos \
  --source-url <url from base-image/macos/sources> --build 26C62 --sha256 <SHA-256 from base-image/macos/sources> \
  --input build.toml --revision r1 --output ~/utm-bases/macos-27-arm64-r1
```

## 3. Check the build

```bash
utm-cli verify macos --base ~/utm-bases/macos-27-arm64-r1/macos-27-arm64-r1.utm
```

## 4. Make a VM and start it

```bash
utm-cli create my-mac --base ~/utm-bases/macos-27-arm64-r1/macos-27-arm64-r1.utm
utm-cli start my-mac
utm-cli ssh my-mac
```

Each VM is a clone with its own identity, SSH key and password. It needs no application: it has the macOS desktop, key-only SSH, `mise`, `uv`, the Metal capability shim and JupyterLab, off. `vmuser` is its administrator; `utm-cli copy credential my-mac` prints its password. `utm-cli copy screen my-mac` switches Screen Sharing on over SSH and opens it, `utm-cli copy screen my-mac --off` switches it off, and `utm-cli stop my-mac` and `utm-cli remove my-mac` stop and delete the VM.

## 5. Optional: an application

Each application has its own guide with the model, the settings, how to connect and how to check that the GPU is used:

- [llama.cpp on macOS](../apps/macos/llama.cpp/README.md)
- [MLX LM on macOS](../apps/macos/mlx-lm/README.md)

Add `--app <app>/<revision> --catalog-commit <commit>` to `utm-cli create`; the page of each application revision in the [catalog](https://romancone.github.io/utm-recipes/) writes the command. JupyterLab and notebooks are in [the workspace guide](workspace.md).

Only one application runs in a VM at a time. What was tested, and with which versions, is in [the results](results/macos-27-arm64-r1.md).
