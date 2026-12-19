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
# From here on SSH reads keys only from the two root-owned files (see setup.sh). Both start empty in every copy.
sudo install -m 644 /usr/local/share/utm-access/060-utm-access.conf /etc/ssh/sshd_config.d/060-utm-access.conf
sudo sh -c 'rm -f /etc/ssh/utm-access/llama/owner_keys /etc/ssh/utm-access/llama/.grant_keys.*; : > /etc/ssh/utm-access/llama/grant_keys'
# Screen Sharing: off, and nobody is allowed. The switch is turned off with launchctl and not in System Settings,
# so that the permissions a person granted during the build stay in place for the copies.
sudo /usr/local/sbin/utm-desktop disable
# The helper account that holds the secure token: a random password that is never stored, no shell, not an
# administrator, hidden, login disabled. macOS does not allow deleting it.
H=imagesetup
if dscl . -read "/Users/$H" >/dev/null 2>&1; then
  HP=$(openssl rand -base64 30 | tr -d '/+=\n' | cut -c1-28); export HP
  sudo --preserve-env=HP PWVAR=HP /usr/bin/expect /usr/local/share/utm-access/feed.exp /usr/sbin/sysadminctl -resetPasswordFor "$H" -newPassword - >/dev/null 2>&1 || true
  HP=; unset HP
  sudo dseditgroup -o edit -d "$H" -t user admin 2>/dev/null || true
  sudo dscl . -create "/Users/$H" UserShell /usr/bin/false
  sudo dscl . -create "/Users/$H" IsHidden 1
  sudo pwpolicy -u "$H" -disableuser >/dev/null 2>&1 || true
  sudo rm -rf "/Users/$H"
fi
# The seal counts only if these hold. build.sh exports nothing unless the last line is seal=done.
[ ! -e "$HOME/.ssh" ] && [ ! -e "$HOME/.build" ] || { echo "seal=failed: the build key or the build tree is still there"; exit 1; }
! ls /etc/ssh/ssh_host_* >/dev/null 2>&1 || { echo "seal=failed: SSH host keys are still there"; exit 1; }
sudo launchctl print-disabled system | grep -q -E '"com.openssh.sshd" => (disabled|true)' || { echo "seal=failed: Remote Login is not disabled"; exit 1; }
[ -x /usr/local/sbin/llama-access-seed ] && [ -f /Library/LaunchDaemons/org.utm-recipes.access-seed.plist ] || { echo "seal=failed: the access seed service is missing"; exit 1; }
sudo test ! -e /etc/ssh/utm-access/llama/owner_keys && sudo test ! -s /etc/ssh/utm-access/llama/grant_keys || { echo "seal=failed: access keys are still there"; exit 1; }
sudo /usr/local/sbin/utm-desktop status | grep -q "desktop_enabled=disabled desktop_service=not-loaded" || { echo "seal=failed: Screen Sharing is not off"; exit 1; }
[ -f /Library/LaunchDaemons/org.utm-recipes.guard.plist ] || { echo "seal=failed: the guest firewall is missing"; exit 1; }
sysadminctl -secureTokenStatus llama 2>&1 | grep -q DISABLED || { echo "seal=failed: the guest user still has a secure token"; exit 1; }
echo "accounts: $(dscl . -list /Users UniqueID | awk '$2 >= 500 {print $1}' | tr '\n' ' ') screen_sharing_permission=$(sudo /usr/local/sbin/utm-desktop check | cut -d= -f2)"
sudo test -f /etc/sudoers.d/llama || { echo "seal=failed: the guest user's sudo rule is missing"; exit 1; }
! ls "$HOME"/Models/* >/dev/null 2>&1 || { echo "seal=failed: a model file is in the image"; exit 1; }
sudo rm -f /var/log/llama-access-seed.log
# Last root command: remove the build's sudo rule and schedule the shutdown.
sudo sh -c 'rm -f /etc/sudoers.d/build && { (sleep 3; launchctl bootout system/com.openssh.sshd 2>/dev/null; shutdown -h now) >/dev/null 2>&1 & }' \
  || { echo "seal=failed: the shutdown could not be scheduled"; exit 1; }
echo "seal=done"
