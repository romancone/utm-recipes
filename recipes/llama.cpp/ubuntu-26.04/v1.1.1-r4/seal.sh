#!/bin/sh
# seal.sh: last step of the build, as root in the guest. Removes everything that belongs to the build or to this one
# machine, then powers off. After it the image has no key, no host key, no machine identity and no build history.
set -eu
install -m 755 /tmp/verify.sh /usr/local/bin/llama-verify
systemctl stop llama-server.service 2>/dev/null || true
rm -rf /home/llama/.ssh /root/.ssh /home/llama/.bash_history /root/.bash_history /home/llama/.cache /root/.cache /home/llama/.sudo_as_admin_successful
rm -f /etc/sudoers.d/90-cloud-init-users
touch /etc/cloud/cloud-init.disabled; rm -rf /var/lib/cloud/instances /var/lib/cloud/instance /var/lib/cloud/data /var/lib/cloud/sem
rm -f /etc/ssh/sshd_config.d/50-cloud-init.conf /etc/ssh/sshd_config.d/60-cloudimg-settings.conf
systemctl disable -q ssh.service ssh.socket 2>/dev/null || true
# From here on SSH reads keys only from the two root-owned files (see setup.sh). Both start empty in every copy.
install -m 644 /usr/local/share/utm-access/20-utm-access.conf /etc/ssh/sshd_config.d/20-utm-access.conf
rm -f /etc/ssh/utm-access/llama/owner_keys /etc/ssh/utm-access/llama/.grant_keys.*; : > /etc/ssh/utm-access/llama/grant_keys
systemctl disable -q --now xrdp.service xrdp-sesman.service 2>/dev/null || true
rm -rf /home/llama/.config /home/llama/.local /home/llama/.Xauthority /home/llama/.xsession-errors /home/llama/.xorgxrdp.*.log /var/log/xrdp*.log
rm -f /etc/ssh/ssh_host_*
apt-get clean; rm -rf /var/lib/apt/lists/* /var/lib/llama-server/.cache /var/lib/llama-server/* /tmp/llama-*.log
rm -f /var/lib/systemd/random-seed /var/lib/dbus/machine-id; : > /etc/machine-id
journalctl --rotate >/dev/null 2>&1 || true; journalctl --vacuum-time=1s >/dev/null 2>&1 || true
find /var/log -type f \( -name '*.log' -o -name '*.gz' -o -name '*.1' -o -name 'wtmp' -o -name 'btmp' -o -name 'lastlog' \) -exec truncate -s 0 {} + 2>/dev/null || true
rm -rf /var/log/journal/* /var/log/cloud-init*.log /var/log/installer 2>/dev/null || true
rm -f /tmp/setup.sh /tmp/seal.sh /tmp/verify.sh
# Overwrite the free space, so that deleted files (the build key, the old host keys, logs) are gone from the disk
# image and not only from the file system. build.sh compacts the image again on the Mac.
# ext4 keeps a reserve that a plain fill cannot reach, and small freed blocks are the last to be reused: set the
# reserve to zero for this last minute, then fill with large and with small writes.
d=$(basename "$(findmnt -n -o SOURCE /)"); echo 0 > "/sys/fs/ext4/$d/reserved_clusters" 2>/dev/null || true
dd if=/dev/zero of=/zero.fill bs=1M 2>/dev/null || true; dd if=/dev/zero of=/zero.fill2 bs=4k 2>/dev/null || true
sync; rm -f /zero.fill /zero.fill2; sync
# The seal counts only if these hold. build.sh exports nothing unless the last line is seal=done.
[ ! -e /home/llama/.ssh ] && [ ! -e /root/.ssh ] || { echo "seal=failed: an SSH folder is still there"; exit 1; }
! ls /etc/ssh/ssh_host_* >/dev/null 2>&1 || { echo "seal=failed: SSH host keys are still there"; exit 1; }
[ ! -s /etc/machine-id ] || { echo "seal=failed: the machine ID is still set"; exit 1; }
[ -e /etc/cloud/cloud-init.disabled ] || { echo "seal=failed: cloud-init is not disabled"; exit 1; }
! systemctl -q is-enabled ssh.service 2>/dev/null && ! systemctl -q is-enabled ssh.socket 2>/dev/null || { echo "seal=failed: SSH is still enabled"; exit 1; }
[ ! -e /etc/ssh/utm-access/llama/owner_keys ] && [ ! -s /etc/ssh/utm-access/llama/grant_keys ] || { echo "seal=failed: access keys are still there"; exit 1; }
ssh-keygen -q -t ed25519 -N '' -f /run/seal-probe-key && sshd -T -h /run/seal-probe-key 2>/dev/null | grep -q -x 'authorizedkeysfile /etc/ssh/utm-access/%u/owner_keys /etc/ssh/utm-access/%u/grant_keys' || { echo "seal=failed: SSH does not read the access key files"; exit 1; }
rm -f /run/seal-probe-key /run/seal-probe-key.pub
! systemctl -q is-enabled xrdp.service 2>/dev/null || { echo "seal=failed: the desktop service is enabled"; exit 1; }
systemctl -q is-enabled nftables.service 2>/dev/null || { echo "seal=failed: the guest firewall is not enabled"; exit 1; }
systemctl -q is-enabled llama-access-seed.service 2>/dev/null || { echo "seal=failed: the access seed service is not enabled"; exit 1; }
[ "$(passwd -S llama | cut -d' ' -f2)" = L ] || { echo "seal=failed: the account has a usable password"; exit 1; }
! ls /srv/llama/models/* >/dev/null 2>&1 || { echo "seal=failed: a model file is in the image"; exit 1; }
systemd-run -q --on-active=3 systemctl poweroff || { echo "seal=failed: the power-off could not be scheduled"; exit 1; }
echo "seal=done"
