#!/bin/sh
# build.sh <work-dir> <output-dir>: builds the UTM package llama.cpp-ubuntu-26.04-v1.1.1-r2.utm on an Apple Silicon Mac.
# Runs on the Mac. Needs UTM (with Automation allowed for the terminal), qemu-img, python3, and about 60 GB of free disk space.
# <work-dir> must be new or empty: it receives the downloaded image, a temporary key and the build log, never the package.
# Existing VMs are not touched; the script stops if a VM with the package's name is already registered in UTM.
# At the end it removes the one VM it created (the build instance); set KEEP_BUILD_INSTANCE=1 to keep it.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
NAME=llama.cpp-ubuntu-26.04-v1.1.1-r2
IMG_URL=https://cloud-images.ubuntu.com/releases/resolute/release-20261016/ubuntu-26.04-server-cloudimg-arm64.img
IMG_SHA256=8eb876c2ccc4b6ff89e4a65d511815923b285e04503ba465809bf587f763da24
SSH_PORT=${SSH_PORT:-2204}
[ $# = 2 ] || { echo "usage: build.sh <work-dir> <output-dir>"; exit 2; }
# check_dirs <work-dir> <output-dir>: both folders are validated before anything is created or changed.
check_dirs() {
  for d in "$1" "$2"; do case "$d" in ""|/|.|..|"$HOME"|"$HOME/") echo "refused: '$d' cannot be used as a folder for this build"; return 1;; esac; done
  [ ! -L "$1" ] || { echo "refused: the work folder is a link: $1"; return 1; }
  if [ -e "$1" ]; then
    [ -d "$1" ] || { echo "refused: the work folder path is not a folder: $1"; return 1; }
    [ -O "$1" ] || { echo "refused: the work folder belongs to another user: $1"; return 1; }
    [ -z "$(ls -A "$1")" ] || { echo "refused: the work folder is not empty: $1"; return 1; }
  fi
  [ ! -e "$2" ] || [ -d "$2" ] || { echo "refused: the output path is not a folder: $2"; return 1; }
  [ ! -e "$2/$NAME.utm" ] || { echo "refused: the package already exists: $2/$NAME.utm"; return 1; }
}
check_dirs "$1" "$2" || exit 1
mkdir -p "$1" "$2"; W="$(cd "$1" && pwd -P)"; O="$(cd "$2" && pwd -P)"
# The same checks on the resolved paths, then the only permission change the build makes outside UTM.
case "$W" in /|"$(cd "$HOME" && pwd -P)"|"$O") echo "refused: the work folder resolves to $W"; exit 1;; esac
case "$O/" in "$W"/*) echo "refused: the output folder is inside the work folder"; exit 1;; esac
chmod 700 "$W"
# confirm_seal <exit status of seal.sh> <file with its output>: the package is exported only if the seal ran to its end
# and the guest then shut down by itself. The guest is never stopped by force.
confirm_seal() {
  [ "$1" = 0 ] || { echo "seal.sh failed in the guest (exit $1); no package is exported"; return 1; }
  [ "$(tail -1 "$2")" = "seal=done" ] || { echo "seal.sh did not end with seal=done; no package is exported"; return 1; }
  i=0; until [ "$(utmctl status "$NAME")" = stopped ]; do i=$((i+1))
    [ $i -gt "${STOP_TRIES:-100}" ] && { echo "the guest did not shut down after sealing; no package is exported. It was not stopped by force."; return 1; }; sleep 3; done
  echo "sealed and shut down: confirmed"
}
# package_digest <package.utm>: one SHA-256 over the sorted list "<sha256>  <path>" of every file in the package
# (Finder metadata and UTM's preview picture excluded). The same package always gives the same value.
package_digest() { ( cd "$1" && find . -type f ! -name .DS_Store ! -name screenshot.png | sed 's|^\./||' | LC_ALL=C sort | while IFS= read -r f; do
    printf '%s  %s\n' "$(shasum -a 256 "$f" | cut -d' ' -f1)" "$f"; done | shasum -a 256 | cut -d' ' -f1 ); }
utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }; log() { printf '%s %s\n' "$(utc)" "$*"; }
for t in utmctl qemu-img hdiutil ssh-keygen osascript curl shasum python3; do command -v $t >/dev/null || { echo "missing: $t"; exit 1; }; done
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
rc=0; g 'sudo sh /tmp/seal.sh' < /dev/null > "$W/seal.out" 2>&1 || rc=$?; cat "$W/seal.out"
confirm_seal "$rc" "$W/seal.out" || exit 1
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
log "remove the build instance from UTM (the package is the only copy that stays)"
if [ "${KEEP_BUILD_INSTANCE:-0}" = 1 ]; then echo "kept: KEEP_BUILD_INSTANCE=1"
else osascript -e 'on run argv' -e 'tell application "UTM" to delete virtual machine id (item 1 of argv)' -e 'end run' "$(cat "$W/vm-id")" \
  && ! utmctl list | grep -q " $NAME\$" && echo "build instance removed" || { echo "the build instance could not be removed; remove it in UTM"; exit 1; }; fi

log "digest and metadata (beside the package, not inside it)"
chmod -R a-w "$O/$NAME.utm"                                  # sealed: a start must use a copy, never this package
D=$(package_digest "$O/$NAME.utm")
python3 - "$O/$NAME.recipe.json" "$D" "$W/guest-build-info.txt" <<PYEOF
import json, sys, subprocess, plistlib
out, digest, info = sys.argv[1:4]
guest = dict(l.strip().split("=", 1) for l in open(info) if "=" in l)
pkgs = dict(l.split(" ", 1) for l in open(info).read().splitlines() if "=" not in l and " " in l)
utm = plistlib.load(open("/Applications/UTM.app/Contents/Info.plist", "rb"))
json.dump({"schema_version": 1, "recipe": "llama.cpp/ubuntu-26.04/v1.1.1-r2", "package": "$NAME.utm", "built": "$(utc)",
  "package_digest": {"sha256": digest, "of": "sorted '<sha256>  <path>' lines of every file in the package"},
  "inputs": {"guest_image": {"url": "$IMG_URL", "sha256": "$IMG_SHA256"}, "llama_cpp": {"tag": guest.get("tag"), "commit": guest.get("commit")}},
  "guest": {"os": "Ubuntu 26.04 arm64", "packages": pkgs, "llama_cpp_options": guest.get("options"), "compiler": guest.get("compiler"), "mesa": guest.get("mesa")},
  "host": {"macos": subprocess.run(["sw_vers", "-productVersion"], capture_output=True, text=True).stdout.strip(),
           "utm": utm.get("CFBundleShortVersionString"), "utm_build": utm.get("CFBundleVersion")},
  "compute": "vulkan", "backend": "qemu", "contains": {"model": False, "ssh_keys": False, "password": "locked"}}, open(out, "w"), indent=2, sort_keys=True)
PYEOF
echo "package_digest=$D"
utc > "$W/t_end"
log "done: $O/$NAME.utm ($(du -sh "$O/$NAME.utm" | cut -f1)), read-only. Metadata: $O/$NAME.recipe.json. To run it, copy it first (cp -cR) or open it in UTM, which makes its own copy on import."
