#!/bin/sh
# build.sh <work-dir> <output-dir>: builds the UTM package llama.cpp-macos-27-v1.1.1-r5.utm on an Apple Silicon Mac
# running macOS 27. Runs on the Mac. Needs UTM (with Automation allowed for the terminal) and about 90 GB of free
# disk space. UTM downloads the macOS restore image from Apple; installing it is subject to Apple's software licence.
# <work-dir> must be new or empty: it receives a temporary key and, until the seal, the random account password; never the package.
# Existing VMs are not touched; the script stops if a VM with the package's name is already registered in UTM.
# At the end it removes the one VM it created (the build instance), so that the package is the only macOS copy the
# build leaves; set KEEP_BUILD_INSTANCE=1 to keep it (it then counts as a second copy).
set -eu
here="$(cd "$(dirname "$0")" && pwd)"
NAME=llama.cpp-macos-27-v1.1.1-r5
U=llama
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
for t in utmctl ssh-keygen ssh-keyscan osascript nc openssl shasum python3; do command -v $t >/dev/null || { echo "missing: $t"; exit 1; }; done
! utmctl list | grep -q " $NAME\$" || { echo "a VM named $NAME is already registered in UTM"; exit 1; }
# The Metal shim is faster only with this host preference. The script reports it and does not change it.
echo "host preference ForceUnrestrictedDeviceFeatureLevel: $(defaults read com.apple.gpusw.ParavirtualizedGraphics ForceUnrestrictedDeviceFeatureLevel 2>/dev/null || echo "not set")"

log "create VM"; utc > "$W/t_start"
osascript "$here/mk-vm.applescript" "$NAME" > "$W/vm-id"
log "install macOS (UTM downloads the restore image from Apple; this is the long step)"
osascript "$here/install.applescript" "$NAME"
# The restore image is UTM's download; record its name and SHA-256 if UTM kept the file.
ipsw=$(find "$HOME/Library/Containers/com.utmapp.UTM" "$HOME/Library/Caches" -name '*.ipsw' -size +1G 2>/dev/null | head -1 || true)
if [ -n "$ipsw" ]; then echo "$(basename "$ipsw") $(shasum -a 256 "$ipsw" | cut -d' ' -f1)" > "$W/restore-image.txt"; else echo "not-kept-by-UTM -" > "$W/restore-image.txt"; fi
cat "$W/restore-image.txt"
log "first start with unattended account setup"
# The account password is random and made for this one build. It is never typed by a person: UTM receives it once
# for the account, this script uses it once to install the build key, and after the seal it is deleted. Nobody
# knows it afterwards and nothing keeps it. In the image, sudo asks the console user for no password.
( umask 077; openssl rand -base64 24 | tr -d '\n/+=' | cut -c1-24 > "$W/build_password" )
[ "$(wc -c < "$W/build_password" | tr -d ' ')" -ge 20 ] || { echo "could not generate a password"; exit 1; }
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
g() { ssh -i "$W/build_key" -o IdentitiesOnly=yes -o BatchMode=yes -o ConnectTimeout=6 -o ServerAliveInterval=5 -o ServerAliveCountMax=3 -o UserKnownHostsFile="$W/known_hosts" -o StrictHostKeyChecking=yes -o LogLevel=ERROR "$U@$ip" "$@"; }
log "install the build key and a temporary sudo rule, using the build password once"
pw "umask 077; mkdir -p ~/.ssh; cat >> ~/.ssh/authorized_keys" < "$W/build_key.pub"
pw "sudo -S -p '' sh -c 'echo \"$U ALL=(ALL) NOPASSWD:ALL\" > /etc/sudoers.d/build; chmod 440 /etc/sudoers.d/build'" < "$W/build_password"
rm -f "$W/askpass.sh"; g true

log "move the secure token of $U to a helper account, so that an instance owner can set a new password later"
g "cat > /tmp/token.sh" < "$here/token.sh"
rc=0; g 'sh /tmp/token.sh' < "$W/build_password" > "$W/token.out" 2>&1 || rc=$?; cat "$W/token.out"
[ "$rc" = 0 ] && [ "$(tail -1 "$W/token.out")" = "token=done" ] || { echo "the secure token could not be moved; the build instance is kept for inspection"; exit 1; }

