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
  old luci-app-passwall + sing-box only (no xray, no hysteria, no other core),
  AmneziaWG (kmod-amneziawg + amneziawg-tools + luci-proto-amneziawg).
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
Passwall README requires, appends the AmneziaWG feed, updates/installs
feeds, loads `.config`, runs `make defconfig`, and enforces the contract
with `scripts/check-config.py` before building. After the build,
`scripts/verify-image.py` unpacks the squashfs rootfs from the sysupgrade
image and checks the overlay files, required binaries, LuCI markers,
themes, forbidden apps, and the 32448k image-size limit. A green build
alone is not "done": the image still needs the real-device checks below.

Feeds (verified against the Passwall README at build-design time):
`passwall_packages` and `passwall_luci` from the Openwrt-Passwall
organisation, main branch; `awg` from Slava-Shchipunov/awg-openwrt.
Kwrt was checked and is NOT used as a feed: its current feed targets
official OpenWrt 25.12 / kernel 6.12 and conflicts with X-WRT master /
kernel 6.18. AmneziaWG has no official statement of support for kernel
6.18, so a successful compile is itself part of the verification.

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
4. LuCI shows SmartDNS, frpc, Passwall, and the AmneziaWG protocol option
   under Network / Interfaces / Add / Protocol. AWG module loads.
5. Passwall with a sing-box node works; rule/geo update works on the device.
6. Removed apps are absent from LuCI; only the bootstrap theme is offered.
