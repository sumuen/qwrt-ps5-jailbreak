# QWRT PS5 Jailbreak

[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](LICENSE)

[简体中文](README.md) | **English**

An all-in-one **PS5 Update Blocker + Offline Transparent Jailbreak Host** LuCI plugin for **QWRT / OpenWrt (`fw4`)** routers. Install on your router and jailbreak your PS5 with no PC and no internet.

## Router Requirements & Tested Environment

- **Firmware & Firewall Requirement**: Requires **`firewall4` (`fw4` / `nftables`)** — OpenWrt `22.03+`, QWRT, ImmortalWrt, or iStoreOS modern `fw4` builds. Non-OpenWrt firmwares (such as Asuswrt-Merlin / Padavan) and legacy `firewall3` (`iptables`-only) firmwares are **not supported**. Zero Python, zero Docker, architecture-independent (`all` / `noarch` — ARM / x86 / MIPS).
- **Tested Hardware**:
  - Router: **JDCloud BE6500** (`ipq53xx` / `aarch64_cortex-a53`), **QWRT `25.12.2`** (`R26.10.3 / QSDK 12.5`, Linux `5.4.213`, `fw4`)
  - Consoles: PS5 Slim **FW `13.60`** & region-locked JP PS5 **FW `14.00.00.39`**
- **Flash Space**: Standard all-in-one package (~`5.8 MB`) needs **≥ 10 MB** free on `/overlay`; 16 MB small-flash routers or audit-first users can install the ~`122 KB` blob-free `luci-app-ps5block-core` package instead.
- **Required Packages & Tested Versions** (pre-installed on most modern `fw4` builds; **no manual `openssl-util` needed**; install any missing core tools via `opkg` / `apk`):

| Required Package / Library | Minimum Recommended | Tested Version (QWRT `25.12.2`) | Purpose |
| :--- | :--- | :--- | :--- |
| `firewall4` (`fw4`) + `nftables` | `fw4` / `nftables ≥ 1.0` | `firewall4 2023-09-01` / `nftables-json 1.0.8` | 3-layer update blocking & transparent traffic redirect |
| `uhttpd` + TLS backend | HTTPS + CGI enabled | `uhttpd 2025-10-03` + `libustream-openssl` | Local offline HTTP/HTTPS host & shell CGI payload folder streaming |
| TLS cert (3-level auto fallback) | `openssl` / `px5g` / `/etc/uhttpd.crt` | `openssl-util 3.0.22` / `px5g-mbedtls` / router cert reuse | Auto-generates or reuses local `:18443` cert (works out-of-the-box without `openssl-util`) |
| `dnsmasq` / `dnsmasq-full` | `dnsmasq ≥ 2.86` | `dnsmasq-full 2.93` | Dedicated PS5 DNS forwarder & 5 User's Guide domain hijack |
| `luci-base` + `rpcd` | OpenWrt `22.03+` LuCI | `luci-base 26.274` / `rpcd 2024-09-17` / `uhttpd-mod-ubus` | LuCI Web UI & ubus backend |
| `busybox` | Built-in | `BusyBox 1.33.2` | POSIX shell, `awk`, `nc`, `sha256sum` |

## Screenshots

<table>
  <tr>
    <th align="center">PS5 User's Guide Jailbreak Page (Auto-Matched Firmware Entry)</th>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/images/en/ps5-jailbreak.png" alt="PS5 User's Guide Jailbreak Page" width="100%" />
    </td>
  </tr>
</table>

<table>
  <tr>
    <th width="64%" align="center">Router LuCI Overview (Desktop)</th>
    <th width="36%" align="center">Router LuCI Overview (Mobile)</th>
  </tr>
  <tr>
    <td width="64%" align="center" valign="middle">
      <img src="docs/images/en/luci-overview-desktop.png" alt="Router LuCI Overview Desktop" width="100%" />
    </td>
    <td width="36%" align="center" valign="middle">
      <img src="docs/images/en/luci-overview-mobile.png" alt="Router LuCI Overview Mobile" width="100%" />
    </td>
  </tr>
