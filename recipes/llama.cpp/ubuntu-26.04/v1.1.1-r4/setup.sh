#!/bin/sh
# setup.sh: runs once as root inside a fresh Ubuntu 26.04 arm64 guest. Installs llama.cpp v1.1.1 with Vulkan and
# the guest's first-login path. It downloads no model and stores no user setting: models, settings and scripts
# belong to the user of the image.
set -eu
LLAMA_REPO=https://github.com/ggml-org/llama.cpp
LLAMA_TAG=v1.1.1
LLAMA_COMMIT=1579b02545274244eb159d204218d8dfab37baf0
RECIPE=llama.cpp/ubuntu-26.04/v1.1.1-r4
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1

echo "== packages"
apt-get update -qq
apt-get install -y -qq --no-install-recommends g++ cmake ninja-build git libvulkan-dev glslc spirv-headers \
  mesa-vulkan-drivers libvulkan1 vulkan-tools libgomp1 curl ca-certificates jq qemu-guest-agent >/dev/null
# Optional desktop (off until the owner enables it for an instance, see utm-desktop below) and the guest firewall.
# They are installed at build time because a running instance has no network path to a package mirror by default.
apt-get install -y -qq --no-install-recommends nftables xrdp xorgxrdp xserver-xorg-core dbus-x11 xfce4-session xfwm4 \
  xfdesktop4 xfce4-panel xfce4-settings xfce4-terminal thunar mousepad xfonts-base fonts-dejavu-core adwaita-icon-theme \
  x11-xserver-utils x11-utils wmctrl xdotool >/dev/null
systemctl disable -q --now xrdp.service xrdp-sesman.service 2>/dev/null || true

echo "== llama.cpp"
rm -rf /opt/llama.cpp /opt/llama-build
git clone -q --depth 1 --branch "$LLAMA_TAG" "$LLAMA_REPO" /opt/llama.cpp
[ "$(git -C /opt/llama.cpp rev-parse HEAD)" = "$LLAMA_COMMIT" ] || { echo "llama.cpp commit mismatch"; exit 1; }
cmake -S /opt/llama.cpp -B /opt/llama-build -G Ninja -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
  -DGGML_VULKAN=ON -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF >/tmp/llama-cmake.log
cmake --build /opt/llama-build --target llama-server >/tmp/llama-build.log 2>&1 || { tail -20 /tmp/llama-build.log; exit 1; }
install -m 755 /opt/llama-build/bin/llama-server /usr/local/bin/llama-server
mkdir -p /usr/local/share/llama.cpp
cp /opt/llama.cpp/LICENSE /usr/local/share/llama.cpp/LICENSE
cat > /usr/local/share/llama.cpp/BUILD-INFO <<S
recipe=$RECIPE
source=$LLAMA_REPO
tag=$LLAMA_TAG
commit=$LLAMA_COMMIT
options=-DGGML_VULKAN=ON -DBUILD_SHARED_LIBS=OFF -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF
compiler=$(g++ --version | head -1)
mesa=$(dpkg-query -W -f '${Version}' mesa-vulkan-drivers)
built=$(date -u +%Y-%m-%dT%H:%M:%SZ)
S
rm -rf /opt/llama.cpp /opt/llama-build
/usr/local/bin/llama-server --version 2>&1 | head -3

