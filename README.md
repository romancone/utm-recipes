# utm-recipes

Ready-to-run virtual machines for [UTM](https://mac.getutm.app/) on Apple Silicon, with the recipes to rebuild them. The GPU of the Mac works inside the VM through Vulkan.

You need an Apple Silicon Mac and stock UTM 5.0.9 or later. Nothing else from this project has to be installed.

## Ubuntu 26.04 ARM64 r1

A plain Ubuntu server VM with Vulkan, Docker, Compose and SSH: 4 cores, 6 GB of memory, a disk that grows to 24 GB. It contains no user, password or key; you add your own at first boot.

| | |
| --- | --- |
| **Download** | [ubuntu-26.04-arm64-r1-utm.zip](https://github.com/romancone/utm-recipes/releases/download/ubuntu-26.04-arm64-r1/ubuntu-26.04-arm64-r1-utm.zip) (1.1 GB) |
| **Open in UTM** | [Open the download page](https://romancone.github.io/utm-recipes/) and press the button. UTM downloads and imports the VM. |
| **Build yourself** | [Build the image](docs/build.md) from this repository and the pinned [builder](https://github.com/romancone/utm-cli/commit/9deaa09e2c82a221be0b210ec52f213fb94d3c95). |
| **SHA-256** | `4768740fac0a1705cf02c6ce472f44e1d9f003c78ca47c1050c439c803ce6747` |

Then follow [the walkthrough](docs/walkthrough.md): keep the imported VM as a template, clone it, add your first-boot data and connect. **Do not start the imported VM itself.**

## Applications

Optional, and added to a running VM.

| Application | Runs on | Files | You bring |
| --- | --- | --- | --- |
| llama.cpp b13499, r1 | Ubuntu 26.04 ARM64 r1, on Vulkan | [compose.yaml, .env.example](apps/ubuntu/llama.cpp/b13499-r1) | A GGUF model |

[Set it up](docs/walkthrough.md#5-optional-llamacpp) in the VM. What was tested, and with which versions, is in [the results](docs/results/ubuntu-26.04-arm64-r1.md).

## For tools and contributors

- [catalog.json](docs/catalog/catalog.json) lists every version with its pins and digests; [the catalog contract](docs/catalog.md) explains it.
- [Contributing](CONTRIBUTING.md) and [releasing](docs/release.md).

## License

Recipes: [Apache License 2.0](LICENSE). Ubuntu, the packages in the VM image, llama.cpp, UTM and your models have their own licenses. This project is not affiliated with Canonical or UTM.
