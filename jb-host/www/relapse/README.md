# PS5 Relapse page (<= 13.60) — ufm42/wobkot engine

Local QWRT offline page for PS5 firmware `7.00 - 13.60`. The browser-side exploit and kernel
stage are upstream `ufm42/wobkot` (MIT, `LICENSE.wobkot`, pinned at `728f988`). It replaces
the unmaintained `ntfargo/Relapse-Exploit` engine, which hung at `checking aio groups` on 13.60.

## Layout

- `index.html` — `<pre id="console">` shell
- `src/main.js` — local wrapper (FW gate, console logger, QWRT autoload handoff) + wobkot `main()`
- `src/misc.js`, `src/userland.js`, `src/kernel.js`, `src/lapse.js`, `src/thread.js`, `src/worker.js` — wobkot engine
- `src/ps5/impl.js`, `src/ps5/relapse.js` — wobkot PS5 implementation and userland bug
- `src/ps5/kexp.bin` — `ufm42/kexp` v1.1 kernel payload (SHA-256 `2982fce1...afcb91`)
- `src/ps5/elfldr.elf` — `ps5-payload-dev/elfldr` v0.28+ (listens on `127.0.0.1:9021`, HTTP `/?uri=`)
- `payloads/pldmgr.elf` — `itsPLK/ps5-payload-manager` v0.6.6

## Flow

1. `main()` gates on `PlayStation 5` and FW `<= 13.60`, loads wobkot, runs `userland_main()` (webkit), then `kernel_main()` (kexp + elfldr).
2. `router_handoff()` probes `127.0.0.1:8084`, asks `/payloads/list`; in `router_dir` mode it opens `/inject.html#auto`, otherwise it jumps to `http://127.0.0.1:9021/?uri=.../relapse/payloads/pldmgr.elf` after 2.5 s (override with `?autoload=`, `?autoloaddelay=`, `?noautoload=1`, `?forceautoload=1`).

## Credits

wobkot: ufm42 and contributors (see upstream README for the full reference list:
CSSFontFace-Exploit, PS5-Webkit-Execution, psfree-lapse, vue-after-free, PS4-webkit-exploit-6.XX,
slopkit, Relapse-Exploit, afterglow-web). elfldr: John Tornblom / ps5-payload-dev.
Payload Manager: itsPLK.
