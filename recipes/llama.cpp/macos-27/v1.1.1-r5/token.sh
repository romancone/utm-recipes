#!/bin/sh
# token.sh: first step in the guest, run once as the guest user "llama" while the build's random password is still
# known. Standard input: that password, one line.
#
# What it is for. macOS gave "llama" a secure token at its first login, and an account with a secure token can only
# get a new password from someone who knows the old one. The image must work the other way round: nobody knows the
# password it ships with, and the owner of an instance sets a fresh one (for the desktop option) without ever
# learning the old one. So the token is moved: a helper account "imagesetup" receives one, then the token of
# "llama" is switched off. After that root can give "llama" a new password at any time. "imagesetup" is then
# disabled and hidden; macOS does not allow deleting the last account that holds a secure token.
#
# No password is ever a command-line argument here: tools read them from a terminal that the feeder script provides.
set -eu
U=llama; H=imagesetup
IFS= read -r P || true; [ ${#P} -ge 20 ] || { echo "token=failed: no build password on standard input"; exit 1; }
export P
sudo install -d -m 755 /usr/local/sbin /usr/local/share/utm-access
sudo tee /usr/local/share/utm-access/feed.exp >/dev/null <<'S'
# feed.exp <program> [arguments]: runs the program on a terminal and answers each of its password prompts with the
# value of the environment variable named in PWVAR. The password never appears in an argument list.
log_user 0; set timeout 60
set pw $env($env(PWVAR))
spawn {*}$argv
expect {
  -re "\[Pp\]assword\[^\r\n\]*:" { after 400; send -- "$pw\r"; exp_continue }
  timeout { catch {exec kill [exp_pid]}; puts "feed: no answer in time"; exit 124 }
  eof
}
lassign [wait] a b c value
exit $value
S
sudo tee /usr/local/sbin/utm-autologin >/dev/null <<'S'
#!/usr/bin/perl
# utm-autologin <user>: makes <user> the automatic-login user with the password given on one line of standard input.
# macOS keeps that password for the login window in /etc/kcpassword (readable by root only) in a fixed, reversible
# encoding; this writes the file the same way macOS does. Root in the guest can therefore read the desktop password.
use strict; my $user = shift or die "usage: utm-autologin <user>\n";
$user =~ /^[a-z][a-z0-9_]{0,30}$/ or die "utm-autologin: bad user name\n";
my @k = (0x7D, 0x89, 0x52, 0x23, 0xD2, 0xBC, 0xDD, 0xEA, 0xA3, 0xB9, 0x1F);
my $p = <STDIN>; defined $p or die "utm-autologin: no password on standard input\n"; chomp $p;
my @b = unpack("C*", $p); push @b, 0; my $n = scalar(@b); my $pad = (12 - ($n % 12)) % 12; my $o = "";
for my $i (0 .. $n - 1) { $o .= chr($b[$i] ^ $k[$i % 11]); }
for my $i ($n .. $n + $pad - 1) { $o .= chr($k[$i % 11]); }
umask 077; open(my $f, ">", "/etc/kcpassword.new") or die "utm-autologin: cannot write\n"; binmode $f; print $f $o; close $f;
rename "/etc/kcpassword.new", "/etc/kcpassword" or die "utm-autologin: cannot replace /etc/kcpassword\n";
system("/usr/bin/defaults", "write", "/Library/Preferences/com.apple.loginwindow", "autoLoginUser", $user) == 0 or die "utm-autologin: cannot set the user\n";
print "autologin_user=$user\n";
S
sudo chmod 755 /usr/local/sbin/utm-autologin; sudo chmod 644 /usr/local/share/utm-access/feed.exp
feed() { sudo --preserve-env=P PWVAR=P /usr/bin/expect /usr/local/share/utm-access/feed.exp "$@" > /tmp/feed.out 2>&1; }
st() { sysadminctl -secureTokenStatus "$1" 2>&1 | grep -o -E 'ENABLED|DISABLED' | head -1; }
# The helper gets the same random password for the few seconds it needs one; the seal replaces it with another
# random value that is never stored.
feed /usr/sbin/sysadminctl -addUser "$H" -fullName "Image setup (disabled)" -admin -password - || { tail -2 /tmp/feed.out; echo "token=failed: the helper account could not be created"; exit 1; }
feed /usr/sbin/sysadminctl -secureTokenOn "$H" -password - -adminUser "$U" -adminPassword - || { tail -2 /tmp/feed.out; echo "token=failed: the helper account did not get a secure token"; exit 1; }
[ "$(st "$H")" = ENABLED ] || { tail -2 /tmp/feed.out; echo "token=failed: the helper account has no secure token"; exit 1; }
feed /usr/sbin/sysadminctl -secureTokenOff "$U" -password - -adminUser "$H" -adminPassword - || { tail -2 /tmp/feed.out; echo "token=failed: the secure token of $U could not be switched off"; exit 1; }
[ "$(st "$U")" = DISABLED ] || { tail -2 /tmp/feed.out; echo "token=failed: $U still has a secure token"; exit 1; }
# Proof that the goal is reached: root sets the password of "llama" (to the value it already has) without the old one.
feed /usr/bin/dscl . -passwd "/Users/$U" || { tail -2 /tmp/feed.out; echo "token=failed: root cannot set the password of $U"; exit 1; }
feed /usr/bin/dscl . -authonly "$U" || { echo "token=failed: the password of $U does not verify"; exit 1; }
P=; unset P; rm -f /tmp/feed.out /tmp/token.sh
sudo dscl . -create "/Users/$H" IsHidden 1
echo "secure_token: $U=$(st "$U") $H=$(st "$H")"
echo "token=done"
