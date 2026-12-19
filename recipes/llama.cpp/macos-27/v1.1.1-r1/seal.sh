#!/bin/sh
# seal.sh: last step of the build, as the guest user. Removes the build's key, sudo rule, build trees and history,
# turns Remote Login off and shuts down. The account keeps the documented initial password and automatic login.
set -eu
sudo install -m 755 /tmp/verify.sh /usr/local/bin/llama-verify
launchctl bootout "gui/$(id -u)/org.utm-recipes.llama-server" 2>/dev/null || true
dscl . -authonly "$(id -un)" llama && echo "initial_password=ok"
echo "autologin_user=$(defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser 2>/dev/null) kcpassword=$(sudo test -s /etc/kcpassword && echo present || echo missing)"
xcrun --find clang >/dev/null 2>&1 && echo "command_line_tools=kept"
rm -rf "$HOME/.build" "$HOME/.ssh" "$HOME/.zsh_history" "$HOME/.zsh_sessions" "$HOME/.bash_history" "$HOME/.cache" "$HOME/Library/Logs/llama-server.log" /tmp/clt-install.log /tmp/setup.sh /tmp/verify.sh
: > "$HOME/Library/Logs/llama-server.log"
echo "seal=done"
sudo sh -c 'launchctl disable system/com.openssh.sshd; rm -f /etc/ssh/ssh_host_* /etc/sudoers.d/build /tmp/seal.sh; (sleep 3; launchctl bootout system/com.openssh.sshd 2>/dev/null; shutdown -h now) >/dev/null 2>&1 &'
