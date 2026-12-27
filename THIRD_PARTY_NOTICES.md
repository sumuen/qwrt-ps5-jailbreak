# Third-Party Notices & Provenance

`qwrt-ps5-jailbreak` integrates and extends several open-source projects. Original modifications, router integration scripts, Chinese localization tooling, and landing UI are released under the **MIT License** (`LICENSE`). All bundled third-party components retain their original copyrights and licenses as listed below.

| Component | Upstream Repository & Authors | Version / Snapshot | License | Location in Repo |
| --- | --- | --- | --- | --- |
| **luci-app-ps5block** | [`dyadf/luci-app-ps5block`](https://github.com/dyadf/luci-app-ps5block) | Based on `1.5.1-r2` (customized to `2.2.0-qwrt`) | MIT | `src/` |
| **HA-Elnino (static bundle base)** | [`gangouskhan/HA-Elnino`](https://github.com/gangouskhan/HA-Elnino) | `v0.5.2` (`UPSTREAM.json` 49/49, `ELNINO.json` 36/36) | GPL-3.0 / MIT | `jb-host/` |
| **ElNino (PS5 14.00–14.42 WebKit + kernel chain)** | [`BreadJS/elnino`](https://github.com/BreadJS/elnino) — BreadJS, Ascend, GK1899 & contributors | PR #54 snapshot (see `jb-host/ELNINO.json`) | GPL-3.0 | `jb-host/www/elnino/` (`LICENSE`) |
| **ElNino Autoloader** | [`eymenhuda/elnino-autoloader`](https://github.com/eymenhuda/elnino-autoloader) | `v1.0.5` (`autoload.elf`) | GPL-3.0 | `jb-host/www/elnino/payloads/autoload.elf` (`AUTOLOADER-LICENSE`) |
| **Relapse Exploit (PS5 ≤ 13.60)** | [`ntfargo/Relapse-Exploit`](https://github.com/ntfargo/Relapse-Exploit) — ntfargo, Sonic_Iso, Jordy, ufm42, TheFlow & contributors | Verified static snapshot (see `jb-host/UPSTREAM.json`) | MIT | `jb-host/www/relapse/` (`LICENSE`) |
| **PS5 ELF Loader (`elfldr`)** | [`ps5-payload-dev/elfldr`](https://github.com/ps5-payload-dev/elfldr) — John Törnblom & contributors | Bundled `elfldr.elf` & `elfldr-ps5-1360.elf` | GPL-3.0 | `jb-host/www/{elnino,relapse}/` |
| **PS5 Payload Manager** | [`itsPLK/ps5-payload-manager`](https://github.com/itsPLK/ps5-payload-manager) | Official release `v0.6.6` (`pldmgr_v0.6.6.elf`, SHA-256 `43817f3d8bc7ab7fde0d38b042b16bd5593999ffca00cbcceef0d9efde087e43`) | GPL-3.0 | `jb-host/www/relapse/payloads/pldmgr.elf` |

## Integrity Verification

Every static file under `jb-host/www/` is covered by `jb-host/SHA256SUMS.txt`:

```bash
cd jb-host && sha256sum -c SHA256SUMS.txt
```

## Source Code Availability (GPL-3.0 Components)

All prebuilt GPL-3.0 binaries bundled in `jb-host/www/` are unmodified official upstream release artifacts whose complete corresponding source code is publicly available at the upstream repository URLs linked in the table above. Modifications made to JS handoff logic (`jb-host/www/elnino/src/main.js` and `jb-host/www/relapse/src/main.js`) are shipped directly in readable source form inside this repository.

## Acknowledgments

- Router Autoload Directory Mode (`jb-http` `/payloads/*` served-receipt counter and `inject.html` cooldown workflow, implemented from scratch in pure POSIX Shell + `uhttpd`) was inspired by the real-PS5 timing observations documented in [`QDL22335/ps5-14.x-selfhosted-autoload`](https://github.com/QDL22335/ps5-14.x-selfhosted-autoload).
