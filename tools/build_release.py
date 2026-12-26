#!/usr/bin/env python3
"""Build reproducible OpenWrt/QWRT release artifacts (.ipk, jb-host .tar.gz, full .tar.gz, SHA256SUMS.txt)."""
import hashlib
import io
import os
import shutil
import subprocess
import tarfile
import time
from pathlib import Path

VERSION = "2.0.0-qwrt"
RELEASE_TAG = "v2.0.0"
REPO_ROOT = Path(__file__).resolve().parent.parent
SRC_DIR = REPO_ROOT / "src"
JB_DIR = REPO_ROOT / "jb-host"
DIST_DIR = REPO_ROOT / "dist"
BUILD_TIME = int(time.time())

POSTINST = """#!/bin/sh
# SPDX-License-Identifier: MIT
[ -n "$IPKG_INSTROOT" ] && exit 0

mkdir -p /etc/ps5block
[ -f /etc/config/ps5block ] || cp /usr/share/ps5block/ps5block.default /etc/config/ps5block

/etc/init.d/rpcd reload >/dev/null 2>&1 || /etc/init.d/rpcd restart >/dev/null 2>&1
/etc/init.d/ps5block enable >/dev/null 2>&1
/etc/init.d/ps5block restart >/dev/null 2>&1
rm -f /tmp/luci-indexcache* 2>/dev/null
rm -rf /tmp/luci-modulecache/* 2>/dev/null
exit 0
"""

PRERM = """#!/bin/sh
# SPDX-License-Identifier: MIT
[ -n "$IPKG_INSTROOT" ] && exit 0
[ "$1" = "upgrade" ] && exit 0
[ -x /usr/sbin/ps5block ] && /usr/sbin/ps5block teardown >/dev/null 2>&1
/etc/init.d/ps5block disable >/dev/null 2>&1
exit 0
"""

INSTALL_SH = """#!/bin/sh
# Universal offline installer for QWRT / OpenWrt (works with both opkg and apk)
# Usage: sh install.sh [jb_host_target_dir]
set -eu

HERE="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
JB_TARGET="${1:-/mnt/storage/ps5/jb-host}"

echo "==> Installing luci-app-ps5block 2.0.0-qwrt files..."
mkdir -p /usr/libexec/ps5block /etc/ps5block
cp -a "$HERE/rootfs/." /
if [ ! -f /etc/config/ps5block ]; then
  cp /usr/share/ps5block/ps5block.default /etc/config/ps5block
fi
chmod 755 \
  /etc/init.d/ps5block \
  /etc/hotplug.d/dhcp/90-ps5block \
  /etc/hotplug.d/iface/90-ps5block \
  /usr/sbin/ps5block \
  /usr/libexec/ps5block/jb-http \
  /usr/libexec/ps5block/jb-https \
  /usr/libexec/rpcd/ps5block

if [ -d "$HERE/jb-host" ]; then
  echo "==> Installing static jb-host bundle to $JB_TARGET ..."
  mkdir -p "$JB_TARGET"
  cp -a "$HERE/jb-host/." "$JB_TARGET/"
  (cd "$JB_TARGET" && sha256sum -c SHA256SUMS.txt >/dev/null)
  echo "==> jb-host SHA-256 verification passed."
fi

/etc/init.d/ps5block enable >/dev/null 2>&1 || true
rm -rf /tmp/luci-indexcache* /tmp/luci-modulecache/* 2>/dev/null || true
/etc/init.d/rpcd restart >/dev/null 2>&1 || true
/usr/sbin/ps5block apply >/dev/null 2>&1 || true
echo "==> Installed successfully. Open LuCI -> Services -> PS5 Update Block."
"""


def add_bytes(tf: tarfile.TarFile, arcname: str, data: bytes, mode: int = 0o644) -> None:
    ti = tarfile.TarInfo(name=arcname)
    ti.size = len(data)
    ti.mode = mode
    ti.uid = 0
    ti.gid = 0
    ti.uname = "root"
    ti.gname = "root"
    ti.mtime = BUILD_TIME
    tf.addfile(ti, io.BytesIO(data))


