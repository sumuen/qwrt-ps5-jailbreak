#!/usr/bin/env python3
"""Build reproducible OpenWrt/QWRT release artifacts:
- luci-app-ps5block_<ver>-r<rel>_all.ipk       (opkg: QWRT / ImmortalWrt / OpenWrt 22.03-24.10)
- luci-app-ps5block-<ver>-r<rel>.apk           (apk v3 noarch: official OpenWrt 25.12+)
- qwrt-ps5-jailbreak-jb-host_v<ver>.tar.gz     (pure-static SHA-256-verified jb-host bundle)
- qwrt-ps5-jailbreak-full_v<ver>.tar.gz        (universal offline tarball with install.sh)
- SHA256SUMS.txt
"""
import argparse
import hashlib
import io
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MAKEFILE = REPO_ROOT / "Makefile"
SRC_DIR = REPO_ROOT / "src"
JB_DIR = REPO_ROOT / "jb-host"
SCRIPTS_DIR = REPO_ROOT / "scripts"
DIST_DIR = REPO_ROOT / "dist"

DESCRIPTION = (
    "QWRT / OpenWrt PS5 Update Blocker + Offline Transparent Jailbreak Host "
    "(ElNino 14.00-14.42 + Relapse <=13.60 + Payload Manager v0.6.6, ZH/EN)"
)

