// PS5 <= 13.60 jailbreak entry for qwrt-ps5-jailbreak.
// Engine: ufm42/wobkot (MIT, see ../../LICENSE.wobkot) — userland (webkit) + kernel (kexp + elfldr).
// Router integration: firmware gate, console logging and the QWRT autoload handoff after elfldr is up.

const logger = {
  verbose: true,

  init() {
    this.console = document.getElementById('console');
  },
  info(msg) {
    this.log('[+]', `${msg}`);
  },
  error(msg) {
    this.log('[-]', `${msg}`);
  },
  debug(msg) {
    if (this.verbose) this.log('[*]', `${msg}`);
  },
  log(prefix, msg) {
    if (!this.console) return;

    this.console.append(`${prefix} ${String(msg).replace(/\n/g, `\n${prefix} `)}\n`);
    this.console.scrollTop = this.console.scrollHeight;
  },
};

window.onerror = function (message, source, line, column, error) {
  let msg = message;

  if (error && error.stack) {
    msg += `\n${error.stack}`;
  } else {
    msg += `\n@${source}:${line}:${column}`;
  }

  logger.error(msg);
  return true;
};

window.onunhandledrejection = function (event) {
  const err = event.reason;

  let msg = err && err.message ? err.message : String(err);

  if (err && err.stack) {
    msg += `\n${err.stack}`;
  }

  logger.error(msg);
};

function load_script(src) {
  return new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = src;
    script.onload = resolve;
    script.onerror = () => {
      reject(new Error(`Failed to load script: ${src}`));
    };
    document.head.appendChild(script);
  });
}

async function load_file(src) {
  const res = await fetch(src);

  if (!res.ok) {
    throw new Error(`HTTP ${res.status}: ${src}`);
  }

  const buf = await res.arrayBuffer();
  return new Uint8Array(buf);
}

// Old-style logger shim used by the router handoff helper below.
function log(message, type = 'log') {
  if (type === 'error') logger.error(message);
  else logger.info(message);
}

window.writeLog = log;

const RELAPSE_SUPPORTED_MAJORS = [7, 8, 9, 10, 11, 12, 13];

function firmware_gate() {
  const ua = navigator.userAgent;
  if (!ua.includes('PlayStation 5')) throw new Error('PlayStation 5 Required');

  const match = /PlayStation 5\/(\d+)\.(\d+)/.exec(ua);
  if (!match) throw new Error('FW version not found');

  const major = Number.parseInt(match[1], 10);
  const minor = Number.parseInt(match[2], 16);
  if (!RELAPSE_SUPPORTED_MAJORS.includes(major) || (major === 13 && minor > 0x60)) {
    throw new Error(`FW ${match[1]}.${match[2]} is not supported by the <= 13.60 Relapse engine (use ElNino on 14.xx)`);
  }

  return `${match[1]}.${match[2]}`;
}

async function probePayloadManager(timeoutMs = 600) {
  return new Promise((resolve) => {
    let done = false;
    const finish = (up) => {
      if (done) return;
      done = true;
      clearTimeout(timer);
      resolve(up);
    };
    const timer = setTimeout(() => finish(false), timeoutMs);
    try {
      fetch('http://127.0.0.1:8084/favicon.svg?_=' + Date.now(), {
        mode: 'no-cors',
        cache: 'no-store',
      })
        .then(() => finish(true))
        .catch(() => finish(false));
    } catch (e) {
      finish(false);
    }
  });
}

