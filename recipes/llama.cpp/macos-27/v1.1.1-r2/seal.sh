#!/bin/sh
# seal.sh: last step of the build, as the guest user. Removes the build's key, sudo rule, build trees and history,
# turns Remote Login off and shuts down. The account keeps automatic login; its password is one nobody knows.
set -eu
sudo install -m 755 /tmp/verify.sh /usr/local/bin/llama-verify
launchctl bootout "gui/$(id -u)/org.utm-recipes.llama-server" 2>/dev/null || true
echo "autologin_user=$(defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser 2>/dev/null) kcpassword=$(sudo test -s /etc/kcpassword && echo present || echo missing)"
xcrun --find clang >/dev/null 2>&1 && echo "command_line_tools=kept"
rm -rf "$HOME/.build" "$HOME/.ssh" "$HOME/.zsh_history" "$HOME/.zsh_sessions" "$HOME/.bash_history" "$HOME/.cache" "$HOME/Library/Logs/llama-server.log" /tmp/clt-install.log /tmp/setup.sh /tmp/verify.sh
: > "$HOME/Library/Logs/llama-server.log"
sudo sh -c 'launchctl disable system/com.openssh.sshd; rm -f /etc/ssh/ssh_host_* /tmp/seal.sh'
# The seal counts only if these hold. build.sh exports nothing unless the last line is seal=done.
[ ! -e "$HOME/.ssh" ] && [ ! -e "$HOME/.build" ] || { echo "seal=failed: the build key or the build tree is still there"; exit 1; }
! ls /etc/ssh/ssh_host_* >/dev/null 2>&1 || { echo "seal=failed: SSH host keys are still there"; exit 1; }
sudo launchctl print-disabled system | grep -q -E '"com.openssh.sshd" => (disabled|true)' || { echo "seal=failed: Remote Login is not disabled"; exit 1; }
[ -x /usr/local/sbin/llama-access-seed ] && [ -f /Library/LaunchDaemons/org.utm-recipes.access-seed.plist ] || { echo "seal=failed: the access seed service is missing"; exit 1; }
sudo test -f /etc/sudoers.d/llama || { echo "seal=failed: the guest user's sudo rule is missing"; exit 1; }
! ls "$HOME"/Models/* >/dev/null 2>&1 || { echo "seal=failed: a model file is in the image"; exit 1; }
sudo rm -f /var/log/llama-access-seed.log
# Last root command: remove the build's sudo rule and schedule the shutdown.
sudo sh -c 'rm -f /etc/sudoers.d/build && { (sleep 3; launchctl bootout system/com.openssh.sshd 2>/dev/null; shutdown -h now) >/dev/null 2>&1 & }' \
  || { echo "seal=failed: the shutdown could not be scheduled"; exit 1; }
echo "seal=done"
