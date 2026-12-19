#!/bin/sh
# macos.sh <copy.utm> <log-dir> <1|2>: check a running copy of the macOS package that was opened in UTM and started
# with Play. The Apple backend has no guest agent, so the check uses SSH on the Mac's own NAT network with the
# image's documented initial password. Remote Login is off in the image: switch it on in the copy first (README.md).
set -eu
[ $# = 3 ] || { echo "usage: macos.sh <copy.utm> <log-dir> <1|2>"; exit 2; }
P=$(cd "$1" && pwd -P); L=$2; n=$3; mkdir -p "$L"; out="$L/start$n.txt"; T=$(mktemp -d); trap 'rm -rf "$T"' EXIT
MODEL_URL=https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf
MODEL_FILE=qwen2.5-0.5b-instruct-q4_k_m.gguf
MODEL_BYTES=491400032
MODEL_SHA256=74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db
say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$out"; }
fail() { say "RESULT start $n: FAIL ($*)"; exit 1; }
: > "$out"
id=$(osascript -e 'on run argv' -e 'tell application "UTM"' -e 'repeat with v in virtual machines' -e 'try' -e 'set f to POSIX path of (file of v as alias)' -e 'on error' -e 'set f to ""' -e 'end try' \
  -e 'if f is (item 1 of argv) & "/" or f is (item 1 of argv) then return id of v' -e 'end repeat' -e 'return ""' -e 'end tell' -e 'end run' "$P")
[ -n "$id" ] || fail "no VM registered in UTM has its package at the copy's path"
say "vm id=$id package=<copy>/$(basename "$P") status=$(utmctl status "$id")"
[ "$(utmctl status "$id")" = started ] || fail "the copy is not running; open it in UTM and press Play"
mac=$(osascript -e 'tell application "UTM"' -e 'set c to configuration of virtual machine id "'"$id"'"' -e 'return address of item 1 of network interfaces of c' -e 'end tell' | tr 'A-F' 'a-f' | sed -E 's/(^|:)0/\1/g')
i=0; ip=""; until [ -n "$ip" ] && nc -z -G 2 "$ip" 8080 2>/dev/null || { [ -n "$ip" ] && ping -c1 -t2 "$ip" >/dev/null 2>&1; }; do
  i=$((i+1)); [ $i -gt 60 ] && fail "the guest did not appear on the NAT network"; sleep 5
  ip=$(awk -v m="1,$mac" '/ip_address=/{split($0,a,"="); x=a[2]} /hw_address=/{split($0,b,"="); if (b[2]==m) print x}' /var/db/dhcpd_leases | tail -1); done
if [ "$n" = 1 ] && [ ! -f "$L/known_hosts" ]; then
  say "ports before Remote Login is switched on for the check: ssh=$(nc -z -G 2 "$ip" 22 2>/dev/null && echo open || echo closed) inference=$(nc -z -G 2 "$ip" 8080 2>/dev/null && echo open || echo closed)"
  say "waiting for Remote Login to be switched on in the copy (see tests/import/README.md)"
  i=0; until ssh-keyscan -t ed25519 "$ip" 2>/dev/null | awk '$2=="ssh-ed25519"{print $2, $3}' | head -1 > "$T/hk" && [ -s "$T/hk" ]; do i=$((i+1)); [ $i -gt 240 ] && fail "Remote Login was not switched on within 20 minutes"; sleep 5; done
  echo "$ip $(cat "$T/hk")" > "$L/known_hosts"
fi
printf '#!/bin/sh\necho llama\n' > "$T/askpass"; chmod 700 "$T/askpass"
g() { SSH_ASKPASS="$T/askpass" SSH_ASKPASS_REQUIRE=force ssh -o PubkeyAuthentication=no -o PreferredAuthentications=password,keyboard-interactive -o NumberOfPasswordPrompts=1 \
      -o ConnectTimeout=8 -o UserKnownHostsFile="$L/known_hosts" -o StrictHostKeyChecking=yes -o LogLevel=ERROR "llama@$ip" "$@"; }
i=0; until g true 2>/dev/null; do i=$((i+1)); [ $i -gt 40 ] && fail "SSH with the initial password did not work"; sleep 5; done

say "== guest identity and first-run state"
g 'echo "boot=$(sysctl -n kern.boottime | cut -d" " -f4 | tr -d ,)"; echo "guest=macOS $(sw_vers -productVersion) ($(sw_vers -buildVersion))"; echo "console_user=$(stat -f %Su /dev/console)"
echo "autologin=$(defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser 2>/dev/null)"; echo "authorized_keys=$(ls ~/.ssh/authorized_keys 2>/dev/null | wc -l | tr -d " ") sudo_rule=$(ls /etc/sudoers.d 2>/dev/null | tr "\n" " ")"
echo "shares=$(mount | grep -ci virtiofs) server_env=$(test -e ~/.config/llama.cpp/server.env && echo present || echo absent) build_trees=$(ls -d ~/.build ~/llama.cpp 2>/dev/null | wc -l | tr -d " ")"
echo "filevault=$(fdesetup status | head -1)"; echo "welcome_agent=$(launchctl print gui/$(id -u)/org.utm-recipes.welcome 2>/dev/null | grep -c "last exit code")"
echo "tcp_listeners=$(netstat -an -p tcp | awk "/LISTEN/{print \$4}" | sort -u | tr "\n" " ")"; cat /usr/local/share/llama.cpp/BUILD-INFO' | tee -a "$out"

if [ "$n" = 1 ]; then
  say "== check without a model, ENV or user script"
  r=$(g 'ls ~/Models | wc -l | tr -d " "; /usr/local/bin/llama-verify; echo "exit=$?"'); echo "$r" | tee -a "$out"
  echo "$r" | grep -q '^guest_ready *yes' || fail "guest not ready"
  echo "$r" | grep -q '^exit=3' || fail "expected exit 3 (guest ready, no model)"
  say "== supply the pinned test model (downloaded inside the running copy)"
  g "cd ~/Models && curl -fL --retry 3 -sS -o $MODEL_FILE.part $MODEL_URL && [ \$(stat -f %z $MODEL_FILE.part) = $MODEL_BYTES ] && echo '$MODEL_SHA256  $MODEL_FILE.part' | shasum -a 256 -c - && mv $MODEL_FILE.part $MODEL_FILE && ls -l ~/Models" | tee -a "$out" | grep -q ': OK' || fail "model download or checksum"
else
  say "== model from start 1 is still there; nothing is downloaded or rebuilt"
  g "cd ~/Models && echo '$MODEL_SHA256  $MODEL_FILE' | shasum -a 256 -c -" | tee -a "$out" | grep -q ': OK' || fail "model missing or changed"
fi
say "== workload check"
r=$(g '/usr/local/bin/llama-verify; echo "exit=$?"'); echo "$r" | tee -a "$out"
echo "$r" | grep -q '^exit=0' || fail "llama-verify"
g 'grep -E "llama.cpp:|LumeMetal|build [0-9]+ \(|device_info|- MTL|using device|offload|listening on|model loaded" ~/Library/Logs/llama-server.log | head -40' > "$L/server-log-start$n.txt"
cat "$L/server-log-start$n.txt" >> "$out"
say "RESULT start $n: PASS"
if [ "$n" = 1 ]; then say "shutting the guest down"; g "echo llama | sudo -S -p '' shutdown -h now" >/dev/null 2>&1 || true
  i=0; until [ "$(utmctl status "$id")" = stopped ]; do i=$((i+1)); [ $i -gt 80 ] && fail "the guest did not stop"; sleep 3; done; say "stopped"; fi
