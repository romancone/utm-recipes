#!/bin/sh
# verify.sh: runs inside the guest (installed as /usr/local/bin/llama-verify). Two separate answers:
#   guest readiness     the right llama.cpp build is installed and the Vulkan GPU device is visible
#   workload readiness  with a model present: HTTP 200, the answer 42, the GPU device selected, layers offloaded
# Exit: 0 guest and workload ready; 3 guest ready, no model supplied; 1 a check failed (CPU fallback is a failure).
# Usage: llama-verify [--guest-only]
set -u
WANT_BUILD=1579b02
bad=0; say() { printf '%-22s %s\n' "$1" "$2"; }
. /etc/os-release
say guest "$PRETTY_NAME $(uname -m), kernel $(uname -r)"
ver=$(/usr/local/bin/llama-server --version 2>&1 | grep -m1 '^version:' || true)
say llama.cpp "${ver:-not found}"
echo "$ver" | grep -q "commit $WANT_BUILD)" || { say FAIL "llama-server is not build $WANT_BUILD"; bad=1; }
dev=$(vulkaninfo --summary 2>/dev/null | sed -n 's/^[[:space:]]*deviceName[[:space:]]*= //p' | tr '\n' ';')
say vulkan_devices "${dev:-none}"
echo "$dev" | grep -q "Venus" || { say FAIL "no Venus (virtio-gpu) Vulkan device: the VM display must be virtio-gpu-gl-pci"; bad=1; }
[ $bad = 0 ] && say guest_ready yes || { say guest_ready no; exit 1; }
[ "${1:-}" = "--guest-only" ] && exit 0

if ! ls /srv/llama/models/*.gguf >/dev/null 2>&1 && ! grep -qs '^LLAMA_MODEL=' /etc/llama.cpp/server.env; then
  say workload_ready "no (no model in /srv/llama/models)"; exit 3; fi
i=0; until [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/health)" = 200 ]; do
  i=$((i+1)); [ $i -gt 90 ] && { say FAIL "llama-server did not become healthy in 180 s (journalctl -u llama-server)"; exit 1; }; sleep 2; done
t=$(mktemp)
code=$(curl -s -o "$t" -w '%{http_code}' -H 'Content-Type: application/json' http://127.0.0.1:8080/v1/chat/completions -d '{
  "model": "qwen-pilot",
  "messages": [{"role": "user", "content": "Compute 12 + 30. Begin with the numeric result, then explain it in one sentence."}],
  "temperature": 0, "seed": 42, "max_tokens": 64, "stream": false}')
ans=$(jq -r '.choices[0].message.content' "$t" 2>/dev/null | tr '\n' ' ')
say http "$code"; say answer "$ans"; say tokens_per_second "$(jq -r '.timings.predicted_per_second // "n/a"' "$t" 2>/dev/null)"; rm -f "$t"
[ "$code" = 200 ] || { say FAIL "HTTP status is not 200"; bad=1; }
echo "$ans" | grep -q '42' || { say FAIL "the answer does not contain 42"; bad=1; }
# Device and offload as logged by the serving process since its last start.
log=$(sudo -n journalctl -u llama-server -o cat --no-pager _PID="$(systemctl show -p MainPID --value llama-server)" 2>/dev/null)
using=$(echo "$log" | grep -m1 'using device' | sed 's/.*using device //')
off=$(echo "$log" | grep -m1 -o 'offloaded [0-9]*/[0-9]* layers to GPU')
say device "${using:-none}"; say offload "${off:-none}"
echo "$using" | grep -q '^Vulkan0 (Virtio-GPU Venus' || { say FAIL "the GPU device was not selected (CPU or software fallback)"; bad=1; }
n=$(echo "$off" | sed -n 's|offloaded \([0-9]*\)/.*|\1|p'); m=$(echo "$off" | sed -n 's|offloaded [0-9]*/\([0-9]*\) .*|\1|p')
[ -n "$n" ] && [ "$n" -gt 0 ] && [ "$n" = "$m" ] || { say FAIL "not all layers were offloaded to the GPU"; bad=1; }
[ $bad = 0 ] && { say workload_ready yes; exit 0; }; say workload_ready no; exit 1
