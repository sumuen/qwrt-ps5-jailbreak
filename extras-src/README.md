# PS5 Japan Region-Locked Remote Play Payloads

Source-available C payloads licensed under [`MITNC-1.1`](../LICENSE) (`LicenseRef-MITNC-1.1`), built with [`ps5-payload-dev/sdk`](https://github.com/ps5-payload-dev/sdk) (`v0.50+`, supporting FW `13.60` through `14.42`).

## Why These Exist

On Japan-only region-locked PS5 Slim models (`CFI-2200`, Region `J1`), boot-time regional validation checks every user with a non-zero `account_id`:

- If `REG_KEY_COUNTRY` (`125874190`, `config.dat` `0x1BE`) is empty or non-`"jp"` (for example `"cn"` when `ps5-syslang` Simplified Chinese is active), or if third-party tools overwrite `config.dat` with hardcoded UIDs, the console wipes the user profile on reboot.
- Existing PIN UI tools can also miss FW `10.00+` per-user `USER_01_16_REMOTEPLAY_rp_enable` and emit malformed double-`=` Base64 Account IDs.

## Included Payloads

| File | Purpose | Writes |
| :--- | :--- | :--- |
| `rp_fg_activate_v4.c` | Activates the active foreground user (must be finalized `user_status == 2`) via pure `sceRegMgr` with `country="jp"`, `language="ja"`, `locale="ja-JP"`, `np_env="np"`, bitwise-preserving `login_flag \|= 0x1002`, 63-bit signed-safe `account_id`, and runtime `sceUserServiceSetIsRemotePlayAllowed(uid, 1)`. Zero `config.dat`/`auth.dat` writes. | `sceRegMgr` only + `/data/rp_fg_activate_v4.log` |
| `rp_pin_notify.c` | Generates an 8-digit Remote Play pairing PIN via `sceRemoteplayGeneratePinCode`, displays the PIN and RFC 4648 single-`=` little-endian Base64 Account ID in a PS5 notification and `/data/rp_pin.txt`, and polls pairing confirmation for 180s. | `/data/rp_pin.txt` only |
| `rp_reg_inspect.c` | 100% read-only diagnostic dumper for Remote Play registry keys and user slots (`1..16`). | `/data/rp_reg_inspect.txt` only |

> **Save-Data Safety Note**: Changing `account_id` from `0` to a non-zero ID on a user that already holds offline game saves can make those existing saves unreadable under the new ID. On an account with existing saves, create a new local user, reboot once (`user_status == 2`), switch to the new user, and activate that user instead.

## Reproducible Build

```bash
# Requires ps5-payload-dev/sdk v0.50+ with clang/lld (e.g. PS5_PAYLOAD_SDK=/opt/ps5-payload-sdk)
make all
```
