# Run a Linux VM with stock UTM

This guide takes you from a Debian or an Ubuntu image to a running VM by hand. You need no command-line tool from this project for a downloaded Debian image. With [utm-cli](https://github.com/romancone/utm-cli#install), one command from the [catalog](https://romancone.github.io/utm-recipes/) does the same and adds an application.

The steps are the same for both distributions. The examples use `debian-13-arm64-r1`; for Ubuntu, which you build yourself, read `ubuntu-26.04-arm64-r1`.

| You need | Notes |
| --- | --- |
| Apple Silicon Mac | The VM uses 4 cores and 6 GB of memory. A Mac with 16 GB runs one such VM comfortably. |
| [UTM](https://mac.getutm.app/) 5.0.9 or later | The stock app. |
| Free disk space | About 4 GB to start. The VM's disk grows up to 24 GB. |

The image contains no user, password or key. You add your own at first boot, so nobody else can log in to your VM, and a VM without that data has no login at all.

## 1. Import the image and keep it as a template

Pick one way. Each ends with a stopped VM named `debian-13-arm64-r1` in UTM. **Do not start it.** It is the template from which you make your VMs.

The [catalog](https://romancone.github.io/utm-recipes/) offers Download and Open in UTM for Debian only, and only while a published release matches its recipe exactly. When it offers neither, and for Ubuntu always, use Build yourself.

**Download.** Save the ZIP from the catalog, then check the file before you open it:

```bash
cd ~/Downloads
shasum -a 256 debian-13-arm64-r1-utm.zip
```

Continue only if it prints the SHA-256 shown in the catalog. Then unpack it and double-click `debian-13-arm64-r1.utm` to import it:

```bash
unzip debian-13-arm64-r1-utm.zip
```

**Open in UTM.** Use the button in the catalog. UTM downloads and imports the same file by itself. It does not check the SHA-256; use Download if you want that check.

**Build yourself.** See [Build a Linux base](build.md). Import the unpacked ZIP it writes, as that page shows, not the read-only `.utm` bundle next to it.

## 2. Write the first-boot data

The VM reads its user, key and name from a small disk image with the volume name `cidata` ([cloud-init NoCloud](https://docs.cloud-init.io/en/latest/reference/datasources/nocloud.html)). Make one per VM. The first command creates a key pair for it.

```bash
mkdir -p ~/my-vm/first-boot && cd ~/my-vm
ssh-keygen -t ed25519 -f ./key -C my-vm
cat > first-boot/user-data <<EOF
#cloud-config
hostname: my-vm
ssh_pwauth: false
users:
  - name: vmuser
    groups: [adm, sudo, docker, render, video]
    sudo: "ALL=(ALL) NOPASSWD:ALL"
    shell: /bin/bash
    lock_passwd: true
    ssh_authorized_keys:
      - "$(cat key.pub)"
EOF
cat > first-boot/meta-data <<EOF
instance-id: my-vm-$(uuidgen)
local-hostname: my-vm
EOF
hdiutil makehybrid -iso -joliet -default-volume-name cidata -o seed.iso first-boot
```

Only the public key goes into `seed.iso`. Keep `key` on your Mac.

## 3. Clone the template and give the clone its own identity

1. Right-click the template in UTM and choose **Clone**. Rename the clone, for example to `my-vm`.
2. Open the clone's settings before its first start:
   - **Network:** press **Random** next to the MAC address. UTM 5.0.9 copies the template's address into every clone, and two VMs must not share one.
   - **Network › Port Forward:** add TCP, guest port `22`, host address `127.0.0.1`, host port `2222`. Use another host port for each VM. Keep `127.0.0.1`: an empty address would open the port to your network.
   - **Drives:** choose **New › Import**, interface VirtIO, and select `seed.iso`.
3. Start the clone.

Always clone first. A VM's machine ID comes from its UTM identifier: a clone gets a new one, while images imported directly on different Macs share one.

## 4. Connect

```bash
ssh -i ~/my-vm/key -p 2222 vmuser@127.0.0.1
```

`vmuser` is the account that utm-cli gives every new VM, so the guides use one name. By hand the name is yours to choose in `user-data`.

In the VM, check that first boot is complete and the virtual GPU is there:

```bash
cloud-init status --wait
vulkaninfo --summary 2>/dev/null | grep deviceName
```

The first command ends with `status: done`. The second must name `Virtio-GPU Venus`. If it shows only `llvmpipe`, Vulkan runs on the CPU.

You now have a plain Linux VM with Docker, Compose, Vulkan and SSH. You can stop here. The seed disk can be removed from the VM's drives after it has shut down.

## 5. Optional: llama.cpp

The application's own guide has everything from here on: [llama.cpp on Linux](../apps/linux/llama.cpp/README.md). It covers the model, the settings, how to connect and how to check that the GPU is used, with [utm-cli](https://github.com/romancone/utm-cli#install) in one command or by hand in a VM made with this walkthrough.

## Good to know

- **Firewall.** The image sets up no firewall. The distribution's and Docker's default network rules apply, and nothing restricts what the VM and its containers can reach. From outside, only the ports you forward reach the VM. Add your own rules if you need a stricter policy.
- **Updates.** Automatic updates are off. Run `sudo apt update && sudo apt upgrade` when you want them.
- **JupyterLab.** It is in the image and off. [The workspace guide](workspace.md) shows how utm-cli switches it on for a VM that it made.
- **More VMs.** Repeat steps 2 and 3 with a new folder, `instance-id`, key and host port.

## Troubleshooting

**UTM can neither clone nor delete a VM.** UTM says "Failed to clone VM", or that the VM "couldn't be removed because you don't have permission to access it". The VM was imported from a read-only `.utm` bundle, such as the sealed bundle next to the ZIP of your own build, and UTM kept its files read-only. While it is in UTM's list, a new build also fails at "exporting the bundle from UTM", because the name is taken.

Remove it in Finder. Terminal cannot do it, with or without `sudo`: macOS keeps other programs out of UTM's folder.

1. In UTM, right-click the VM and choose **Show in Finder**.
2. Move the selected `.utm` bundle to the Trash.
3. Quit UTM and open it again if the VM is still listed.

Then import a writable copy: unpack the ZIP into a new folder and open the `.utm` bundle inside it.
