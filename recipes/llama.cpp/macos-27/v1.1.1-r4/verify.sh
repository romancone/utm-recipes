#!/bin/sh
# verify.sh: runs inside the guest (installed as /usr/local/bin/llama-verify). Two separate answers:
#   guest readiness     the right llama.cpp build is installed and the paravirtual Metal GPU is present
#   workload readiness  with a model present: HTTP 200, the answer 42, the GPU device selected, layers offloaded
# Exit: 0 guest and workload ready; 3 guest ready, no model supplied; 1 a check failed (CPU fallback is a failure).
# Usage: llama-verify [--guest-only]
set -u
WANT_BUILD=1579b02
LOG="$HOME/Library/Logs/llama-server.log"
bad=0; say() { printf '%-22s %s\n' "$1" "$2"; }
say guest "macOS $(sw_vers -productVersion) ($(sw_vers -buildVersion)) $(uname -m)"
ver=$(/usr/local/bin/llama-server --version 2>&1 | grep -m1 '^version:' || true)
say llama.cpp "${ver:-not found}"
echo "$ver" | grep -q "commit $WANT_BUILD)" || { say FAIL "llama-server is not build $WANT_BUILD"; bad=1; }
L=/usr/local/lib/llama.cpp
# The default Metal device, as reported by the probe that ships with the shim (system_profiler reports no display in a guest).
gpu=$($L/metal-capabilities 1009 2>/dev/null | sed -n 's/^device=//p')
say metal_device "${gpu:-none}"
[ "$gpu" = "Apple Paravirtual device" ] || { say FAIL "the default Metal device is not the Apple paravirtual GPU"; bad=1; }
if DYLD_INSERT_LIBRARIES=$L/LumeMetalCapabilities-arm64.dylib LUME_METAL_APPLE_FAMILY_MAX=1009 $L/metal-capabilities 1009 2>&1 | grep -q "supports_family=true"; then
  say metal_shim "effective"; else say metal_shim "not effective (host preference not set): stock Metal, slower"; fi
[ $bad = 0 ] && say guest_ready yes || { say guest_ready no; exit 1; }
[ "${1:-}" = "--guest-only" ] && exit 0

if ! ls "$HOME"/Models/*.gguf >/dev/null 2>&1 && ! grep -qs '^LLAMA_MODEL=' "$HOME/.config/llama.cpp/server.env"; then
  say workload_ready "no (no model in ~/Models)"; exit 3; fi
i=0; until [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/health)" = 200 ]; do
  i=$((i+1)); [ $i -gt 90 ] && { say FAIL "llama-server did not become healthy in 180 s (see $LOG)"; exit 1; }; sleep 2; done
t=$(mktemp)
code=$(curl -s -o "$t" -w '%{http_code}' -H 'Content-Type: application/json' http://127.0.0.1:8080/v1/chat/completions -d '{
  "model": "qwen-pilot",
  "messages": [{"role": "user", "content": "Compute 12 + 30. Begin with the numeric result, then explain it in one sentence."}],
  "temperature": 0, "seed": 42, "max_tokens": 64, "stream": false}')
ans=$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["choices"][0]["message"]["content"].replace("\n"," "))' "$t" 2>/dev/null)
tps=$(/usr/bin/python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("timings",{}).get("predicted_per_second","n/a"))' "$t" 2>/dev/null)
say http "$code"; say answer "$ans"; say tokens_per_second "$tps"; rm -f "$t"
[ "$code" = 200 ] || { say FAIL "HTTP status is not 200"; bad=1; }
echo "$ans" | grep -q '42' || { say FAIL "the answer does not contain 42"; bad=1; }
# Device and offload as logged by the serving process since its last start (the start script empties the log).
using=$(grep -m1 'using device' "$LOG" | sed 's/.*using device //')
off=$(grep -m1 -o 'offloaded [0-9]*/[0-9]* layers to GPU' "$LOG")
say device "${using:-none}"; say offload "${off:-none}"
echo "$using" | grep -q '^MTL0 (Apple Paravirtual device)' || { say FAIL "the Metal GPU device was not selected (CPU fallback)"; bad=1; }
n=$(echo "$off" | sed -n 's|offloaded \([0-9]*\)/.*|\1|p'); m=$(echo "$off" | sed -n 's|offloaded [0-9]*/\([0-9]*\) .*|\1|p')
[ -n "$n" ] && [ "$n" -gt 0 ] && [ "$n" = "$m" ] || { say FAIL "not all layers were offloaded to the GPU"; bad=1; }
[ $bad = 0 ] && { say workload_ready yes; exit 0; }; say workload_ready no; exit 1
