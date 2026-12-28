# Third-Party Notices & Provenance

`qwrt-ps5-jailbreak` integrates and extends several open-source projects. Original code, router integration scripts, Chinese localization tooling, `extras-src/` C payloads, documentation, and landing UI are released under the **MIT + No Capture License (`MITNC-1.1` / `LicenseRef-MITNC-1.1`, see [`LICENSE`](LICENSE))**. All bundled and upstream third-party components retain their original copyrights and licenses as listed below.

| Component | Upstream Repository & Authors | Version / Snapshot | License | Location in Repo |
| --- | --- | --- | --- | --- |
| **luci-app-ps5block** | [`dyadf/luci-app-ps5block`](https://github.com/dyadf/luci-app-ps5block) | Based on `1.5.1-r2` + `1.6.0` CDN fix (customized to `2.3.0-qwrt`) | MIT | `src/` |
| **HA-Elnino (static bundle base)** | [`gangouskhan/HA-Elnino`](https://github.com/gangouskhan/HA-Elnino) | `v0.5.2` (`UPSTREAM.json` / `ELNINO.json` / `UPSTREAM_MANIFEST.json`) | GPL-3.0 / MIT | `jb-host/` |
| **ElNino (PS5 14.00–14.42 WebKit + kernel chain)** | [`BreadJS/elnino`](https://github.com/BreadJS/elnino) — BreadJS, Ascend, GK1899 & contributors | `main @ c8f63be` (merged PR #54 + PR #16; see `jb-host/ELNINO.json`) | GPL-3.0 | `jb-host/www/elnino/` (`LICENSE`) |
| **ElNino Autoloader & Offline Media App (`ELNA00001`)** | [`eymenhuda/elnino-autoloader`](https://github.com/eymenhuda/elnino-autoloader) | `elnino-v1.0.7` (`autoload.elf` unchanged from v1.0.6, SHA-256 `33a76cb08647876d16524e0bae8253b90e507b45f159bb41dd7e894885851529`; installer `eymenhuda-elninoautoloader.elf`, SHA-256 `43b17b3bb177713469310ce7c7891b03273a78bf4c33eb5971d2440b1b028e81`) | GPL-3.0 | `jb-host/www/elnino/payloads/autoload.elf`, `jb-host/www/extras/eymenhuda-elninoautoloader.elf` |
| **wobkot (PS5 ≤ 13.60 userland + kernel chain)** | [`ufm42/wobkot`](https://github.com/ufm42/wobkot) — ufm42 & contributors | `main @ 728f988` (see `jb-host/UPSTREAM.json`) | MIT | `jb-host/www/relapse/src/` (`LICENSE.wobkot`) |
| **kexp (PS5 kernel payload)** | [`ufm42/kexp`](https://github.com/ufm42/kexp) | Release `v1.1` (`kexp.bin`, SHA-256 `2982fce1c71b342f44bd9f89cd1aa87155161685e4fad8c21c0d57752cafcb91`) | MIT | `jb-host/www/relapse/src/ps5/kexp.bin` |
| **PS5 ELF Loader (`elfldr`)** | [`ps5-payload-dev/elfldr`](https://github.com/ps5-payload-dev/elfldr) — John Törnblom & contributors | `v0.28+` (`Dec 21 2026` build, HTTP `/?uri=` + CORS, FW `01.00–14.xx`) | GPL-3.0 | `jb-host/www/elnino/elfldr.elf`, `jb-host/www/relapse/src/ps5/elfldr.elf` |
| **PS5 Payload Manager** | [`itsPLK/ps5-payload-manager`](https://github.com/itsPLK/ps5-payload-manager) | Official release `v0.6.6` (`pldmgr_v0.6.6.elf`, SHA-256 `43817f3d8bc7ab7fde0d38b042b16bd5593999ffca00cbcceef0d9efde087e43`) | GPL-3.0 | `jb-host/www/relapse/payloads/pldmgr.elf` |
| **PS5 SysLang (`zh-Hans`)** | [`owendswang/ps5-syslang`](https://github.com/owendswang/ps5-syslang) | Official release `v0.3b` (`syslang-zh-Hans-v0.3b.elf`, FW ≤ 14.42, SHA-256 `03e5fd471735fd05d6774b64c0e3e133894787b4ce87df56d5be5e51141720de`) | MIT | `jb-host/www/extras/syslang-zh-Hans-v0.3b.elf` |
| **PS5 FTP Server (`ftpsrv`)** | [`ps5-payload-dev/ftpsrv`](https://github.com/ps5-payload-dev/ftpsrv) — John Törnblom & contributors | Official release `v0.23` (`ftpsrv-ps5.elf`, SHA-256 `93a20d6279e41af4a3d7c5d19edfa7954711a30e6dee921f7a33f3e447ef2ab9`) | GPL-3.0 | `jb-host/www/extras/ftpsrv-ps5.elf` |
| **Safe JP Remote Play Payloads (`rp_fg_activate_v4`, `rp_pin_notify`, `rp_reg_inspect`)** | This repository (`extras-src/`, built with [`ps5-payload-dev/sdk`](https://github.com/ps5-payload-dev/sdk) `v0.50`) | `v2.3.0` (`rp_fg_activate_v4.elf` SHA-256 `fc41f12f...`, `rp_pin_notify.elf` SHA-256 `bc892c1e...`) | `LicenseRef-MITNC-1.1` | `extras-src/`, `jb-host/www/extras/` |
| **Sony Interactive Entertainment MAC Prefixes** | IEEE MA-L Registry via [Wireshark `manuf`](https://www.wireshark.org/download/automated/data/manuf) | 45 official SIE OUI prefixes (tracked automatically via `tools/check_upstream.py`) | Public Registry | `src/usr/share/ps5block/oui.txt` |

## Integrity Verification

Every static file under `jb-host/www/` is covered by `jb-host/SHA256SUMS.txt`:

```bash
cd jb-host && sha256sum -c SHA256SUMS.txt
```

## Source Code Availability (GPL-3.0 Components)

All prebuilt GPL-3.0 binaries bundled in `jb-host/www/` are unmodified official upstream release artifacts whose complete corresponding source code is publicly available at the upstream repository URLs linked in the table above. Modifications made to JS handoff logic (`jb-host/www/elnino/src/main.js` and `jb-host/www/relapse/src/main.js`) are shipped directly in readable source form inside this repository. wobkot is MIT-licensed and kept byte-identical to upstream (`728f988`) except for the local `src/main.js` wrapper noted above.

## Acknowledgments

- Router Autoload Directory Mode (`jb-http` `/payloads/*` served-receipt counter and `inject.html` cooldown workflow, implemented from scratch in pure POSIX Shell + `uhttpd`) was inspired by the real-PS5 timing observations documented in [`QDL22335/ps5-14.x-selfhosted-autoload`](https://github.com/QDL22335/ps5-14.x-selfhosted-autoload).