echo "== service"
id llama-server >/dev/null 2>&1 || useradd --system --no-create-home --shell /usr/sbin/nologin --groups render,video llama-server
mkdir -p /srv/llama/models /etc/llama.cpp; chown llama:llama /srv/llama /srv/llama/models; chmod 755 /srv/llama /srv/llama/models
cat > /usr/local/bin/llama-server-start <<'S'
#!/bin/sh
# Starts llama-server with the first *.gguf file in /srv/llama/models, on the guest's loopback address.
# Without a model the guest is ready and the workload is not started: this is not an error.
# Optional, owned by the user: /etc/llama.cpp/server.env with LLAMA_MODEL=<file> and LLAMA_ARGS=<extra options>.
set -eu
m=${LLAMA_MODEL:-}
[ -n "$m" ] || m=$(ls /srv/llama/models/*.gguf 2>/dev/null | head -1 || true)
if [ -z "$m" ]; then echo "llama.cpp: guest ready; no model in /srv/llama/models, workload not started"; exit 0; fi
# -lv 4 makes the log show the selected device and the number of layers offloaded to it.
exec /usr/local/bin/llama-server -m "$m" --host 127.0.0.1 --port 8080 -ngl 99 -lv 4 ${LLAMA_ARGS:-}
S
chmod 755 /usr/local/bin/llama-server-start
cat > /etc/systemd/system/llama-server.service <<'S'
[Unit]
Description=llama.cpp server (loopback only; starts when a model is present)
After=network.target

[Service]
User=llama-server
SupplementaryGroups=render video
StateDirectory=llama-server
WorkingDirectory=/var/lib/llama-server
Environment=HOME=/var/lib/llama-server
EnvironmentFile=-/etc/llama.cpp/server.env
ExecStart=/usr/local/bin/llama-server-start
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
S
cat > /etc/systemd/system/llama-server.path <<'S'
[Unit]
Description=Start llama-server when a model file appears

[Path]
PathExistsGlob=/srv/llama/models/*.gguf
Unit=llama-server.service

[Install]
WantedBy=multi-user.target
S

echo "== first login"
# Console login without a password: the account's password is locked, so nothing can log in over a network.
mkdir -p /etc/systemd/system/getty@tty1.service.d
cat > /etc/systemd/system/getty@tty1.service.d/autologin.conf <<'S'
[Service]
ExecStart=
ExecStart=-/sbin/agetty --autologin llama --noclear %I $TERM
S
echo 'llama ALL=(ALL) NOPASSWD:ALL' > /etc/sudoers.d/llama; chmod 440 /etc/sudoers.d/llama
usermod -aG render,video llama        # without these groups the user sees only the software renderer
# New SSH host keys on the first start of every copy (seal.sh deletes the build's keys). SSH itself stays off.
cat > /etc/systemd/system/ssh-host-keys.service <<'S'
[Unit]
Description=Create SSH host keys if this copy has none
ConditionPathExists=!/etc/ssh/ssh_host_ed25519_key
Before=ssh.service ssh.socket

[Service]
Type=oneshot
ExecStart=/usr/bin/ssh-keygen -A

[Install]
WantedBy=multi-user.target
S
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' > /etc/ssh/sshd_config.d/10-keys-only.conf
# Where SSH looks for keys from r4 on. Two files per user, both owned by root, each with exactly one writer:
#   owner_keys  written by llama-access-seed at boot from the designated seed (the owner's keys)
#   grant_keys  emptied at every boot, then written as a whole by utm-access-grants (keys the owner granted to others)
# seal.sh puts this file in place as the last step, so that the build's own key keeps working until then.
install -d -m 755 /usr/local/share/utm-access /etc/ssh/utm-access /etc/ssh/utm-access/llama
cat > /usr/local/share/utm-access/20-utm-access.conf <<'S'
AuthorizedKeysFile /etc/ssh/utm-access/%u/owner_keys /etc/ssh/utm-access/%u/grant_keys
AllowUsers llama
PermitRootLogin no
AllowTcpForwarding local
GatewayPorts no
AllowAgentForwarding no
AllowStreamLocalForwarding no
X11Forwarding no
PermitTunnel no
PermitUserEnvironment no
ClientAliveInterval 15
ClientAliveCountMax 4
# Every connection reaches this guest through the Mac, so they all have one source address. A penalty for that
# address would lock out every key because of one failed attempt; the keys themselves are the protection here.
PerSourcePenalties no
S

echo "== access seed"
# Access without a password and without the console: attach a disk that carries your public key. See the README.
cat > /usr/local/sbin/llama-access-seed <<'S'
#!/bin/sh
# llama-access-seed: runs as root at every start. It first empties the granted keys: a grant never survives a boot
# by itself, the owner's tool writes the valid ones again once this boot is ready. Then, if the designated access seed
# is attached, its keys become the owner keys of the user "llama", SSH is switched on (keys only) and the readiness
# marker for this boot is written. Without a seed, or when it is refused, the owner keys are left as they are.
#
# Which disk may give access. Only one: the drive that the launcher (UTM's configuration, written by
# tools/access-seed.sh attach or by a runtime) marked as the access seed. All of these must hold:
#   1. it is a VirtIO drive whose serial number is the seed designation below. UTM derives the serial from the
#      drive's identifier in the VM configuration, so it is set outside the guest and no disk content can claim it;
#   2. exactly one drive has that serial;
#   3. the hypervisor attached it read-only;
#   4. it is small, has no partitions and holds an ISO 9660 volume named UTMSEED;
#   5. it holds exactly one key block ("#UTMSEED-BEGIN v1" ... "#UTMSEED-END") with plain public-key lines:
#      no options, at most 16 keys.
# Every other disk is ignored and never read, whatever it contains. A designated drive that fails rule 2 to 5 is
# refused: the service ends with an error and changes nothing.
#   llama-access-seed --check [root]   says what would be decided and prints the keys; installs nothing
#                                      (root: a folder with sys/block and dev, for tests)
set -u
U=llama
SEED_SERIAL=55544D53454544018000        # first 20 hex digits of the drive identifier 55544D53-4545-4401-8000-000000000001
CHECK=""; R=""; if [ "${1:-}" = "--check" ]; then CHECK=1; R=${2:-}; fi
SYS="$R/sys/block"; DEV="$R/dev"
# -- seed reader: the same text in both guests --
SEED_LABEL=UTMSEED          # ISO 9660 volume name of an access seed
SEED_MAX_BYTES=8388608      # a seed is under 1 MiB; a larger disk is not one and is not read
iso_label() { # <device>: the ISO 9660 volume name on that device, nothing if it holds no ISO 9660 volume
  [ "$(dd if="$1" bs=2048 skip=16 count=1 2>/dev/null | dd bs=1 skip=1 count=5 2>/dev/null | LC_ALL=C tr -d '\000')" = CD001 ] || return 0
  dd if="$1" bs=2048 skip=16 count=1 2>/dev/null | dd bs=1 skip=40 count=32 2>/dev/null | LC_ALL=C tr -d '\000' | sed 's/ *$//'
}
keys_from() { # <device>: the accepted key lines of the seed on that device; nothing unless it holds exactly one key block
  dd if="$1" bs=1048576 count=8 2>/dev/null | LC_ALL=C tr -d '\000\r' | LC_ALL=C awk '
    $0 == "#UTMSEED-BEGIN v1" { b++; on = 1; next }
    $0 == "#UTMSEED-END" { if (on) e++; on = 0; next }
    on { line[++n] = $0 }
    END { if (b == 1 && e == 1) for (i = 1; i <= n; i++) print line[i] }' \
  | LC_ALL=C grep -E '^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/]+=*( [A-Za-z0-9._@:+-]{1,80})?$' | head -16
}
say() { echo "llama-access-seed: $*"; }
refuse() { say "refused: $*. Nothing changed"; exit 1; }
# -- end of seed reader --
D=/etc/ssh/utm-access/$U; READY=/run/utm-access/ready
if [ -z "$CHECK" ]; then
  install -d -m 755 -o root -g root /etc/ssh/utm-access "$D" /run/utm-access
  rm -f "$READY"; : > "$D/grant_keys.new"; chmod 644 "$D/grant_keys.new"; mv "$D/grant_keys.new" "$D/grant_keys"
fi
i=0
while :; do
  seeds=""
  for d in "$SYS"/vd*; do
    [ -r "$d/serial" ] || continue
    [ "$(cat "$d/serial" 2>/dev/null)" = "$SEED_SERIAL" ] || continue        # not designated: ignored, not read
    seeds="$seeds $(basename "$d")"
  done
  i=$((i+1)); [ -z "$seeds" ] && [ -z "$CHECK" ] && [ $i -lt 5 ] || break; sleep 1
done
set -- $seeds
[ $# -ge 1 ] || { say "no designated access seed attached; nothing changed"; exit 0; }
[ $# = 1 ] || refuse "$# drives carry the seed designation ($*)"
s=$1
[ "$(cat "$SYS/$s/ro" 2>/dev/null)" = 1 ] || refuse "$s is designated but not attached read-only"
sectors=$(cat "$SYS/$s/size" 2>/dev/null); case "$sectors" in ''|*[!0-9]*) sectors=0;; esac
[ "$sectors" -gt 0 ] && [ $((sectors * 512)) -le "$SEED_MAX_BYTES" ] || refuse "$s is designated but is not the size of a seed"
for p in "$SYS/$s/$s"[0-9]*; do [ ! -e "$p" ] || refuse "$s is designated but has partitions"; done
[ "$(iso_label "$DEV/$s")" = "$SEED_LABEL" ] || refuse "$s is designated but holds no volume named $SEED_LABEL"
keys=$(keys_from "$DEV/$s")
[ -n "$keys" ] || refuse "$s holds no single block of usable public keys"
if [ -n "$CHECK" ]; then say "seed: $s"; printf '%s\n' "$keys"; exit 0; fi
printf '%s\n' "$keys" > "$D/owner_keys.new"
chown root:root "$D/owner_keys.new"; chmod 644 "$D/owner_keys.new"; mv "$D/owner_keys.new" "$D/owner_keys"
ssh-keygen -A >/dev/null
systemctl enable -q ssh.service 2>/dev/null || true
# Readiness for this boot: written after the owner keys are in place and the grants are empty, before SSH answers.
printf 'boot_id=%s\nowner_keys=%s\n' "$(cat /proc/sys/kernel/random/boot_id)" "$(printf '%s\n' "$keys" | wc -l | tr -d ' ')" > "$READY.new"; mv "$READY.new" "$READY"
systemctl --no-block start ssh.service
say "$(printf '%s\n' "$keys" | wc -l | tr -d ' ') owner key(s) installed for $U from $s; grants emptied; SSH is on, keys only"
S
chmod 755 /usr/local/sbin/llama-access-seed
cat > /etc/systemd/system/llama-access-seed.service <<'S'
[Unit]
Description=Apply an access seed (a disk that carries SSH public keys) if one is attached
After=local-fs.target systemd-udev-settle.service ssh-host-keys.service

[Service]
Type=oneshot
ExecStart=/usr/local/sbin/llama-access-seed

[Install]
WantedBy=multi-user.target
S
echo "== granted keys"
cat > /usr/local/sbin/utm-access-grants <<'S'
#!/bin/sh
# utm-access-grants: the only writer of the granted keys (run as root, by the owner's tool over the owner's SSH key).
#   utm-access-grants status   one line: readiness of this boot, boot ID, number of keys, digest of the granted keys
#   utm-access-grants apply    replaces the granted keys with the lines on standard input, as a whole
# apply refuses until llama-access-seed has finished in this boot, so the two never write at the same time. Every
# line must be a restricted key with an expiry; anything else is refused and nothing is changed.
set -u
U=llama; D=/etc/ssh/utm-access/$U; READY=/run/utm-access/ready
boot=$(cat /proc/sys/kernel/random/boot_id)
ready() { [ -r "$READY" ] && grep -q -x "boot_id=$boot" "$READY"; }
status() {
  ready && r=yes || r=no
  echo "ready=$r boot_id=$boot owner_keys=$(grep -c . "$D/owner_keys" 2>/dev/null || true) grants=$(grep -c . "$D/grant_keys" 2>/dev/null || true) grants_sha256=$(sha256sum < "$D/grant_keys" | cut -d' ' -f1)"
}
LINE='^restrict(,pty)?(,port-forwarding(,permitopen="127\.0\.0\.1:[0-9]{1,5}"){1,4})?(,command="(/usr)?/sbin/nologin")?,expiry-time="[0-9]{12}Z" (ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp(256|384|521)|sk-ssh-ed25519@openssh\.com|sk-ecdsa-sha2-nistp256@openssh\.com) [A-Za-z0-9+/]+=*( [A-Za-z0-9._@:+-]{1,80})?$'
case "${1:-}" in
  status) status ;;
  apply)
    ready || { echo "utm-access-grants: not ready: the access seed has not been applied in this boot"; exit 3; }
    t=$(mktemp "$D/.grant_keys.XXXXXX") || exit 1
    cat > "$t"
    bad=$(LC_ALL=C grep -c -v -E "$LINE" "$t" || true)
    n=$(grep -c . "$t" || true)
    if [ "$bad" != 0 ] || [ "$n" -gt 64 ]; then rm -f "$t"; echo "utm-access-grants: refused: $bad line(s) are not restricted keys with an expiry, or more than 64 keys. Nothing changed"; exit 2; fi
    chown root:root "$t"; chmod 644 "$t"; mv "$t" "$D/grant_keys"
    status ;;
  *) echo "usage: utm-access-grants status|apply"; exit 2 ;;
esac
S
chmod 755 /usr/local/sbin/utm-access-grants

echo "== desktop option"
# A graphical session over RDP for a viewer who comes through an SSH tunnel. Off in the image. xrdp listens on the
# guest's loopback only, so the only way in is a forward through SSH. The session is a separate X session of the
# user "llama" (Xfce), not a mirror of the text console. The login needs a password: the owner's tool sets a fresh
# one per instance on standard input; SSH never accepts it.
sed -i 's|^port=3389$|port=tcp://127.0.0.1:3389|' /etc/xrdp/xrdp.ini
grep -q '^port=tcp://127.0.0.1:3389$' /etc/xrdp/xrdp.ini || { echo "xrdp.ini: the listener line was not found"; exit 1; }
printf '#!/bin/sh\nexec startxfce4\n' > /home/llama/.xsession; chown llama:llama /home/llama/.xsession; chmod 755 /home/llama/.xsession
cat > /usr/local/sbin/utm-desktop <<'S'
#!/bin/sh
# utm-desktop enable|disable|credential|status   (as root)
#   enable      starts the RDP service on 127.0.0.1:3389
#   credential  sets the desktop password of "llama" from one line on standard input (never an argument)
#   disable     stops the service, ends desktop sessions and locks the password again
set -u
U=llama
status() {
  echo "desktop_enabled=$(systemctl is-enabled xrdp.service 2>/dev/null || true) desktop_active=$(systemctl is-active xrdp.service 2>/dev/null || true) password=$(passwd -S $U | cut -d' ' -f2) listeners=$(ss -Hltn 'sport = :3389' | awk '{print $4}' | tr '\n' ',') sessions=$(pgrep -c -u $U -x Xorg || true)"
}
case "${1:-}" in
  enable) systemctl enable -q --now xrdp-sesman.service xrdp.service; status ;;
  credential) IFS= read -r p || true; [ ${#p} -ge 12 ] || { echo "utm-desktop: refused: the credential must have at least 12 characters"; exit 2; }
    printf '%s:%s\n' "$U" "$p" | chpasswd; p=; status ;;
  disable) systemctl disable -q --now xrdp.service xrdp-sesman.service 2>/dev/null || true
    pkill -u $U -x Xorg 2>/dev/null || true; pkill -u $U -x xfce4-session 2>/dev/null || true
    passwd -q -l $U; status ;;
  status) status ;;
  *) echo "usage: utm-desktop enable|disable|credential|status"; exit 2 ;;
esac
S
chmod 755 /usr/local/sbin/utm-desktop

echo "== guest firewall"
# Inbound: SSH only. Outbound: no private, link-local or carrier-NAT address, so the guest cannot reach the Mac's own
# services or devices on the owner's network even when the owner lets it reach the internet. The owner's launcher can
# cut the network outside the guest as well; this rule set is the part that travels with the image. Whoever has root
# in the guest can change it.
cat > /etc/nftables.conf <<'S'
#!/usr/sbin/nft -f
flush ruleset
table inet utm_guard {
  chain input {
    type filter hook input priority 0; policy drop;
    iif lo accept
    ct state established,related accept
    ct state invalid drop
    meta l4proto { icmp, ipv6-icmp } accept
    udp sport 67 udp dport 68 accept
    tcp dport 22 accept
  }
  chain forward { type filter hook forward priority 0; policy drop; }
  chain output {
    type filter hook output priority 0; policy accept;
    oif lo accept
    ct state established,related accept
    meta l4proto ipv6-icmp accept
    ip daddr 10.0.2.3 meta l4proto { tcp, udp } th dport 53 accept
    udp dport 67 accept
    ip daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 169.254.0.0/16, 100.64.0.0/10 } reject with icmp type admin-prohibited
    ip6 daddr { fc00::/7, fe80::/10 } reject with icmpv6 type admin-prohibited
  }
}
S
systemctl enable -q nftables.service
nft -c -f /etc/nftables.conf

cat > /etc/motd <<'S'

  llama.cpp v1.1.1 (Vulkan) on Ubuntu 26.04 arm64   recipe: llama.cpp/ubuntu-26.04/v1.1.1-r4

  You are logged in as "llama" on the console. The account has no password and sudo asks for none.
  Nothing listens on the network: SSH is off, llama-server answers on 127.0.0.1:8080 only, the desktop is off.

  Check the guest:        llama-verify
  Add a model:            copy a .gguf file to /srv/llama/models (download as *.part, then rename)
                          llama-server starts by itself; check again with: llama-verify
  Settings (optional):    /etc/llama.cpp/server.env   see /etc/llama.cpp/README
  Set a password:         sudo passwd llama
  Turn on SSH (keys):     add your key to /etc/ssh/utm-access/llama/owner_keys (as root), then: sudo systemctl enable --now ssh
  Or without the console: attach an access seed with your public key before starting the VM (see the README)

S
cat > /etc/llama.cpp/README <<'S'
llama-server is started by systemd (llama-server.service) as the user "llama-server".
It loads the first *.gguf file in /srv/llama/models and listens on 127.0.0.1:8080.

Optional file /etc/llama.cpp/server.env (create it yourself; the image ships none):
  LLAMA_MODEL=/srv/llama/models/<file>.gguf    choose a model when there are several
  LLAMA_ARGS=-c 4096                           extra llama-server options; later options win
After a change: sudo systemctl restart llama-server
Log: journalctl -u llama-server
Build details: /usr/local/share/llama.cpp/BUILD-INFO
S
systemctl daemon-reload
systemctl enable -q llama-server.service llama-server.path ssh-host-keys.service llama-access-seed.service qemu-guest-agent.service 2>/dev/null || true
systemctl start llama-server.path
echo "setup=done"