INSTALL_SH = """#!/bin/sh
# Universal offline installer for QWRT / OpenWrt (works with both opkg and apk)
# Usage: sh install.sh [jb_host_target_dir]
set -eu

HERE="$(CDPATH= cd -- "$(dirname "$0")" && pwd)"
JB_TARGET="${1:-/mnt/storage/ps5/jb-host}"

echo "==> Installing luci-app-ps5block files..."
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


def parse_makefile_var(name: str) -> str:
    txt = MAKEFILE.read_text(encoding="utf-8")
    m = re.search(rf"^{re.escape(name)}:=(.+)$", txt, re.M)
    if not m:
        raise RuntimeError(f"Missing {name} in Makefile")
    return m.group(1).strip()


def resolve_epoch() -> int:
    env_val = os.environ.get("SOURCE_DATE_EPOCH")
    if env_val and env_val.isdigit():
        return int(env_val)
    try:
        out = subprocess.check_output(
            ["git", "log", "-1", "--format=%ct"], cwd=REPO_ROOT, text=True
        ).strip()
        if out.isdigit():
            return int(out)
    except Exception:
        pass
    return int(time.time())


def add_bytes(tf: tarfile.TarFile, arcname: str, data: bytes, mode: int, epoch: int) -> None:
    ti = tarfile.TarInfo(name=arcname)
    ti.size = len(data)
    ti.mode = mode
    ti.uid = 0
    ti.gid = 0
    ti.uname = "root"
    ti.gname = "root"
    ti.mtime = epoch
    tf.addfile(ti, io.BytesIO(data))


def add_dir_entries(
    tf: tarfile.TarFile, base_dir: Path, epoch: int, prefix: str = ".", skip_rel: set[str] | None = None
) -> int:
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
        ti.mtime = epoch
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


def build_ipk(out_path: Path, pkg_name: str, full_ver: str, url: str, maintainer: str, license_str: str, epoch: int) -> None:
    data_buf = io.BytesIO()
    with tarfile.open(fileobj=data_buf, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        installed_size = add_dir_entries(tf, SRC_DIR, epoch, prefix=".", skip_rel={"etc/config/ps5block"})
    data_bytes = data_buf.getvalue()

    control_txt = (
        f"Package: {pkg_name}\n"
        f"Version: {full_ver}\n"
        f"Depends: libc, luci-base, firewall4\n"
        f"License: {license_str}\n"
        f"Section: luci\n"
        f"SourceDateEpoch: {epoch}\n"
        f"URL: {url}\n"
        f"Maintainer: {maintainer}\n"
        f"Architecture: all\n"
        f"Installed-Size: {installed_size}\n"
        f"Description: {DESCRIPTION}\n"
    ).encode("utf-8")

    ctrl_buf = io.BytesIO()
    with tarfile.open(fileobj=ctrl_buf, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        add_bytes(tf, "./control", control_txt, 0o644, epoch)
        for script_name in ("postinst", "prerm", "postrm"):
            add_bytes(tf, f"./{script_name}", (SCRIPTS_DIR / script_name).read_bytes(), 0o755, epoch)
    ctrl_bytes = ctrl_buf.getvalue()

    with tarfile.open(out_path, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        add_bytes(tf, "./debian-binary", b"2.0\n", 0o644, epoch)
        add_bytes(tf, "./data.tar.gz", data_bytes, 0o644, epoch)
        add_bytes(tf, "./control.tar.gz", ctrl_bytes, 0o644, epoch)


def build_apk(
    out_path: Path, pkg_name: str, full_ver: str, url: str, maintainer: str, license_str: str, epoch: int, apk_bin: str | None
) -> bool:
    """Build a real OpenWrt 25.12+ apk-tools v3 package (ADB format) using native apk v3 or alpine:edge docker."""
    with tempfile.TemporaryDirectory(prefix="ps5block-apk-") as tmp:
        tmp_path = Path(tmp)
        stage = tmp_path / "files"
        shutil.copytree(SRC_DIR, stage)
        cfg = stage / "etc/config/ps5block"
        if cfg.exists():
            cfg.unlink()
        scripts_copy = tmp_path / "scripts"
        shutil.copytree(SCRIPTS_DIR, scripts_copy)
        for p in stage.rglob("*"):
            if p.is_dir():
                os.chmod(p, 0o755)
            else:
                os.chmod(p, 0o755 if os.access(p, os.X_OK) else 0o644)
        for p in scripts_copy.rglob("*"):
            if p.is_file():
                os.chmod(p, 0o755)

        out_dir = tmp_path / "out"
        out_dir.mkdir()
        out_file_in_tmp = out_dir / out_path.name

        common_args = [
            "mkpkg",
            "--info", f"name:{pkg_name}",
            "--info", f"version:{full_ver}",
            "--info", f"description:{DESCRIPTION}",
            "--info", "arch:noarch",
            "--info", f"license:{license_str}",
            "--info", f"origin:{pkg_name}",
            "--info", f"url:{url}",
            "--info", f"maintainer:{maintainer}",
            "--info", "depends:luci-base firewall4",
        ]

        if apk_bin:
            cmd = [
                apk_bin,
                *common_args,
                "--script", f"post-install:{scripts_copy / 'postinst'}",
                "--script", f"post-upgrade:{scripts_copy / 'postinst'}",
                "--script", f"pre-deinstall:{scripts_copy / 'prerm'}",
                "--script", f"post-deinstall:{scripts_copy / 'postrm'}",
                "--files", str(stage),
                "--output", str(out_file_in_tmp),
            ]
            env = dict(os.environ, SOURCE_DATE_EPOCH=str(epoch))
            subprocess.run(cmd, check=True, env=env)
            subprocess.run([apk_bin, "adbdump", str(out_file_in_tmp)], check=True, stdout=subprocess.DEVNULL)
        elif shutil.which("docker"):
            docker_cmd = [
                "docker", "run", "--rm",
                "-e", f"SOURCE_DATE_EPOCH={epoch}",
                "-v", f"{tmp_path}:/work",
                "alpine:edge",
                "sh", "-eu", "-c",
                (
                    "cp -a /work/files /tmp/stage && "
                    "cp -a /work/scripts /tmp/scripts && "
                    "chown -R 0:0 /tmp/stage /tmp/scripts && "
                    "apk mkpkg "
                    f"--info 'name:{pkg_name}' "
                    f"--info 'version:{full_ver}' "
                    f"--info 'description:{DESCRIPTION}' "
                    "--info 'arch:noarch' "
                    f"--info 'license:{license_str}' "
                    f"--info 'origin:{pkg_name}' "
                    f"--info 'url:{url}' "
                    f"--info 'maintainer:{maintainer}' "
                    "--info 'depends:luci-base firewall4' "
                    "--script 'post-install:/tmp/scripts/postinst' "
                    "--script 'post-upgrade:/tmp/scripts/postinst' "
                    "--script 'pre-deinstall:/tmp/scripts/prerm' "
                    "--script 'post-deinstall:/tmp/scripts/postrm' "
                    "--files /tmp/stage "
                    f"--output '/work/out/{out_path.name}' && "
                    f"apk adbdump '/work/out/{out_path.name}' >/dev/null && "
                    f"chown {os.getuid()}:{os.getgid()} '/work/out/{out_path.name}'"
                ),
            ]
            subprocess.run(docker_cmd, check=True)
        else:
            print("WARNING: neither apk-tools v3 nor docker found; skipping .apk build.")
            return False

        shutil.copy2(out_file_in_tmp, out_path)
        return True


def build_jb_host_tar(out_path: Path, epoch: int) -> None:
    with tarfile.open(out_path, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        add_dir_entries(tf, JB_DIR, epoch, prefix=".")


def build_full_tar(out_path: Path, epoch: int) -> None:
    with tarfile.open(out_path, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
        add_bytes(tf, "./install.sh", INSTALL_SH.encode("utf-8"), 0o755, epoch)
        add_dir_entries(tf, SRC_DIR, epoch, prefix="./rootfs", skip_rel={"etc/config/ps5block"})
        add_dir_entries(tf, JB_DIR, epoch, prefix="./jb-host")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk-bin", default=os.environ.get("APK", ""), help="Path to native apk-tools v3 binary")
    parser.add_argument("--skip-apk", action="store_true", help="Skip building OpenWrt 25.12 .apk package")
    args = parser.parse_args()

    pkg_name = parse_makefile_var("PKG_NAME")
    pkg_ver = parse_makefile_var("PKG_VERSION")
    pkg_rel = parse_makefile_var("PKG_RELEASE")
    pkg_url = parse_makefile_var("PKG_URL")
    pkg_maint = parse_makefile_var("PKG_MAINTAINER")
    pkg_lic = parse_makefile_var("PKG_LICENSE")
    full_ver = f"{pkg_ver}-r{pkg_rel}"
    release_tag = f"v{pkg_ver}"
    epoch = resolve_epoch()

    subprocess.run(["python3", str(REPO_ROOT / "tools/build_lmo.py")], check=True)
    subprocess.run(["sha256sum", "-c", "SHA256SUMS.txt"], cwd=JB_DIR, check=True, stdout=subprocess.DEVNULL)

    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True)

    ipk_path = DIST_DIR / f"{pkg_name}_{full_ver}_all.ipk"
    apk_path = DIST_DIR / f"{pkg_name}-{full_ver}.apk"
    jb_tar = DIST_DIR / f"qwrt-ps5-jailbreak-jb-host_{release_tag}.tar.gz"
    full_tar = DIST_DIR / f"qwrt-ps5-jailbreak-full_{release_tag}.tar.gz"

    build_ipk(ipk_path, pkg_name, full_ver, pkg_url, pkg_maint, pkg_lic, epoch)
    artifacts = [ipk_path]

    if not args.skip_apk:
        apk_bin = args.apk_bin or ""
        if apk_bin and not os.access(apk_bin, os.X_OK):
            raise RuntimeError(f"--apk-bin not executable: {apk_bin}")
        if not apk_bin:
            found = shutil.which("apk")
            if found:
                ver_out = subprocess.check_output([found, "--version"], text=True)
                if "apk-tools 3." in ver_out:
                    apk_bin = found
        if build_apk(apk_path, pkg_name, full_ver, pkg_url, pkg_maint, pkg_lic, epoch, apk_bin or None):
            artifacts.append(apk_path)

    build_jb_host_tar(jb_tar, epoch)
    build_full_tar(full_tar, epoch)
    artifacts.extend([jb_tar, full_tar])

    sums = []
    for p in artifacts:
        digest = sha256_file(p)
        sums.append(f"{digest}  {p.name}\n")
        print(f"Built {p.name} ({p.stat().st_size:,} B) sha256={digest}")

    sums_path = DIST_DIR / "SHA256SUMS.txt"
    sums_path.write_text("".join(sums), encoding="utf-8")
    print(f"Wrote {sums_path.name}")


if __name__ == "__main__":
    main()
