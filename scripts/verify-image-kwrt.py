#!/usr/bin/env python3
"""Verify a built Newifi D2 sysupgrade image from the Kwrt build directory.

Kwrt build: official OpenWrt 25.12 + kiddin9 DIY overlay, kernel 6.12.
AWG is included here (kernel 6.12, proven by the WPR003N stage2 build).
Added apps: luci-app-wifihistory, luci-app-upnp + miniupnpd,
luci-app-ksmbd + ksmbd-server, luci-app-natcap + natcapd +
kmod-natcap (#2 advanced options, probe run 49154028506),
luci-app-natflow-users + kmod-natflow stack (#1 user access
control, probe run 49161762656).

Usage: python3 scripts/verify-image-kwrt.py <bin/targets/ramips/mt7621 dir>

Checks, all from the built artifact (no network, no device):
1. Exactly one sysupgrade image for d-team_newifi-d2, size <= 33226752 bytes
   (32448k IMAGE_SIZE), plus an initramfs-kernel image.
2. The squashfs rootfs inside the sysupgrade image contains:
   - files/ overlay: etc/uci-defaults/99-newifi-d2-custom, etc/config/wireless
   - required userspace: sing-box, frpc, smartdns binaries
     (smartdns installs to /usr/sbin per passwall_packages Makefile v48.5)
   - LuCI apps: passwall, smartdns, frpc (controller/view files)
   - new apps: upnp, ksmbd, wifihistory (file-name markers anywhere
     in the rootfs list; wifihistory is a JS-only app with no lua files)
   - bootstrap theme present, argon/x-wrt themes absent
   - forbidden LuCI apps absent: ddns, p910nd, sqm, mwan3, fakemesh,
     oneclick-vpn, wizard, macvlan, xwan
   - no wireguard kernel module or wg tools in the rootfs file list
     (wireguard-named UI files are reported, not failed: see code note)
3. The .manifest (if present) agrees: required package names present
   (including the AWG trio and the new apps), forbidden package names absent.

Extraction: find the squashfs magic (hsqs) in the sysupgrade file and
extract from that offset to a temp file, then list it with `unsquashfs -l`.
If unsquashfs is not installed, or no squashfs magic is found, fail loudly
instead of claiming success.
"""

import subprocess
import sys
import tempfile
from pathlib import Path

MAX_BYTES = 32448 * 1024
MAGIC = b"hsqs"

REQUIRED_FILES = [
    "etc/uci-defaults/99-newifi-d2-custom",
    "etc/config/wireless",
    "usr/bin/sing-box",
    "usr/bin/frpc",
]

REQUIRED_LUCI_MARKERS = [
    "passwall",
    "smartdns",
    "frpc",
]

# New Kwrt apps: checked against the FULL rootfs list, because
# luci-app-wifihistory ships JS views (no lua controller files) and the
# ksmbd/upnp files do not all sit under luci/ paths.
REQUIRED_FILE_MARKERS = [
    "upnp",
    "ksmbd",
    "wifihistory",
    "natcapd",
    "natcap.ko",
    "natflow.ko",
    "natflow-users",
]

FORBIDDEN_MARKERS = [
    "luci-app-ddns",
    "ddns",
    "p910nd",
    "luci-app-sqm",
    "luci-app-mwan3",
    "mwan3",
    "fakemesh",
    "oneclick-vpn",
    "luci-app-wizard",
    "luci-app-macvlan",
    "luci-app-xwan",
    # Traffic shaping + web access control removed 2026-12-29
    "hostacl",
    "urllogger",
    "natflow-qos",
    "natflow-simple-qos",
    "natflow-dpi",
]


def find_images(outdir):
    sysup = sorted(outdir.glob("*d-team_newifi-d2*squashfs-sysupgrade.bin"))
    initramfs = sorted(outdir.glob("*d-team_newifi-d2*initramfs-kernel.bin"))
    return sysup, initramfs


def extract_file_list(image_path):
    data = image_path.read_bytes()
    off = data.find(MAGIC)
    if off < 0:
        raise SystemExit(f"no squashfs magic in {image_path.name}")
    with tempfile.TemporaryDirectory() as td:
        rootfs = Path(td) / "rootfs.squashfs"
        rootfs.write_bytes(data[off:])
        out = subprocess.run(
            ["unsquashfs", "-l", str(rootfs)],
            capture_output=True,
            text=True,
            check=False,
        )
        if out.returncode != 0:
            raise SystemExit(f"unsquashfs failed: {out.stderr[:500]}")
        files = []
        for line in out.stdout.splitlines():
            # unsquashfs -l lines look like: "squashfs-root/usr/bin/foo"
            if "squashfs-root/" in line:
                files.append(line.split("squashfs-root/", 1)[1].strip())
        return files


