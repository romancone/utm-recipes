# utm-recipes

Ready-to-run virtual machines for [UTM](https://mac.getutm.app/) on Apple Silicon, with the recipes to rebuild them. The GPU of the Mac works inside the VM: through Vulkan in Ubuntu, through Metal in macOS.

You need an Apple Silicon Mac and stock UTM 5.0.9 or later. Nothing else from this project has to be installed; [utm-cli](https://github.com/romancone/utm-cli#install) is optional and does the steps for you.

## Ubuntu 26.04 ARM64 r1

A plain Ubuntu server VM with Vulkan, Docker, Compose and SSH: 4 cores, 6 GB of memory, a disk that grows to 24 GB. It contains no user, password or key; you add your own at first boot.

| | |
| --- | --- |
| **Download** or **Open in UTM** | On the [download page](https://romancone.github.io/utm-recipes/), with the SHA-256 and the exact versions. It offers them only while a published release matches this recipe. |
| **Build yourself** | [Build the image](docs/build.md) from this repository and the pinned builder. |

Then follow [the walkthrough](docs/walkthrough.md): keep the imported VM as a template, clone it, add your first-boot data and connect. **Do not start the imported VM itself.**

## macOS 27 ARM64 r1

A macOS VM with its desktop, key-only SSH, mise, uv and Metal: 4 cores, 6 GB of memory, a 64 GB disk. You build it on your own Mac from Apple's restore image; it is not offered as a download, because Apple's licence does not allow a macOS image to be passed on.

| | |
| --- | --- |
| **Build yourself** | [Build the macOS image](docs/build-macos.md) from this repository and the pinned builder, then make VMs from it. |

## Applications

Optional. Each runs an inference server on the GPU and is reached from the Mac over SSH forwarding.

| Application | Runs on | Guide | Ready-to-use revision | Revision for your own model file |
| --- | --- | --- | --- | --- |
| llama.cpp b13499 | Ubuntu 26.04 ARM64 r1, on Vulkan | [llama.cpp on Ubuntu](apps/ubuntu/llama.cpp/README.md) | [r2](apps/ubuntu/llama.cpp/b13499-r2) | [r1](apps/ubuntu/llama.cpp/b13499-r1) |
| llama.cpp b13526 | macOS 27 ARM64 r1, on Metal | [llama.cpp on macOS](apps/macos/llama.cpp/README.md) | [r2](apps/macos/llama.cpp/b13526-r2) | [r1](apps/macos/llama.cpp/b13526-r1) |
| MLX LM 0.32.2 | macOS 27 ARM64 r1, on Metal | [MLX LM on macOS](apps/macos/mlx-lm/README.md) | [r2](apps/macos/mlx-lm/0.32.2-r2) | [r1](apps/macos/mlx-lm/0.32.2-r1) |

A ready-to-use revision starts with its defaults: the application downloads a small public model in the VM on first start. The [catalog](https://romancone.github.io/utm-recipes/) lists every revision; a revision's page shows the whole recipe, lets you change its settings and writes the [utm-cli](https://github.com/romancone/utm-cli#install) command that creates the VM. The same page links `parameters.json`, the revision's public inputs for programs.

What was tested, and with which versions, is in the results for [Ubuntu](docs/results/ubuntu-26.04-arm64-r1.md) and [macOS](docs/results/macos-27-arm64-r1.md).

## For contributors

[Contributing](CONTRIBUTING.md) and [releasing](docs/release.md).

## License

Recipes: [Apache License 2.0](LICENSE). Ubuntu, macOS, the packages in the VM image, llama.cpp, MLX LM, UTM and your models have their own licenses. This project is not affiliated with Canonical, Apple or UTM.
