# QWRT PS5 Jailbreak

[简体中文](README.md) | **English**

An all-in-one **PS5 Update Blocker + Offline Transparent Jailbreak Host** LuCI plugin for **QWRT / OpenWrt** routers.  
All offline exploit pages and `Payload Manager v0.6.6` are bundled inside a single package — install once and jailbreak with no PC and no internet.

## What You Get

- **Hardened 3-Layer Update Blocking**: DNS + DoT/DoH + IPv4/IPv6 Sony CDN blocking with IP mode for wireless repeaters, OpenClash coexistence, and QCA ECM offload flushing.
- **Offline Transparent Jailbreak Host**: Open **User's Guide** on your PS5 to jailbreak directly from the router — supports both **FW `≤ 13.60` (Relapse)** and **FW `14.00–14.42` (ElNino)**.
- **Auto Payload Manager Handoff**: Automatically hands off to bundled official **`Payload Manager v0.6.6`** (or `autoload.elf` on 14.xx) to run your console's autoload list.
- **Native PS5 Bilingual UI + Anti-Relaunch Guard**: Chinese-first with one-press **`△`** English toggle, full DualSense navigation, and a dual-layer `:8084` guard against accidental relaunch.

## How to Install & Use

> Single all-in-one package — works on all router CPUs, no manual extraction or path setup required.

1. **Download 1 package** from [**Releases**](https://github.com/sumuen/qwrt-ps5-jailbreak/releases):
   - **QWRT / ImmortalWrt / iStoreOS / OpenWrt ≤ 24.10** → download **`.ipk`**
   - **Official OpenWrt 25.12+** → download **`.apk`**
2. **Install on your router**:
   - **`.ipk`**: In LuCI go to **System → Software → Upload Package** and install the `.ipk`.
   - **`.apk`**: Via SSH run `apk add --allow-untrusted luci-app-ps5block-*.apk`.
3. **Turn on two switches in LuCI**:
   - Go to **Services → PS5 Update Block**, add your PS5 (use **By IP address** if behind a wireless repeater), and enable blocking.
   - Switch to the **Local Transparent JB Host** tab, enable it, and click **Save & Apply** (the built-in path works out of the box).
4. **Run on PS5**:
   - Leave PS5 DNS on Automatic (or set it to your router IP).
   - Open **Settings → Guide & Tips, Health & Safety, and Other Information → User's Guide**, accept the self-signed certificate once, press **`△`** for English if desired, and press **`×`** to jailbreak.

## Further Documentation

- [Troubleshooting & Developer Guide](docs/DEPLOY.md)
- [Architecture & How It Works](docs/ARCHITECTURE.md)
- [Third-Party Notices & Licenses](THIRD_PARTY_NOTICES.md)
