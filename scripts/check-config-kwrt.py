#!/usr/bin/env python3
"""Enforce the Newifi D2 config contract after `make defconfig`.

Kwrt build variant: official OpenWrt 25.12 + kiddin9 DIY overlay,
kernel 6.12. AWG is REQUIRED here (unlike the X-WRT build, where kernel
6.18 broke it); wifihistory/upnp/ksmbd are required additions.

Usage: python3 scripts/check-config.py <expanded .config path>

Fails (exit 1) with a clear message if:
- more than one ramips/mt7621 device is selected, or d-team_newifi-d2 is not selected
- a required package is not =y
- a forbidden package is =y or =m
This script reads the expanded config only. It does not edit anything.
`kmod-sched-core` is intentionally NOT forbidden: it is a shared dependency.
`ddns-scripts-*` is checked by prefix, not by an exhaustive list.
"""

import re
import sys
from pathlib import Path

REQUIRED_Y = [
    "CONFIG_TARGET_ramips_mt7621_DEVICE_d-team_newifi-d2",
    "CONFIG_PACKAGE_luci",
    "CONFIG_PACKAGE_luci-theme-bootstrap",
    "CONFIG_PACKAGE_smartdns",
    "CONFIG_PACKAGE_luci-app-smartdns",
    "CONFIG_PACKAGE_frpc",
    "CONFIG_PACKAGE_luci-app-frpc",
    "CONFIG_PACKAGE_luci-app-passwall",
    "CONFIG_PACKAGE_sing-box",
    "CONFIG_PACKAGE_kmod-amneziawg",
    "CONFIG_PACKAGE_amneziawg-tools",
    "CONFIG_PACKAGE_luci-proto-amneziawg",
    "CONFIG_PACKAGE_luci-app-wifihistory",
    "CONFIG_PACKAGE_luci-app-upnp",
    # kiddin9's miniupnpd ships only -iptables/-nftables variants
    # (PROVIDES miniupnpd); the nftables variant is the firewall4 one.
    "CONFIG_PACKAGE_miniupnpd-nftables",
    "CONFIG_PACKAGE_luci-app-ksmbd",
    "CONFIG_PACKAGE_ksmbd-server",
    # NATCap #2 advanced options (probe run 49154028506: compiles on 6.12)
    "CONFIG_PACKAGE_luci-app-natcap",
    "CONFIG_PACKAGE_natcapd",
    "CONFIG_PACKAGE_kmod-natcap",
    # NATFlow #1 user access control (probe run 49161762656)
    "CONFIG_PACKAGE_luci-app-natflow-users",
    "CONFIG_PACKAGE_luci-app-natflow",
    "CONFIG_PACKAGE_kmod-natflow",
    "CONFIG_PACKAGE_natflow-auth",
    "CONFIG_PACKAGE_lua-ipops",
    "CONFIG_PACKAGE_wpad-mbedtls",
    "CONFIG_PACKAGE_dnsmasq-full",
    "CONFIG_PACKAGE_px5g-mbedtls",
]

FORBIDDEN = [
    # Traffic shaping + web access control removed 2026-12-29
    "CONFIG_PACKAGE_natflow-hostacl",
    "CONFIG_PACKAGE_urllogger",
    "CONFIG_PACKAGE_natflow-dpi-usage",
    "CONFIG_PACKAGE_natflow-dpi-reader",
    "CONFIG_PACKAGE_kmod-wireguard",
    "CONFIG_PACKAGE_wireguard-tools",
    "CONFIG_PACKAGE_luci-proto-wireguard",
    "CONFIG_PACKAGE_luci-app-ddns",
    "CONFIG_PACKAGE_ddns-scripts",
    "CONFIG_PACKAGE_ddns-scripts-services",
    "CONFIG_PACKAGE_luci-app-p910nd",
    "CONFIG_PACKAGE_p910nd",
    "CONFIG_PACKAGE_kmod-usb-printer",
    "CONFIG_PACKAGE_luci-app-sqm",
    "CONFIG_PACKAGE_sqm-scripts",
    "CONFIG_PACKAGE_kmod-sched-cake",
    # NOTE: kmod-macvlan is deliberately NOT forbidden. `make defconfig`
    # forces it to =y in this tree (verified 2026-12-13: only 5 symbols
    # flip from the seed, 4 of them AWG crypto libs; no selected package
    # names it in DEPENDS). The bare module creates no interfaces, menu
    # or feature; luci-app-macvlan/mwan3/xwan below stay forbidden.
    "CONFIG_PACKAGE_luci-app-macvlan",
    "CONFIG_PACKAGE_mwan3",
    "CONFIG_PACKAGE_mwan3plus",
    "CONFIG_PACKAGE_luci-app-mwan3",
    "CONFIG_PACKAGE_luci-app-xwan",
    "CONFIG_PACKAGE_luci-app-fakemesh",
    "CONFIG_PACKAGE_luci-app-dawn",
    "CONFIG_PACKAGE_luci-app-usteer",
    "CONFIG_PACKAGE_dawn",
    "CONFIG_PACKAGE_usteer",
    "CONFIG_PACKAGE_luci-app-oneclick-vpn",
    "CONFIG_PACKAGE_luci-i18n-oneclick-vpn-zh-cn",
    "CONFIG_PACKAGE_luci-app-wizard",
    "CONFIG_PACKAGE_luci-theme-argon",
    "CONFIG_PACKAGE_luci-theme-x-wrt",
    "CONFIG_PACKAGE_luci-app-passwall2",
    "CONFIG_PACKAGE_xray-core",
    "CONFIG_PACKAGE_hysteria",
    "CONFIG_PACKAGE_frps",
    "CONFIG_PACKAGE_wpad-mini",
    "CONFIG_PACKAGE_wpad-basic-mbedtls",
    "CONFIG_PACKAGE_dnsmasq",
    # Image-size slimming (run 49105404115 oversize): Kwrt default
    # extras + SmartDNS dashboard + Passwall other-core components.
    # umdns/kmod-zram are deselected in the seed but not forbidden
    # here: they are tiny and might be dependency-forced.
    "CONFIG_PACKAGE_bash",
    "CONFIG_PACKAGE_nano",
    "CONFIG_PACKAGE_htop",
    "CONFIG_PACKAGE_coremark",
    "CONFIG_PACKAGE_zram-swap",
    "CONFIG_PACKAGE_swconfig",
    "CONFIG_PACKAGE_ds-lite",
    "CONFIG_PACKAGE_wget-ssl",
    "CONFIG_PACKAGE_block-mount",
    "CONFIG_PACKAGE_openssh-sftp-server",
    "CONFIG_PACKAGE_luci-app-footstrap-files",
    "CONFIG_PACKAGE_luci-app-quickactions",
    "CONFIG_PACKAGE_luci-app-crontab-wizard",
    "CONFIG_PACKAGE_shellsync",
    "CONFIG_PACKAGE_smartdns-ui",
    "CONFIG_PACKAGE_shadowsocksr-libev-ssr-local",
    "CONFIG_PACKAGE_shadowsocksr-libev-ssr-redir",
    "CONFIG_PACKAGE_simple-obfs-client",
]

