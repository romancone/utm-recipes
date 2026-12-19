#!/bin/sh
# access-seed.sh: makes an access seed and attaches it to one VM. Runs on the Mac.
#   access-seed.sh <public-key-file> <seed.iso>      make a seed that carries your SSH public key(s)
#   access-seed.sh attach <seed.iso> <copy.utm>      attach it to your copy of a package as the designated seed drive
#   access-seed.sh detach <copy.utm>                 remove the designated seed drive again
# A seed is a small read-only disk image. A VM made from an image of this catalog installs the seed's keys for its
# user "llama" at the next start and switches SSH on, keys only. The image itself holds no key and no password;
# whoever attaches the seed decides who can log in. The private key never leaves your Mac.
# "attach" writes the drive into the VM's configuration with a fixed identifier and read-only. From revision r3 on,
# the guest accepts a seed only from that drive: a disk attached any other way is never a source of keys.
# Quit UTM before attach or detach, so that it reads the changed configuration.
set -eu
SEED_ID=55544D53-4545-4401-8000-000000000001      # the guest sees its first 20 hex digits as the drive's serial number
SEED_NAME=access-seed.iso
usage() { sed -n '2,5p' "$0"; exit 2; }
label() { [ "$(dd if="$1" bs=2048 skip=16 count=1 2>/dev/null | dd bs=1 skip=1 count=5 2>/dev/null | LC_ALL=C tr -d '\000')" = CD001 ] || return 0
  dd if="$1" bs=2048 skip=16 count=1 2>/dev/null | dd bs=1 skip=40 count=32 2>/dev/null | LC_ALL=C tr -d '\000' | sed 's/ *$//'; }
edit() { # <config.plist> <add|remove>: rewrites the drive list, keeping the file's format
  python3 - "$1" "$2" "$SEED_ID" "$SEED_NAME" <<'P'
import plistlib, sys
path, what, sid, name = sys.argv[1:5]
raw = open(path, "rb").read()
fmt = plistlib.FMT_BINARY if raw.startswith(b"bplist") else plistlib.FMT_XML
c = plistlib.loads(raw)
if c.get("Backend") not in ("QEMU", "Apple"): sys.exit("refused: not a UTM configuration this tool knows (Backend)")
drives = [d for d in c.get("Drive", []) if d.get("Identifier") != sid and d.get("ImageName") != name]
if what == "add":
    if c["Backend"] == "QEMU":
        drives.append({"Identifier": sid, "ImageName": name, "ImageType": "Disk", "Interface": "VirtIO", "InterfaceVersion": 1, "ReadOnly": True})
    else:
        drives.append({"Identifier": sid, "ImageName": name, "Nvme": False, "ReadOnly": True})
c["Drive"] = drives
open(path, "wb").write(plistlib.dumps(c, fmt=fmt, sort_keys=False))
P
}
package() { # <copy.utm>: checks that it is a package that may be changed
  [ -f "$1/config.plist" ] || { echo "no UTM package at $1"; exit 1; }
  [ -w "$1/config.plist" ] && [ -w "$1/Data" ] || { echo "refused: $1 is read-only. A sealed package is never changed: copy it (cp -cR), give yourself write permission on the copy only (chmod -R u+w <copy>) and attach the seed to the copy"; exit 1; }
}
case "${1:-}" in
attach)
  [ $# = 3 ] || usage; [ -f "$2" ] || { echo "no such file: $2"; exit 1; }; package "$3"
  [ "$(label "$2")" = UTMSEED ] || { echo "refused: $2 is not an access seed (no ISO 9660 volume named UTMSEED)"; exit 1; }
  [ "$(wc -c < "$2" | tr -d ' ')" -le 8388608 ] || { echo "refused: $2 is larger than a seed can be (8 MiB)"; exit 1; }
  rm -f "$3/Data/$SEED_NAME"; cp "$2" "$3/Data/$SEED_NAME"; chmod 400 "$3/Data/$SEED_NAME"
  edit "$3/config.plist" add
  echo "attached: $3/Data/$SEED_NAME as the designated seed drive (read-only). Start the VM."; exit 0;;
detach)
  [ $# = 2 ] || usage; package "$2"
  edit "$2/config.plist" remove; rm -f "$2/Data/$SEED_NAME"
  echo "detached: $2 has no seed drive. Keys installed earlier stay in the guest until you remove them there."; exit 0;;
esac
[ $# = 2 ] || usage
[ -f "$1" ] || { echo "no such file: $1"; exit 1; }
[ ! -e "$2" ] || { echo "refused: $2 exists"; exit 1; }
ok=$(grep -c -E '^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/]+=*( [A-Za-z0-9._@:+-]{1,80})?$' "$1" || true)
[ "$ok" -ge 1 ] || { echo "no usable public key line in $1 (plain 'type key comment' lines only, no options)"; exit 1; }
! grep -q 'PRIVATE KEY' "$1" || { echo "refused: $1 is a private key; give the .pub file"; exit 1; }
t=$(mktemp -d); trap 'rm -rf "$t"' EXIT
mkdir "$t/seed"
{ printf '\n#UTMSEED-BEGIN v1\n'; grep -E '^(ssh-|ecdsa-|sk-)' "$1"; printf '#UTMSEED-END\n'; } > "$t/seed/authorized_keys"
hdiutil makehybrid -quiet -iso -joliet -default-volume-name UTMSEED -o "$t/seed.iso" "$t/seed"
mv "$t/seed.iso" "$2"; chmod 600 "$2"
echo "written: $2 ($ok key line(s)). Attach it: sh $0 attach $2 <your copy>.utm"
