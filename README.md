# D-Team Newifi D2 firmware on X-WRT

Public build repository. No passwords are preset: the root password is
blank and Wi-Fi is open by default. Set a root password and a Wi-Fi
password in LuCI immediately after the first boot, before leaving the
router connected.

## What this builds

- Base: X-WRT master at the commit recorded in `xwrt-commit.txt` in each
  artifact set (cloned shallow at build time; the commit is recorded, not
  pinned in the workflow, because X-WRT master moves).
- Target: ramips / mt7621, single device `d-team_newifi-d2` only.
- Added: SmartDNS + luci-app-smartdns, frpc + luci-app-frpc,
  old luci-app-passwall + sing-box only (no xray, no hysteria, no other core).
  AmneziaWG was removed (see Feeds section below): its kernel module does
  not build on kernel 6.18.66.
- Removed: WireGuard, dynamic DNS, print server, SQM traffic shaping,
  Macvlan, MultiWAN (mwan3/mwan3plus), xwan, mesh helpers
  (fakemesh/dawn/usteer), one-click VPN, setup wizard.
  "Website access control" had no matching package in the X-WRT template,
  so there was nothing to remove for it. `kmod-sched-core` is retained:
  it is a shared dependency, not SQM itself.
- Theme: bootstrap only.
- Defaults (applied by `files/etc/uci-defaults/99-newifi-d2-custom` on first
  boot, reinforced by `files/etc/config/wireless`):
  hostname iKuai, LAN 192.168.168.1/24, LAN IPv6 RA/DHCPv6/NDP disabled,
  SYN-flood protection disabled, HTTP redirected to HTTPS (px5g self-signed
  certificate, first visit shows a certificate warning),
  dual-band Wi-Fi with the same SSID, channel auto, country CN,
  no Wi-Fi encryption by default (open network). Wireless radios are matched by PCIe path,
  not by radio number, and a radio with no path is disabled rather than
  deleted.

## How the build works

`.github/workflows/build.yml` clones X-WRT, prepends the Passwall feeds
(Openwrt-Passwall organisation) to the top of `feeds.conf.default` as the
Passwall README requires, updates/installs feeds, loads `.config`, runs `make defconfig`, and enforces the contract
with `scripts/check-config.py` before building. After the build,
`scripts/verify-image.py` unpacks the squashfs rootfs from the sysupgrade
image and checks the overlay files, required binaries, LuCI markers,
themes, forbidden apps, and the 32448k image-size limit. A green build
alone is not "done": the image still needs the real-device checks below.

Feeds (verified against the Passwall README at build-design time):
`passwall_packages` and `passwall_luci` from the Openwrt-Passwall
organisation, main branch.
Kwrt was checked and is NOT used as a feed: its current feed targets
official OpenWrt 25.12 / kernel 6.12 and conflicts with X-WRT master /
kernel 6.18. AmneziaWG was removed by user decision on 2026-12-12: its
kernel module 3.1.20260906 does not build on kernel 6.18.66 (modpost
undefined symbols; runs 48834765709 and 48851299976).

## Flashing with Breed

No factory image is produced for this device in X-WRT: the artifacts are
a `squashfs-sysupgrade` image and an `initramfs-kernel` image.
Before flashing anything: back up u-boot and art, and keep a known-good
firmware ready to flash back. Flash the sysupgrade image through Breed,
without keeping settings. After the first boot, set a root password and
a Wi-Fi password in LuCI immediately; until then the Wi-Fi network is open. The network is DSA (lan1-lan4 + wan); there is
no swconfig "Switch" menu in LuCI. Switch behaviour is bridge-VLAN.

## Real-device checks (all must pass before this is called done)

1. Router boots, LuCI opens at 192.168.168.1, HTTP redirects to HTTPS.
2. `uci show network` shows the DSA LAN/WAN layout; LAN hands out IPv4,
   no LAN IPv6 RA/DHCPv6.
3. `uci show wireless` shows two radios with paths, correct band per radio
   (2.4 GHz + 5 GHz), SSID set on both, encryption none by default (open until a Wi-Fi password is set), no extra "OpenWrt" SSID.
4. LuCI shows SmartDNS, frpc, Passwall. No AmneziaWG protocol option
   (removed: incompatible with kernel 6.18.66).
5. Passwall with a sing-box node works; rule/geo update works on the device.
6. Removed apps are absent from LuCI; only the bootstrap theme is offered.

## Kwrt build (2026-12-13, `build-kwrt.yml`)

