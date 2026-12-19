#!/bin/sh
# build.sh <work-dir> <output-dir>: builds the UTM package llama.cpp-ubuntu-26.04-v1.1.1-r1.utm on an Apple Silicon Mac.
# Runs on the Mac. Needs UTM (with Automation allowed for the terminal), qemu-img, python3, and about 60 GB of free disk space.
# <work-dir> must be new or empty: it receives the downloaded image, a temporary key and the build log, never the package.
# Existing VMs are not touched; the script stops if a VM with the package's name is already registered in UTM.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
NAME=llama.cpp-ubuntu-26.04-v1.1.1-r1
IMG_URL=https://cloud-images.ubuntu.com/releases/resolute/release-20261016/ubuntu-26.04-server-cloudimg-arm64.img
IMG_SHA256=8eb876c2ccc4b6ff89e4a65d511815923b285e04503ba465809bf587f763da24
SSH_PORT=${SSH_PORT:-2204}
[ $# = 2 ] || { echo "usage: build.sh <work-dir> <output-dir>"; exit 2; }
mkdir -p "$1" "$2"; W="$(cd "$1" && pwd)"; O="$(cd "$2" && pwd)"; chmod 700 "$W"
utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }; log() { printf '%s %s\n' "$(utc)" "$*"; }
for t in utmctl qemu-img hdiutil ssh-keygen osascript curl shasum python3; do command -v $t >/dev/null || { echo "missing: $t"; exit 1; }; done
[ -z "$(ls -A "$W")" ] || { echo "work directory is not empty: $W"; exit 1; }
[ ! -e "$O/$NAME.utm" ] || { echo "the package already exists: $O/$NAME.utm"; exit 1; }
! utmctl list | grep -q " $NAME\$" || { echo "a VM named $NAME is already registered in UTM"; exit 1; }
! nc -z 127.0.0.1 "$SSH_PORT" 2>/dev/null || { echo "port $SSH_PORT is in use; set SSH_PORT"; exit 1; }
g() { ssh -i "$W/build_key" -p "$SSH_PORT" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=6 -o UserKnownHostsFile="$W/known_hosts" \
      -o StrictHostKeyChecking=accept-new -o LogLevel=ERROR llama@127.0.0.1 "$@"; }

log "image: download and verify"; utc > "$W/t_start"
curl -fL --retry 3 -sS -o "$W/system.qcow2" "$IMG_URL"
echo "$IMG_SHA256  $W/system.qcow2" | shasum -a 256 -c - >/dev/null || { echo "cloud image checksum mismatch"; exit 1; }
qemu-img resize -q "$W/system.qcow2" 24G

log "seed: temporary build key"
ssh-keygen -q -t ed25519 -N '' -C utm-recipes-build-key -f "$W/build_key"
mkdir "$W/seed"; cp "$here/meta-data" "$here/network-config" "$W/seed/"
sed "s|@ADMIN_PUBLIC_KEY@|$(cat "$W/build_key.pub")|" "$here/user-data.tmpl" > "$W/seed/user-data"
hdiutil makehybrid -quiet -iso -joliet -default-volume-name cidata -o "$W/seed.iso" "$W/seed"

log "create and start the VM"
osascript "$here/mk-vm.applescript" "$NAME" "$W/system.qcow2" "$W/seed.iso" "$SSH_PORT" > "$W/vm-id"
rm -f "$W/system.qcow2" "$W/seed.iso"          # UTM copied both into the VM
utmctl start "$NAME"
i=0; until g true 2>/dev/null; do i=$((i+1)); [ $i -gt 60 ] && { echo "no SSH after 300 s"; exit 1; }; sleep 5; done
g 'sudo cloud-init status --wait >/dev/null 2>&1; cloud-init status'

log "guest setup"
for f in setup.sh verify.sh seal.sh; do g "cat > /tmp/$f" < "$here/$f"; done
g 'sudo sh /tmp/setup.sh' < /dev/null
log "guest check before sealing"
g 'sudo install -m 755 /tmp/verify.sh /usr/local/bin/llama-verify; llama-verify --guest-only' < /dev/null
g 'cat /usr/local/share/llama.cpp/BUILD-INFO; dpkg-query -W -f "\${Package} \${Version}\n" linux-image-virtual mesa-vulkan-drivers libvulkan1 qemu-guest-agent' < /dev/null > "$W/guest-build-info.txt"
log "seal and power off"
g 'sudo sh /tmp/seal.sh' < /dev/null || true
i=0; until [ "$(utmctl status "$NAME")" = stopped ]; do i=$((i+1)); [ $i -gt 60 ] && { echo "the VM did not stop"; exit 1; }; sleep 3; done
keyblob=$(cut -d' ' -f2 "$W/build_key.pub")
rm -f "$W/build_key" "$W/build_key.pub" "$W/known_hosts"; rm -rf "$W/seed"

log "remove build devices and export"
osascript "$here/finalize.applescript" "$NAME" "$O/$NAME.utm"
[ -f "$O/$NAME.utm/config.plist" ] || { echo "export failed"; exit 1; }

log "compact the disk image and scan it for the build key"
P="$O/$NAME.utm"; d=$(ls "$P"/Data/*.qcow2); [ "$(echo "$d" | wc -l)" -eq 1 ] || { echo "expected one disk image in the package"; exit 1; }
qemu-img convert -O qcow2 "$d" "$W/compact.qcow2"; mv "$W/compact.qcow2" "$d"
qemu-img convert -O raw "$d" "$W/scan.raw"
# Positive control first: a string that must be on the disk. Then the key data and the key's label must be absent.
python3 "$here/scan-disk.py" "$W/scan.raw" llama-server-start >/dev/null && { rm -f "$W/scan.raw"; echo "the disk scan did not read the image"; exit 1; }
python3 "$here/scan-disk.py" "$W/scan.raw" "$keyblob" utm-recipes-build-key || { rm -f "$W/scan.raw"; echo "the build key is still on the disk image"; exit 1; }
rm -f "$W/scan.raw" "$P/screenshot.png"                    # the thumbnail shows the build instance, not the package
! grep -a -q -e "$W" -e "$HOME" "$P/config.plist" || { echo "the package configuration refers to this Mac"; exit 1; }
echo "package scan: build key not found on the disk image; no path of this Mac in the configuration"
utc > "$W/t_end"
log "done: $O/$NAME.utm ($(du -sh "$O/$NAME.utm" | cut -f1)). The VM registered in UTM under the same name is the build instance; the package is the copy to hand on."
