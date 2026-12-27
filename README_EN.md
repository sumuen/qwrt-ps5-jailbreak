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

- **3-Layer Update Blocking**: DNS + DoT/DoH + IPv4/IPv6 Sony CDN blocking with IP mode for wireless repeaters, OpenClash coexistence, and QCA ECM offload flushing.
- **Offline Router Jailbreak**: Open **User's Guide** on your PS5 to jailbreak directly from the router — supports **FW `≤ 13.60` (Relapse)** and **FW `14.00–14.42` (ElNino)**.
- **Auto Payload Manager Handoff (Default)**: Automatically launches bundled **`Payload Manager v0.6.6`** (or `autoload.elf` on 14.xx) to run your console's autoload list.
- **Router Payload Folder Mode (Optional)**: Switch post-jailbreak loading to the router's `/etc/ps5block/payloads/` folder (upload via LuCI or SCP, e.g. `10-kstuff.elf`, `20-ps5upload.elf`). Payloads auto-inject in natural order over HTTP with confirmed download receipts and cooldown protection — no USB stick and no restarts needed.
- **Native PS5 Bilingual UI + Anti-Relaunch Guard**: Chinese-first with one-press **`△`** English toggle, full DualSense navigation, and automatic protection against accidental relaunch.

## Install & Use

1. **Download** from [**Releases**](https://github.com/sumuen/qwrt-ps5-jailbreak/releases):
   - **QWRT / ImmortalWrt / iStoreOS / OpenWrt ≤ 24.10** → download **`.ipk`**
   - **Official OpenWrt 25.12+** → download **`.apk`**
2. **Install on your router**:
   - **`.ipk`**: In LuCI go to **System → Software → Upload Package** and install the `.ipk`.
   - **`.apk`**: Via SSH run `apk add --allow-untrusted luci-app-ps5block-*.apk`.
3. **Enable in LuCI**:
   - Go to **Services → PS5 Jailbreak**, click **Enable Jailbreak & Protection**, and confirm your PS5 is listed as Managed.
4. **Jailbreak on PS5**:
   - Leave PS5 DNS on Automatic (or set it to your router IP).
   - Open **Settings → Guide & Tips, Health & Safety, and Other Information → User's Guide**, accept the certificate once, press **`△`** for English if desired, and press **`×`** to start.

### Install with a Local AI Agent (Optional)

If you use a local AI agent such as **Codex** or **Claude Code**, fill in your router's SSH info below and send it the prompt so it automatically detects `opkg` vs `apk` and installs the right package:

```text
Inspect the latest release of https://github.com/sumuen/qwrt-ps5-jailbreak, connect to my router via SSH (host: <ROUTER_IP>, user: root, password: <PASSWORD>), check whether it uses opkg or apk, download and verify the matching .ipk or .apk package, install it, and confirm the service is ready.
```

## Documentation

- [Troubleshooting & Developer Guide](docs/DEPLOY.md)
- [Architecture & How It Works](docs/ARCHITECTURE.md)
- [Third-Party Notices & Licenses](THIRD_PARTY_NOTICES.md)
