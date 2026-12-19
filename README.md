# utm-recipes

Recipes that build ready-to-open virtual machines for [UTM](https://mac.getutm.app/) on Apple Silicon. Each recipe version is a folder with everything needed to rebuild one image on your own Mac: the VM settings, the guest setup, and a check that the application really uses the GPU.

This repository holds **source recipes only**. No VM image, operating-system installer or model is published here or anywhere else by this project: you build an image locally from a recipe.

The companion tool [utm-cli](https://github.com/romancone/utm-cli) builds images from this catalog, runs disposable instances of them in stock UTM, and lets people you choose reach one VM from another computer. You can use the recipes without it; the two are separate projects.

**Status.** One application, llama.cpp, on two guests. The recommended versions were built from a clean copy of this tree and checked live on one Apple Silicon Mac (Apple M4, 16 GB, macOS 27, stock UTM 5.0.9): GPU inference with every layer on the GPU, access by SSH keys only, and the optional guest desktop.

## Catalog

| Application | Guest | GPU path | Recommended version | Recipe |
| --- | --- | --- | --- | --- |
| llama.cpp | Ubuntu 26.04 arm64 | Vulkan | v1.1.1-r4 | [recipes/llama.cpp/ubuntu-26.04/v1.1.1-r4](recipes/llama.cpp/ubuntu-26.04/v1.1.1-r4/) |
| llama.cpp | macOS 27 arm64 | Metal | v1.1.1-r5 | [recipes/llama.cpp/macos-27/v1.1.1-r5](recipes/llama.cpp/macos-27/v1.1.1-r5/) · see the notice below |

> **macOS 27 · Personal, non-commercial use only in this guide.** Download the recipe and build locally on a Mac you own or control that already runs macOS. Apple’s standard limit is two additional macOS copies or instances per Mac. No macOS image is included. [Apple's software licence for macOS](https://www.apple.com/legal/sla/docs/macOSGoldenGate.pdf)

Every other version stays in the tree and keeps its classification:

| Guest | Version | Status | Recipe |
| --- | --- | --- | --- |
| Ubuntu 26.04 arm64 | v1.1.1-r3 | unverified: never built, cannot be selected | [recipes/llama.cpp/ubuntu-26.04/v1.1.1-r3](recipes/llama.cpp/ubuntu-26.04/v1.1.1-r3/) |
| Ubuntu 26.04 arm64 | v1.1.1-r2 | legacy: works, but accepts SSH keys from any attached disk | [recipes/llama.cpp/ubuntu-26.04/v1.1.1-r2](recipes/llama.cpp/ubuntu-26.04/v1.1.1-r2/) |
| Ubuntu 26.04 arm64 | v1.1.1-r1 | withdrawn | [recipes/llama.cpp/ubuntu-26.04/v1.1.1-r1](recipes/llama.cpp/ubuntu-26.04/v1.1.1-r1/) |
| macOS 27 arm64 | v1.1.1-r4 | legacy: same guest as r5, built without the Screen Sharing permission | [recipes/llama.cpp/macos-27/v1.1.1-r4](recipes/llama.cpp/macos-27/v1.1.1-r4/) |
| macOS 27 arm64 | v1.1.1-r3 | unverified: never built, cannot be selected | [recipes/llama.cpp/macos-27/v1.1.1-r3](recipes/llama.cpp/macos-27/v1.1.1-r3/) |
| macOS 27 arm64 | v1.1.1-r2 | legacy: works, but accepts SSH keys from any attached disk | [recipes/llama.cpp/macos-27/v1.1.1-r2](recipes/llama.cpp/macos-27/v1.1.1-r2/) |
| macOS 27 arm64 | v1.1.1-r1 | withdrawn | [recipes/llama.cpp/macos-27/v1.1.1-r1](recipes/llama.cpp/macos-27/v1.1.1-r1/) |

The same list for programs is [`catalog.json`](catalog.json), generated from the version folders; do not edit it. What each version changed, and why two were withdrawn, is in [recipes/llama.cpp](recipes/llama.cpp/README.md).

## Requirements

- An Apple Silicon Mac with [UTM](https://mac.getutm.app/) 5 installed. No modified UTM build.
- For a build: 60 GB of free disk space for the Ubuntu image, 90 GB for macOS, and `qemu-img` for Ubuntu (for example from Homebrew's `qemu`).
- A model file of your own in GGUF format. None is included.
- macOS asks once whether your terminal may control UTM (System Settings, Privacy & Security, Automation). Allow it.

## Quick start with utm-cli

```sh
git clone https://github.com/romancone/utm-recipes.git
export UTM_RECIPES="$PWD/utm-recipes"
MODEL="$HOME/Downloads/model.gguf"
utm-cli doctor
utm-cli recipe list
utm-cli image build llama.cpp --guest ubuntu-26.04
utm-cli instance create demo --image llama.cpp-ubuntu-26.04-v1.1.1-r4
utm-cli instance start demo
utm-cli model add demo "$MODEL"
utm-cli verify demo
```

Set `MODEL` to a GGUF model file of your own. The commands can be pasted into zsh as they are:

| Command | What it does |
| --- | --- |
| `utm-cli doctor` | says what this Mac has and lacks |
| `utm-cli recipe list` | lists this catalog with each version's status |
| `utm-cli image build` | builds the recommended version and registers the sealed image |
| `utm-cli instance create`, `start` | makes a writable copy of the image, starts it and waits until the guest is ready |
| `utm-cli model add` | copies your model into the guest and checks its digest there |
| `utm-cli verify` | one real completion: the answer, the GPU device and the layers on the GPU |

Installing `utm-cli`, remote access and the guest desktop are described in [its README](https://github.com/romancone/utm-cli#readme) and [owner guide](https://github.com/romancone/utm-cli/blob/main/docs/owner-guide.md). Its [architecture diagram](https://github.com/romancone/utm-cli/blob/main/docs/architecture.svg) shows how an image from this catalog is reached from another computer.

## Build an image without utm-cli

> **macOS 27 · Personal, non-commercial use only in this guide.** Download the recipe and build locally on a Mac you own or control that already runs macOS. Apple’s standard limit is two additional macOS copies or instances per Mac. No macOS image is included. [Apple's software licence for macOS](https://www.apple.com/legal/sla/docs/macOSGoldenGate.pdf)

Each version folder has a `build.sh` that runs on the Mac and produces the package and, beside it, a build record with the package's SHA-256 identity:

```sh
sh recipes/llama.cpp/ubuntu-26.04/v1.1.1-r4/build.sh "$HOME/utm-build/ubuntu" "$HOME/utm-images"
sh tools/manifest.sh digest "$HOME/utm-images/llama.cpp-ubuntu-26.04-v1.1.1-r4.utm"
```

The second command prints the package's digest; it must equal `package_digest` in the build record beside the package.

The Ubuntu build takes about ten minutes and needs no interaction. The macOS build installs macOS from Apple through UTM (about half an hour) and has one step for a person: switching Screen Sharing on in the build VM's window, so that copies of the image can share their desktop later. `SCREEN_SHARING_GRANT=skip` builds without it. Details: [Rebuild](recipes/llama.cpp/README.md#rebuild).

## Open an image you built

1. Make a disposable copy of the sealed `.utm` package and give yourself write permission on the copy:

   ```sh
   SEALED="$HOME/utm-images/llama.cpp-ubuntu-26.04-v1.1.1-r4.utm"
   COPY="$HOME/utm-vms/demo.utm"
   mkdir -p "$(dirname "$COPY")"
   cp -cR "$SEALED" "$COPY"
   chmod -R u+w "$COPY"
   ```

   `cp -cR` keeps the sealed package's read-only permissions, and UTM cannot start a VM it cannot write to, nor can an access seed be attached to it. `chmod -R u+w` restores the owner's write permission on the copy only. Never change the sealed package: it stays read-only so that its SHA-256 identity keeps matching the build record.
2. Open the copy in UTM (**File → Open**) and press **Play**. The guest logs in by itself and shows the first steps on screen. No password, key or model is in the image.
3. Copy a `.gguf` model into the guest's model folder; `llama-server` starts by itself. For SSH access, attach an [access seed](recipes/llama.cpp/README.md#access) with your own public key.
4. Run `llama-verify` in the guest. It reports guest readiness and workload readiness separately and fails if the model does not run on the GPU.

Details for each guest, including the first login and how to add a model: [recipes/llama.cpp](recipes/llama.cpp/README.md).

## Security assumptions

- **The person who builds and runs an image owns it completely.** They can open the VM's window, attach disks and read everything in the guest.
- **SSH is off in an image and accepts keys only.** A guest takes its owner's key from the access seed, a small read-only disk. The Ubuntu guest accepts only the drive with the designated serial number; the macOS guest cannot see such a number and accepts one small read-only disk with the seed's volume name.
- **The guest user is an administrator of the guest** (`sudo` asks for no password). Whoever has a guest shell can change the guest's firewall and read what is in it.
- **The guest firewall** lets only SSH in and refuses private and link-local addresses going out. It is inside the guest, so guest root can change it.
- **A macOS image contains a second, disabled account** that only holds the secure token macOS issued at the first login. It is hidden, has no shell and its password was random and is not kept. macOS does not allow deleting it. This is what lets the owner of a copy set a new desktop password without knowing the image's.

## Known limitations

- Checked on one Mac model and one macOS and UTM version. Other combinations are untested.
- The macOS restore image is whatever Apple offers the build Mac at that moment; it is recorded in the build record but not pinned.
- A copy of a macOS image keeps the image's hardware UUID and serial number.
- The macOS build needs UTM to load Apple's restore image catalog. If UTM reports that it failed to load, quit UTM, open it again and run the build again.
- Versions marked unverified were never built. Do not rely on them.
- Redistributing a built image is not something this project does or has cleared: macOS images may not be redistributed, and Canonical's policy for Ubuntu-based images has not been checked.

## Clean up

A build removes its own build VM from UTM. What stays is yours to delete: the work folder you named (it holds only logs after a successful build), the package and its build record in the output folder, and any copies you opened in UTM (remove them in UTM first, then delete their files).

## Layout

```text
catalog.json        generated index
lifecycle.json      recommended, legacy and withdrawn versions (the only place for these decisions)
frozen.lock         SHA-256 of every file in every released version folder
recipes/<application>/<guest>/<release>-r<revision>/
  recipe.yaml       metadata, one file per version
  build.sh          runs on the Mac: creates the VM, runs setup, exports the package
  setup.sh          runs in the guest: installs the application
  verify.sh         runs in the guest: readiness checks
tools/catalog.py    build, check, freeze, list, resolve
tools/manifest.sh   SHA-256 manifest and digest of a package
tools/access-seed.sh  makes the small disk that carries your SSH public key into a VM
tests/              offline checks and fixture entries
```

## Versions

- A released version folder never changes. To change anything, copy the folder to the next revision (`-r2`) and edit the copy. Copies are intended; nothing is shared between versions.
- `<release>` is the upstream tag as written upstream. A new upstream release or a new guest OS line starts at `-r1`.
- Every version stays on the default branch and is linked from this page and the application page. You never need Git history to find one.
- An *unverified* version is a recipe from which no image has been built and checked. It is listed, cannot be selected, and may still change; it is frozen when an image built from it has passed.
- *Latest* is the highest version that is neither withdrawn nor unverified. *Recommended*, *legacy* and *withdrawn* are set per guest in `lifecycle.json`. A legacy version still resolves for those who selected it. A withdrawn version stays readable, states its reason and cannot be newly selected.
- Models, application settings, environment variables and start scripts belong to the user. They are not part of a recipe or of the catalog.

## Contributing and licence

See [CONTRIBUTING.md](CONTRIBUTING.md). [Apache License 2.0](LICENSE). Third-party software, operating systems and model weights keep their own licences. This is an independent project: it is not part of UTM and not endorsed by its authors.
