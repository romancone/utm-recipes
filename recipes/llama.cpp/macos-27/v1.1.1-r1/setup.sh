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
RECIPE=llama.cpp/macos-27/v1.1.1-r1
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
sudo tee /usr/local/bin/llama-welcome >/dev/null <<'S'
#!/bin/sh
cat <<'T'

  llama.cpp v1.1.1 (Metal) on macOS 27 arm64      recipe: llama.cpp/macos-27/v1.1.1-r1

  You are logged in as "llama". The initial password is: llama
  Change it:              System Settings > Users & Groups. macOS then switches automatic login
                          off; switch it on again there, because llama-server starts at login.
  Nothing listens on the network: Remote Login and sharing are off, and llama-server
  answers on 127.0.0.1:8080 only.

  Check the guest:        llama-verify
  Add a model:            put a .gguf file into ~/Models (download as *.part, then rename)
                          llama-server starts by itself; check again with: llama-verify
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
printf '#!/bin/sh\nclear; /usr/local/bin/llama-welcome\nexec /bin/zsh -l\n' | sudo tee /usr/local/share/llama.cpp/welcome.command >/dev/null
sudo chmod 755 /usr/local/bin/llama-server-start /usr/local/bin/llama-welcome /usr/local/share/llama.cpp/welcome.command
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
echo "setup=done"