log "guest setup"
for f in setup.sh verify.sh seal.sh; do g "cat > /tmp/$f" < "$here/$f"; done
g 'sh /tmp/setup.sh' < /dev/null
log "guest check before sealing"
g 'sudo install -m 755 /tmp/verify.sh /usr/local/bin/llama-verify; /usr/local/bin/llama-verify --guest-only' < /dev/null
g 'cat /usr/local/share/llama.cpp/BUILD-INFO' < /dev/null > "$W/guest-build-info.txt"
# Screen Sharing needs two permissions (to capture the screen and to send input) that macOS grants only when a
# person uses the switch in System Settings. This is the one step of the build a person does, in the VM's window.
# The switch may ask for the account's password. Nobody types it: while the step waits, the build's temporary
# password is on the guest's own clipboard (sent on standard input, never as an argument) and can be pasted there;
# the clipboard is emptied as soon as the step ends. The script only watches for the result; it changes no
# permission itself. Set SCREEN_SHARING_GRANT=skip to build without it: every instance then needs the same step
# once before its desktop can be shared.
grant=skipped
clip() { g 'sudo launchctl asuser $(id -u) sudo -u "$(id -un)" /usr/bin/pbcopy'; }
if [ "${SCREEN_SHARING_GRANT:-ask}" != skip ]; then
  clip < "$W/build_password" || echo "the password could not be put on the guest's clipboard; the step may need it"
  cat <<'T'

  ACTION NEEDED in the UTM window of this build VM (the guest is logged in as "llama"):
    1. Open System Settings, General, Sharing.
    2. Switch "Screen Sharing" on.
    3. If it asks for a password: user "llama", click the password field and press Cmd-V (the password is on the
       guest's clipboard), then Return.
  Leave the window open. The build continues by itself as soon as the guest reports the permission
  (it waits up to 45 minutes).

T
  i=0; grant=missing
  until [ "$grant" = granted ]; do
    grant=$(g 'sudo /usr/local/sbin/utm-desktop check' < /dev/null 2>/dev/null | sed -n 's/^permission=//p'); [ "$grant" = granted ] && break
    i=$((i+1)); [ $i -gt 270 ] && break; sleep 10
  done
  printf '' | clip || true
  log "screen sharing permission: ${grant:-missing}"
fi
echo "screen_sharing_permission=${grant:-missing}" > "$W/desktop-permission.txt"
log "seal and shut down"
rc=0; g 'sh /tmp/seal.sh' < /dev/null > "$W/seal.out" 2>&1 || rc=$?; cat "$W/seal.out"
confirm_seal "$rc" "$W/seal.out" || exit 1
rm -f "$W/build_key" "$W/build_key.pub" "$W/known_hosts" "$W/host_key.pub" "$W/build_password"

log "export"
osascript "$here/finalize.applescript" "$NAME" "$O/$NAME.utm"
[ -f "$O/$NAME.utm/config.plist" ] || { echo "export failed"; exit 1; }
rm -f "$O/$NAME.utm/screenshot.png"                        # the thumbnail shows the build instance, not the package
! grep -a -q -e "$W" -e "$HOME" "$O/$NAME.utm/config.plist" || { echo "the package configuration refers to this Mac"; exit 1; }
log "remove the build instance from UTM (the package is the only copy that stays)"
if [ "${KEEP_BUILD_INSTANCE:-0}" = 1 ]; then echo "kept: KEEP_BUILD_INSTANCE=1"
else osascript -e 'on run argv' -e 'tell application "UTM" to delete virtual machine id (item 1 of argv)' -e 'end run' "$(cat "$W/vm-id")" \
  && ! utmctl list | grep -q " $NAME\$" && echo "build instance removed" || { echo "the build instance could not be removed; remove it in UTM"; exit 1; }; fi

log "digest and metadata (beside the package, not inside it)"
chmod -R a-w "$O/$NAME.utm"                                  # sealed: a start must use a copy, never this package
D=$(package_digest "$O/$NAME.utm")
python3 - "$O/$NAME.recipe.json" "$D" "$W/guest-build-info.txt" "$W/restore-image.txt" "$W/desktop-permission.txt" <<PYEOF
import json, sys, subprocess, plistlib
out, digest, info, ipsw, perm = sys.argv[1:6]
guest = dict(l.strip().split("=", 1) for l in open(info) if "=" in l)
name, sha = open(ipsw).read().split()[:2]
utm = plistlib.load(open("/Applications/UTM.app/Contents/Info.plist", "rb"))
json.dump({"schema_version": 1, "recipe": "llama.cpp/macos-27/v1.1.1-r5", "package": "$NAME.utm", "built": "$(utc)",
  "package_digest": {"sha256": digest, "of": "sorted '<sha256>  <path>' lines of every file in the package"},
  "inputs": {"restore_image": {"source": "Apple, latest image supported by the build Mac, downloaded by UTM", "file": name, "sha256": None if sha == "-" else sha},
             "llama_cpp": {"tag": guest.get("tag"), "commit": guest.get("commit")}, "metal_capability_shim": {"source": guest.get("shim_source"), "sha256": guest.get("shim_sha256")}},
  "guest": {"os": "macOS " + guest.get("guest_build", "?") + " arm64", "llama_cpp_options": guest.get("options"), "compiler": guest.get("compiler")},
  "host": {"macos": subprocess.run(["sw_vers", "-productVersion"], capture_output=True, text=True).stdout.strip(),
           "utm": utm.get("CFBundleShortVersionString"), "utm_build": utm.get("CFBundleVersion")},
  "compute": "metal", "backend": "apple", "contains": {"model": False, "ssh_keys": False, "password": "random, discarded at build",
               "accounts": {"llama": "console user, automatic login, no secure token", "imagesetup": "holds the secure token; disabled, hidden, random password discarded"},
               "screen_sharing_permission": open(perm).read().strip().split("=")[1], "screen_sharing": "off"},
  "licence_notice": "macOS guest: personal, non-commercial use on the Mac that built it; not for redistribution. See the recipe README."}, open(out, "w"), indent=2, sort_keys=True)
PYEOF
echo "package_digest=$D"
utc > "$W/t_end"
log "done: $O/$NAME.utm ($(du -sh "$O/$NAME.utm" | cut -f1)), read-only. Metadata: $O/$NAME.recipe.json. The build instance is gone, so this package is one macOS copy on this Mac."