</table>

<table>
  <tr>
    <th align="center">Router LuCI · Payloads &amp; Tools (Direct Push · Autoload Folder · JP Starter Toolbox)</th>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/images/en/luci-payload.png" alt="Router LuCI Payloads and Tools" width="100%" />
    </td>
  </tr>
</table>

## Features

- **Beginner-Friendly Dual Scenario Presets**:
  - **Online Protection + Jailbreak (Main Router)**: 3-layer DNS + DoT/DoH + IPv4/IPv6 Sony CDN blocking with 45 official IEEE Sony OUI prefixes, IP mode for wireless repeaters, OpenClash coexistence, and QCA ECM / Filogic offload flushing.
  - **Pure LAN Minimal Jailbreak (Offline / Secondary Router)**: Cuts all PS5 WAN traffic and answers non-jailbreak DNS with instant `NXDOMAIN` (`local=/#/`), skipping external L3 IP polling, eliminating offline warnings, and speeding up Payload Manager launch.
- **Offline User's Guide Jailbreak**: Open **User's Guide** on your PS5 to jailbreak directly from the router — supports FW `≤ 13.60` (Relapse, ufm42/wobkot engine with fast non-blocking `Payload Manager` handoff) and FW `14.00–14.42` (ElNino).
- **Dual Payload Loading Modes**:
  - **Payload Manager (Default)**: Automatically hands off to bundled `Payload Manager v0.6.6` (or `autoload.elf` on 14.xx) to run your console's autoload list.
  - **Router Payload Folder**: Put `.elf` / `.bin` files in `/etc/ps5block/payloads/` via LuCI or SCP to auto-inject in natural order over HTTP with confirmed download receipts and cooldown protection — no USB stick needed.
- **Native PS5 Bilingual UI & Anti-Relaunch Guard**: Full DualSense navigation, one-press `△` English/Chinese toggle, and automatic protection against accidental double-launches.
- **Opt-In Starter Helpers & 122 KB Core Build**: Standard package includes optional tools (off by default): `ftpsrv v0.23`, `ELNA00001` 14.xx offline Media app installer, and open-source registry-only language / Remote Play activation & PIN popup payloads under [`extras-src/`](extras-src/). Small-flash (16 MB) or audit-first users can install the ~122 KB blob-free `-core` package instead.

## Install & Use

