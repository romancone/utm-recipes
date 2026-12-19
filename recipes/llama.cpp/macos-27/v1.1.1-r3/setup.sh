#!/bin/sh
# setup.sh: runs once as the guest user (passwordless sudo during the build) inside a fresh macOS 27 guest.
# Installs llama.cpp v1.1.1 with Metal, the Cua Metal capability shim, and the guest's first-login path.
# It downloads no model and stores no user setting: models, settings and scripts belong to the user of the image.
set -eu
LLAMA_REPO=https://github.com/ggml-org/llama.cpp
LLAMA_TAG=v1.1.1
LLAMA_COMMIT=1579b02545274244eb159d204218d8dfab37baf0
# Cua Metal capability shim: lets llama.cpp use its fast Metal kernels on the guest's paravirtual GPU.
SHIM_REPO=https://github.com/trycua/cua
SHIM_COMMIT=043f13c29d1dd501f59e678696ab408d76ecd3e3
SHIM_PATH=libs/lume/metal-capability-shim
RECIPE=llama.cpp/macos-27/v1.1.1-r3
B="$HOME/.build"; mkdir -p "$B"

echo "== build tools"
if ! xcrun --find clang >/dev/null 2>&1; then
  # Headless install of the Command Line Tools through Software Update.
  sudo touch /tmp/.com.apple.dt.CommandLineTools.installondemand.in-progress
  label=$(softwareupdate -l 2>/dev/null | sed -n 's/^.*Label: \(Command Line Tools.*\)$/\1/p' | sort -V | tail -1)
  [ -n "$label" ] || { echo "Software Update offers no Command Line Tools"; exit 1; }
  echo "installing: $label"
  sudo softwareupdate -i "$label" >/tmp/clt-install.log 2>&1 || { tail -5 /tmp/clt-install.log; exit 1; }
  sudo rm -f /tmp/.com.apple.dt.CommandLineTools.installondemand.in-progress
fi
clang --version | head -1
python3 -m venv "$B/venv" && "$B/venv/bin/pip" install -q cmake
"$B/venv/bin/cmake" --version | head -1

echo "== llama.cpp"
git clone -q --depth 1 --branch "$LLAMA_TAG" "$LLAMA_REPO" "$B/llama.cpp" 2>/dev/null
[ "$(git -C "$B/llama.cpp" rev-parse HEAD)" = "$LLAMA_COMMIT" ] || { echo "llama.cpp commit mismatch"; exit 1; }
"$B/venv/bin/cmake" -S "$B/llama.cpp" -B "$B/llama-build" -DCMAKE_BUILD_TYPE=Release -DBUILD_SHARED_LIBS=OFF \
  -DGGML_METAL=ON -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF > "$B/llama-cmake.log"
"$B/venv/bin/cmake" --build "$B/llama-build" --target llama-server -j 4 > "$B/llama-build.log" 2>&1 || { tail -20 "$B/llama-build.log"; exit 1; }
sudo mkdir -p /usr/local/bin /usr/local/lib/llama.cpp /usr/local/share/llama.cpp
sudo install -m 755 "$B/llama-build/bin/llama-server" /usr/local/bin/llama-server
sudo cp "$B/llama.cpp/LICENSE" /usr/local/share/llama.cpp/LICENSE
/usr/local/bin/llama-server --version 2>&1 | head -3

echo "== Metal capability shim"
mkdir -p "$B/cua"; git -C "$B/cua" init -q
git -C "$B/cua" remote add origin "$SHIM_REPO"
git -C "$B/cua" sparse-checkout set "$SHIM_PATH"
git -C "$B/cua" fetch -q --depth 1 --filter=blob:none origin "$SHIM_COMMIT"
git -C "$B/cua" checkout -q FETCH_HEAD
[ "$(git -C "$B/cua" rev-parse HEAD)" = "$SHIM_COMMIT" ] || { echo "shim commit mismatch"; exit 1; }
(cd "$B/cua/$SHIM_PATH" && ./Scripts/build.sh >/dev/null && ./Scripts/verify.sh --no-build >/dev/null)
sudo install -m 755 "$B/cua/$SHIM_PATH/dist/LumeMetalCapabilities-arm64.dylib" "$B/cua/$SHIM_PATH/dist/metal-capabilities" /usr/local/lib/llama.cpp/
git -C "$B/cua" show FETCH_HEAD:LICENSE.md > "$B/shim-license" 2>/dev/null || git -C "$B/cua" show FETCH_HEAD:LICENSE > "$B/shim-license" 2>/dev/null || echo "see $SHIM_REPO at $SHIM_COMMIT" > "$B/shim-license"
sudo cp "$B/shim-license" /usr/local/share/llama.cpp/LICENSE.metal-capability-shim
L=/usr/local/lib/llama.cpp
echo "without shim: $($L/metal-capabilities 1009 2>&1 | grep supports_family)"
echo "with shim:    $(DYLD_INSERT_LIBRARIES=$L/LumeMetalCapabilities-arm64.dylib LUME_METAL_APPLE_FAMILY_MAX=1009 $L/metal-capabilities 1009 2>&1 | grep supports_family)"

