# QWRT PS5 Jailbreak

[简体中文](README.md) | **English**

An all-in-one **PS5 Update Blocker + Offline Transparent Jailbreak Host** LuCI plugin for **QWRT / OpenWrt** routers.  
Install on your router and jailbreak your PS5 with no PC and no internet.

## Screenshots

| PS5 User's Guide Jailbreak Page | Router LuCI Overview (Desktop) |
| :---: | :---: |
| ![PS5 Jailbreak Page](docs/images/en/ps5-jailbreak.png) | ![LuCI Overview Desktop](docs/images/en/luci-overview-desktop.png) |

| Router LuCI Overview (Mobile) | Payload Sender |
| :---: | :---: |
| <img src="docs/images/en/luci-overview-mobile.png" width="260" alt="LuCI Overview Mobile" /> | ![Payload Sender](docs/images/en/luci-payload.png) |

## Features

- **3-Layer Update Blocking + Auto PS5 Detection**: DNS + DoT/DoH + IPv4/IPv6 Sony CDN blocking with 45 official IEEE Sony Interactive Entertainment OUI prefixes (including latest Slim/Pro models), IP mode for wireless repeaters, OpenClash coexistence, and QCA ECM offload flushing.
- **Offline Router Jailbreak**: Open **User's Guide** on your PS5 to jailbreak directly from the router — supports **FW `≤ 13.60` (Relapse)** and **FW `14.00–14.42` (ElNino)**.
- **Auto Payload Manager Handoff (Default)**: Automatically launches bundled **`Payload Manager v0.6.6`** (or `autoload.elf` on 14.xx) to run your console's autoload list.
- **Router Payload Folder Mode (Optional)**: Switch post-jailbreak loading to the router's `/etc/ps5block/payloads/` folder (upload via LuCI or SCP, e.g. `10-kstuff.elf`, `20-ps5upload.elf`). Payloads auto-inject in natural order over HTTP with confirmed download receipts and cooldown protection — no USB stick and no restarts needed.
- **Native PS5 Bilingual UI + Anti-Relaunch Guard**: Full DualSense navigation, one-press **`△`** English/Chinese toggle, and automatic protection against accidental relaunch.
- **Optional One-Click Starter Helpers & Small-Flash Core Build**: Standard package also includes opt-in open-source helpers (FTP `ftpsrv v0.23`, `ELNA00001` 14.xx offline Media app installer, and optional region-locked language/Remote Play tools under [`extras-src/`](extras-src/), all off by default). Small-flash (16 MB) or audit-first users can install the ~75 KB blob-free `-core` package instead.

## Install & Use

1. **Download** from [**Releases**](https://github.com/sumuen/qwrt-ps5-jailbreak/releases) (standard all-in-one package ~5.8 MB recommended):
   - **QWRT / ImmortalWrt / iStoreOS / OpenWrt ≤ 24.10** → download **`luci-app-ps5block_*_all.ipk`**
   - **Official OpenWrt 25.12+** → download **`luci-app-ps5block-*.apk`**
   - *Need a tiny blob-free package (~75 KB, zero upstream ELFs) for a 16 MB flash router? Grab `luci-app-ps5block-core` from the same Release.*
2. **Install on your router**:
   - **`.ipk`**: In LuCI go to **System → Software → Upload Package** and install the `.ipk`.
   - **`.apk`**: Via SSH run `apk add --allow-untrusted luci-app-ps5block-*.apk`.
3. **Enable in LuCI**:
   - Go to **Services → PS5 Jailbreak**, click **Enable Jailbreak & Protection**, and confirm your PS5 is listed as Managed.
4. **Jailbreak on PS5**:
   - Leave PS5 DNS on Automatic (or set it to your router IP).
   - Open **Settings → Guide & Tips, Health & Safety, and Other Information → User's Guide**, accept the certificate once, press **`△`** for English if desired, and press **`×`** to start.

### Install with a Local AI Agent (Optional)

If you use a local AI agent such as **Codex**, **Claude Code**, **OpenClaw**, **Cursor**, or **Antigravity**, fill in your router's SSH details below and send it the prompt to detect `opkg` vs `apk`, check free flash space, verify SHA-256, and finish setup automatically:

```text
Deploy the latest release of https://github.com/sumuen/qwrt-ps5-jailbreak to my router:
- SSH host: <ROUTER_IP> (port 22)
- User: root, Password: <ROUTER_PASSWORD>

Please execute these steps:
1. Connect via SSH, detect whether the router uses opkg or apk, and check free space on /overlay (df -m /overlay).
2. If free space >= 10 MB, download the standard all-in-one package (luci-app-ps5block_*_all.ipk or luci-app-ps5block-*.apk); if < 10 MB, tell me first and use the ~75 KB blob-free core package (luci-app-ps5block-core) instead.
3. Download SHA256SUMS.txt from the same release, verify the package SHA-256 before installing, then install and clear the LuCI cache.
4. Enable update protection and offline jailbreak hosting (ps5block enable && ps5block jb-host on), then run ps5block detect and ps5block status to confirm the service is healthy and check if any PS5 is detected on LAN.
5. Summarize the LuCI URL, detected consoles, and next steps on the PS5.
```

## Documentation

- [Troubleshooting & Developer Guide](docs/DEPLOY.md)
- [Architecture & How It Works](docs/ARCHITECTURE.md)
- [Third-Party Notices & Licenses](THIRD_PARTY_NOTICES.md)