1. **Download** from [**Releases**](https://github.com/sumuen/qwrt-ps5-jailbreak/releases) (standard all-in-one package ~`5.8 MB`):
   - QWRT / ImmortalWrt / iStoreOS / OpenWrt `22.03–24.10` (`fw4`) → download `luci-app-ps5block_*_all.ipk`
   - Official OpenWrt `25.12+` (`fw4`) → download `luci-app-ps5block-*.apk`
   - For 16 MB flash routers or audit-first setups, grab the ~`122 KB` blob-free `luci-app-ps5block-core` package from the same Release.
2. **Install on your router**:
   - `.ipk`: In LuCI go to **System → Software → Upload Package** and install the `.ipk`.
   - `.apk`: Via SSH run `apk add --allow-untrusted luci-app-ps5block-*.apk`.
3. **Enable in LuCI**:
   - Go to **Services → PS5 Jailbreak**, choose **Enable Online Protection & Jailbreak** (main router) or **Enable Pure LAN Minimal Mode** (offline/secondary router), and confirm your PS5 is listed as Managed.
4. **Jailbreak on PS5**:
   - Leave PS5 DNS on Automatic, or set it to your router IP.
   - Open **Settings → Guide & Tips, Health & Safety, and Other Information → User's Guide**, accept the certificate once, press `△` for English if needed, and press `×` to start.

### Install with a Local AI Agent (Optional)

If you use **Codex**, **Claude Code**, **OpenClaw**, **Cursor**, or **Antigravity**, fill in your router's SSH details below to verify `fw4` and dependencies, detect `opkg` vs `apk`, check flash space, verify SHA-256, and finish setup automatically:

```text
Deploy the latest release of https://github.com/sumuen/qwrt-ps5-jailbreak to my router:
- SSH host: <ROUTER_IP> (port 22)
- User: root, Password: <ROUTER_PASSWORD>

Please execute these steps:
1. Connect via SSH, verify the router uses firewall4 (fw4) / nftables (`command -v fw4 && nft --version`), check uhttpd/dnsmasq/openssl-or-px5g availability, detect opkg vs apk, and check free space on /overlay (`df -m /overlay`). If the router is legacy fw3/iptables-only, stop and inform me immediately.
2. If free space >= 10 MB, download the standard all-in-one package (luci-app-ps5block_*_all.ipk or luci-app-ps5block-*.apk); if < 10 MB, tell me first and use the ~75 KB blob-free core package (luci-app-ps5block-core) instead.
3. Download SHA256SUMS.txt from the same release, verify the package SHA-256 before installing, then install and clear the LuCI cache.
4. Enable update protection and offline jailbreak hosting (ps5block enable && ps5block jb-host on), then run ps5block detect and ps5block status to confirm the service is healthy and check if any PS5 is detected on LAN.
5. Summarize the LuCI URL, detected consoles, and next steps on the PS5.
```

## Troubleshooting & 1-Line Environment Pre-Check

- **Plugin already installed**: Open **Services → PS5 Jailbreak → Status & Diagnostics** in LuCI and click **Export Sanitized Diagnostics** (or run `ps5block diag-report` over SSH). It generates a compact 40–60 line Markdown report with public IPv4/IPv6 prefixes scrubbed to `<PUBLIC_V4>`/`<PUBLIC_V6>`, MACs masked to OUI prefix, and zero proxy subscriptions or credentials. For online upgrades and optional GitHub mirror settings, open the dedicated **Services → PS5 Jailbreak → Software Update** tab (automatically matching Standard vs `-core` with full SHA-256 verification).
- **DNS coexistence note**: The plugin runs isolated `:5553` / `:5554` DNS engines without polluting main `dnsmasq`, working seamlessly alongside OpenClash, PassWall, Nikki, AdGuardHome, SmartDNS, and MosDNS. Even if main `:53` is served by AdGuardHome or SmartDNS, keep the lightweight `dnsmasq` binary installed for the isolated sinkhole (if startup fails, `ps5block` refuses to load redirects to prevent a DNS blackhole).
- **Cannot install or open LuCI yet (1-line SSH pre-check)**: Run this read-only, zero-secret command over SSH and paste its output in your issue report to immediately inspect firmware type, `fw4`, core dependencies, package manager (`opkg` vs `apk`), and `/overlay` free space:

```sh
sh -c 'echo "=== Pre-check ==="; grep -E "DISTRIB_(ID|RELEASE|TARGET|ARCH)" /etc/openwrt_release 2>/dev/null || uname -a; cat /tmp/sysinfo/model 2>/dev/null; echo "fw4=$(command -v fw4 || echo MISSING) nft=$(nft --version 2>/dev/null || echo MISSING) pkgmgr=$(command -v apk || command -v opkg || echo MISSING)"; echo "uhttpd=$(command -v uhttpd || echo MISSING) openssl=$(openssl version 2>/dev/null || echo MISSING) px5g=$(command -v px5g || [ -x /usr/sbin/px5g ] && echo /usr/sbin/px5g || echo MISSING) dnsmasq=$(dnsmasq --version 2>/dev/null | head -n1 || echo MISSING)"; df -h /overlay /tmp 2>/dev/null'
```

## Documentation

- [Troubleshooting & Developer Guide](docs/DEPLOY.md)
- [Architecture & How It Works](docs/ARCHITECTURE.md)
- [License (`MITNC-1.1`)](LICENSE) & [Third-Party Notices](THIRD_PARTY_NOTICES.md)
