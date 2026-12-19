#!/bin/sh
# build.sh <work-dir> <output-dir>: builds the UTM package llama.cpp-macos-27-v1.1.1-r1.utm on an Apple Silicon Mac
# running macOS 27. Runs on the Mac. Needs UTM (with Automation allowed for the terminal) and about 90 GB of free
# disk space. UTM downloads the macOS restore image from Apple; installing it is subject to Apple's software licence.
# <work-dir> must be new or empty: it receives a temporary key and the build log, never the package.
# Existing VMs are not touched; the script stops if a VM with the package's name is already registered in UTM.
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
NAME=llama.cpp-macos-27-v1.1.1-r1
U=llama
[ $# = 2 ] || { echo "usage: build.sh <work-dir> <output-dir>"; exit 2; }
mkdir -p "$1" "$2"; W="$(cd "$1" && pwd)"; O="$(cd "$2" && pwd)"; chmod 700 "$W"
utc() { date -u +%Y-%m-%dT%H:%M:%SZ; }; log() { printf '%s %s\n' "$(utc)" "$*"; }
for t in utmctl ssh-keygen ssh-keyscan osascript nc; do command -v $t >/dev/null || { echo "missing: $t"; exit 1; }; done
[ -z "$(ls -A "$W")" ] || { echo "work directory is not empty: $W"; exit 1; }
[ ! -e "$O/$NAME.utm" ] || { echo "the package already exists: $O/$NAME.utm"; exit 1; }
! utmctl list | grep -q " $NAME\$" || { echo "a VM named $NAME is already registered in UTM"; exit 1; }
# The Metal shim is faster only with this host preference. The script reports it and does not change it.
echo "host preference ForceUnrestrictedDeviceFeatureLevel: $(defaults read com.apple.gpusw.ParavirtualizedGraphics ForceUnrestrictedDeviceFeatureLevel 2>/dev/null || echo "not set")"

log "create VM"; utc > "$W/t_start"
osascript "$here/mk-vm.applescript" "$NAME" > "$W/vm-id"
log "install macOS (UTM downloads the restore image from Apple; this is the long step)"
osascript "$here/install.applescript" "$NAME"
log "first start with unattended account setup"
# The account is created with the image's documented initial password. Changing a password later breaks macOS
# automatic login, which llama-server needs. During the build Remote Login accepts this password on the Mac's own
# NAT network only; seal.sh switches Remote Login off.
( umask 077; echo llama > "$W/build_password" )
osascript "$here/first-start.applescript" "$NAME" "$U" "$W/build_password"

# Address on the shared (NAT) network: the lease for the VM's network interface.
nat_mac=$(osascript -e 'tell application "UTM"' -e 'set c to configuration of virtual machine named "'$NAME'"' -e 'return address of item 1 of network interfaces of c' -e 'end tell' | tr 'A-F' 'a-f')
[ -n "$nat_mac" ] || { echo "cannot read the VM network address"; exit 1; }
lease_mac=$(echo "$nat_mac" | sed -E 's/(^|:)0/\1/g')        # dhcpd_leases drops leading zeros
i=0; ip=""; until [ -n "$ip" ] && nc -z -G 2 "$ip" 22 2>/dev/null; do
  i=$((i+1)); [ $i -gt 120 ] && { echo "no SSH on the NAT network after 600 s"; exit 1; }; sleep 5
  ip=$(awk -v m="1,$lease_mac" '/ip_address=/{split($0,a,"="); x=a[2]} /hw_address=/{split($0,b,"="); if (b[2]==m) print x}' /var/db/dhcpd_leases | tail -1)
done
log "ssh port open"
# First contact is on the Mac's own NAT network. The port opens a moment before the host key exists, so retry (bounded).
i=0; until ssh-keyscan -t ed25519 "$ip" 2>/dev/null | awk '$2=="ssh-ed25519"{print $2, $3}' | head -1 > "$W/host_key.pub" && [ -s "$W/host_key.pub" ]; do
  i=$((i+1)); [ $i -gt 24 ] && break; sleep 5; done
[ -s "$W/host_key.pub" ] || { echo "could not read the guest host key"; exit 1; }
echo "$ip $(cat "$W/host_key.pub")" > "$W/known_hosts"
ssh-keygen -q -t ed25519 -N '' -C utm-recipes-build-key -f "$W/build_key"
printf '#!/bin/sh\ncat "%s"\n' "$W/build_password" > "$W/askpass.sh"; chmod 700 "$W/askpass.sh"
pw() { SSH_ASKPASS="$W/askpass.sh" SSH_ASKPASS_REQUIRE=force ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive \
       -o NumberOfPasswordPrompts=1 -o ConnectTimeout=6 -o UserKnownHostsFile="$W/known_hosts" -o StrictHostKeyChecking=yes -o LogLevel=ERROR "$U@$ip" "$@"; }
g() { ssh -i "$W/build_key" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=6 -o UserKnownHostsFile="$W/known_hosts" -o StrictHostKeyChecking=yes -o LogLevel=ERROR "$U@$ip" "$@"; }
log "install the build key and a temporary sudo rule, using the build password once"
pw "umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys" < "$W/build_key.pub"
pw "sudo -S -p '' sh -c 'echo \"$U ALL=(ALL) NOPASSWD:ALL\" > /etc/sudoers.d/build; chmod 440 /etc/sudoers.d/build'" < "$W/build_password"
rm -f "$W/askpass.sh"; g true

log "guest setup"
for f in setup.sh verify.sh seal.sh; do g "cat > /tmp/$f" < "$here/$f"; done
g 'sh /tmp/setup.sh' < /dev/null
log "guest check before sealing"
g 'sudo install -m 755 /tmp/verify.sh /usr/local/bin/llama-verify; /usr/local/bin/llama-verify --guest-only' < /dev/null
g 'cat /usr/local/share/llama.cpp/BUILD-INFO' < /dev/null > "$W/guest-build-info.txt"
log "seal and shut down"
g 'sh /tmp/seal.sh' < /dev/null || true
i=0; until [ "$(utmctl status "$NAME")" = stopped ]; do i=$((i+1)); [ $i -gt 100 ] && { echo "the VM did not stop"; exit 1; }; sleep 3; done
rm -f "$W/build_key" "$W/build_key.pub" "$W/known_hosts" "$W/host_key.pub" "$W/build_password"

log "export"
osascript "$here/finalize.applescript" "$NAME" "$O/$NAME.utm"
[ -f "$O/$NAME.utm/config.plist" ] || { echo "export failed"; exit 1; }
rm -f "$O/$NAME.utm/screenshot.png"                        # the thumbnail shows the build instance, not the package
! grep -a -q -e "$W" -e "$HOME" "$O/$NAME.utm/config.plist" || { echo "the package configuration refers to this Mac"; exit 1; }
utc > "$W/t_end"
log "done: $O/$NAME.utm ($(du -sh "$O/$NAME.utm" | cut -f1)). The VM registered in UTM under the same name is the build instance; the package is the copy to hand on."
