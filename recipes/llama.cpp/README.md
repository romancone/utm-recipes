# llama.cpp

[llama.cpp](https://github.com/ggml-org/llama.cpp) with GPU acceleration in a UTM guest. Use case: text generation.

| Guest | GPU path | Version | Package name | Status |
| --- | --- | --- | --- | --- |
| Ubuntu 26.04 arm64 | Vulkan (Venus on virtio-gpu) | [v1.1.1-r4](ubuntu-26.04/v1.1.1-r4/) | `llama.cpp-ubuntu-26.04-v1.1.1-r4.utm` | **recommended**: built from a clean copy of this tree and checked live with stock UTM (GPU inference, access seed, granted keys, desktop option). See "What r4 changes" |
| macOS 27 arm64 | Metal (Apple paravirtual GPU) | [v1.1.1-r5](macos-27/v1.1.1-r5/) | `llama.cpp-macos-27-v1.1.1-r5.utm` | **recommended**: the r4 guest with a build step that lets the person at the build VM grant the Screen Sharing permission; checked live. See "What r5 changes". Personal, non-commercial use; build locally; see the notice below |
| macOS 27 arm64 | Metal | [v1.1.1-r4](macos-27/v1.1.1-r4/) | `llama.cpp-macos-27-v1.1.1-r4.utm` | legacy: checked live like r5, but its image has no Screen Sharing permission. Same notice |
| Ubuntu 26.04 arm64 | Vulkan | [v1.1.1-r3](ubuntu-26.04/v1.1.1-r3/) | `llama.cpp-ubuntu-26.04-v1.1.1-r3.utm` | unverified: no image has been built or started from it; cannot be selected |
| macOS 27 arm64 | Metal | [v1.1.1-r3](macos-27/v1.1.1-r3/) | `llama.cpp-macos-27-v1.1.1-r3.utm` | unverified: no image has been built or started from it; cannot be selected. Same notice |
| Ubuntu 26.04 arm64 | Vulkan | [v1.1.1-r2](ubuntu-26.04/v1.1.1-r2/) | `llama.cpp-ubuntu-26.04-v1.1.1-r2.utm` | legacy: works, but its seed service accepts keys from any attached disk |
| macOS 27 arm64 | Metal | [v1.1.1-r2](macos-27/v1.1.1-r2/) | `llama.cpp-macos-27-v1.1.1-r2.utm` | legacy: as the Ubuntu r2. Same notice |
| Ubuntu 26.04 arm64 | Vulkan | [v1.1.1-r1](ubuntu-26.04/v1.1.1-r1/) | `llama.cpp-ubuntu-26.04-v1.1.1-r1.utm` | withdrawn: cannot be selected |
| macOS 27 arm64 | Metal | [v1.1.1-r1](macos-27/v1.1.1-r1/) | `llama.cpp-macos-27-v1.1.1-r1.utm` | withdrawn: cannot be selected. Same notice |

> **macOS 27 · Personal, non-commercial use only in this guide.** Download the recipe and build locally on a Mac you own or control that already runs macOS. Apple’s standard limit is two additional macOS copies or instances per Mac. No macOS image is included. [Apple's software licence for macOS](https://www.apple.com/legal/sla/docs/macOSGoldenGate.pdf)

Both install llama.cpp `v1.1.1`, commit `1579b02545274244eb159d204218d8dfab37baf0`, built in the guest. `llama-server` listens on the guest's own `127.0.0.1:8080` and nowhere else. No model is included.

### What r4 changes (recommended)

`-r4` is `-r3` plus what remote access needs. It was built from a clean copy of this tree and one instance of each guest was
tested live with stock UTM. `-r2` stays as a legacy version: it works, but its seed service accepts keys from any
attached disk. `-r3` was never built and stays an unverified candidate.

- **Two key files, one writer each.** SSH reads `/etc/ssh/utm-access/llama/owner_keys` (written at boot from the
  access seed) and `/etc/ssh/utm-access/llama/grant_keys` (emptied at every boot, then written as a whole by
  `utm-access-grants apply`). Nothing appends to a shared `authorized_keys` any more.
- **Readiness marker.** The seed service writes a marker with the boot's ID when it has finished.
  `utm-access-grants status` reports it; `apply` refuses until then. A launcher waits for it instead of a delay.
- **Granted keys are restricted.** `apply` accepts only lines that start with `restrict`, carry an expiry and at
  most a terminal and forwards to the guest's own loopback ports. Anything else is refused as a whole.
- **Desktop option, off in the image.** `utm-desktop enable|credential|disable|status`. Ubuntu: Xfce over RDP on
  `127.0.0.1:3389`, a separate session. macOS: Screen Sharing of the console session. The desktop password is set
  per instance from standard input; SSH never accepts it.
- **Guest firewall.** Only SSH comes in. Going out, private, link-local and carrier-NAT addresses are refused, so the
  guest cannot reach the Mac's services or the owner's network. Root in the guest can change it.
- **SSH server.** Only the user `llama`; no root login; local forwards only; no per-source penalties, because every
  connection arrives through the Mac and has one source address.
- **Ubuntu.** The network interface is optional at boot, so a guest whose network is cut from outside starts in
  seconds instead of waiting two minutes.
- **macOS accounts.** The image has two accounts. `llama` is the console user (automatic login) and has no secure
  token, so root in an instance can give it a new password without the old one. `imagesetup` only holds the secure
  token that macOS issued at the first login; it is hidden, has no shell, is not an administrator and its password
  was random and is not kept. macOS does not allow deleting it.
- **macOS Screen Sharing permission.** macOS grants Screen Sharing its screen and input permissions only when a
  person uses the switch in System Settings, and that switch asks for the account password. During a build nobody
  knows that password, so the build's optional step for it does not succeed as written: build with
  `SCREEN_SHARING_GRANT=skip`. Each instance then needs the switch once (off and on again), after its owner has set
  the desktop password. The permission then survives restarts of that instance. Whether a permission granted in the
  build would survive sealing and copying was not tested.
- **What a copy keeps.** A macOS instance has the image's hardware UUID and serial number, its own host key and
  network address. An Ubuntu instance has its own machine ID and host key.

### What r5 changes (macOS only, recommended)

The guest of `-r5` is the guest of `-r4`; only the build differs.

- **The Screen Sharing permission can be granted during the build.** While the build waits at that step, the
  build's temporary password is on the guest's own clipboard, so the person at the build VM's window can confirm the
  switch with Cmd-V if macOS asks. The build then switches the service off with `launchctl`, which keeps the
  permission, and seals. Verified: a fresh instance of the image reported the permission as granted and a viewer on
  another Mac controlled its desktop with no step at the instance's window. With `SCREEN_SHARING_GRANT=skip` the
  image is built without it, as `-r4` was.
- **Command Line Tools.** The setup asks Software Update again for up to five minutes when the tools are not listed
  yet right after the first start.
- **Build VM memory** is 6 GiB.

The `-r5` image that was tested came from a build that stopped at the Command Line Tools step and was continued in
the same build VM with the corrected setup, not from one uninterrupted run.

### What r3 changes (unverified candidate)

`-r3` differs from `-r2` in one thing: which disk may give SSH access. Nothing else in the recipe changed.

- **`-r2`** reads the first 4 MiB of every attached disk and accepts a key block from any of them. A data disk whose content holds such a block, by accident or on purpose, would install its keys. With an `-r2` image, attach only disks whose content you trust.
- **`-r3`** accepts keys from one source only: the drive that the launcher attached as the access seed, read-only. See [Access](#access) for the rule in each guest. Every other disk is ignored and never read.

`-r3` has not been built and no guest has run its code. Its seed service is covered by offline tests only (`tests/run.sh`). It stays *unverified*, cannot be selected and is not frozen until an image built from it passes on both guests. `-r2` stays the recommended version and its folders are unchanged.

### What r2 changes

`-r1` is withdrawn: its macOS image had the same documented password in every copy, and both builds exported a package without confirming that the seal had run. The `-r1` folders stay readable and unchanged. Whether an image has been built and checked from `-r2` is the version's status in `catalog.json`: *unverified* until then.

- **No shared secret.** Neither image has a password anyone knows, a key or a model. The Ubuntu account's password is locked. The macOS account's password is random, made by the build and deleted by it.
- **The console user is the administrator.** The guest logs in by itself at its console and `sudo` asks for no password. Whoever can open the VM window controls the guest.
- **Access seed.** To log in over SSH without touching the console, attach a small disk that carries your public key. See [Access](#access).
- **Sealed or not exported.** The build exports a package only if `seal.sh` ran to its end, reported `seal=done` and the guest shut down by itself. The seal refuses an image that holds a model, a usable password (Ubuntu) or lacks the seed service.
- **One copy left.** The build removes its own build instance from UTM, makes the package read-only and writes `<package name>.recipe.json` beside it: recipe, inputs with their hashes, versions and a digest of the package.
- macOS: `llama-report` checks the guest locally and saves the result. AirPlay Receiver, screen lock and sleep are switched off.

## Use the Ubuntu image

1. Make a disposable copy of the sealed package, give yourself write permission on the copy only (see [Copy a sealed package](#copy-a-sealed-package)), open the copy in UTM and press Play. The VM window shows a text console that logs in as `llama` by itself.
2. The account's password is locked and `sudo` asks for none. Nothing can log in over the network: SSH is off and has no keys.
3. Add a model: download it in the guest as `/srv/llama/models/<name>.gguf.part`, then rename it to `<name>.gguf`. `llama-server` starts by itself.
4. Run `llama-verify`.
5. Optional: set a password with `sudo passwd llama`.

Settings are yours: an optional `/etc/llama.cpp/server.env` with `LLAMA_MODEL` and `LLAMA_ARGS`, described in `/etc/llama.cpp/README` in the guest. To reach the server from the Mac, add a port forward in the VM's network settings and start `llama-server` with a host and an API key of your choice; the image does not do this.

## Use the macOS image

1. Make a disposable copy of the sealed package and give yourself write permission on the copy only (see [Copy a sealed package](#copy-a-sealed-package); this is a second macOS copy on the Mac), open the copy in UTM and press Play. The desktop logs in as `llama` by itself and a Terminal window shows the first steps.
2. Nothing needs a password: `sudo` asks for none. The account's own password is unknown to everyone. Set yours with `sudo passwd llama`; macOS then needs automatic login switched on again in System Settings → Users & Groups, and makes a new login keychain.
   Network: Remote Login is off and accepts keys only when switched on. `llama-server` answers on the guest's loopback address only. AirPlay Receiver is switched off.
3. Add a model: put a `.gguf` file into `~/Models` (download as `.part`, then rename). `llama-server` starts by itself.
4. Run `llama-report` (or `llama-verify`).

`llama-server` runs as a login item of the desktop session, because Metal needs that session. Keep automatic login on, or log in at the window after a start.

Speed: llama.cpp is several times faster in a macOS guest when the Mac that runs the VM has this preference, set once, and the VM is restarted:

```sh
defaults write com.apple.gpusw.ParavirtualizedGraphics ForceUnrestrictedDeviceFeatureLevel -bool true
```

It is a setting of the Mac, not of the image. Without it the image still uses Metal. With it, `llama-server` loads the [Cua Metal capability shim](https://github.com/trycua/cua/tree/043f13c29d1dd501f59e678696ab408d76ecd3e3/libs/lume/metal-capability-shim) into its own process.

## Copy a sealed package

A build leaves the package read-only, and it must stay that way: its SHA-256 identity is recorded beside it, and every VM you run is a copy. `cp -cR` makes that copy instantly on APFS, but it also copies the read-only permissions. UTM cannot start a VM it cannot write to, and `access-seed.sh attach` refuses a read-only package. So restore the owner's write permission on the copy, and only on the copy:

```sh
SEALED="$HOME/utm-images/llama.cpp-ubuntu-26.04-v1.1.1-r4.utm"
COPY="$HOME/utm-vms/demo.utm"
mkdir -p "$(dirname "$COPY")"
cp -cR "$SEALED" "$COPY"
chmod -R u+w "$COPY"
```

Use the macOS package name for a macOS guest. Never run `chmod` on the sealed package itself, and never attach a seed to it or start it. To check that the sealed package is still what was built: `sh tools/manifest.sh digest "$SEALED"` must print the digest in its build record.

## Access

[utm-cli](https://github.com/romancone/utm-cli) does everything in this section for you: it makes the key and the
seed, attaches the seed to a copy of the image, waits for the readiness marker and writes the granted keys. What
follows is how it works underneath, and how to do it by hand.

The images hold no credential, so access is something you bring.

- **At the console.** Open the VM window. You are logged in, and `sudo` asks for no password.
- **Over SSH, with an access seed.** A seed is a small read-only disk image that carries your SSH public key. Make one on the Mac and attach it to *your copy* of the package before you start it:

  ```sh
  ssh-keygen -t ed25519 -f "$HOME/.ssh/my-vm-key"
  sh tools/access-seed.sh "$HOME/.ssh/my-vm-key.pub" seed.iso
  sh tools/access-seed.sh attach seed.iso "$COPY"
  ```

  `$COPY` is the writable copy from [Copy a sealed package](#copy-a-sealed-package). Skip the first command if you already have a key. Quit UTM before `attach`, or UTM keeps the configuration it has in memory.

  At the next start the guest installs the key for the user `llama` and switches SSH on, keys only; password login stays refused. The guest makes its own SSH host keys at its first start, so check the host key fingerprint in the VM window (`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`) when you connect for the first time.
  - Ubuntu: add a port forward to guest port 22 in the VM's network settings, on `127.0.0.1` only.
  - macOS: the guest is on the Mac's private NAT network; its address is shown by `ipconfig getifaddr en0` in the guest.
- A seed is read at every start. Without one the guest changes nothing. Every copy started with a different seed accepts only that seed's keys. The seed is not part of the image and the image never contains it.

`attach` copies the seed into your copy of the package and writes one drive into the VM's configuration: read-only, with a fixed identifier. `detach` removes it. A read-only package is refused: that is the sealed package, or a copy whose write permission was not restored yet.

Which disk a guest accepts as a seed:

| | `-r2` (legacy) | `-r3` (unverified candidate; `-r4` has the same seed rule) |
| --- | --- | --- |
| Ubuntu | any attached disk with a key block in its first 4 MiB | only the VirtIO drive whose serial number is the seed designation (UTM derives it from the fixed drive identifier that `attach` writes), and only if exactly one drive has it, it is attached read-only, is at most 8 MiB, has no partitions, holds an ISO 9660 volume named `UTMSEED` and exactly one key block |
| macOS | any attached disk with a key block in its first 4 MiB | only a whole disk that the hypervisor attached read-only, of at most 8 MiB, holding an ISO 9660 volume named `UTMSEED`, and only if exactly one disk is like that and it holds exactly one key block |
| Other disks | read | ignored, never read |
| A seed that breaks a rule | – | refused: the service ends with an error and changes nothing |

In the macOS guest of `-r3` the designation is the read-only attachment, which only the VM's configuration can set; the drive's serial number is not checked there, because how a macOS guest shows it has not been examined. So an image that someone built to look like a seed and that you attach read-only yourself would be accepted in the macOS guest, and refused in the Ubuntu guest unless attached with `attach`.

The console user stays the administrator in both revisions: automatic login at the console and `sudo` without a password are unchanged.

## What `llama-verify` reports

| Line | Meaning |
| --- | --- |
| `guest_ready yes` | the pinned llama.cpp build is installed and the GPU device is visible. Needs no model |
| `workload_ready no (no model …)`, exit 3 | the guest is ready and no model has been supplied yet |
| `workload_ready yes`, exit 0 | HTTP 200, the test answer contains 42, the GPU device was selected and all layers were offloaded |
| `FAIL …`, exit 1 | a check failed. Running on the CPU or on a software renderer is a failure |

## macOS and Apple's licence

> **macOS 27 · Personal, non-commercial use only in this guide.** Download the recipe and build locally on a Mac you own or control that already runs macOS. Apple’s standard limit is two additional macOS copies or instances per Mac. No macOS image is included. [Apple's software licence for macOS](https://www.apple.com/legal/sla/docs/macOSGoldenGate.pdf)

What this means for the macOS recipe, as this project reads Apple's licence. The licence text decides, not this summary.

- **Local builds only.** The recipe is source code. Running it downloads macOS from Apple to your Mac and installs it in a VM there. That is a use of macOS on your Mac under Apple's licence, which you accept for yourself.
- **The count is per Mac.** Every installed macOS guest on the Mac is a copy: VMs from other tools, packages you built earlier, and copies of a package made for testing. A powered-off guest still counts as an installed copy. Count what is on the Mac before you build, and delete guests you no longer use.
- **Test copies.** Copying a package to test it makes another copy on the same Mac. Delete the copy, or the original, when the test is done.
- **No redistribution.** Do not publish, upload, sell or hand on a macOS package or its disk image. Share the recipe instead; the other person builds on their own Mac.
- **Not for commercial use in this guide.** Apple's licence has separate terms for other uses, for example software development and testing. This guide does not cover them.
- **The recipe source stays Apache 2.0.** The notice is about Apple's software that the recipe installs, not about the files in this repository.

## Rebuild

> **macOS 27 · Personal, non-commercial use only in this guide.** Download the recipe and build locally on a Mac you own or control that already runs macOS. Apple’s standard limit is two additional macOS copies or instances per Mac. No macOS image is included. [Apple's software licence for macOS](https://www.apple.com/legal/sla/docs/macOSGoldenGate.pdf)

Run on an Apple Silicon Mac with UTM 5.0.9 or later. Allow the terminal to control UTM when macOS asks (Automation). The scripts create one new VM and do not touch existing ones.

If the macOS script stops with "The restore image catalog failed to load", quit UTM, open it again and rerun with an empty work folder. UTM shows this error after it has been running for a while.

```sh
sh recipes/llama.cpp/ubuntu-26.04/v1.1.1-r2/build.sh <empty work folder> <output folder>
sh recipes/llama.cpp/macos-27/v1.1.1-r2/build.sh <empty work folder> <output folder>
```

Each ends with `package_digest=<sha256>`. Check a package at any time, then remove what you no longer need:

```sh
sh tools/manifest.sh digest <output folder>/<package name>.utm     # must equal package_digest in <package name>.recipe.json
rm -rf <work folder>                                               # holds logs only after a finished build
chmod -R u+w <output folder>/<package name>.utm && rm -rf <output folder>/<package name>.utm    # only when you want the package gone
```

| | Ubuntu | macOS |
| --- | --- | --- |
| Also needed on the Mac | `qemu-img` (for example Homebrew `qemu`), `python3` | macOS 27 on the Mac |
| Guest media | Ubuntu cloud image `release-20261016`, checked by SHA-256 | Apple's restore image, downloaded by UTM |
| Free disk space | about 60 GB | about 90 GB |
| What the script removes before export | build key, SSH host keys, cloud-init state, machine ID, seed disk, port forward, logs | build key, temporary sudo rule, SSH host keys, build trees, shell history; Remote Login off |

The work folder holds a temporary key during the build and is cleared of it at the end. The package is written to the output folder, read-only, with `<package name>.recipe.json` beside it. The build removes its own build instance from UTM (`KEEP_BUILD_INSTANCE=1` keeps it).

Manual steps: allow the terminal to control UTM when macOS asks, once. Nothing else is typed or clicked; the macOS account, automatic login and the first start are set up by UTM from the script.

After a rebuild, check a copy of the package, never the package: make a writable copy as in [Copy a sealed package](#copy-a-sealed-package), attach an access seed or open the copy's window, start it, add the test model and run `llama-verify`.

Test model used for the checks: [Qwen2.5-0.5B-Instruct Q4_K_M](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf), 491400032 bytes, SHA-256 `74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db`.

## Licences

| Part | Licence | May the image be passed on? |
| --- | --- | --- |
| llama.cpp | MIT | yes, with its licence file (included in the guest) |
| Ubuntu 26.04 and its packages | various free licences; Ubuntu is a trademark of Canonical | open: Canonical's policy for redistributing modified Ubuntu images under the Ubuntu name has not been checked for this project |
| Mesa Vulkan drivers (from Ubuntu) | MIT and similar | yes, as part of Ubuntu |
| macOS 27, Command Line Tools | [Apple software licence agreements](https://www.apple.com/legal/sla/docs/macOSGoldenGate.pdf) | no. See [macOS and Apple's licence](#macos-and-apples-licence). Build it on your own Mac |
| Cua Metal capability shim | MIT | yes, with its licence file (included in the guest) |
| Model weights | not included | – |

## Limits

- Checked on one Mac (Apple M4, UTM 5.0.9). Opening on another Mac has not been tested.
- A macOS guest keeps the hardware identifiers it was installed with. Two copies of the same macOS package should not run at the same time.
- The macOS package is not wiped like the Ubuntu one: the build's public key can remain in an unallocated disk block. Its private half is deleted at the end of the build, so it gives no access.
- The macOS guest is whatever macOS 27 release Apple's restore image holds on the day of the build (27.3 in the checked build).
- Anyone who can open the VM window, or attach a disk to the VM, is the administrator of the guest. This holds for both images.
- The macOS account's password is unknown. If the guest's screen were ever locked, only SSH (with a seed) or a password you set earlier gets you back in. Lock and sleep are switched off in the image.