def add_dir_entries(tf: tarfile.TarFile, base_dir: Path, prefix: str = ".", skip_rel: set[str] | None = None) -> int:
    total_size = 0
    skip_rel = skip_rel or set()
    for path in sorted(base_dir.rglob("*")):
        rel = path.relative_to(base_dir).as_posix()
        if rel in skip_rel:
            continue
        arcname = f"{prefix}/{rel}" if prefix else rel
        ti = tf.gettarinfo(str(path), arcname=arcname)
        ti.uid = 0
        ti.gid = 0
        ti.uname = "root"
        ti.gname = "root"
        ti.mtime = BUILD_TIME
        if path.is_dir():
            ti.mode = 0o755
            tf.addfile(ti)
        else:
            ti.mode = 0o755 if os.access(path, os.X_OK) else 0o644
            total_size += path.stat().st_size
            with path.open("rb") as fh:
                tf.addfile(ti, fh)
    return total_size


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_ipk(out_path: Path) -> None:
    # Build data.tar.gz (exclude etc/config/ps5block so upgrades preserve user UCI config via postinst)
    data_buf = io.BytesIO()
    with tarfile.open(fileobj=data_buf, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        installed_size = add_dir_entries(tf, SRC_DIR, prefix=".", skip_rel={"etc/config/ps5block"})
    data_bytes = data_buf.getvalue()

    control_txt = (
        f"Package: luci-app-ps5block\n"
        f"Version: {VERSION}\n"
        f"Depends: libc, luci-base, firewall4\n"
        f"License: MIT\n"
        f"Section: luci\n"
        f"URL: https://github.com/sumuen/qwrt-ps5-jailbreak\n"
        f"Maintainer: sumuen <sumuen@users.noreply.github.com>\n"
        f"Architecture: all\n"
        f"Installed-Size: {installed_size}\n"
        f"Description: QWRT / OpenWrt PS5 Update Blocker + Offline Transparent Jailbreak Host (ElNino 14.00-14.42 + Relapse <=13.60, ZH/EN)\n"
    ).encode("utf-8")

    ctrl_buf = io.BytesIO()
    with tarfile.open(fileobj=ctrl_buf, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        add_bytes(tf, "./control", control_txt, 0o644)
        add_bytes(tf, "./postinst", POSTINST.encode("utf-8"), 0o755)
        add_bytes(tf, "./prerm", PRERM.encode("utf-8"), 0o755)
    ctrl_bytes = ctrl_buf.getvalue()

    with tarfile.open(out_path, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        add_bytes(tf, "./debian-binary", b"2.0\n", 0o644)
        add_bytes(tf, "./data.tar.gz", data_bytes, 0o644)
        add_bytes(tf, "./control.tar.gz", ctrl_bytes, 0o644)


def build_jb_host_tar(out_path: Path) -> None:
    with tarfile.open(out_path, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        add_dir_entries(tf, JB_DIR, prefix=".")


def build_full_tar(out_path: Path) -> None:
    with tarfile.open(out_path, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        add_bytes(tf, "./install.sh", INSTALL_SH.encode("utf-8"), 0o755)
        add_dir_entries(tf, SRC_DIR, prefix="./rootfs", skip_rel={"etc/config/ps5block"})
        add_dir_entries(tf, JB_DIR, prefix="./jb-host")


def main() -> None:
    # Ensure LMO is fresh and verified before packaging
    subprocess.run(["python3", str(REPO_ROOT / "tools/build_lmo.py")], check=True)
    subprocess.run(["sha256sum", "-c", "SHA256SUMS.txt"], cwd=JB_DIR, check=True, stdout=subprocess.DEVNULL)

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True)

    ipk_path = DIST_DIR / f"luci-app-ps5block_{VERSION}_all.ipk"
    jb_tar = DIST_DIR / f"qwrt-ps5-jailbreak-jb-host_{RELEASE_TAG}.tar.gz"
    full_tar = DIST_DIR / f"qwrt-ps5-jailbreak-full_{RELEASE_TAG}.tar.gz"

    build_ipk(ipk_path)
    build_jb_host_tar(jb_tar)
    build_full_tar(full_tar)

    sums = []
    for p in [ipk_path, jb_tar, full_tar]:
        digest = sha256_file(p)
        sums.append(f"{digest}  {p.name}\n")
        print(f"Built {p.name} ({p.stat().st_size:,} B) sha256={digest}")

    sums_path = DIST_DIR / "SHA256SUMS.txt"
    sums_path.write_text("".join(sums), encoding="utf-8")
    print(f"Wrote {sums_path.name}")


if __name__ == "__main__":
    main()
