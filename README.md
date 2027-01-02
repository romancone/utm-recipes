# utm-recipes

Ready-to-run virtual machines for [UTM](https://mac.getutm.app/) on Apple Silicon, with the recipes to rebuild them. The GPU of the Mac works inside the VM: through Vulkan in Ubuntu and Debian, through Metal in macOS.

You need an Apple Silicon Mac and stock UTM 5.0.9 or later. [utm-cli](https://github.com/romancone/utm-cli#install) builds the bases and does the steps for you; a downloaded Debian image also runs by hand with nothing from this project installed.

## Start with a working application

A chat model on the GPU of your Mac, in a Debian VM, in three commands. Install [utm-cli](https://github.com/romancone/utm-cli#install) and `qemu-img` (for example `brew install qemu`) first.

```sh
utm-cli build --base debian-13-arm64-r1 --output ~/utm-bases/debian-13-arm64-r1
utm-cli create llama --base ~/utm-bases/debian-13-arm64-r1/debian-13-arm64-r1.utm --app llama.cpp/b13499-r2
utm-cli start llama
```

The first command builds the base once, in a few minutes, from Debian's own cloud image. The second makes a VM from it. The third starts it: llama.cpp downloads a small public model (1.3 GB) inside the VM, and `start` prints the address of its API on your Mac. Ask it something:

```sh
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages":[{"role":"user","content":"What is the capital of France? One word."}],"max_tokens":800}'
```

Use the address that `start` printed if it is not port 8080. The answer is JSON with the text in `choices[0].message.content`; `http://127.0.0.1:8080/` is a chat page in the browser. `utm-cli stop llama` stops the VM and `utm-cli remove llama` deletes it with its disk. The [catalog](https://romancone.github.io/utm-recipes/) writes these commands for every application and base, with your settings.

## Ubuntu 26.04 ARM64 r1 and Debian 13 ARM64 r1

Plain Linux server VMs with Vulkan, Docker, Compose, SSH and JupyterLab, which is off until you enable it: 4 cores, 6 GB of memory, a disk that grows to 24 GB. An image contains no user, password or key; each VM gets its own at first boot.

| | |
| --- | --- |
| **Build yourself** | [Build a Linux base](docs/build.md) with the installed utm-cli: one command from the [catalog](https://romancone.github.io/utm-recipes/), no checkout of any repository. Always available. |
| **Download** or **Open in UTM** | Debian only. In the [catalog](https://romancone.github.io/utm-recipes/), with the SHA-256 and the exact versions, and only while a published release matches the Debian recipe exactly; otherwise it offers neither. Ubuntu is not offered as a download. |

With utm-cli, `utm-cli create` makes a VM from a base. By hand, follow [the walkthrough](docs/walkthrough.md): keep the imported VM as a template, clone it, add your first-boot data and connect. **Do not start the imported VM itself.**

## macOS 27 ARM64 r1

A macOS VM with its desktop, key-only SSH, mise, uv, Metal and JupyterLab, off: 4 cores, 6 GB of memory, a 64 GB disk. You build it on your own Mac from Apple's restore image; it is not offered as a download, because Apple's licence does not allow a macOS image to be passed on.

| | |
| --- | --- |
| **Build yourself** | [Build the macOS base](docs/build-macos.md) with the installed utm-cli, then make VMs from it. |

## Applications

Optional. An inference server runs on the GPU and is reached from the Mac over SSH forwarding; an environment gives you Python with a framework for your own scripts and notebooks.

| Application | Runs on | Guide | Revision |
| --- | --- | --- | --- |
| llama.cpp b13499 | Ubuntu 26.04 ARM64 r1 and Debian 13 ARM64 r1, on Vulkan | [llama.cpp on Linux](apps/linux/llama.cpp/README.md) | [r2](apps/linux/llama.cpp/b13499-r2): a default model, or your own GGUF file |
| llama.cpp b13526 | macOS 27 ARM64 r1, on Metal | [llama.cpp on macOS](apps/macos/llama.cpp/README.md) | [r2](apps/macos/llama.cpp/b13526-r2): a default model, or your own GGUF file |
| MLX LM 0.32.2 | macOS 27 ARM64 r1, on Metal | [MLX LM on macOS](apps/macos/mlx-lm/README.md) | [r2](apps/macos/mlx-lm/0.32.2-r2): a default model, or your own MLX model folder |
| PyTorch 2.16.0 | macOS 27 ARM64 r1, on Metal | [PyTorch on macOS](apps/macos/pytorch/README.md) | [r1](apps/macos/pytorch/2.16.0-r1): an environment, no model and no server |
| ComfyUI 0.50.0 | macOS 27 ARM64 r1, on Metal | [ComfyUI on macOS](apps/macos/comfyui/README.md) | [r1](apps/macos/comfyui/0.50.0-r1): image generation in the browser, Stable Diffusion 1.5 by default |
| Stable Diffusion, LocalAI 5.3.1 | Ubuntu 26.04 ARM64 r1 and Debian 13 ARM64 r1, on Vulkan | [Stable Diffusion on Linux](apps/linux/stable-diffusion/README.md) | [r1](apps/linux/stable-diffusion/5.3.1-r1): images from a prompt over an HTTP API, Stable Diffusion 1.5 by default |

A server starts with its defaults: the application downloads a small public model in the VM on first start. An environment, such as PyTorch, takes no model. The [catalog](https://romancone.github.io/utm-recipes/) lists every revision; a revision's page shows the whole recipe, lets you change its settings and writes the [utm-cli](https://github.com/romancone/utm-cli#install) command that creates the VM. The same page links `parameters.json`, the revision's public inputs for programs.

Ubuntu and Debian share the Linux applications. On a Linux application's page you choose the base; the command, the test evidence and, for Debian, the download follow your choice. Each base is tested on its own: a result for Ubuntu says nothing about Debian. An untested combination is allowed and marked with a warning.

Every VM can open JupyterLab in the browser of the Mac: see [the workspace guide](docs/workspace.md).

What was tested, and with which versions, is in the results of the r1 bases: [2027-01-02](docs/results/r1-bases-2027-01-02.md) for the recipes as they are now, with [2026-12-29](docs/results/r1-bases-2026-12-29.md) for the bases and the workspace and [2026-12-31](docs/results/r1-bases-2026-12-31.md) for Stable Diffusion. Earlier results for [Ubuntu](docs/results/ubuntu-26.04-arm64-r1.md) and [macOS](docs/results/macos-27-arm64-r1.md) describe the earlier builds they name. A base or a recipe that has changed since a run is untested until it is run again, and the catalog says so.

## For contributors

[Contributing](CONTRIBUTING.md) and [releasing](docs/release.md).

## License

Recipes: [Apache License 2.0](LICENSE). The Debian image that is offered as a download has [its own page of sources, licenses and notices](docs/sources/debian-13-arm64-r1.md); it is not an official Debian image. Ubuntu, Debian, macOS, the packages in the VM image, llama.cpp, MLX LM, PyTorch, ComfyUI, LocalAI, stable-diffusion.cpp, UTM and your models have their own licenses. This project is not affiliated with Canonical, Debian, Apple or UTM.
