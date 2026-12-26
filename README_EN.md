# QWRT PS5 Jailbreak

[简体中文](README.md) | **English**

An all-in-one **PS5 Update Blocker + Offline Transparent Jailbreak Host** LuCI plugin for **QWRT / OpenWrt** routers.  
No PC, no Docker, no Python, and no internet required.

## What You Get

- **Hardened 3-Layer Update Blocking**: DNS + DoT/DoH + IPv4/IPv6 Sony CDN blocking with IP mode for wireless repeaters, OpenClash coexistence, and QCA ECM offload flushing.
- **Offline Transparent Jailbreak Host**: Open **User's Guide** on your PS5 to jailbreak directly from the router — supports both **FW `≤ 13.60` (Relapse)** and **FW `14.00–14.42` (ElNino)**.
- **Auto Payload Manager Handoff**: Automatically hands off to bundled official **`Payload Manager v0.6.6`** (or `autoload.elf` on 14.xx) to run your console's autoload list.
- **Native PS5 Bilingual UI + Anti-Relaunch Guard**: Chinese-first with one-press **`△`** English toggle, full DualSense navigation, and a dual-layer `:8084` guard against accidental relaunch.

## Quick Start (3 Steps)

1. **Install**: Download `luci-app-ps5block_2.0.0-qwrt_all.ipk` (install via LuCI or `opkg install`) and `qwrt-ps5-jailbreak-jb-host_v2.0.0.tar.gz` (extract to router storage, e.g. `/mnt/storage/ps5/jb-host`) from [**Releases**](https://github.com/sumuen/qwrt-ps5-jailbreak/releases).
2. **Enable in LuCI**: Go to **Services → PS5 Update Block**, add your PS5 (`mode=ip` recommended behind repeaters), enable blocking, then turn on **Local Transparent JB Host** pointing to `jb-host/www`.
3. **Run on PS5**: Leave PS5 DNS on Automatic (or router IP), open **Settings → Guide & Tips, Health & Safety, and Other Information → User's Guide**, accept the self-signed certificate once, press **`△`** for English if desired, and press **`×`** to launch.

## Further Documentation

- [Deployment, Layout & Troubleshooting](docs/DEPLOY.md)
- [Architecture & How It Works](docs/ARCHITECTURE.md)
- [Third-Party Notices & Licenses](THIRD_PARTY_NOTICES.md)
