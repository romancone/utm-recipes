#!/bin/sh
# ubuntu.sh <copy.utm> <log-dir> <1|2>: check a running copy of the Ubuntu package that was opened in UTM and started
# with Play. Uses UTM's guest agent channel only (no SSH, no key). Writes start<N>.txt and files beside it.
set -eu
[ $# = 3 ] || { echo "usage: ubuntu.sh <copy.utm> <log-dir> <1|2>"; exit 2; }
P=$(cd "$1" && pwd -P); L=$2; n=$3; mkdir -p "$L"; out="$L/start$n.txt"
MODEL_URL=https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/qwen2.5-0.5b-instruct-q4_k_m.gguf
MODEL_FILE=qwen2.5-0.5b-instruct-q4_k_m.gguf
MODEL_BYTES=491400032
MODEL_SHA256=74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db
say() { printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" | tee -a "$out"; }
fail() { say "RESULT start $n: FAIL ($*)"; exit 1; }
: > "$out"
# The VM to check is the one whose package is the copy, whatever its name.
id=$(osascript -e 'on run argv' -e 'tell application "UTM"' -e 'repeat with v in virtual machines' -e 'try' -e 'set f to POSIX path of (file of v as alias)' -e 'on error' -e 'set f to ""' -e 'end try' \
  -e 'if f is (item 1 of argv) & "/" or f is (item 1 of argv) then return id of v' -e 'end repeat' -e 'return ""' -e 'end tell' -e 'end run' "$P")
[ -n "$id" ] || fail "no VM registered in UTM has its package at the copy's path"
say "vm id=$id package=<copy>/$(basename "$P") status=$(utmctl status "$id")"
[ "$(utmctl status "$id")" = started ] || fail "the copy is not running; open it in UTM and press Play"
q=$(ps -axo args | grep -F "$P/Data/" | grep -v grep | grep -c qemu || true)
say "qemu processes using a disk inside the copy: $q"; [ "$q" -ge 1 ] || fail "no QEMU process uses the copy's disk"
x() { utmctl exec "$id" --cmd /bin/sh -c "$1" 2>&1; }
i=0; until x true >/dev/null 2>&1; do i=$((i+1)); [ $i -gt 60 ] && fail "guest agent did not answer in 180 s"; sleep 3; done
# long: run a script in the guest in the background and wait for its end marker
long() { printf '%s\n' "$1" | utmctl file push "$id" /run/import-step.sh; x 'rm -f /run/import-step.out; nohup sh -c "sh /run/import-step.sh > /run/import-step.tmp 2>&1; echo END rc=\$? >> /run/import-step.tmp; mv /run/import-step.tmp /run/import-step.out" >/dev/null 2>&1 &' >/dev/null
  j=0; until x 'grep -q "^END rc=" /run/import-step.out' >/dev/null 2>&1; do j=$((j+1)); [ $j -gt 200 ] && fail "guest step timed out"; sleep 3; done; x 'cat /run/import-step.out'; }

say "== guest identity and first-run state"
x 'echo "boot_id=$(cat /proc/sys/kernel/random/boot_id)"; . /etc/os-release; echo "guest=$PRETTY_NAME kernel=$(uname -r)"; echo "uptime_s=$(cut -d. -f1 /proc/uptime)"
echo "console_login=$(who | tr -s " " | tr "\n" ";")"; echo "password_state=$(passwd -S llama | cut -d" " -f2)"
echo "ssh=$(systemctl is-active ssh.service 2>/dev/null) socket=$(systemctl is-active ssh.socket 2>/dev/null) authorized_keys=$(ls /home/llama/.ssh/authorized_keys /root/.ssh/authorized_keys 2>/dev/null | wc -l)"
echo "tcp_listeners=$(ss -Hltn | tr -s " " | cut -d" " -f4 | tr "\n" " ")"; echo "cloud_init=$(test -e /etc/cloud/cloud-init.disabled && echo disabled)"
echo "shares_9p=$(grep -c " 9p " /proc/mounts) server_env=$(test -e /etc/llama.cpp/server.env && echo present || echo absent) failed_units=$(systemctl --failed --no-legend | wc -l)"
cat /usr/local/share/llama.cpp/BUILD-INFO' | tee -a "$out"
x 'echo "machine_id=$(cat /etc/machine-id)"; echo "host_key=$(ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub | cut -d" " -f2)"' > "$L/identity-start$n.txt"

if [ "$n" = 1 ]; then
  say "== check without a model, ENV or user script"
  r=$(x 'ls /srv/llama/models | wc -l; sudo -u llama /usr/local/bin/llama-verify; echo "exit=$?"'); echo "$r" | tee -a "$out"
  echo "$r" | grep -q '^guest_ready *yes' || fail "guest not ready"
  echo "$r" | grep -q '^exit=3' || fail "expected exit 3 (guest ready, no model)"
  say "== supply the pinned test model (downloaded inside the running copy)"
  long "cd /srv/llama/models && curl -fL --retry 3 -sS -o $MODEL_FILE.part $MODEL_URL && [ \$(stat -c %s $MODEL_FILE.part) = $MODEL_BYTES ] && echo '$MODEL_SHA256  $MODEL_FILE.part' | sha256sum -c - && chown llama:llama $MODEL_FILE.part && mv $MODEL_FILE.part $MODEL_FILE && ls -l /srv/llama/models" | tee -a "$out" | grep -q '^END rc=0' || fail "model download or checksum"
else
  say "== model from start 1 is still there; nothing is downloaded or rebuilt"
  x "cd /srv/llama/models && echo '$MODEL_SHA256  $MODEL_FILE' | sha256sum -c -" | tee -a "$out" | grep -q ': OK' || fail "model missing or changed"
fi
say "== workload check"
r=$(long 'sudo -u llama /usr/local/bin/llama-verify'); echo "$r" | tee -a "$out"
echo "$r" | grep -q '^END rc=0' || fail "llama-verify"
x 'journalctl -u llama-server -o cat --no-pager -b | grep -E "llama.cpp:|build [0-9]+ \(|device_info|- Vulkan|using device|offload|model buffer size|listening on|model loaded" | head -40' > "$L/server-log-start$n.txt"
cat "$L/server-log-start$n.txt" >> "$out"
say "RESULT start $n: PASS"
if [ "$n" = 1 ]; then say "shutting the guest down"; x 'systemctl poweroff' >/dev/null 2>&1 || true
  i=0; until [ "$(utmctl status "$id")" = stopped ]; do i=$((i+1)); [ $i -gt 60 ] && fail "the guest did not stop"; sleep 3; done; say "stopped"; fi