async function router_handoff() {
  log('kernel exploit complete', 'info');
  log('elfldr is listening on port 9021', 'info');

  try {
    const params = new URLSearchParams(window.location.search || '');
    if (params.get('noautoload') === '1' || params.get('nopld') === '1') {
      log('autoload skipped (?noautoload=1)', 'info');
      return;
    }
    if (params.get('forceautoload') !== '1') {
      const alreadyUp = await probePayloadManager(600);
      if (alreadyUp) {
        log('Payload Manager (:8084) already running - skipping autoload to prevent duplicate launch (?forceautoload=1 to override)', 'info');
        return;
      }
    }
    const delayRaw = params.get('autoloaddelay') || params.get('plddelay') || '';
    const delayMatch = /^(\d+)$/.exec(delayRaw);

    if (!params.get('autoload')) {
      const routerCfg = await new Promise((resolve) => {
        let done = false;
        const finish = (v) => {
          if (done) return;
          done = true;
          clearTimeout(timer);
          resolve(v);
        };
        const timer = setTimeout(() => finish(null), 900);
        try {
          fetch('/payloads/list?_=' + Date.now(), { cache: 'no-store' })
            .then((r) => (r.ok ? r.json() : null))
            .then((d) => finish(d))
            .catch(() => finish(null));
        } catch (e) {
          finish(null);
        }
      });
      if (routerCfg && routerCfg.mode === 'router_dir') {
        const list = Array.isArray(routerCfg.payloads) ? routerCfg.payloads : [];
        const navDelay = delayMatch ? Math.max(0, Math.min(60000, Number(delayMatch[1]))) : 800;
        const injectTarget = list.length > 0 ? (routerCfg.inject_url || '/inject.html#auto') : '/inject.html';
        log(`Router Autoload mode active (${list.length} payload(s)); opening ${injectTarget} in ${(navDelay / 1000).toFixed(1)}s`, 'info');
        setTimeout(() => {
          try {
            window.location.href = injectTarget;
          } catch (e) {}
        }, navDelay);
        return;
      }
    }

    const delay = delayMatch ? Math.max(0, Math.min(60000, Number(delayMatch[1]))) : 600;
    const defaultUrl = new URL('/relapse/payloads/pldmgr.elf', window.location.origin).href;
    const payloadUrl = params.get('autoload') || defaultUrl;
    const dest = 'http://127.0.0.1:9021/?uri=' + encodeURIComponent(payloadUrl);
    log(`loading Payload Manager in ${(delay / 1000).toFixed(1)}s: ${payloadUrl}`, 'info');
    try {
      fetch('/pldmgr/ensure-zh?wait=1&_=' + Date.now(), { cache: 'no-store' }).catch(() => {});
    } catch (e) {}
    setTimeout(async () => {
      // Trigger elfldr via non-blocking fetch so User's Guide WebView does not collide with
      // Payload Manager's own sceSystemServiceLaunchWebBrowser(:8084) on PS5 12.40+.
      let dispatched = false;
      try {
        fetch(dest, { mode: 'no-cors', cache: 'no-store' }).catch(() => {});
        dispatched = true;
        log('requested Payload Manager via elfldr (:9021); waiting for :8084...', 'info');
      } catch (e) {}
      if (!dispatched) {
        try { window.location.href = dest; } catch (e) {}
        return;
      }
      for (let i = 0; i < 16; i++) {
        await new Promise((r) => setTimeout(r, 700));
        if (await probePayloadManager(500)) {
          log('Payload Manager (:8084) is ready! Press PS to return Home, or manage from phone/PC at http://<PS5-IP>:8084', 'info');
          return;
        }
        if (i === 7) {
          log('still waiting on :8084 — retrying via direct loader navigation...', 'info');
          try { window.location.href = dest; } catch (e) {}
          return;
        }
      }
    }, delay);
  } catch (e) {
    log(`autoload handoff error: ${(e && e.message) || e}`, 'warn');
  }
}

async function main() {
  logger.init();
  logger.info('Credits: Sonic_Iso, Jordy, ntfargo, ufm42, Dr. Yenyen, TheFlow, SlidyBat, Flatz, cow, nhk, bollarz, Sleirsgoevy, EchoStretch, EarthOnion');
  logger.info(`Agent: ${navigator.userAgent}`);
  logger.info(`Firmware: ${firmware_gate()}`);

  await load_script('src/misc.js');

  version.init();

  switch (version.console) {
    case 5:
      await load_script('src/ps5/impl.js');
      break;
    default:
      throw new Error(`Unsupported console ${version.console}`);
  }

  await load_script('src/userland.js');
  await userland_main();

  await load_script('src/kernel.js');
  await kernel_main();

  await router_handoff();
}

main().catch((error) => {
  logger.error(error && error.stack ? error.stack : String(error));
});
