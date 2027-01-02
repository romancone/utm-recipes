# Debian 13 ARM64 r1 · sources, licenses and notices

This page belongs to the VM image `debian-13-arm64-r1-utm.zip`, built on 2026-12-29 from the recipe in [base-image/debian/13/r1](../../base-image/debian/13/r1) and the source record in [base-image/debian/sources](../../base-image/debian/sources). It says what the image contains, where the source of every part is, and under which terms the parts are passed on.

**This is not an official Debian image.** It is made by this project from Debian's own cloud image and Debian's own packages, and it is not produced, endorsed or supported by the Debian Project. Debian is a registered trademark of Software in the Public Interest, Inc.; the name is used here only to say what the image contains.

## What the image is

| Part | Origin |
| --- | --- |
| Base system | Debian 13 (trixie), the generic ARM64 cloud image, build `20261217-2695`: [debian-13-generic-arm64-20261217-2695.qcow2](https://cloud.debian.org/images/cloud/trixie/20261217-2695/debian-13-generic-arm64-20261217-2695.qcow2), SHA-512 `659b0c994ed75fc74aeeb1b199b25c584caac2128726546343165e9b5bf5598f838cd6ed72c0a8114498722b796bb5cb3b39fce2a7c435f7f431b3ba03b10a9d` |
| Added packages | from Debian's `main` archive for trixie, and the kernel from `trixie-backports/main`, installed by the recipe's `cloud-init.yaml` |
| Kernel | `linux-image-7.3.8+deb13-arm64` 7.3.8-1~bpo13+1 from `trixie-backports/main`, not the kernel of the stable release |
| Workspace | JupyterLab 4.7.0 and its Python packages from PyPI, in an environment of their own on Debian's Python 3.13.5; installed and switched off |
| Workspace helper and service | two small files that the builder writes into the image: the command `utm-workspace` and the unit `utm-workspace@.service`. They are part of [utm-cli](https://github.com/romancone/utm-cli) at commit [`512832b`](https://github.com/romancone/utm-cli/tree/512832b11965bb9b85f145b61bb96dae2a81df38/Sources/UTMCore/Resources/linux), under the Apache License 2.0 |
| Not in the image | no user, password or key; no container image; no model. The recipe adds packages from `main` and `trixie-backports/main` only |

The image holds 401 Debian binary packages, built from 263 source packages, and 90 Python packages. All of them are listed below with their exact versions, as the build recorded them.

## Licenses

The image is a collection of separate works. Each keeps its own license; this project adds none and changes none.

- **Debian packages.** Each package's copyright and license text is in the image at `/usr/share/doc/<package>/copyright`, and the full texts of the common licenses are in `/usr/share/common-licenses/`. They include the GNU General Public License versions 2 and 3, the GNU Lesser General Public License, the Apache License 2.0, and MIT and BSD licenses.
- **Python packages of the workspace.** Each is under its own license; the license of each is in its metadata in the image (`*.dist-info` in the workspace's environment) and on its PyPI page, linked below.
- **The recipe** that produced the image is under the [Apache License 2.0](../../LICENSE) of this repository.
- **No warranty.** The software comes as it is, without warranty of any kind, to the extent the law allows; the licenses above say so in their own words.

## Source code

The complete corresponding source of every Debian package in the image is published by Debian and kept permanently by [Debian Snapshot](https://snapshot.debian.org/). Each link below leads to the source package in exactly the version the image was built from: the `.dsc` file, the upstream source and Debian's changes. This project hosts no copy of that source.

With Debian's own tools, `apt-get source <package>=<version>` fetches the same source from an archive that still carries that version.

The packages were not modified. The image differs from a Debian installation only by what the recipe's `cloud-init.yaml` does, which installs packages, writes configuration and switches services on or off, and by the builder's two workspace files named above.

Two kernels are installed: the one the image runs, from backports, and the one of the cloud image. Each comes as a signed package, whose own source package holds only the signatures; the kernel source itself is the source package `linux` in the same version. Both are in the table: `linux` 7.3.8-1~bpo13+1 and `linux` 6.12.122-1.

### Debian source packages

| Source package and version, on Debian Snapshot | Binary packages in the image, with their versions |
| --- | --- |
| [acl 2.3.2-2](https://snapshot.debian.org/package/acl/2.3.2-2/) | `libacl1` 2.3.2-2+b1 |
| [adduser 3.152](https://snapshot.debian.org/package/adduser/3.152/) | `adduser` 3.152 |
| [apparmor 4.1.0-1](https://snapshot.debian.org/package/apparmor/4.1.0-1/) | `apparmor` 4.1.0-1, `libapparmor1` 4.1.0-1 |
| [apt 3.0.4](https://snapshot.debian.org/package/apt/3.0.4/) | `apt` 3.0.4, `apt-utils` 3.0.4, `libapt-pkg7.0` 3.0.4 |
| [apt-listchanges 4.8](https://snapshot.debian.org/package/apt-listchanges/4.8/) | `apt-listchanges` 4.8 |
| [attr 1:2.5.2-3](https://snapshot.debian.org/package/attr/1%3A2.5.2-3/) | `libattr1` 1:2.5.2-3 |
| [audit 1:4.0.2-2+deb13u1](https://snapshot.debian.org/package/audit/1%3A4.0.2-2%2Bdeb13u1/) | `libaudit-common` 1:4.0.2-2+deb13u1, `libaudit1` 1:4.0.2-2+deb13u1 |
| [base-files 13.8+deb13u8](https://snapshot.debian.org/package/base-files/13.8%2Bdeb13u8/) | `base-files` 13.8+deb13u8 |
| [base-passwd 3.6.7](https://snapshot.debian.org/package/base-passwd/3.6.7/) | `base-passwd` 3.6.7 |
| [bash 5.2.37-2](https://snapshot.debian.org/package/bash/5.2.37-2/) | `bash` 5.2.37-2+b10 |
| [bash-completion 1:2.16.0-7](https://snapshot.debian.org/package/bash-completion/1%3A2.16.0-7/) | `bash-completion` 1:2.16.0-7 |
| [bind9 1:9.20.30-1~deb13u1](https://snapshot.debian.org/package/bind9/1%3A9.20.30-1~deb13u1/) | `bind9-dnsutils` 1:9.20.30-1~deb13u1, `bind9-host` 1:9.20.30-1~deb13u1, `bind9-libs` 1:9.20.30-1~deb13u1 |
| [blinker 1.9.0-1](https://snapshot.debian.org/package/blinker/1.9.0-1/) | `python3-blinker` 1.9.0-1 |
| [brotli 1.1.0-2+deb13u1](https://snapshot.debian.org/package/brotli/1.1.0-2%2Bdeb13u1/) | `libbrotli1` 1.1.0-2+deb13u1 |
| [bzip2 1.0.8-6](https://snapshot.debian.org/package/bzip2/1.0.8-6/) | `libbz2-1.0` 1.0.8-6 |
| [ca-certificates 20250419+deb13u1](https://snapshot.debian.org/package/ca-certificates/20250419%2Bdeb13u1/) | `ca-certificates` 20250419+deb13u1 |
| [cdebconf 0.280](https://snapshot.debian.org/package/cdebconf/0.280/) | `libdebconfclient0` 0.280 |
| [cdrkit 9:1.1.11-4](https://snapshot.debian.org/package/cdrkit/9%3A1.1.11-4/) | `genisoimage` 9:1.1.11-4 |
| [chardet 5.2.0+dfsg-2](https://snapshot.debian.org/package/chardet/5.2.0%2Bdfsg-2/) | `python3-chardet` 5.2.0+dfsg-2 |
| [cloud-init 25.1.4-1+deb13u1](https://snapshot.debian.org/package/cloud-init/25.1.4-1%2Bdeb13u1/) | `cloud-init` 25.1.4-1+deb13u1 |
| [cloud-initramfs-tools 0.18.debian14](https://snapshot.debian.org/package/cloud-initramfs-tools/0.18.debian14/) | `cloud-initramfs-growroot` 0.18.debian14 |
| [cloud-utils 0.33-1](https://snapshot.debian.org/package/cloud-utils/0.33-1/) | `cloud-guest-utils` 0.33-1, `cloud-image-utils` 0.33-1, `cloud-utils` 0.33-1 |
| [configobj 5.0.9-1](https://snapshot.debian.org/package/configobj/5.0.9-1/) | `python3-configobj` 5.0.9-1 |
| [containerd 1.7.24~ds1-6+deb13u2](https://snapshot.debian.org/package/containerd/1.7.24~ds1-6%2Bdeb13u2/) | `containerd` 1.7.24~ds1-6+deb13u2 |
| [coreutils 9.7-3](https://snapshot.debian.org/package/coreutils/9.7-3/) | `coreutils` 9.7-3 |
| [cpio 2.15+dfsg-2](https://snapshot.debian.org/package/cpio/2.15%2Bdfsg-2/) | `cpio` 2.15+dfsg-2 |
| [criu 4.1.1-1](https://snapshot.debian.org/package/criu/4.1.1-1/) | `criu` 4.1.1-1, `libcompel1` 4.1.1-1, `python3-pycriu` 4.1.1-1 |
| [curl 8.14.1-2+deb13u7](https://snapshot.debian.org/package/curl/8.14.1-2%2Bdeb13u7/) | `curl` 8.14.1-2+deb13u7, `libcurl3t64-gnutls` 8.14.1-2+deb13u7, `libcurl4t64` 8.14.1-2+deb13u7 |
| [cyrus-sasl2 2.1.28+dfsg1-9](https://snapshot.debian.org/package/cyrus-sasl2/2.1.28%2Bdfsg1-9/) | `libsasl2-2` 2.1.28+dfsg1-9, `libsasl2-modules-db` 2.1.28+dfsg1-9 |
| [dash 0.5.12-12](https://snapshot.debian.org/package/dash/0.5.12-12/) | `dash` 0.5.12-12 |
| [db5.3 5.3.28+dfsg2-9](https://snapshot.debian.org/package/db5.3/5.3.28%2Bdfsg2-9/) | `libdb5.3t64` 5.3.28+dfsg2-9 |
| [dbus 1.16.6-0+deb13u1](https://snapshot.debian.org/package/dbus/1.16.6-0%2Bdeb13u1/) | `dbus` 1.16.6-0+deb13u1, `dbus-bin` 1.16.6-0+deb13u1, `dbus-daemon` 1.16.6-0+deb13u1, `dbus-session-bus-common` 1.16.6-0+deb13u1, `dbus-system-bus-common` 1.16.6-0+deb13u1, `dbus-user-session` 1.16.6-0+deb13u1, `libdbus-1-3` 1.16.6-0+deb13u1 |
| [dbus-python 1.4.0-1](https://snapshot.debian.org/package/dbus-python/1.4.0-1/) | `python3-dbus` 1.4.0-1 |
| [debconf 1.5.91](https://snapshot.debian.org/package/debconf/1.5.91/) | `debconf` 1.5.91, `python3-debconf` 1.5.91 |
| [debian-archive-keyring 2025.1](https://snapshot.debian.org/package/debian-archive-keyring/2025.1/) | `debian-archive-keyring` 2025.1 |
| [debianutils 5.23.2](https://snapshot.debian.org/package/debianutils/5.23.2/) | `debianutils` 5.23.2 |
| [dh-runit 2.16.4](https://snapshot.debian.org/package/dh-runit/2.16.4/) | `runit-helper` 2.16.4 |
| [dhcpcd 1:10.1.0-11+deb13u5](https://snapshot.debian.org/package/dhcpcd/1%3A10.1.0-11%2Bdeb13u5/) | `dhcpcd-base` 1:10.1.0-11+deb13u5 |
| [diffutils 1:3.10-4](https://snapshot.debian.org/package/diffutils/1%3A3.10-4/) | `diffutils` 1:3.10-4 |
| [distro-info 1.13](https://snapshot.debian.org/package/distro-info/1.13/) | `python3-distro-info` 1.13 |
| [distro-info-data 0.66+deb13u2](https://snapshot.debian.org/package/distro-info-data/0.66%2Bdeb13u2/) | `distro-info-data` 0.66+deb13u2 |
| [docker-buildx 0.13.1+ds1-3](https://snapshot.debian.org/package/docker-buildx/0.13.1%2Bds1-3/) | `docker-buildx` 0.13.1+ds1-3 |
| [docker-compose 2.26.1-4](https://snapshot.debian.org/package/docker-compose/2.26.1-4/) | `docker-compose` 2.26.1-4 |
| [docker.io 26.1.5+dfsg1-9+deb13u1](https://snapshot.debian.org/package/docker.io/26.1.5%2Bdfsg1-9%2Bdeb13u1/) | `docker-cli` 26.1.5+dfsg1-9+deb13u1+b1, `docker.io` 26.1.5+dfsg1-9+deb13u1+b1 |
| [dosfstools 4.2-1.2](https://snapshot.debian.org/package/dosfstools/4.2-1.2/) | `dosfstools` 4.2-1.2 |
| [dpkg 1.22.22](https://snapshot.debian.org/package/dpkg/1.22.22/) | `dpkg` 1.22.22 |
| [dracut 106-6](https://snapshot.debian.org/package/dracut/106-6/) | `dracut-install` 106-6 |
| [duktape 2.7.0-2](https://snapshot.debian.org/package/duktape/2.7.0-2/) | `libduktape207` 2.7.0-2+b2 |
| [e2fsprogs 1.47.2-3](https://snapshot.debian.org/package/e2fsprogs/1.47.2-3/) | `e2fsprogs` 1.47.2-3+b12, `libcom-err2` 1.47.2-3+b12, `libext2fs2t64` 1.47.2-3+b12, `libss2` 1.47.2-3+b12, `logsave` 1.47.2-3+b12 |
| [efivar 38-3.1+deb13u1](https://snapshot.debian.org/package/efivar/38-3.1%2Bdeb13u1/) | `libefiboot1t64` 38-3.1+deb13u1, `libefivar1t64` 38-3.1+deb13u1 |
| [elfutils 0.192-4](https://snapshot.debian.org/package/elfutils/0.192-4/) | `libelf1t64` 0.192-4 |
| [ethtool 1:6.14.2-1](https://snapshot.debian.org/package/ethtool/1%3A6.14.2-1/) | `ethtool` 1:6.14.2-1 |
| [expat 2.9.0-1~deb13u1](https://snapshot.debian.org/package/expat/2.9.0-1~deb13u1/) | `libexpat1` 2.9.0-1~deb13u1 |
| [file 1:5.46-5](https://snapshot.debian.org/package/file/1%3A5.46-5/) | `file` 1:5.46-5, `libmagic-mgc` 1:5.46-5, `libmagic1t64` 1:5.46-5 |
| [findutils 4.10.0-3](https://snapshot.debian.org/package/findutils/4.10.0-3/) | `findutils` 4.10.0-3 |
| [freetype 2.13.3+dfsg-1+deb13u2](https://snapshot.debian.org/package/freetype/2.13.3%2Bdfsg-1%2Bdeb13u2/) | `libfreetype6` 2.13.3+dfsg-1+deb13u2 |
| [fstrm 0.6.1-1](https://snapshot.debian.org/package/fstrm/0.6.1-1/) | `libfstrm0` 0.6.1-1+b3 |
| [fuse3 3.17.2-3](https://snapshot.debian.org/package/fuse3/3.17.2-3/) | `libfuse3-4` 3.17.2-3 |
| [gcc-14 14.2.0-19](https://snapshot.debian.org/package/gcc-14/14.2.0-19/) | `gcc-14-base` 14.2.0-19, `libatomic1` 14.2.0-19, `libgcc-s1` 14.2.0-19, `libstdc++6` 14.2.0-19 |
| [gdbm 1.24-2](https://snapshot.debian.org/package/gdbm/1.24-2/) | `libgdbm-compat4t64` 1.24-2, `libgdbm6t64` 1.24-2 |
| [gdisk 1.0.10-2](https://snapshot.debian.org/package/gdisk/1.0.10-2/) | `gdisk` 1.0.10-2+b1 |
| [gettext 0.23.1-2](https://snapshot.debian.org/package/gettext/0.23.1-2/) | `gettext-base` 0.23.1-2 |
| [git 1:2.47.3-0+deb13u1](https://snapshot.debian.org/package/git/1%3A2.47.3-0%2Bdeb13u1/) | `git` 1:2.47.3-0+deb13u1, `git-man` 1:2.47.3-0+deb13u1 |
| [glib2.0 2.84.4-3~deb13u5](https://snapshot.debian.org/package/glib2.0/2.84.4-3~deb13u5/) | `libglib2.0-0t64` 2.84.4-3~deb13u5 |
| [glibc 2.41-12+deb13u6](https://snapshot.debian.org/package/glibc/2.41-12%2Bdeb13u6/) | `libc-bin` 2.41-12+deb13u6, `libc-l10n` 2.41-12+deb13u6, `libc6` 2.41-12+deb13u6, `locales` 2.41-12+deb13u6 |
| [gmp 2:6.3.0+dfsg-3](https://snapshot.debian.org/package/gmp/2%3A6.3.0%2Bdfsg-3/) | `libgmp10` 2:6.3.0+dfsg-3 |
| [gnutls28 3.8.9-3+deb13u4](https://snapshot.debian.org/package/gnutls28/3.8.9-3%2Bdeb13u4/) | `libgnutls30t64` 3.8.9-3+deb13u4 |
| [gpm 1.20.7-11](https://snapshot.debian.org/package/gpm/1.20.7-11/) | `libgpm2` 1.20.7-11+b2 |
| [grep 3.11-4](https://snapshot.debian.org/package/grep/3.11-4/) | `grep` 3.11-4+b1 |
| [groff 1.23.0-9](https://snapshot.debian.org/package/groff/1.23.0-9/) | `groff-base` 1.23.0-9 |
| [grub-cloud 0.1.1](https://snapshot.debian.org/package/grub-cloud/0.1.1/) | `grub-cloud-arm64` 0.1.1 |
| [grub-efi-arm64-signed 1+2.12+9+deb13u4](https://snapshot.debian.org/package/grub-efi-arm64-signed/1%2B2.12%2B9%2Bdeb13u4/) | `grub-efi-arm64-signed` 1+2.12+9+deb13u4 |
| [grub2 2.12-9+deb13u4](https://snapshot.debian.org/package/grub2/2.12-9%2Bdeb13u4/) | `grub-common` 2.12-9+deb13u4, `grub-efi-arm64-bin` 2.12-9+deb13u4, `grub-efi-arm64-unsigned` 2.12-9+deb13u4, `grub2-common` 2.12-9+deb13u4 |
| [gzip 1.13-1+deb13u1](https://snapshot.debian.org/package/gzip/1.13-1%2Bdeb13u1/) | `gzip` 1.13-1+deb13u1 |
| [hostname 3.25](https://snapshot.debian.org/package/hostname/3.25/) | `hostname` 3.25 |
| [htop 3.4.1-5](https://snapshot.debian.org/package/htop/3.4.1-5/) | `htop` 3.4.1-5 |
| [init-system-helpers 1.69~deb13u1](https://snapshot.debian.org/package/init-system-helpers/1.69~deb13u1/) | `init` 1.69~deb13u1, `init-system-helpers` 1.69~deb13u1 |
| [initramfs-tools 0.148.4](https://snapshot.debian.org/package/initramfs-tools/0.148.4/) | `initramfs-tools` 0.148.4, `initramfs-tools-bin` 0.148.4, `initramfs-tools-core` 0.148.4 |
| [iproute2 6.15.0-1](https://snapshot.debian.org/package/iproute2/6.15.0-1/) | `iproute2` 6.15.0-1 |
| [iptables 1.8.11-2](https://snapshot.debian.org/package/iptables/1.8.11-2/) | `iptables` 1.8.11-2, `libip4tc2` 1.8.11-2, `libip6tc2` 1.8.11-2, `libxtables12` 1.8.11-2 |
| [iputils 3:20240905-3](https://snapshot.debian.org/package/iputils/3%3A20240905-3/) | `iputils-ping` 3:20240905-3 |
| [jansson 2.14-2](https://snapshot.debian.org/package/jansson/2.14-2/) | `libjansson4` 2.14-2+b3 |
| [jemalloc 5.3.0-3](https://snapshot.debian.org/package/jemalloc/5.3.0-3/) | `libjemalloc2` 5.3.0-3 |
| [jinja2 3.1.6-1](https://snapshot.debian.org/package/jinja2/3.1.6-1/) | `python3-jinja2` 3.1.6-1 |
| [jq 1.7.1-6+deb13u4](https://snapshot.debian.org/package/jq/1.7.1-6%2Bdeb13u4/) | `jq` 1.7.1-6+deb13u4, `libjq1` 1.7.1-6+deb13u4 |
| [json-c 0.18+ds-1](https://snapshot.debian.org/package/json-c/0.18%2Bds-1/) | `libjson-c5` 0.18+ds-1 |
| [keyutils 1.6.3-6](https://snapshot.debian.org/package/keyutils/1.6.3-6/) | `libkeyutils1` 1.6.3-6 |
| [klibc 2.0.14-1](https://snapshot.debian.org/package/klibc/2.0.14-1/) | `klibc-utils` 2.0.14-1, `libklibc` 2.0.14-1 |
| [kmod 34.2-2](https://snapshot.debian.org/package/kmod/34.2-2/) | `kmod` 34.2-2, `libkmod2` 34.2-2 |
| [krb5 1.21.3-5+deb13u2](https://snapshot.debian.org/package/krb5/1.21.3-5%2Bdeb13u2/) | `libgssapi-krb5-2` 1.21.3-5+deb13u2, `libk5crypto3` 1.21.3-5+deb13u2, `libkrb5-3` 1.21.3-5+deb13u2, `libkrb5support0` 1.21.3-5+deb13u2 |
| [less 668-1](https://snapshot.debian.org/package/less/668-1/) | `less` 668-1 |
| [libaio 0.3.113-8](https://snapshot.debian.org/package/libaio/0.3.113-8/) | `libaio1t64` 0.3.113-8+b1 |
| [libbpf 1.5.0-3](https://snapshot.debian.org/package/libbpf/1.5.0-3/) | `libbpf1` 1:1.5.0-3 |
| [libbsd 0.12.2-2](https://snapshot.debian.org/package/libbsd/0.12.2-2/) | `libbsd0` 0.12.2-2 |
| [libcap-ng 0.8.5-4](https://snapshot.debian.org/package/libcap-ng/0.8.5-4/) | `libcap-ng0` 0.8.5-4+b1 |
| [libcap2 1:2.75-10+deb13u1](https://snapshot.debian.org/package/libcap2/1%3A2.75-10%2Bdeb13u1/) | `libcap2` 1:2.75-10+deb13u1+b3, `libcap2-bin` 1:2.75-10+deb13u1+b3 |
| [libcbor 0.10.2-2](https://snapshot.debian.org/package/libcbor/0.10.2-2/) | `libcbor0.10` 0.10.2-2 |
| [libdrm 2.4.124-2](https://snapshot.debian.org/package/libdrm/2.4.124-2/) | `libdrm-amdgpu1` 2.4.124-2, `libdrm-common` 2.4.124-2, `libdrm2` 2.4.124-2 |
| [libedit 3.1-20250104-1](https://snapshot.debian.org/package/libedit/3.1-20250104-1/) | `libedit2` 3.1-20250104-1 |
| [liberror-perl 0.17030-1](https://snapshot.debian.org/package/liberror-perl/0.17030-1/) | `liberror-perl` 0.17030-1 |
| [libevent 2.1.13-stable-1~deb13u1](https://snapshot.debian.org/package/libevent/2.1.13-stable-1~deb13u1/) | `libevent-core-2.1-7t64` 2.1.13-stable-1~deb13u1 |
| [libffi 3.4.8-2](https://snapshot.debian.org/package/libffi/3.4.8-2/) | `libffi8` 3.4.8-2 |
| [libfido2 1.15.0-1](https://snapshot.debian.org/package/libfido2/1.15.0-1/) | `libfido2-1` 1.15.0-1+b1 |
| [libidn2 2.3.8-2](https://snapshot.debian.org/package/libidn2/2.3.8-2/) | `libidn2-0` 2.3.8-2 |
| [libintl-perl 1.35-1](https://snapshot.debian.org/package/libintl-perl/1.35-1/) | `libintl-perl` 1.35-1, `libintl-xs-perl` 1.35-1 |
| [libmaxminddb 1.12.2-1](https://snapshot.debian.org/package/libmaxminddb/1.12.2-1/) | `libmaxminddb0` 1.12.2-1 |
| [libmd 1.1.0-2](https://snapshot.debian.org/package/libmd/1.1.0-2/) | `libmd0` 1.1.0-2+b1 |
| [libmnl 1.0.5-3](https://snapshot.debian.org/package/libmnl/1.0.5-3/) | `libmnl0` 1.0.5-3 |
| [libmodule-find-perl 0.17-1](https://snapshot.debian.org/package/libmodule-find-perl/0.17-1/) | `libmodule-find-perl` 0.17-1 |
| [libnet 1.3+dfsg-2](https://snapshot.debian.org/package/libnet/1.3%2Bdfsg-2/) | `libnet1` 1.3+dfsg-2 |
| [libnetfilter-conntrack 1.1.0-1](https://snapshot.debian.org/package/libnetfilter-conntrack/1.1.0-1/) | `libnetfilter-conntrack3` 1.1.0-1 |
| [libnfnetlink 1.0.2-3](https://snapshot.debian.org/package/libnfnetlink/1.0.2-3/) | `libnfnetlink0` 1.0.2-3 |
| [libnftnl 1.2.9-1](https://snapshot.debian.org/package/libnftnl/1.2.9-1/) | `libnftnl11` 1.2.9-1 |
| [libnl3 3.7.0-2](https://snapshot.debian.org/package/libnl3/3.7.0-2/) | `libnl-3-200` 3.7.0-2 |
| [libonig 6.9.9-1](https://snapshot.debian.org/package/libonig/6.9.9-1/) | `libonig5` 6.9.9-1+b1 |
| [libpcap 1.10.5-2](https://snapshot.debian.org/package/libpcap/1.10.5-2/) | `libpcap0.8t64` 1.10.5-2 |
| [libpipeline 1.5.8-1](https://snapshot.debian.org/package/libpipeline/1.5.8-1/) | `libpipeline1` 1.5.8-1 |
| [libpng1.6 1.6.48-1+deb13u6](https://snapshot.debian.org/package/libpng1.6/1.6.48-1%2Bdeb13u6/) | `libpng16-16t64` 1.6.48-1+deb13u6 |
| [libproc-processtable-perl 0.636-1](https://snapshot.debian.org/package/libproc-processtable-perl/0.636-1/) | `libproc-processtable-perl` 0.636-1+b3 |
| [libpsl 0.21.2-1.1](https://snapshot.debian.org/package/libpsl/0.21.2-1.1/) | `libpsl5t64` 0.21.2-1.1+b1 |
| [libseccomp 2.6.0-2](https://snapshot.debian.org/package/libseccomp/2.6.0-2/) | `libseccomp2` 2.6.0-2 |
| [libselinux 3.8.1-1](https://snapshot.debian.org/package/libselinux/3.8.1-1/) | `libselinux1` 3.8.1-1 |
| [libsemanage 3.8.1-1](https://snapshot.debian.org/package/libsemanage/3.8.1-1/) | `libsemanage-common` 3.8.1-1, `libsemanage2` 3.8.1-1 |
| [libsepol 3.8.1-1](https://snapshot.debian.org/package/libsepol/3.8.1-1/) | `libsepol2` 3.8.1-1 |
| [libsodium 1.0.18-1+deb13u1](https://snapshot.debian.org/package/libsodium/1.0.18-1%2Bdeb13u1/) | `libsodium23` 1.0.18-1+deb13u1 |
| [libsort-naturally-perl 1.03-4](https://snapshot.debian.org/package/libsort-naturally-perl/1.03-4/) | `libsort-naturally-perl` 1.03-4 |
| [libssh2 1.11.1-1+deb13u2](https://snapshot.debian.org/package/libssh2/1.11.1-1%2Bdeb13u2/) | `libssh2-1t64` 1.11.1-1+deb13u2 |
| [libtasn1-6 4.20.0-2+deb13u1](https://snapshot.debian.org/package/libtasn1-6/4.20.0-2%2Bdeb13u1/) | `libtasn1-6` 4.20.0-2+deb13u1 |
| [libterm-readkey-perl 2.38-2](https://snapshot.debian.org/package/libterm-readkey-perl/2.38-2/) | `libterm-readkey-perl` 2.38-2+b4 |
| [libtext-charwidth-perl 0.04-11](https://snapshot.debian.org/package/libtext-charwidth-perl/0.04-11/) | `libtext-charwidth-perl` 0.04-11+b4 |
| [libtext-wrapi18n-perl 0.06-10](https://snapshot.debian.org/package/libtext-wrapi18n-perl/0.06-10/) | `libtext-wrapi18n-perl` 0.06-10 |
| [libtirpc 1.3.6+ds-1](https://snapshot.debian.org/package/libtirpc/1.3.6%2Bds-1/) | `libtirpc-common` 1.3.6+ds-1, `libtirpc3t64` 1.3.6+ds-1 |
| [libunistring 1.3-2](https://snapshot.debian.org/package/libunistring/1.3-2/) | `libunistring5` 1.3-2 |
| [liburcu 0.15.2-2](https://snapshot.debian.org/package/liburcu/0.15.2-2/) | `liburcu8t64` 0.15.2-2 |
| [liburing 2.9-1](https://snapshot.debian.org/package/liburing/2.9-1/) | `liburing2` 2.9-1 |
| [libuv1 1.50.0-2](https://snapshot.debian.org/package/libuv1/1.50.0-2/) | `libuv1t64` 1.50.0-2 |
| [libx11 2:1.8.12-1](https://snapshot.debian.org/package/libx11/2%3A1.8.12-1/) | `libx11-6` 2:1.8.12-1, `libx11-data` 2:1.8.12-1, `libx11-xcb1` 2:1.8.12-1 |
| [libxau 1:1.0.11-1](https://snapshot.debian.org/package/libxau/1%3A1.0.11-1/) | `libxau6` 1:1.0.11-1 |
| [libxcb 1.17.0-2](https://snapshot.debian.org/package/libxcb/1.17.0-2/) | `libxcb-dri3-0` 1.17.0-2+b1, `libxcb-present0` 1.17.0-2+b1, `libxcb-randr0` 1.17.0-2+b1, `libxcb-shm0` 1.17.0-2+b1, `libxcb-sync1` 1.17.0-2+b1, `libxcb-xfixes0` 1.17.0-2+b1, `libxcb1` 1.17.0-2+b1 |
| [libxcrypt 1:4.4.38-1](https://snapshot.debian.org/package/libxcrypt/1%3A4.4.38-1/) | `libcrypt1` 1:4.4.38-1 |
| [libxdmcp 1:1.1.5-1](https://snapshot.debian.org/package/libxdmcp/1%3A1.1.5-1/) | `libxdmcp6` 1:1.1.5-1 |
| [libxml2 2.12.7+dfsg+really2.9.14-2.1+deb13u3](https://snapshot.debian.org/package/libxml2/2.12.7%2Bdfsg%2Breally2.9.14-2.1%2Bdeb13u3/) | `libxml2` 2.12.7+dfsg+really2.9.14-2.1+deb13u3 |
| [libxshmfence 1.3.3-1](https://snapshot.debian.org/package/libxshmfence/1.3.3-1/) | `libxshmfence1` 1.3.3-1 |
| [libyaml 0.2.5-2](https://snapshot.debian.org/package/libyaml/0.2.5-2/) | `libyaml-0-2` 0.2.5-2 |
| [libzstd 1.5.7+dfsg-1+deb13u1](https://snapshot.debian.org/package/libzstd/1.5.7%2Bdfsg-1%2Bdeb13u1/) | `libzstd1` 1.5.7+dfsg-1+deb13u1, `zstd` 1.5.7+dfsg-1+deb13u1 |
| [linux 6.12.122-1](https://snapshot.debian.org/package/linux/6.12.122-1/) | the source of the kernel in `linux-image-6.12.122+deb13-arm64` 6.12.122-1, whose signed package is listed under `linux-signed-arm64` |
| [linux 7.3.8-1~bpo13+1](https://snapshot.debian.org/package/linux/7.3.8-1~bpo13%2B1/) | `linux-base-7.3.8+deb13-arm64` 7.3.8-1~bpo13+1, `linux-modules-7.3.8+deb13-arm64` 7.3.8-1~bpo13+1 |
| [linux-base 4.17~bpo13+1](https://snapshot.debian.org/package/linux-base/4.17~bpo13%2B1/) | `linux-base` 4.17~bpo13+1, `linux-sysctl-defaults` 4.17~bpo13+1 |
| [linux-signed-arm64 6.12.122+1](https://snapshot.debian.org/package/linux-signed-arm64/6.12.122%2B1/) | `linux-image-6.12.122+deb13-arm64` 6.12.122-1 |
| [linux-signed-arm64 7.3.8+1~bpo13+1](https://snapshot.debian.org/package/linux-signed-arm64/7.3.8%2B1~bpo13%2B1/) | `linux-base-arm64` 7.3.8-1~bpo13+1, `linux-binary-7.3.8+deb13-arm64` 7.3.8-1~bpo13+1, `linux-image-7.3.8+deb13-arm64` 7.3.8-1~bpo13+1, `linux-image-arm64` 7.3.8-1~bpo13+1, `linux-modules-arm64` 7.3.8-1~bpo13+1 |
| [llvm-toolchain-19 1:19.1.7-3](https://snapshot.debian.org/package/llvm-toolchain-19/1%3A19.1.7-3/) | `libllvm19` 1:19.1.7-3+b1 |
| [lmdb 0.9.31-1](https://snapshot.debian.org/package/lmdb/0.9.31-1/) | `liblmdb0` 0.9.31-1+b2 |
| [lsb-release-minimal 12.1-1](https://snapshot.debian.org/package/lsb-release-minimal/12.1-1/) | `lsb-release` 12.1-1 |
| [lsof 4.99.4+dfsg-2](https://snapshot.debian.org/package/lsof/4.99.4%2Bdfsg-2/) | `liblsof0` 4.99.4+dfsg-2, `lsof` 4.99.4+dfsg-2 |
| [lvm2 2.03.31-2](https://snapshot.debian.org/package/lvm2/2.03.31-2/) | `dmsetup` 2:1.02.205-2, `libdevmapper1.02.1` 2:1.02.205-2 |
| [lz4 1.10.0-4](https://snapshot.debian.org/package/lz4/1.10.0-4/) | `liblz4-1` 1.10.0-4 |
| [man-db 2.13.1-1](https://snapshot.debian.org/package/man-db/2.13.1-1/) | `man-db` 2.13.1-1 |
| [manpages 6.9.1-1](https://snapshot.debian.org/package/manpages/6.9.1-1/) | `manpages` 6.9.1-1 |
| [markupsafe 2.1.5-1](https://snapshot.debian.org/package/markupsafe/2.1.5-1/) | `python3-markupsafe` 2.1.5-1+b4 |
| [mawk 1.3.4.20250131-1](https://snapshot.debian.org/package/mawk/1.3.4.20250131-1/) | `mawk` 1.3.4.20250131-1 |
| [media-types 13.0.0](https://snapshot.debian.org/package/media-types/13.0.0/) | `media-types` 13.0.0 |
| [mesa 25.0.7-2+deb13u1](https://snapshot.debian.org/package/mesa/25.0.7-2%2Bdeb13u1/) | `mesa-vulkan-drivers` 25.0.7-2+deb13u1 |
| [mokutil 0.7.2-1](https://snapshot.debian.org/package/mokutil/0.7.2-1/) | `mokutil` 0.7.2-1 |
| [nano 8.4-1+deb13u1](https://snapshot.debian.org/package/nano/8.4-1%2Bdeb13u1/) | `nano` 8.4-1+deb13u1 |
| [ncurses 6.5+20250216-2](https://snapshot.debian.org/package/ncurses/6.5%2B20250216-2/) | `libncursesw6` 6.5+20250216-2, `libtinfo6` 6.5+20250216-2, `ncurses-base` 6.5+20250216-2, `ncurses-bin` 6.5+20250216-2 |
| [needrestart 3.11-1.1~deb13u2](https://snapshot.debian.org/package/needrestart/3.11-1.1~deb13u2/) | `needrestart` 3.11-1.1~deb13u2 |
| [netbase 6.5](https://snapshot.debian.org/package/netbase/6.5/) | `netbase` 6.5 |
| [netcat-openbsd 1.229-1](https://snapshot.debian.org/package/netcat-openbsd/1.229-1/) | `netcat-openbsd` 1.229-1 |
| [netplan.io 1.1.2-7](https://snapshot.debian.org/package/netplan.io/1.1.2-7/) | `libnetplan1` 1.1.2-7, `netplan-generator` 1.1.2-7, `netplan.io` 1.1.2-7, `python3-netplan` 1.1.2-7 |
| [nettle 3.10.1-1](https://snapshot.debian.org/package/nettle/3.10.1-1/) | `libhogweed6t64` 3.10.1-1, `libnettle8t64` 3.10.1-1 |
| [newt 0.52.25-1](https://snapshot.debian.org/package/newt/0.52.25-1/) | `libnewt0.52` 0.52.25-1, `whiptail` 0.52.25-1 |
| [nftables 1.1.3-1](https://snapshot.debian.org/package/nftables/1.1.3-1/) | `libnftables1` 1.1.3-1 |
| [nghttp2 1.64.0-1.1+deb13u2](https://snapshot.debian.org/package/nghttp2/1.64.0-1.1%2Bdeb13u2/) | `libnghttp2-14` 1.64.0-1.1+deb13u2 |
| [nghttp3 1.8.0-1](https://snapshot.debian.org/package/nghttp3/1.8.0-1/) | `libnghttp3-9` 1.8.0-1 |
| [ngtcp2 1.11.0-1+deb13u1](https://snapshot.debian.org/package/ngtcp2/1.11.0-1%2Bdeb13u1/) | `libngtcp2-16` 1.11.0-1+deb13u1, `libngtcp2-crypto-gnutls8` 1.11.0-1+deb13u1 |
| [numactl 2.0.19-1](https://snapshot.debian.org/package/numactl/2.0.19-1/) | `libnuma1` 2.0.19-1 |
| [openldap 2.6.10+dfsg-1](https://snapshot.debian.org/package/openldap/2.6.10%2Bdfsg-1/) | `libldap2` 2.6.10+dfsg-1 |
| [openssh 1:10.0p1-7+deb13u4](https://snapshot.debian.org/package/openssh/1%3A10.0p1-7%2Bdeb13u4/) | `openssh-client` 1:10.0p1-7+deb13u4, `openssh-server` 1:10.0p1-7+deb13u4, `openssh-sftp-server` 1:10.0p1-7+deb13u4 |
| [openssl 3.5.10-1~deb13u1](https://snapshot.debian.org/package/openssl/3.5.10-1~deb13u1/) | `libssl3t64` 3.5.10-1~deb13u1, `openssl` 3.5.10-1~deb13u1, `openssl-provider-legacy` 3.5.10-1~deb13u1 |
| [p11-kit 0.25.5-3](https://snapshot.debian.org/package/p11-kit/0.25.5-3/) | `libp11-kit0` 0.25.5-3 |
| [pam 1.7.0-5](https://snapshot.debian.org/package/pam/1.7.0-5/) | `libpam-modules` 1.7.0-5, `libpam-modules-bin` 1.7.0-5, `libpam-runtime` 1.7.0-5, `libpam0g` 1.7.0-5 |
| [patch 2.8-2+deb13u1](https://snapshot.debian.org/package/patch/2.8-2%2Bdeb13u1/) | `patch` 2.8-2+deb13u1 |
| [pci.ids 0.0~2025.06.09-1](https://snapshot.debian.org/package/pci.ids/0.0~2025.06.09-1/) | `pci.ids` 0.0~2025.06.09-1 |
| [pciutils 1:3.13.0-2](https://snapshot.debian.org/package/pciutils/1%3A3.13.0-2/) | `libpci3` 1:3.13.0-2, `pciutils` 1:3.13.0-2 |
| [pcre2 10.46-1~deb13u3](https://snapshot.debian.org/package/pcre2/10.46-1~deb13u3/) | `libpcre2-8-0` 10.46-1~deb13u3 |
| [perl 5.40.1-6+deb13u1](https://snapshot.debian.org/package/perl/5.40.1-6%2Bdeb13u1/) | `libperl5.40` 5.40.1-6+deb13u1, `perl` 5.40.1-6+deb13u1, `perl-base` 5.40.1-6+deb13u1, `perl-modules-5.40` 5.40.1-6+deb13u1 |
| [policykit-1 126-2](https://snapshot.debian.org/package/policykit-1/126-2/) | `libpolkit-agent-1-0` 126-2, `libpolkit-gobject-1-0` 126-2, `polkitd` 126-2 |
| [popt 1.19+dfsg-2](https://snapshot.debian.org/package/popt/1.19%2Bdfsg-2/) | `libpopt0` 1.19+dfsg-2 |
| [procps 2:4.0.4-9](https://snapshot.debian.org/package/procps/2%3A4.0.4-9/) | `libproc2-0` 2:4.0.4-9, `procps` 2:4.0.4-9 |
| [protobuf 3.21.12-11+deb13u1](https://snapshot.debian.org/package/protobuf/3.21.12-11%2Bdeb13u1/) | `libprotobuf32t64` 3.21.12-11+deb13u1, `python3-protobuf` 3.21.12-11+deb13u1 |
| [protobuf-c 1.5.1-1](https://snapshot.debian.org/package/protobuf-c/1.5.1-1/) | `libprotobuf-c1` 1.5.1-1 |
| [psmisc 23.7-2](https://snapshot.debian.org/package/psmisc/23.7-2/) | `psmisc` 23.7-2 |
| [pyjwt 2.10.1-2+deb13u1](https://snapshot.debian.org/package/pyjwt/2.10.1-2%2Bdeb13u1/) | `python3-jwt` 2.10.1-2+deb13u1 |
| [python-apt 3.0.0](https://snapshot.debian.org/package/python-apt/3.0.0/) | `python-apt-common` 3.0.0, `python3-apt` 3.0.0 |
| [python-attrs 25.3.0-1](https://snapshot.debian.org/package/python-attrs/25.3.0-1/) | `python3-attr` 25.3.0-1 |
| [python-bcrypt 4.2.0-2.1](https://snapshot.debian.org/package/python-bcrypt/4.2.0-2.1/) | `python3-bcrypt` 4.2.0-2.1+b1 |
| [python-certifi 2025.1.31+ds-1](https://snapshot.debian.org/package/python-certifi/2025.1.31%2Bds-1/) | `python3-certifi` 2025.1.31+ds-1 |
| [python-cffi 1.17.1-3](https://snapshot.debian.org/package/python-cffi/1.17.1-3/) | `python3-cffi-backend` 1.17.1-3 |
| [python-charset-normalizer 3.4.2-1](https://snapshot.debian.org/package/python-charset-normalizer/3.4.2-1/) | `python3-charset-normalizer` 3.4.2-1 |
| [python-cryptography 43.0.0-3+deb13u1](https://snapshot.debian.org/package/python-cryptography/43.0.0-3%2Bdeb13u1/) | `python3-cryptography` 43.0.0-3+deb13u1 |
| [python-debian 1.0.1](https://snapshot.debian.org/package/python-debian/1.0.1/) | `python3-debian` 1.0.1 |
| [python-debianbts 4.1.1](https://snapshot.debian.org/package/python-debianbts/4.1.1/) | `python3-debianbts` 4.1.1 |
| [python-distro 1.9.0-1](https://snapshot.debian.org/package/python-distro/1.9.0-1/) | `python3-distro` 1.9.0-1 |
| [python-idna 3.10-1+deb13u1](https://snapshot.debian.org/package/python-idna/3.10-1%2Bdeb13u1/) | `python3-idna` 3.10-1+deb13u1 |
| [python-json-patch 1.32-5](https://snapshot.debian.org/package/python-json-patch/1.32-5/) | `python3-jsonpatch` 1.32-5 |
| [python-json-pointer 2.4-3](https://snapshot.debian.org/package/python-json-pointer/2.4-3/) | `python3-json-pointer` 2.4-3 |
| [python-jsonschema 4.19.2-6](https://snapshot.debian.org/package/python-jsonschema/4.19.2-6/) | `python3-jsonschema` 4.19.2-6 |
| [python-jsonschema-specifications 2023.12.1-2](https://snapshot.debian.org/package/python-jsonschema-specifications/2023.12.1-2/) | `python3-jsonschema-specifications` 2023.12.1-2 |
| [python-oauthlib 3.2.2-3](https://snapshot.debian.org/package/python-oauthlib/3.2.2-3/) | `python3-oauthlib` 3.2.2-3 |
| [python-pip 25.1.1+dfsg-1](https://snapshot.debian.org/package/python-pip/25.1.1%2Bdfsg-1/) | `python3-pip-whl` 25.1.1+dfsg-1 |
| [python-urllib3 2.3.0-3+deb13u2](https://snapshot.debian.org/package/python-urllib3/2.3.0-3%2Bdeb13u2/) | `python3-urllib3` 2.3.0-3+deb13u2 |
| [python3-defaults 3.13.5-1](https://snapshot.debian.org/package/python3-defaults/3.13.5-1/) | `libpython3-stdlib` 3.13.5-1, `python3` 3.13.5-1, `python3-minimal` 3.13.5-1, `python3-venv` 3.13.5-1 |
| [python3.13 3.13.5-2+deb13u5](https://snapshot.debian.org/package/python3.13/3.13.5-2%2Bdeb13u5/) | `libpython3.13-minimal` 3.13.5-2+deb13u5, `libpython3.13-stdlib` 3.13.5-2+deb13u5, `python3.13` 3.13.5-2+deb13u5, `python3.13-minimal` 3.13.5-2+deb13u5, `python3.13-venv` 3.13.5-2+deb13u5 |
| [pyyaml 6.0.2-1](https://snapshot.debian.org/package/pyyaml/6.0.2-1/) | `python3-yaml` 6.0.2-1+b2 |
| [qemu 1:10.0.13+ds-0+deb13u1](https://snapshot.debian.org/package/qemu/1%3A10.0.13%2Bds-0%2Bdeb13u1/) | `qemu-guest-agent` 1:10.0.13+ds-0+deb13u1, `qemu-utils` 1:10.0.13+ds-0+deb13u1 |
| [readline 8.2-6](https://snapshot.debian.org/package/readline/8.2-6/) | `libreadline8t64` 8.2-6, `readline-common` 8.2-6 |
| [referencing 0.36.2-1](https://snapshot.debian.org/package/referencing/0.36.2-1/) | `python3-referencing` 0.36.2-1 |
| [reportbug 13.2.0](https://snapshot.debian.org/package/reportbug/13.2.0/) | `python3-reportbug` 13.2.0, `reportbug` 13.2.0 |
| [requests 2.32.3+dfsg-5+deb13u1](https://snapshot.debian.org/package/requests/2.32.3%2Bdfsg-5%2Bdeb13u1/) | `python3-requests` 2.32.3+dfsg-5+deb13u1 |
| [rpds-py 0.21.0-2](https://snapshot.debian.org/package/rpds-py/0.21.0-2/) | `python3-rpds-py` 0.21.0-2+b1 |
| [rsync 3.5.0+ds1-0+deb13u2](https://snapshot.debian.org/package/rsync/3.5.0%2Bds1-0%2Bdeb13u2/) | `rsync` 3.5.0+ds1-0+deb13u2 |
| [rtmpdump 2.4+20151223.gitfa8646d.1-2](https://snapshot.debian.org/package/rtmpdump/2.4%2B20151223.gitfa8646d.1-2/) | `librtmp1` 2.4+20151223.gitfa8646d.1-2+b5 |
| [runc 1.1.15+ds1-2+deb13u1](https://snapshot.debian.org/package/runc/1.1.15%2Bds1-2%2Bdeb13u1/) | `runc` 1.1.15+ds1-2+deb13u1 |
| [rust-sequoia-sqv 1.3.0-3](https://snapshot.debian.org/package/rust-sequoia-sqv/1.3.0-3/) | `sqv` 1.3.0-3+b2 |
| [screen 4.9.1-3](https://snapshot.debian.org/package/screen/4.9.1-3/) | `screen` 4.9.1-3 |
| [sed 4.9-2+deb13u1](https://snapshot.debian.org/package/sed/4.9-2%2Bdeb13u1/) | `sed` 4.9-2+deb13u1 |
| [sensible-utils 0.0.25](https://snapshot.debian.org/package/sensible-utils/0.0.25/) | `sensible-utils` 0.0.25 |
| [setuptools 78.1.1-0.1](https://snapshot.debian.org/package/setuptools/78.1.1-0.1/) | `python3-setuptools-whl` 78.1.1-0.1 |
| [sgml-base 1.31+nmu1](https://snapshot.debian.org/package/sgml-base/1.31%2Bnmu1/) | `sgml-base` 1.31+nmu1 |
| [shadow 1:4.17.5-0+deb13u1](https://snapshot.debian.org/package/shadow/1%3A4.17.5-0%2Bdeb13u1/) | `login.defs` 1:4.17.5-0+deb13u1, `passwd` 1:4.17.5-0+deb13u1 |
| [shim 16.1-2~deb13u1](https://snapshot.debian.org/package/shim/16.1-2~deb13u1/) | `shim-unsigned` 16.1-2~deb13u1 |
| [shim-helpers-arm64-signed 1+16.1+2~deb13u1](https://snapshot.debian.org/package/shim-helpers-arm64-signed/1%2B16.1%2B2~deb13u1/) | `shim-helpers-arm64-signed` 1+16.1+2~deb13u1 |
| [shim-signed 1.51~1+deb13u1](https://snapshot.debian.org/package/shim-signed/1.51~1%2Bdeb13u1/) | `shim-signed` 1.51~1+deb13u1+16.1-2~deb13u1, `shim-signed-common` 1.51~1+deb13u1+16.1-2~deb13u1 |
| [slang2 2.3.3-5](https://snapshot.debian.org/package/slang2/2.3.3-5/) | `libslang2` 2.3.3-5+b2 |
| [socat 1.8.0.3-1+deb13u1](https://snapshot.debian.org/package/socat/1.8.0.3-1%2Bdeb13u1/) | `socat` 1.8.0.3-1+deb13u1 |
| [sqlite3 3.46.1-7+deb13u2](https://snapshot.debian.org/package/sqlite3/3.46.1-7%2Bdeb13u2/) | `libsqlite3-0` 3.46.1-7+deb13u2 |
| [ssh-import-id 5.10-3](https://snapshot.debian.org/package/ssh-import-id/5.10-3/) | `ssh-import-id` 5.10-3 |
| [sudo 1.9.16p2-3+deb13u5](https://snapshot.debian.org/package/sudo/1.9.16p2-3%2Bdeb13u5/) | `sudo` 1.9.16p2-3+deb13u5 |
| [systemd 257.13-1~deb13u1](https://snapshot.debian.org/package/systemd/257.13-1~deb13u1/) | `libnss-myhostname` 257.13-1~deb13u1, `libnss-resolve` 257.13-1~deb13u1, `libpam-systemd` 257.13-1~deb13u1, `libsystemd-shared` 257.13-1~deb13u1, `libsystemd0` 257.13-1~deb13u1, `libudev1` 257.13-1~deb13u1, `systemd` 257.13-1~deb13u1, `systemd-resolved` 257.13-1~deb13u1, `systemd-sysv` 257.13-1~deb13u1, `systemd-timesyncd` 257.13-1~deb13u1, `udev` 257.13-1~deb13u1 |
| [sysvinit 3.14-4](https://snapshot.debian.org/package/sysvinit/3.14-4/) | `sysvinit-utils` 3.14-4 |
| [tar 1.35+dfsg-3.1](https://snapshot.debian.org/package/tar/1.35%2Bdfsg-3.1/) | `tar` 1.35+dfsg-3.1 |
| [tcp-wrappers 7.6.q-36](https://snapshot.debian.org/package/tcp-wrappers/7.6.q-36/) | `libwrap0` 7.6.q-36 |
| [tcpdump 4.99.5-2](https://snapshot.debian.org/package/tcpdump/4.99.5-2/) | `tcpdump` 4.99.5-2 |
| [tini 0.19.0-3](https://snapshot.debian.org/package/tini/0.19.0-3/) | `tini` 0.19.0-3+b8 |
| [tmux 3.5a-3](https://snapshot.debian.org/package/tmux/3.5a-3/) | `tmux` 3.5a-3 |
| [traceroute 1:2.1.6-1](https://snapshot.debian.org/package/traceroute/1%3A2.1.6-1/) | `traceroute` 1:2.1.6-1 |
| [tzdata 2026f-0+deb13u1](https://snapshot.debian.org/package/tzdata/2026f-0%2Bdeb13u1/) | `tzdata` 2026f-0+deb13u1 |
| [ucf 3.0052](https://snapshot.debian.org/package/ucf/3.0052/) | `ucf` 3.0052 |
| [uchardet 0.0.8-1](https://snapshot.debian.org/package/uchardet/0.0.8-1/) | `libuchardet0` 0.0.8-1+b2 |
| [unattended-upgrades 2.12](https://snapshot.debian.org/package/unattended-upgrades/2.12/) | `unattended-upgrades` 2.12 |
| [unzip 6.0-29+deb13u1](https://snapshot.debian.org/package/unzip/6.0-29%2Bdeb13u1/) | `unzip` 6.0-29+deb13u1 |
| [util-linux 2.41.5-0+deb13u1](https://snapshot.debian.org/package/util-linux/2.41.5-0%2Bdeb13u1/) | `bsdextrautils` 2.41.5-0+deb13u1, `bsdutils` 1:2.41.5-0+deb13u1, `eject` 2.41.5-0+deb13u1, `fdisk` 2.41.5-0+deb13u1, `libblkid1` 2.41.5-0+deb13u1, `libfdisk1` 2.41.5-0+deb13u1, `liblastlog2-2` 2.41.5-0+deb13u1, `libmount1` 2.41.5-0+deb13u1, `libsmartcols1` 2.41.5-0+deb13u1, `libuuid1` 2.41.5-0+deb13u1, `login` 1:4.16.0-2+really2.41.5-0+deb13u1, `mount` 2.41.5-0+deb13u1, `util-linux` 2.41.5-0+deb13u1, `uuid-runtime` 2.41.5-0+deb13u1 |
| [vim 2:9.1.1230-2+deb13u2](https://snapshot.debian.org/package/vim/2%3A9.1.1230-2%2Bdeb13u2/) | `vim` 2:9.1.1230-2+deb13u2, `vim-common` 2:9.1.1230-2+deb13u2, `vim-runtime` 2:9.1.1230-2+deb13u2, `vim-tiny` 2:9.1.1230-2+deb13u2 |
| [vulkan-loader 1.4.309.0-1](https://snapshot.debian.org/package/vulkan-loader/1.4.309.0-1/) | `libvulkan1` 1.4.309.0-1 |
| [vulkan-tools 1.4.304.0+dfsg1-1](https://snapshot.debian.org/package/vulkan-tools/1.4.304.0%2Bdfsg1-1/) | `vulkan-tools` 1.4.304.0+dfsg1-1 |
| [wayland 1.23.1-3](https://snapshot.debian.org/package/wayland/1.23.1-3/) | `libwayland-client0` 1.23.1-3 |
| [wget 1.25.0-2](https://snapshot.debian.org/package/wget/1.25.0-2/) | `wget` 1.25.0-2 |
| [wtmpdb 0.73.0-3+deb13u1](https://snapshot.debian.org/package/wtmpdb/0.73.0-3%2Bdeb13u1/) | `libwtmpdb0` 0.73.0-3+deb13u1 |
| [xml-core 0.19](https://snapshot.debian.org/package/xml-core/0.19/) | `xml-core` 0.19 |
| [xxhash 0.8.3-2](https://snapshot.debian.org/package/xxhash/0.8.3-2/) | `libxxhash0` 0.8.3-2 |
| [xz-utils 5.8.1-1+deb13u2](https://snapshot.debian.org/package/xz-utils/5.8.1-1%2Bdeb13u2/) | `liblzma5` 5.8.1-1+deb13u2, `xz-utils` 5.8.1-1+deb13u2 |
| [z3 4.13.3-1](https://snapshot.debian.org/package/z3/4.13.3-1/) | `libz3-4` 4.13.3-1 |
| [zip 3.0-15+deb13u1](https://snapshot.debian.org/package/zip/3.0-15%2Bdeb13u1/) | `zip` 3.0-15+deb13u1 |
| [zlib 1:1.3.dfsg+really1.3.1-1+deb13u1](https://snapshot.debian.org/package/zlib/1%3A1.3.dfsg%2Breally1.3.1-1%2Bdeb13u1/) | `zlib1g` 1:1.3.dfsg+really1.3.1-1+deb13u1 |

### Python packages of the workspace

Installed from [PyPI](https://pypi.org/) as published there. Each link leads to the exact version, with its source distribution where the project publishes one.

| Package | Version |
| --- | --- |
| [anyio](https://pypi.org/project/anyio/4.16.0/) | 4.16.0 |
| [argon2-cffi](https://pypi.org/project/argon2-cffi/25.1.0/) | 25.1.0 |
| [argon2-cffi-bindings](https://pypi.org/project/argon2-cffi-bindings/26.2.0/) | 26.2.0 |
| [arrow](https://pypi.org/project/arrow/1.4.0/) | 1.4.0 |
| [asttokens](https://pypi.org/project/asttokens/3.0.2/) | 3.0.2 |
| [async-lru](https://pypi.org/project/async-lru/2.5.0/) | 2.5.0 |
| [attrs](https://pypi.org/project/attrs/26.1.0/) | 26.1.0 |
| [babel](https://pypi.org/project/babel/2.19.0/) | 2.19.0 |
| [beautifulsoup4](https://pypi.org/project/beautifulsoup4/4.15.0/) | 4.15.0 |
| [certifi](https://pypi.org/project/certifi/2026.11.20/) | 2026.11.20 |
| [cffi](https://pypi.org/project/cffi/2.1.1/) | 2.1.1 |
| [charset-normalizer](https://pypi.org/project/charset-normalizer/3.5.3/) | 3.5.3 |
| [comm](https://pypi.org/project/comm/0.2.3/) | 0.2.3 |
| [debugpy](https://pypi.org/project/debugpy/1.8.23/) | 1.8.23 |
| [defusedxml](https://pypi.org/project/defusedxml/0.7.1/) | 0.7.1 |
| [executing](https://pypi.org/project/executing/2.3.0/) | 2.3.0 |
| [fastjsonschema](https://pypi.org/project/fastjsonschema/2.22.3/) | 2.22.3 |
| [fqdn](https://pypi.org/project/fqdn/1.6.0/) | 1.6.0 |
| [h11](https://pypi.org/project/h11/0.16.0/) | 0.16.0 |
| [httpcore2](https://pypi.org/project/httpcore2/2.18.4/) | 2.18.4 |
| [httpx2](https://pypi.org/project/httpx2/2.18.4/) | 2.18.4 |
| [idna](https://pypi.org/project/idna/3.22/) | 3.22 |
| [ipykernel](https://pypi.org/project/ipykernel/7.4.0/) | 7.4.0 |
| [ipython](https://pypi.org/project/ipython/9.19.1/) | 9.19.1 |
| [ipython_pygments_lexers](https://pypi.org/project/ipython_pygments_lexers/1.2.0/) | 1.2.0 |
| [isoduration](https://pypi.org/project/isoduration/20.11.0/) | 20.11.0 |
| [jedi](https://pypi.org/project/jedi/0.20.2/) | 0.20.2 |
| [Jinja2](https://pypi.org/project/Jinja2/3.1.6/) | 3.1.6 |
| [json5](https://pypi.org/project/json5/0.18.0/) | 0.18.0 |
| [jsonpointer](https://pypi.org/project/jsonpointer/3.13/) | 3.13 |
| [jsonschema](https://pypi.org/project/jsonschema/4.26.0/) | 4.26.0 |
| [jsonschema-specifications](https://pypi.org/project/jsonschema-specifications/2025.9.1/) | 2025.9.1 |
| [jupyter-events](https://pypi.org/project/jupyter-events/0.12.1/) | 0.12.1 |
| [jupyter-lsp](https://pypi.org/project/jupyter-lsp/2.3.1/) | 2.3.1 |
| [jupyter_builder](https://pypi.org/project/jupyter_builder/1.4.0/) | 1.4.0 |
| [jupyter_client](https://pypi.org/project/jupyter_client/8.10.0/) | 8.10.0 |
| [jupyter_core](https://pypi.org/project/jupyter_core/5.9.1/) | 5.9.1 |
| [jupyter_server](https://pypi.org/project/jupyter_server/2.21.3/) | 2.21.3 |
| [jupyter_server_terminals](https://pypi.org/project/jupyter_server_terminals/0.5.4/) | 0.5.4 |
| [jupyterlab](https://pypi.org/project/jupyterlab/4.7.0/) | 4.7.0 |
| [jupyterlab_pygments](https://pypi.org/project/jupyterlab_pygments/0.3.0/) | 0.3.0 |
| [jupyterlab_server](https://pypi.org/project/jupyterlab_server/2.29.0/) | 2.29.0 |
| [lark](https://pypi.org/project/lark/1.3.1/) | 1.3.1 |
| [MarkupSafe](https://pypi.org/project/MarkupSafe/3.0.4/) | 3.0.4 |
| [matplotlib-inline](https://pypi.org/project/matplotlib-inline/0.2.2/) | 0.2.2 |
| [mistune](https://pypi.org/project/mistune/3.4.0/) | 3.4.0 |
| [nbclient](https://pypi.org/project/nbclient/0.11.0/) | 0.11.0 |
| [nbconvert](https://pypi.org/project/nbconvert/7.18.0/) | 7.18.0 |
| [nbformat](https://pypi.org/project/nbformat/5.11.1/) | 5.11.1 |
| [nest-asyncio2](https://pypi.org/project/nest-asyncio2/1.7.4/) | 1.7.4 |
| [notebook_shim](https://pypi.org/project/notebook_shim/0.2.4/) | 0.2.4 |
| [packaging](https://pypi.org/project/packaging/26.4/) | 26.4 |
| [pandocfilters](https://pypi.org/project/pandocfilters/1.5.1/) | 1.5.1 |
| [parso](https://pypi.org/project/parso/0.8.8/) | 0.8.8 |
| [pexpect](https://pypi.org/project/pexpect/4.9.0/) | 4.9.0 |
| [pip](https://pypi.org/project/pip/25.1.1/) | 25.1.1 |
| [platformdirs](https://pypi.org/project/platformdirs/4.16.0/) | 4.16.0 |
| [prometheus_client](https://pypi.org/project/prometheus_client/0.27.0/) | 0.27.0 |
| [prompt_toolkit](https://pypi.org/project/prompt_toolkit/3.0.53/) | 3.0.53 |
| [psutil](https://pypi.org/project/psutil/7.2.2/) | 7.2.2 |
| [ptyprocess](https://pypi.org/project/ptyprocess/0.7.0/) | 0.7.0 |
| [pure_eval](https://pypi.org/project/pure_eval/0.2.4/) | 0.2.4 |
| [pycparser](https://pypi.org/project/pycparser/3.12/) | 3.12 |
| [Pygments](https://pypi.org/project/Pygments/2.21.1/) | 2.21.1 |
| [python-dateutil](https://pypi.org/project/python-dateutil/4.0.0/) | 4.0.0 |
| [python-json-logger](https://pypi.org/project/python-json-logger/4.2.0/) | 4.2.0 |
| [PyYAML](https://pypi.org/project/PyYAML/6.0.5/) | 6.0.5 |
| [pyzmq](https://pypi.org/project/pyzmq/27.3.0/) | 27.3.0 |
| [referencing](https://pypi.org/project/referencing/0.37.0/) | 0.37.0 |
| [requests](https://pypi.org/project/requests/2.34.2/) | 2.34.2 |
| [rfc3339-validator](https://pypi.org/project/rfc3339-validator/0.1.4/) | 0.1.4 |
| [rfc3986-validator](https://pypi.org/project/rfc3986-validator/0.1.1/) | 0.1.1 |
| [rfc3987-syntax](https://pypi.org/project/rfc3987-syntax/1.1.0/) | 1.1.0 |
| [rpds-py](https://pypi.org/project/rpds-py/2026.12.2/) | 2026.12.2 |
| [Send2Trash](https://pypi.org/project/Send2Trash/2.2.0/) | 2.2.0 |
| [six](https://pypi.org/project/six/1.17.0/) | 1.17.0 |
| [soupsieve](https://pypi.org/project/soupsieve/4.1.6/) | 4.1.6 |
| [stack-data](https://pypi.org/project/stack-data/0.6.3/) | 0.6.3 |
| [terminado](https://pypi.org/project/terminado/0.19.0/) | 0.19.0 |
| [tornado](https://pypi.org/project/tornado/6.6.2/) | 6.6.2 |
| [traitlets](https://pypi.org/project/traitlets/5.16.1/) | 5.16.1 |
| [truststore](https://pypi.org/project/truststore/0.10.5/) | 0.10.5 |
| [turbohtml](https://pypi.org/project/turbohtml/1.18.2/) | 1.18.2 |
| [typing_extensions](https://pypi.org/project/typing_extensions/4.16.0/) | 4.16.0 |
| [tzdata](https://pypi.org/project/tzdata/2026.6/) | 2026.6 |
| [uri-template](https://pypi.org/project/uri-template/1.3.0/) | 1.3.0 |
| [urllib3](https://pypi.org/project/urllib3/2.8.1/) | 2.8.1 |
| [wcwidth](https://pypi.org/project/wcwidth/0.9.6/) | 0.9.6 |
| [webcolors](https://pypi.org/project/webcolors/26.12.1/) | 26.12.1 |
| [websocket-client](https://pypi.org/project/websocket-client/1.9.2/) | 1.9.2 |

## What is built on top

Applications of this catalog are not part of the image. A VM made from it pulls container images and models only when you start an application, and those have licenses of their own, named in each application's guide.
