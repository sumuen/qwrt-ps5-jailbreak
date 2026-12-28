#!/usr/bin/env python3
"""Build reproducible OpenWrt / QWRT release packages in two tiers:
1. Standard all-in-one (recommended):
   - luci-app-ps5block_<ver>-r<rel>_all.ipk   (opkg: QWRT / ImmortalWrt / iStoreOS / OpenWrt <= 24.10)
   - luci-app-ps5block-<ver>-r<rel>.apk       (apk v3 noarch: official OpenWrt 25.12+)
   Bundles the LuCI plugin, offline jailbreak pages, and optional Japan region-locked toolbox.
2. Pure-code blob-free core (for 16 MB small-flash routers and audit-first users):
   - luci-app-ps5block-core_<ver>-r<rel>_all.ipk
   - luci-app-ps5block-core-<ver>-r<rel>.apk
   Contains zero upstream .elf/.bin blobs and zero jb-host web assets.
- SHA256SUMS.txt covering all built artifacts.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import io
import json
import os
import re
import shlex
import shutil
import subprocess
import tarfile
import tempfile
import time
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
MAKEFILE = REPO_ROOT / "Makefile"
SRC_DIR = REPO_ROOT / "src"
JB_DIR = REPO_ROOT / "jb-host"
JB_WWW_DIR = JB_DIR / "www"
SCRIPTS_DIR = REPO_ROOT / "scripts"
DIST_DIR = REPO_ROOT / "dist"

RELEASE_SUMMARIES: dict[str, tuple[str, str]] = {
    "2.4.0": (
        "小白友好双场景模式与离线提速大升级（响应 Issue #1 实机反馈）：新增「联网防更新 + 越狱（主力路由）」与「纯局域网精简越狱（副路由/断外网）」两大一键场景（ps5block preset online|lan_minimal）；纯局域网模式 :5553 直接 local=/#/ 秒回非越狱域 NXDOMAIN 并免除 L3 外网拉取与告警，彻底解决断网环境下 Payload Manager 拉起卡顿 15–30 秒与 4 秒重复 refresh 日志；Relapse 改非阻塞触发 :9021 避免抢占用户指南窗口；证书签发新增第 3 级兜底（openssl → px5g → 复用本机 /etc/uhttpd.crt），免装 openssl-util。",
        "Beginner-friendly dual-mode presets & offline speedup (Issue #1 feedback): adds one-click Online Protection + Jailbreak (main router) and Pure LAN Minimal Jailbreak (offline/secondary router) presets via ps5block preset online|lan_minimal; pure-LAN isolated :5553 returns instant NXDOMAIN (local=/#/) for non-jailbreak domains and skips external L3 polling/warnings, eliminating 15-30s offline Payload Manager startup stalls and 4s refresh log spam; Relapse uses fast non-blocking :9021 fetch to avoid User's Guide WebView contention; TLS cert generation adds 3rd-level local /etc/uhttpd.crt reuse fallback after openssl and px5g.",
    ),
    "2.3.7": (
        "修复 ImmortalWrt / OpenWrt 25.12 实机兼容性问题（Issue #1）：自签证书新增 px5g 自动兜底（免强制安装 openssl-util）并暴露明确错误提示；fw4 持久化自动创建 /usr/share/nftables.d/ruleset-post 目录；L3 解析新增 WAN 上游与国内/国际双区预检探活 + 有界并发，告别国内无代理/离线路由 31 秒全超时；顺手优化联发科 Filogic 硬件流表按主机清理与脱敏诊断端口配额。",
        "Fixes ImmortalWrt / OpenWrt 25.12 compatibility issues (Issue #1): adds automatic px5g TLS cert fallback (works out-of-the-box without openssl-util) plus explicit cert-tool error reporting; auto-creates /usr/share/nftables.d/ruleset-post for fw4 persistence; replaces blind overseas-only L3 refresh with WAN/dual-region pre-flight probing and bounded concurrency; adds surgical per-console conntrack flush for flow_offloading and balanced :53/:5553/:5554 listener quotas in diag-report.",
    ),
    "2.3.6": (
        "上游追更：ElNino 媒体栏离线 App 安装器升至 elnino-v1.0.7（autoload.elf 未变），并顺手修正发布说明与清单注释。",
        "Upstream refresh: ElNino Media-tab offline app installer bumped to elnino-v1.0.7 (autoload.elf unchanged), plus release-note wording and manifest comment cleanups.",
    ),
    "2.3.5": (
        "越狱引擎升级：13.60 由停更的 ntfargo/Relapse-Exploit 换为 ufm42/wobkot（wobkot 用户态 + ufm42/kexp v1.1 + elfldr v0.28+），修复在 checking aio groups 卡死；新增上游停更门禁、首页推荐主卡居中防误触与 LuCI 五分页中文界面。",
        "Jailbreak engine upgrade: 13.60 switches from unmaintained ntfargo/Relapse-Exploit to ufm42/wobkot (wobkot userland + ufm42/kexp v1.1 + elfldr v0.28+), fixing the hang at checking aio groups; adds upstream staleness gate, centered landing primary card anti-misclick guard, and 5-tab Chinese LuCI UI.",
    ),
    "2.3.4": (
        "大幅优化 LuCI 首页秒开性能：首屏采用非阻塞快速快照 + 60 秒实测缓存，渲染后异步无感刷新实时端口与 DNS 自检；后端合并为单次 nft 读表、单遍纯 Shell 计数器聚合、并发 DNS 自检、客户端/证书/安装包档位缓存，彻底消除 ~150 次重复子进程开销。",
        "Major LuCI first-paint speedup: non-blocking fast snapshot with 60s probe/DNS cache plus immediate post-render background live refresh; backend consolidated to single nft table dump, zero-fork shell counter aggregation, parallel DNS self-checks, and client/TLS/package-tier memoization.",
    ),
    "2.3.3": (
        "三层正交 DNS 架构减法重构（双栈 :5553 隔离解析、零污染主 dnsmasq、智能上游自动适配 OpenClash/AdGuardHome/SmartDNS/MosDNS/Nikki、mode=ip 独立纯更新 IPv6 :5554 盾、@upd6 移出共享 CDN 去误伤、一键纯局域网断外网模式）与 LuCI 网络诊断页重设计。",
        "Three-layer orthogonal DNS refactor (dual-stack :5553 sinkhole, zero main dnsmasq pollution, smart upstream auto-detection for OpenClash/AdGuardHome/SmartDNS/MosDNS/Nikki, isolated :5554 update-only IPv6 guard, pure-update @upd6 without shared CDN collateral, one-click LAN-only mode) and redesigned LuCI Diagnostics page.",
    ),
    "2.3.2": (
        "新增系统诊断一键脱敏报告导出（公网 IP/MAC 自动脱敏、非 HTTPS 兼容复制）与 LuCI 自动检查/一键后台验签更新（区分标准包与 -core 精简包、防 rpcd 重启断流）。",
        "Added one-click sanitized diagnostic report export (public IP/MAC scrubbing, HTTP-safe copy) and LuCI update check with detached SHA-256 verified background upgrade (standard vs -core aware).",
    ),
    "2.3.1": (
        "新增主机在线与 :8084/:9021/:2121 实时探测、LAN IPv6 防偷跑自检与 OpenClash DNS 端口防冲突加固。",
        "Added live PS5 :8084/:9021/:2121 status probing, local IPv6 anti-leak self-check, and OpenClash DNS hijack port collision hardening.",
    ),
}


@dataclass(frozen=True)
class PackageTier:
    pkg_name: str
    description: str
    bundle_jb_host: bool
    ipk_conflicts: str
    ipk_provides: str
    apk_depends: str
    apk_provides: str


def build_package_tiers(base_name: str, full_ver: str) -> tuple[PackageTier, PackageTier]:
    core_name = f"{base_name}-core"
    standard = PackageTier(
        pkg_name=base_name,
        description=(
            "QWRT / OpenWrt PS5 Update Blocker + Offline Transparent Jailbreak Host "
            "(all-in-one: ElNino 14.00-14.42 + Relapse <=13.60 + Payload Manager v0.6.6 + optional toolbox, ZH/EN)"
        ),
        bundle_jb_host=True,
        ipk_conflicts=core_name,
        ipk_provides="",
        apk_depends=f"luci-base firewall4 uhttpd !{core_name}",
        apk_provides="",
    )
    core = PackageTier(
        pkg_name=core_name,
        description=(
            "QWRT / OpenWrt PS5 Update Blocker + Transparent Jailbreak Host Engine "
            "(pure-code blob-free core for small-flash routers; zero bundled ELFs, ZH/EN)"
        ),
        bundle_jb_host=False,
        ipk_conflicts=base_name,
        ipk_provides=base_name,
        apk_depends=f"luci-base firewall4 uhttpd !{base_name}",
        apk_provides=f"{base_name}={full_ver}",
    )
    return standard, core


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


def stage_rootfs(stage: Path, tier: PackageTier) -> None:
    shutil.copytree(SRC_DIR, stage)
    cfg = stage / "etc/config/ps5block"
    if cfg.exists():
        cfg.unlink()
    jb_target = stage / "usr/share/ps5block/jb-host/www"
    if tier.bundle_jb_host:
        shutil.copytree(JB_WWW_DIR, jb_target)
    for p in stage.rglob("*"):
        if p.is_dir():
            os.chmod(p, 0o755)
        else:
            # Static web assets under jb-host/www are always 0644
            if tier.bundle_jb_host and jb_target in p.parents:
                os.chmod(p, 0o644)
            else:
                os.chmod(p, 0o755 if os.access(p, os.X_OK) else 0o644)


def build_ipk(
    out_path: Path, tier: PackageTier, full_ver: str, url: str, maintainer: str, license_str: str, epoch: int
) -> None:
    with tempfile.TemporaryDirectory(prefix="ps5block-ipk-") as tmp:
        stage = Path(tmp) / "files"
        stage_rootfs(stage, tier)
        data_buf = io.BytesIO()
        with tarfile.open(fileobj=data_buf, mode="w:gz", format=tarfile.GNU_FORMAT) as tf:
            installed_size = add_dir_entries(tf, stage, epoch, prefix=".")
        data_bytes = data_buf.getvalue()

    lines = [
        f"Package: {tier.pkg_name}",
        f"Version: {full_ver}",
        "Depends: libc, luci-base, firewall4, uhttpd",
    ]
    if tier.ipk_conflicts:
        lines.append(f"Conflicts: {tier.ipk_conflicts}")
    if tier.ipk_provides:
        lines.append(f"Provides: {tier.ipk_provides}")
    lines.extend([
        f"License: {license_str}",
        "Section: luci",
        f"SourceDateEpoch: {epoch}",
        f"URL: {url}",
        f"Maintainer: {maintainer}",
        "Architecture: all",
        f"Installed-Size: {installed_size}",
        f"Description: {tier.description}",
    ])
    control_txt = ("\n".join(lines) + "\n").encode("utf-8")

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
    out_path: Path, tier: PackageTier, full_ver: str, url: str, maintainer: str, license_str: str, epoch: int, apk_bin: str | None
) -> bool:
    """Build a real OpenWrt 25.12+ apk-tools v3 package (ADB format) using native apk v3 or alpine:edge docker."""
    with tempfile.TemporaryDirectory(prefix="ps5block-apk-") as tmp:
        tmp_path = Path(tmp)
        stage = tmp_path / "files"
        stage_rootfs(stage, tier)
        scripts_copy = tmp_path / "scripts"
        shutil.copytree(SCRIPTS_DIR, scripts_copy)
        for p in scripts_copy.rglob("*"):
            if p.is_file():
                os.chmod(p, 0o755)

        out_dir = tmp_path / "out"
        out_dir.mkdir()
        out_file_in_tmp = out_dir / out_path.name

        info_pairs = [
            f"name:{tier.pkg_name}",
            f"version:{full_ver}",
            f"description:{tier.description}",
            "arch:noarch",
            f"license:{license_str}",
            f"origin:{tier.pkg_name}",
            f"url:{url}",
            f"maintainer:{maintainer}",
            f"depends:{tier.apk_depends}",
        ]
        if tier.apk_provides:
            info_pairs.append(f"provides:{tier.apk_provides}")

        common_args = ["mkpkg"]
        for pair in info_pairs:
            common_args.extend(["--info", pair])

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
            info_flags = " ".join(f"--info {shlex.quote(pair)}" for pair in info_pairs)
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
                    f"apk mkpkg {info_flags} "
                    "--script 'post-install:/tmp/scripts/postinst' "
                    "--script 'post-upgrade:/tmp/scripts/postinst' "
                    "--script 'pre-deinstall:/tmp/scripts/prerm' "
                    "--script 'post-deinstall:/tmp/scripts/postrm' "
                    "--files /tmp/stage "
                    f"--output {shlex.quote('/work/out/' + out_path.name)} && "
                    f"apk adbdump {shlex.quote('/work/out/' + out_path.name)} >/dev/null && "
                    f"chown {os.getuid()}:{os.getgid()} {shlex.quote('/work/out/' + out_path.name)}"
                ),
            ]
            subprocess.run(docker_cmd, check=True)
        else:
            print("WARNING: neither apk-tools v3 nor docker found; skipping .apk build.")
            return False

        shutil.copy2(out_file_in_tmp, out_path)
        return True


def resolve_apk_binary(explicit_path: str) -> str | None:
    if explicit_path:
        if not os.access(explicit_path, os.X_OK):
            raise RuntimeError(f"--apk-bin not executable: {explicit_path}")
        return explicit_path
    found = shutil.which("apk")
    if found:
        ver_out = subprocess.check_output([found, "--version"], text=True)
        if "apk-tools 3." in ver_out:
            return found
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--apk-bin", default=os.environ.get("APK", ""), help="Path to native apk-tools v3 binary")
    parser.add_argument("--skip-apk", action="store_true", help="Skip building OpenWrt 25.12 .apk packages")
    parser.add_argument("--out-dir", default=str(DIST_DIR), help="Output directory for built artifacts")
    parser.add_argument("--notes-zh", default="", help="Optional Chinese summary for release-manifest.json")
    parser.add_argument("--notes-en", default="", help="Optional English summary for release-manifest.json")
    parser.add_argument(
        "--check-upstreams",
        action="store_true",
        help="Run live online tools/check_upstream.py check before packaging (blocks on DRIFT/STALE)",
    )
    args = parser.parse_args()

    pkg_name = parse_makefile_var("PKG_NAME")
    pkg_ver = parse_makefile_var("PKG_VERSION")
    pkg_rel = parse_makefile_var("PKG_RELEASE")
    pkg_url = parse_makefile_var("PKG_URL")
    pkg_maint = parse_makefile_var("PKG_MAINTAINER")
    pkg_lic = parse_makefile_var("PKG_LICENSE")
    full_ver = f"{pkg_ver}-r{pkg_rel}"
    tag = f"v{pkg_ver}"
    epoch = resolve_epoch()
    published_at = datetime.datetime.fromtimestamp(epoch, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    subprocess.run(["python3", str(REPO_ROOT / "tools/build_lmo.py")], check=True)
    subprocess.run(["python3", str(REPO_ROOT / "tools/check_upstream.py"), "verify"], check=True)
    if args.check_upstreams:
        subprocess.run(["python3", str(REPO_ROOT / "tools/check_upstream.py"), "check"], check=True)
    subprocess.run(["sha256sum", "-c", "SHA256SUMS.txt"], cwd=JB_DIR, check=True, stdout=subprocess.DEVNULL)

    out_dir = Path(args.out_dir)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)

    apk_bin = None if args.skip_apk else resolve_apk_binary(args.apk_bin or "")
    tiers = build_package_tiers(pkg_name, full_ver)

    artifacts: list[tuple[str, str, str, Path]] = []
    for tier in tiers:
        tier_key = "standard" if tier.bundle_jb_host else "core"
        ipk_path = out_dir / f"{tier.pkg_name}_{full_ver}_all.ipk"
        build_ipk(ipk_path, tier, full_ver, pkg_url, pkg_maint, pkg_lic, epoch)
        artifacts.append((f"{tier_key}_ipk", tier_key, "opkg", ipk_path))

        if not args.skip_apk:
            apk_path = out_dir / f"{tier.pkg_name}-{full_ver}.apk"
            if build_apk(apk_path, tier, full_ver, pkg_url, pkg_maint, pkg_lic, epoch, apk_bin):
                artifacts.append((f"{tier_key}_apk", tier_key, "apk", apk_path))

    sums = []
    manifest_pkgs: dict[str, dict[str, object]] = {}
    base_url = pkg_url.rstrip("/")
    for asset_key, tier_key, pkg_mgr, p in artifacts:
        digest = sha256_file(p)
        sz = p.stat().st_size
        sums.append(f"{digest}  {p.name}\n")
        manifest_pkgs[asset_key] = {
            "pkg_name": pkg_name if tier_key == "standard" else f"{pkg_name}-core",
            "tier": tier_key,
            "pkg_manager": pkg_mgr,
            "filename": p.name,
            "size": sz,
            "sha256": digest,
            "github_url": f"{base_url}/releases/download/{tag}/{p.name}",
        }
        print(f"Built {p.name} ({sz:,} B) sha256={digest}")

    sums_path = out_dir / "SHA256SUMS.txt"
    sums_path.write_text("".join(sums), encoding="utf-8")
    print(f"Wrote {sums_path.name}")

    default_zh, default_en = RELEASE_SUMMARIES.get(
        pkg_ver,
        (f"QWRT PS5 越狱 {tag} 正式版更新。", f"QWRT PS5 Jailbreak {tag} release."),
    )
    manifest = {
        "schema": 1,
        "version": pkg_ver,
        "release": int(pkg_rel) if pkg_rel.isdigit() else 1,
        "full_version": full_ver,
        "tag": tag,
        "published_at": published_at,
        "release_url": f"{base_url}/releases/tag/{tag}",
        "notes_zh": args.notes_zh.strip() or default_zh,
        "notes_en": args.notes_en.strip() or default_en,
        "packages": manifest_pkgs,
    }
    manifest_path = out_dir / "release-manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {manifest_path.name}")


if __name__ == "__main__":
    main()