A second workflow builds the same device from official OpenWrt 25.12 +
the kiddin9 Kwrt DIY overlay (kernel 6.12), keeping the X-WRT workflow
above untouched. It adds what the X-WRT build was missing: UPnP
(luci-app-upnp + miniupnpd), network sharing (luci-app-ksmbd), WiFi
client history (luci-app-wifihistory), and AmneziaWG (builds on 6.12;
the 6.18 failure does not apply). The X-WRT-only NATFlow/NATCap pages
(user access control, advanced options) are NOT in this build: they need
kernel modules unproven on 6.12 and are probed separately. The Passwall
feeds are installed after the Kwrt diy.sh step by uninstalling the three
overlapping packages kiddin9's feed already installed (sing-box, smartdns,
luci-app-passwall) and reinstalling them from the Passwall feeds: `feeds
install -f` cannot re-point an already-installed feed package (it only
overrides core packages), which run 49015145574 proved. Kwrt's diy.sh
also writes a dotted-date REVISION (`12.12.2026`) into
`include/version.mk`; base-files' APK version becomes `1~12.12.2026`,
which apk-tools v3 rejects (`~` must be followed by hex digits only),
so the workflow rewrites REVISION to YYYYMMDD right after diy.sh
(run 49031924992). The banner/version codename shows that date.
Kiddin9's feed also overrides firewall4 and luci-app-ksmbd with
versions newer than this tree (they need kmod-nft-nat6 and nbnsd,
which do not exist in 25.12), so the workflow uninstalls those two
copies and reinstalls the official 25.12 versions instead
(run 49047452689); firewall4 is a core package, so removing its feed
symlink reverts to the core copy. Kwrt's dnsmasq.patch also bundles
four shared libraries into dnsmasq-full; under 25.12's apk that
collides with the standalone lib packages, so the workflow strips
just the bundling lines after applying the patches (run 49063775509)
and restores the nftables-json dependency the patch had removed
(without it the library-dependency check fails, run 49088986155) —
the libraries stay in the image via libmnl0/jansson4/libnftnl11/
nftables-json.
Image size: run 49105404115 compiled everything but the sysupgrade
image was 39,387,140 bytes, over the 33,226,752-byte (32,448k)
limit. The seed now deselects Kwrt's default extras (bash, nano,
htop, coremark, zram-swap, swconfig, ds-lite, wget-ssl, block-mount,
openssh-sftp-server, footstrap-files, quickactions, crontab-wizard,
shellsync), the SmartDNS dashboard UI and Passwall's SSR/obfs
default components, and builds sing-box without Tailscale, gVisor,
Clash API and ACME (user confirmed unused; QUIC/uTLS/WireGuard
outbound stay). The checker forbids the removed packages and the
four sing-box options so regressions fail at config time, and the
workflow always prints a size breakdown (largest rootfs files and
.apk packages) even when image assembly fails. One slimming item,
shellsync (kiddin9 multi-dial helper), is re-selected by defconfig
despite an explicit seed "not set" (run 49125529394, caught by the
checker before compiling): diy.sh replaces ppp with immortalwrt's,
whose Makefile hard-depends on shellsync (which depends on
kmod-macvlan — the same chain that forced the macvlan module on).
ppp.sh only invokes shellsync when syncdial is enabled, so the
workflow drops `+shellsync` from ppp's DEPENDS after diy.sh and
also uninstalls the kiddin9 feed package before defconfig.
Base commits are recorded per artifact set in `openwrt-commit.txt` and
`kwrt-commit.txt`.

NATCap (#2 advanced options) was added 2026-12-14 after probe run
49154028506 proved luci-app-natcap + natcapd + kmod-natcap compile
on kernel 6.12. The workflow copies `natcap` and `luci-app-natcap`
from x-wrt/com.x-wrt into `package/xwrt-probe/` (no feed, so nothing
else from that repo can shadow selected packages) and rewrites
natcapd's `+libustream-ssl` dependency to `+libustream-mbedtls`:
libustream-ssl does not exist in official 25.12, and apk would
refuse the package at image install time. NATFlow (#1 user access
control) is still excluded pending its probe
(`probe-natflow-natcap.yml`, dispatch only).

NATFlow (#1 user access control) was added 2026-12-14 after probe
run 49161762656 proved the com.x-wrt stack (luci-app-natflow-users,
luci-app-natflow, natflow, urllogger, lua-ipops) compiles on kernel
6.12. The workflow copies those directories into
`package/xwrt-probe/` alongside the natcap ones and uninstalls
kiddin9's same-name `natflow` package first: the kiddin9 copy
(20260930) shadows the com.x-wrt copy (20261231) and fails on the
removed `nf_bridge_get_physindev` kernel API (probe run
49154028506).

Traffic shaping and web access control were removed 2026-12-29
(user decision; User Access stays). The workflow patches the copied
com.x-wrt packages: luci-app-natflow-users drops its
natflow-hostacl/urllogger dependencies, the Traffic Shaping / Web
Access Control / URL Log menu entries and view files are deleted,
and natflow-auth no longer installs the QoS scripts. Seed and
checker forbid natflow-hostacl and urllogger. Root password hash
and Wi-Fi key are preset in the overlay per user decision the same
day (public repo; move to an Actions secret for the final build).
Application recognition (natflow DPI) was also removed 2026-12-29
(user decision after flashing): menu entry, view files, the
natflow-dpi-usage dependency and the DPI init/ucitrack lines are
patched out the same way; seed and checker forbid
natflow-dpi-usage/reader.
