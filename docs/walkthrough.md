# Run an Ubuntu VM with stock UTM

This guide takes you from the published image to a running VM, and then, if you want it, to llama.cpp on the GPU. You need no command-line tool from this project.

| You need | Notes |
| --- | --- |
| Apple Silicon Mac | The VM uses 4 cores and 6 GB of memory. A Mac with 16 GB runs one such VM comfortably. |
| [UTM](https://mac.getutm.app/) 5.0.9 or later | The stock app. |
| Free disk space | About 4 GB to start. The VM's disk grows up to 24 GB. |

The image contains no user, password or key. You add your own at first boot, so nobody else can log in to your VM, and a VM without that data has no login at all.

## 1. Import the image and keep it as a template

Pick one way. Each ends with a stopped VM named `ubuntu-26.04-arm64-r1` in UTM. **Do not start it.** It is the template from which you make your VMs.

**Download.** Save the ZIP from the [download page](https://romancone.github.io/utm-recipes/), then check the file before you open it:

```bash
cd ~/Downloads
shasum -a 256 ubuntu-26.04-arm64-r1-utm.zip
```

Continue only if it prints the SHA-256 shown on the download page. Then unpack it and double-click `ubuntu-26.04-arm64-r1.utm` to import it:

```bash
unzip ubuntu-26.04-arm64-r1-utm.zip
```

**Open in UTM.** Use the button on the [download page](https://romancone.github.io/utm-recipes/). UTM downloads and imports the same file by itself. It does not check the SHA-256; use Download if you want that check.

**Build yourself.** See [Build the image](build.md). Import the unpacked ZIP it writes, as that page shows, not the read-only `.utm` bundle next to it.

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
  - name: ubuntu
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
ssh -i ~/my-vm/key -p 2222 ubuntu@127.0.0.1
```

In the VM, check that first boot is complete and the virtual GPU is there:

```bash
cloud-init status --wait
vulkaninfo --summary 2>/dev/null | grep deviceName
```

The first command ends with `status: done`. The second must name `Virtio-GPU Venus`. If it shows only `llvmpipe`, Vulkan runs on the CPU.

You now have a plain Ubuntu VM with Docker, Compose, Vulkan and SSH. You can stop here. The seed disk can be removed from the VM's drives after it has shut down.

## 5. Optional: llama.cpp

The [recipe](../apps/ubuntu/llama.cpp/b13499-r1/compose.yaml) runs the upstream llama.cpp server on the GPU. It downloads no model: you bring a GGUF file that fits in the VM's memory.

On the Mac, copy the model into the VM:

```bash
scp -i ~/my-vm/key -P 2222 your-model.gguf ubuntu@127.0.0.1:
```

In the VM, put it in the model folder and fetch the recipe:

```bash
sudo install -D -m 0644 your-model.gguf /srv/models/your-model.gguf && rm your-model.gguf
mkdir -p ~/llama && cd ~/llama
R=https://raw.githubusercontent.com/romancone/utm-recipes/main/apps/ubuntu/llama.cpp/b13499-r1
curl -fsSL "$R/compose.yaml" -o compose.yaml
curl -fsSL "$R/.env.example" -o .env
```

Edit `.env`. Two values describe the model, one on each side of the mount:

| Value | Meaning | Example |
| --- | --- | --- |
| `MODELS_DIR` | Folder in the VM. Mounted read-only at `/models` in the container. | `/srv/models` |
| `LLAMA_MODEL` | The file as the container sees it, always under `/models`. Required. | `/models/your-model.gguf` |

Start the server and ask it something:

```bash
LOG_VERBOSITY=4 docker compose up -d
until curl -sf http://127.0.0.1:8080/health; do sleep 1; done
curl -s http://127.0.0.1:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages": [{"role": "user", "content": "What is the capital of France?"}]}' | jq -r '.choices[0].message.content'
```

If the health check does not answer within a minute or two after the image is downloaded, look at `docker compose logs`.

Confirm that the model runs on the GPU:

```bash
docker compose logs | grep -E 'using device|offloaded'
```

Both must hold: the device is `Virtio-GPU Venus`, and all layers are offloaded, for example `offloaded 25/25 layers to GPU`. These lines need `LOG_VERBOSITY=4`; a plain `docker compose up -d` returns to the quieter default.

To change the context size, edit `CONTEXT_SIZE` in `.env` and run `docker compose up -d` again. The model stays where it is.

The API listens only inside the VM and has no authentication. To use it from the Mac, open a tunnel and browse to `http://127.0.0.1:8080`:

```bash
ssh -i ~/my-vm/key -p 2222 -N -L 127.0.0.1:8080:127.0.0.1:8080 ubuntu@127.0.0.1
```

## Good to know

- **Firewall.** The image sets up no firewall. Ubuntu's and Docker's default network rules apply, and nothing restricts what the VM and its containers can reach. From outside, only the ports you forward reach the VM. Add your own rules if you need a stricter policy.
- **Updates.** Automatic updates are off. Run `sudo apt update && sudo apt upgrade` when you want them.
- **More VMs.** Repeat steps 2 and 3 with a new folder, `instance-id`, key and host port.

## Troubleshooting

**UTM can neither clone nor delete a VM.** UTM says "Failed to clone VM", or that the VM "couldn't be removed because you don't have permission to access it". The VM was imported from a read-only `.utm` bundle, such as the sealed bundle next to the ZIP of your own build, and UTM kept its files read-only. While it is in UTM's list, a new build also fails at "exporting the bundle from UTM", because the name is taken.

Remove it in Finder. Terminal cannot do it, with or without `sudo`: macOS keeps other programs out of UTM's folder.

1. In UTM, right-click the VM and choose **Show in Finder**.
2. Move the selected `.utm` bundle to the Trash.
3. Quit UTM and open it again if the VM is still listed.

Then import a writable copy: unpack the ZIP into a new folder and open the `.utm` bundle inside it.