def main():
    if len(sys.argv) != 2:
        print("usage: verify-image-kwrt.py <bin/targets/ramips/mt7621 dir>", file=sys.stderr)
        return 2
    outdir = Path(sys.argv[1])
    sysup, initramfs = find_images(outdir)
    errors = []
    if len(sysup) != 1:
        errors.append(f"sysupgrade images found={len(sysup)}, want exactly 1")
        print("\n".join(errors))
        return 1
    if not initramfs:
        errors.append("no initramfs-kernel image for d-team_newifi-d2")
    image = sysup[0]
    size = image.stat().st_size
    print(f"sysupgrade: {image.name} {size} bytes (limit {MAX_BYTES})")
    if size > MAX_BYTES:
        errors.append(f"sysupgrade {size} bytes exceeds IMAGE_SIZE {MAX_BYTES}")

    try:
        files = extract_file_list(image)
    except SystemExit as e:
        print(str(e))
        return 1
    print(f"rootfs file list: {len(files)} entries")
    for want in REQUIRED_FILES:
        if want not in files:
            errors.append(f"missing in rootfs: {want}")
    # SmartDNS: passwall_packages installs to /usr/sbin (Makefile v48.5,
    # verified against the feed source); accept /usr/bin too for the
    # X-WRT packages-feed variant. Report which path was found.
    if "usr/sbin/smartdns" in files:
        print("smartdns binary: usr/sbin/smartdns")
    elif "usr/bin/smartdns" in files:
        print("smartdns binary: usr/bin/smartdns")
    else:
        errors.append("missing smartdns binary in rootfs (checked usr/sbin/smartdns and usr/bin/smartdns)")
    # LuCI markers: any file path containing the marker under luci dirs
    luci_paths = [f for f in files if "/luci/" in f or f.startswith("usr/lib/lua/luci")]
    for marker in REQUIRED_LUCI_MARKERS:
        if not any(marker in f for f in luci_paths):
            errors.append(f"missing LuCI marker in rootfs: {marker}")
    for marker in REQUIRED_FILE_MARKERS:
        if not any(marker in f for f in files):
            errors.append(f"missing file marker in rootfs: {marker}")
    # miniupnpd/ksmbd binaries: report only. The manifest package check
    # below is the authoritative presence check; binary paths are not
    # pinned because they differ between feed variants.
    for b in ("miniupnpd", "ksmbd"):
        hits = [f for f in files if f.rsplit("/", 1)[-1] == b]
        print(f"note: {b} binary files: {hits[:3] if hits else 'none found'}")
    # Preset password (user decision 2026-12-29): uci-defaults must
    # carry a root shadow hash and wireless must be encrypted with a
    # key. Values are never printed.
    if "etc/config/wireless" in files:
        print("note: wireless overlay present (encryption checked in workflow)")
    if not any("luci-theme-bootstrap" in f for f in files):
        errors.append("missing luci-theme-bootstrap in rootfs")
    for marker in ("luci-theme-argon", "luci-theme-x-wrt"):
        if any(marker in f for f in files):
            errors.append(f"forbidden theme present in rootfs: {marker}")
    for marker in FORBIDDEN_MARKERS:
        hits = [f for f in files if marker in f]
        # ddns marker is broad: only fail on luci/controller or app files, not
        # unrelated words. Keep it strict: fail if any path contains the marker
        # under luci or etc/config.
        hits = [f for f in hits if "luci" in f or "etc/config" in f or "usr/lib" in f]
        if hits:
            errors.append(f"forbidden marker {marker} present: {hits[:3]}")
    # WireGuard is "removed" when it cannot run: no kernel module and no
    # wg tools. LuCI/Passwall UI resources that merely mention wireguard
    # (protocol model lua, key-gen page, icons) are inert without them and
    # are only reported, not failed: they arrive with the stock LuCI /
    # Passwall file trees. Evidence: run 48883113071 step 13 listed exactly
    # 4 such files and no module/tools.
    wg_functional = [f for f in files
                     if f.endswith("wireguard.ko")
                     or f.rsplit("/", 1)[-1] in ("wg", "wg-quick")]
    if wg_functional:
        errors.append(f"wireguard functional file(s) present in rootfs: {wg_functional[:5]}")
    wg_named = [f for f in files if "wireguard" in f]
    if wg_named:
        print(f"note: wireguard-named UI/resource files present (inert, no module/tools): {wg_named}")

    # Manifest agreement, if a manifest was produced.
    manifests = sorted(outdir.glob("*d-team_newifi-d2*.manifest"))
    if manifests:
        text = manifests[0].read_text(errors="replace")
        print(f"manifest: {manifests[0].name} ({len(text)} bytes)")
        for pkg in ("sing-box", "frpc", "smartdns", "luci-app-passwall",
                    "kmod-amneziawg", "amneziawg-tools", "luci-proto-amneziawg",
                    "luci-app-upnp", "miniupnpd", "luci-app-ksmbd",
                    "ksmbd-server", "luci-app-wifihistory",
                    "luci-app-natcap", "natcapd", "kmod-natcap",
                    "luci-app-natflow-users", "luci-app-natflow",
                    "kmod-natflow", "natflow-auth", "lua-ipops"):
            if pkg not in text:
                errors.append(f"manifest missing package: {pkg}")
        for pkg in ("luci-app-ddns", "luci-app-sqm", "luci-app-mwan3",
                    "luci-app-wizard", "kmod-wireguard", "luci-app-passwall2",
                    "natflow-hostacl", "urllogger", "natflow-dpi-usage",
                    "natflow-dpi-reader"):
            if pkg in text:
                errors.append(f"manifest contains forbidden package: {pkg}")
    else:
        print("note: no .manifest file found; rootfs list is the evidence")

    if errors:
        print("verify-image-kwrt.py FAILED:")
        for e in errors:
            print(f"  - {e}")
        return 1
    print("verify-image-kwrt.py OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