FORBIDDEN_PREFIXES = [
    "CONFIG_PACKAGE_ddns-scripts_",
]


def parse(path):
    values = {}
    for line in Path(path).read_text(errors="replace").splitlines():
        line = line.strip()
        m = re.match(r"#\s+(CONFIG_\S+)\s+is not set", line)
        if m:
            values[m.group(1)] = "n"
            continue
        m = re.match(r"(CONFIG_\S+)=(\S+)", line)
        if m:
            values[m.group(1)] = m.group(2)
    return values


def main():
    if len(sys.argv) != 2:
        print("usage: check-config-kwrt.py <expanded .config>", file=sys.stderr)
        return 2
    values = parse(sys.argv[1])
    errors = []

    devices = sorted(
        k for k, v in values.items()
        if k.startswith("CONFIG_TARGET_ramips_mt7621_DEVICE_") and v == "y"
    )
    if devices != ["CONFIG_TARGET_ramips_mt7621_DEVICE_d-team_newifi-d2"]:
        errors.append(f"devices selected={devices}, want only d-team_newifi-d2")

    for name in REQUIRED_Y:
        if values.get(name) != "y":
            errors.append(f"required {name}={values.get(name)!r}, want =y")

    for name in FORBIDDEN:
        if values.get(name) in ("y", "m"):
            errors.append(f"forbidden {name}={values.get(name)}, want not set")
    # Kernel strictness (run 49025520453): the seed disables -Werror
    # because lede patch 952 leaves a benign unused static function in
    # nf_conntrack_ecache.c when CHAIN_EVENTS is on. Fail loudly here
    # if the seed line did not take, instead of losing 40 minutes in
    # the kernel compile.
    if values.get("CONFIG_KERNEL_WERROR") == "y":
        errors.append(
            "CONFIG_KERNEL_WERROR=y, want not set "
            "(seed disables -Werror: patch 952 unused-function warning)"
        )
    chain = values.get("CONFIG_KERNEL_NF_CONNTRACK_CHAIN_EVENTS")
    if chain == "y":
        print(
            "note: CONFIG_KERNEL_NF_CONNTRACK_CHAIN_EVENTS=y was forced on "
            "by a hidden select; build relies on WERROR-off for patch 952"
        )
    # sing-box build options (image size, run 49105404115): Tailscale,
    # gVisor, Clash API and ACME stay off (user confirmed unused
    # 2026-12-13); QUIC, uTLS and WireGuard outbound stay on for
    # Hysteria/TUIC/Reality/WG nodes. Fail at config time if the seed
    # lines did not take, instead of after a 3-hour build.
    for name in (
        "CONFIG_SING_BOX_BUILD_TAILSCALE",
        "CONFIG_SING_BOX_BUILD_GVISOR",
        "CONFIG_SING_BOX_BUILD_CLASH_API",
        "CONFIG_SING_BOX_BUILD_ACME",
    ):
        if values.get(name) == "y":
            errors.append(f"{name}=y, want not set (sing-box slimming)")
    for name in (
        "CONFIG_SING_BOX_BUILD_QUIC",
        "CONFIG_SING_BOX_BUILD_UTLS",
        "CONFIG_SING_BOX_BUILD_WIREGUARD",
    ):
        if values.get(name) != "y":
            errors.append(f"{name}={values.get(name)!r}, want =y")
    for name, value in sorted(values.items()):
        if value in ("y", "m") and any(
            name.startswith(p) for p in FORBIDDEN_PREFIXES
        ):
            errors.append(f"forbidden {name}={value}, want not set")

    if errors:
        print("check-config-kwrt.py FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print(
        f"check-config-kwrt.py OK: 1 device, {len(REQUIRED_Y)} required =y, "
        f"forbidden packages absent"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