sudo tee /usr/local/share/llama.cpp/BUILD-INFO >/dev/null <<S
recipe=$RECIPE
source=$LLAMA_REPO
tag=$LLAMA_TAG
commit=$LLAMA_COMMIT
options=-DGGML_METAL=ON -DBUILD_SHARED_LIBS=OFF -DLLAMA_CURL=OFF -DLLAMA_OPENSSL=OFF
compiler=$(clang --version | head -1)
shim_source=$SHIM_REPO/tree/$SHIM_COMMIT/$SHIM_PATH
shim_sha256=$(shasum -a 256 $L/LumeMetalCapabilities-arm64.dylib | cut -d' ' -f1)
guest_build=$(sw_vers -productVersion) ($(sw_vers -buildVersion))
built=$(date -u +%Y-%m-%dT%H:%M:%SZ)
S

echo "== service"
sudo tee /usr/local/bin/llama-server-start >/dev/null <<'S'
#!/bin/sh
# Starts llama-server with the first *.gguf file in ~/Models, on the guest's loopback address.
# Without a model the guest is ready and the workload is not started: this is not an error.
# Optional, owned by the user: ~/.config/llama.cpp/server.env with LLAMA_MODEL=<file> and LLAMA_ARGS=<extra options>.
: > "$HOME/Library/Logs/llama-server.log"
[ ! -f "$HOME/.config/llama.cpp/server.env" ] || . "$HOME/.config/llama.cpp/server.env"
m=${LLAMA_MODEL:-}
[ -n "$m" ] || m=$(ls "$HOME"/Models/*.gguf 2>/dev/null | head -1)
if [ -z "$m" ]; then echo "llama.cpp: guest ready; no model in ~/Models, workload not started"; exit 0; fi
# The shim is loaded into this one process only. It takes effect only when the Mac that runs the VM has the
# preference com.apple.gpusw.ParavirtualizedGraphics ForceUnrestrictedDeviceFeatureLevel set; otherwise stock Metal is used.
L=/usr/local/lib/llama.cpp
if DYLD_INSERT_LIBRARIES=$L/LumeMetalCapabilities-arm64.dylib LUME_METAL_APPLE_FAMILY_MAX=1009 $L/metal-capabilities 1009 2>&1 | grep -q "supports_family=true"; then
  export DYLD_INSERT_LIBRARIES=$L/LumeMetalCapabilities-arm64.dylib LUME_METAL_APPLE_FAMILY_MAX=1009; echo "llama.cpp: Metal capability shim on"
else echo "llama.cpp: Metal capability shim off (host preference not set), using stock Metal"; fi
# -lv 4 makes the log show the selected device and the number of layers offloaded to it.
exec /usr/local/bin/llama-server -m "$m" --host 127.0.0.1 --port 8080 -ngl 99 -lv 4 ${LLAMA_ARGS:-}
S
sudo tee /usr/local/bin/llama-report >/dev/null <<'S'
#!/bin/sh
# llama-report: run llama-verify in this desktop session and keep the result, so that the image can be checked
# without Remote Login and without a password. The report goes to ~/Library/Logs/llama-verify-report.txt and, when
# the person testing has attached a shared folder to this VM in UTM, also into that folder.
R="$HOME/Library/Logs/llama-verify-report.txt"
{ echo "report $(date -u +%Y-%m-%dT%H:%M:%SZ) boot $(sysctl -n kern.boottime | cut -d' ' -f4 | tr -d ,)"
  /usr/local/bin/llama-verify; echo "exit=$?"
  grep -E "llama.cpp:|LumeMetal|device_info|- MTL|using device|offload|listening on|model loaded" "$HOME/Library/Logs/llama-server.log" 2>/dev/null | head -30; } > "$R" 2>&1
cat "$R"
for d in "/Volumes/My Shared Files" "/Volumes/My Shared Files"/*; do
  [ -d "$d" ] && [ -w "$d" ] && cp "$R" "$d/llama-verify-report-$(date -u +%Y%m%dT%H%M%SZ).txt" 2>/dev/null && echo "report copied to the shared folder: $d" && break
done
S
sudo tee /usr/local/bin/llama-welcome >/dev/null <<'S'
#!/bin/sh
cat <<'T'

  llama.cpp v1.1.1 (Metal) on macOS 27 arm64      recipe: llama.cpp/macos-27/v1.1.1-r3

  You are logged in as "llama" by automatic login. Nothing here needs a password: sudo asks for none.
  The account's own password was made at random when this image was built and thrown away.
  Set your own:           sudo passwd "$USER"    (then switch automatic login on again in
                          System Settings, Users & Groups; macOS makes a new login keychain)
  Access over SSH:        attach an access seed with your public key before starting the VM (see the README)

  Remote Login, the sharing services and AirPlay Receiver are off. llama-server answers on
  127.0.0.1:8080 of this guest only.

  Check the guest:        llama-report     (also saved to ~/Library/Logs/llama-verify-report.txt)
  Add a model:            put a .gguf file into ~/Models (download as *.part, then rename)
                          llama-server starts by itself; check again with: llama-report
  Settings (optional):    ~/.config/llama.cpp/server.env   see /usr/local/share/llama.cpp/README
  Stop this window from opening at login:   touch ~/.config/llama.cpp/welcome-done

T
S
sudo tee /usr/local/share/llama.cpp/README >/dev/null <<'S'
llama-server is started at login by the LaunchAgent org.utm-recipes.llama-server (it needs the logged-in desktop session).
It loads the first *.gguf file in ~/Models and listens on 127.0.0.1:8080.

Optional file ~/.config/llama.cpp/server.env (create it yourself; the image ships none):
  LLAMA_MODEL="$HOME/Models/<file>.gguf"     choose a model when there are several
  LLAMA_ARGS="-c 4096"                       extra llama-server options; later options win
After a change: launchctl kickstart -k gui/$(id -u)/org.utm-recipes.llama-server
Log: ~/Library/Logs/llama-server.log
Speed: on the Mac that runs this VM, set once
  defaults write com.apple.gpusw.ParavirtualizedGraphics ForceUnrestrictedDeviceFeatureLevel -bool true
and restart the VM. Without it llama-server still uses Metal, but several times slower.
Build details: /usr/local/share/llama.cpp/BUILD-INFO
S
printf '#!/bin/sh\nclear; /usr/local/bin/llama-welcome\n/usr/local/bin/llama-report\nexec /bin/zsh -l\n' | sudo tee /usr/local/share/llama.cpp/welcome.command >/dev/null
sudo chmod 755 /usr/local/bin/llama-server-start /usr/local/bin/llama-welcome /usr/local/bin/llama-report /usr/local/share/llama.cpp/welcome.command
mkdir -p "$HOME/Models" "$HOME/Library/LaunchAgents" "$HOME/Library/Logs" "$HOME/.config/llama.cpp"
cat > "$HOME/Library/LaunchAgents/org.utm-recipes.llama-server.plist" <<S
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>org.utm-recipes.llama-server</string>
  <key>ProgramArguments</key><array><string>/usr/local/bin/llama-server-start</string></array>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><dict><key>SuccessfulExit</key><false/></dict>
  <key>WatchPaths</key><array><string>$HOME/Models</string></array>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>WorkingDirectory</key><string>$HOME</string>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/llama-server.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/llama-server.log</string>
</dict></plist>
S
cat > "$HOME/Library/LaunchAgents/org.utm-recipes.welcome.plist" <<S
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>org.utm-recipes.welcome</string>
  <key>ProgramArguments</key><array><string>/bin/sh</string><string>-c</string><string>[ -e "\$HOME/.config/llama.cpp/welcome-done" ] || open -a Terminal /usr/local/share/llama.cpp/welcome.command</string></array>
  <key>RunAtLoad</key><true/>
</dict></plist>
S
echo "== access"
# The console user is the administrator of this guest, as in the Ubuntu image: sudo asks for no password.
# The account's own password is random, made by the build and thrown away; nobody knows it. See the README.
U=$(id -un)
echo "$U ALL=(ALL) NOPASSWD:ALL" | sudo tee /etc/sudoers.d/llama >/dev/null; sudo chmod 440 /etc/sudoers.d/llama
sudo mkdir -p /etc/ssh/sshd_config.d /usr/local/sbin
printf 'PasswordAuthentication no\nKbdInteractiveAuthentication no\n' | sudo tee /etc/ssh/sshd_config.d/050-keys-only.conf >/dev/null
sudo tee /usr/local/sbin/llama-access-seed >/dev/null <<'S'
#!/bin/sh
# llama-access-seed: runs as root at every start. If the designated access seed is attached, its keys become the
# keys of the guest user and Remote Login is switched on, keys only. Without it, or when it is refused, nothing is changed.
#
# Which disk may give access. Only a drive that the launcher (UTM's configuration, written by
# tools/access-seed.sh attach or by a runtime) attached as the access seed. All of these must hold:
#   1. the hypervisor attached it read-only. This is set in the VM configuration, outside the guest; a disk that
#      the guest can write is never a seed, whatever it contains;
#   2. it is a whole disk of at most 8 MiB that holds an ISO 9660 volume named UTMSEED;
#   3. exactly one attached disk meets rules 1 and 2;
#   4. it holds exactly one key block ("#UTMSEED-BEGIN v1" ... "#UTMSEED-END") with plain public-key lines:
#      no options, at most 16 keys.
# Writable disks and larger disks are ignored and never read. If rule 3 or 4 fails the seed is refused: the service
# ends with an error and changes nothing.
#   llama-access-seed --check [root]   says what would be decided and prints the keys; installs nothing
#                                      (root: a folder with dev and a diskutil stand-in, for tests)
set -u
u=llama
CHECK=""; R=""; if [ "${1:-}" = "--check" ]; then CHECK=1; R=${2:-}; fi
DEV="$R/dev"; DU=/usr/sbin/diskutil; [ -z "$R" ] || DU="$R/diskutil"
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
val() { # <key>: the value of that key in $info, the output of "diskutil info -plist"
  printf '%s\n' "$info" | awk -v k="<key>$1</key>" '
    f { v = $0; gsub(/^[ \t]+|[ \t]+$/, "", v)
        if (v ~ /^<(true|false)\/>$/) gsub(/[<\/>]/, "", v); else gsub(/^<[a-z]+>|<\/[a-z]+>$/, "", v)
        print v; exit }
    index($0, k) { f = 1 }'
}
i=0
while :; do
  seeds=""
  for d in "$DEV"/disk[0-9] "$DEV"/disk[0-9][0-9]; do
    [ -e "$d" ] || continue
    n=$(basename "$d"); info=$("$DU" info -plist "$n" 2>/dev/null) || continue
    [ "$(val WholeDisk)" = true ] || continue
    [ "$(val WritableMedia)" = false ] || continue                             # writable: ignored, not read
    size=$(val Size); case "$size" in ''|*[!0-9]*) continue;; esac
    [ "$size" -gt 0 ] && [ "$size" -le "$SEED_MAX_BYTES" ] || continue         # not the size of a seed: ignored, not read
    [ "$(iso_label "$DEV/r$n")" = "$SEED_LABEL" ] || continue
    seeds="$seeds $n"
  done
  i=$((i+1)); [ -z "$seeds" ] && [ -z "$CHECK" ] && [ $i -lt 10 ] || break; sleep 2
done
set -- $seeds
[ $# -ge 1 ] || { say "no access seed attached read-only; nothing changed"; exit 0; }
[ $# = 1 ] || refuse "$# read-only disks are access seed volumes ($*)"
s=$1
keys=$(keys_from "$DEV/r$s")
[ -n "$keys" ] || refuse "$s holds no single block of usable public keys"
if [ -n "$CHECK" ]; then say "seed: $s"; printf '%s\n' "$keys"; exit 0; fi
h="/Users/$u"
install -d -m 700 -o "$u" -g staff "$h/.ssh"
printf '%s\n' "$keys" > "$h/.ssh/authorized_keys.new"
chown "$u:staff" "$h/.ssh/authorized_keys.new"; chmod 600 "$h/.ssh/authorized_keys.new"; mv "$h/.ssh/authorized_keys.new" "$h/.ssh/authorized_keys"
launchctl enable system/com.openssh.sshd
launchctl bootstrap system /System/Library/LaunchDaemons/ssh.plist 2>/dev/null || true
say "$(printf '%s\n' "$keys" | wc -l | tr -d ' ') key(s) installed for $u from $s; Remote Login is on, keys only"
S
sudo chmod 755 /usr/local/sbin/llama-access-seed
sudo tee /Library/LaunchDaemons/org.utm-recipes.access-seed.plist >/dev/null <<'S'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>org.utm-recipes.access-seed</string>
  <key>ProgramArguments</key><array><string>/usr/local/sbin/llama-access-seed</string></array>
  <key>RunAtLoad</key><true/>
  <key>StandardOutPath</key><string>/var/log/llama-access-seed.log</string>
  <key>StandardErrorPath</key><string>/var/log/llama-access-seed.log</string>
</dict></plist>
S
sudo chown root:wheel /Library/LaunchDaemons/org.utm-recipes.access-seed.plist; sudo chmod 644 /Library/LaunchDaemons/org.utm-recipes.access-seed.plist
# Nobody knows the account password, so the screen must never lock and the guest must not sleep.
defaults -currentHost write com.apple.screensaver idleTime -int 0 || true
defaults write com.apple.screensaver askForPassword -int 0 || true
sudo pmset -a sleep 0 displaysleep 0 disksleep 0 >/dev/null 2>&1 || true

# AirPlay Receiver is a macOS default that listens on ports 5000 and 7000. Switch it off for this user.
defaults -currentHost write com.apple.controlcenter AirplayRecieverEnabled -bool false || true
echo "setup=done"
