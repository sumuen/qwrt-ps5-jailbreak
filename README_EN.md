# QWRT PS5 Jailbreak (`qwrt-ps5-jailbreak`)

[简体中文](README.md) | **English**

An all-in-one **PS5 Update Blocker + Offline Transparent Router Jailbreak Host** LuCI plugin crafted for **QWRT / OpenWrt (`fw4` / `nftables`)** routers.

**Zero Python, zero Docker, zero internet required** — runs purely on native router `uhttpd` + `openssl` + `dnsmasq` + `nftables`. Even with your PC powered off and WAN unplugged, opening **User's Guide** on your PS5 launches the exploit and hands off automatically to **Payload Manager**.

---

## Highlights

- **Chinese-First, Instant Bilingual Toggle (ZH / EN)**:
  - **PS5 TV Landing Page**: Defaults to Simplified Chinese with a native PS5 flat dark UI (zero CSS gradients, rounded tiles, crisp white focus ring), full DualSense 2D spatial D-Pad navigation, `L1/R1` quick switching, `×` confirm, `○` cancel, and **one-press `△` (or click) ZH/EN switching** persisted via `localStorage`;
  - **LuCI Admin UI**: Ships with a 100%-covered (`325/325`) Simplified Chinese `.lmo` catalog alongside full English strings, switching automatically with LuCI's language setting.
- **Dual-Firmware Offline Hosting + Auto Payload Manager Handoff**:
  - **FW `≤ 13.60` (Relapse)**: Pure static `ntfargo/Relapse-Exploit`; once `elfldr` (`:9021`) is up, automatically hands off after 2.5s to the router-hosted official **`Payload Manager v0.6.6`**, triggering your console's `/data/pldmgr/autoload.txt`;
  - **FW `14.00–14.42` (ElNino)**: Pure static `BreadJS/elnino` + `eymenhuda/elnino-autoloader v1.0.5` (reads USB or `/data/ps5_autoloader/autoload.txt`, falls back to Payload Manager when absent).
- **Dual-Layer Anti-Relaunch Guard (`:8084`)**:
  - **Landing Guard**: Probes local `:8084` on page load; if already jailbroken, highlights a green status banner, shifts focus to **Open Payload Manager**, and requires an in-page second `×` confirmation on exploit tiles (`○` disarms);
  - **Pre-Handoff Brake**: Both `Relapse` and `ElNino` re-check `:8084` right before handing off to `elfldr`, skipping duplicate launches automatically (`?forceautoload=1` overrides for debugging).
- **Hardened Update Blocking + OpenClash / Repeater / QCA ECM Compatibility**:
  - **3-Layer Update Block**: DNS NXDOMAIN + DoT/DoH drop + L3 IPv4/IPv6 Sony CDN drop with inbound `TCP RST`, running at `nftables` `prerouting -170/-160` **ahead of OpenClash / `fw4` / SSR Plus+**, persisted across `fw4` reloads;
  - **IP Blocking Mode (`mode=ip`)**: Works reliably behind wireless repeaters / Mesh nodes that rewrite downstream client MACs, plus QCA ECM hardware-offload cache flushing;
  - **Zero-Conflict Transparent Hijack**: Intercepts only 5 User's Guide / connectivity domains for configured consoles via dedicated `dnsmasq:5553` and redirects console `80/443` traffic targeting the router LAN IP to high-port `uhttpd` (`:18443` self-signed HTTPS → `302` downgrade to `:18080` plain HTTP), leaving LuCI `80/443`, other LAN devices, and all Sony update blocks untouched.

---

## Quick Deploy (OpenWrt / QWRT 25.12+)

### Router Requirements
- `nftables` (`fw4`), `dnsmasq`, `uhttpd`, `openssl-util`, `luci-base`, `rpcd`

### One-Command Deploy

```bash
# Replace 192.168.1.1 with your router LAN IP
# Deploy/upgrade the LuCI plugin only (preserves existing /etc/config/ps5block)
./deploy.sh root@192.168.1.1

# Deploy both plugin and SHA-256-verified static jb-host bundle (e.g., USB/external storage)
./deploy.sh root@192.168.1.1 --with-jb-host --jb-remote-dir /mnt/storage/ps5/jb-host
```

> Tip: Add `/etc/ps5block/` to `/etc/sysupgrade.conf` on your router to preserve the generated self-signed certificate across firmware upgrades.

### Usage

1. Open LuCI → **Services → PS5 Update Block**, register your PS5 console (`mode=ip` recommended behind repeaters), and enable protection;
2. Open the **Local Transparent JB Host** tab, enable hosting, and point the static root to your `jb-host/www` directory;
3. Preview the landing page from any LAN browser at `http://<router-ip>:18080/` (append `?lang=en` or press **`△` / `T`** to toggle language);
4. On your PS5, leave DNS on Automatic (or router IP) and open **Settings → Guide & Tips, Health & Safety, and Other Information → User's Guide**. Accept the self-signed certificate once to enter **QWRT PS5 Jailbreak**.

---

## Credits & Licensing

Original modifications and packaging in this repository are MIT-licensed (`LICENSE`). Bundled upstream exploits and binaries retain their respective MIT / GPL-3.0 licenses; see **[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)** for full attribution, upstream links, and SHA-256 verification records.
