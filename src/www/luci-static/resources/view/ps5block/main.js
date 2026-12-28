'use strict';
'require view';
'require form';
'require rpc';
'require uci';
'require ui';
'require poll';
'require dom';
'require tools.widgets as widgets';

var callStatus = rpc.declare({ object: 'ps5block', method: 'status', params: [ 'fast', 'force' ], expect: { '': {} } });
var callApply = rpc.declare({ object: 'ps5block', method: 'apply', expect: { '': {} } });
var callRefresh = rpc.declare({ object: 'ps5block', method: 'refresh', expect: { '': {} } });
var callFlushOffload = rpc.declare({ object: 'ps5block', method: 'flush_offload', expect: { '': {} } });
var callToggle = rpc.declare({ object: 'ps5block', method: 'toggle', params: [ 'enabled' ], expect: { '': {} } });
var callPreset = rpc.declare({ object: 'ps5block', method: 'preset', params: [ 'mode' ], expect: { '': {} } });
var callLanOnly = rpc.declare({ object: 'ps5block', method: 'lan_only', params: [ 'enabled' ], expect: { '': {} } });
var callRepeaterBlock = rpc.declare({ object: 'ps5block', method: 'repeater_block', params: [ 'enabled' ], expect: { '': {} } });
var callJbToggle = rpc.declare({ object: 'ps5block', method: 'jb_toggle', params: [ 'enabled' ], expect: { '': {} } });
var callJbRegenCert = rpc.declare({ object: 'ps5block', method: 'jb_regen_cert', expect: { '': {} } });
var callConsole = rpc.declare({ object: 'ps5block', method: 'console', params: [ 'mac', 'ip', 'action', 'name' ], expect: { '': {} } });
var callPayloadPrepare = rpc.declare({ object: 'ps5block', method: 'payload_prepare', expect: { '': {} } });
var callPayloadSend = rpc.declare({ object: 'ps5block', method: 'payload', params: [ 'target', 'name' ], expect: { '': {} } });
var callPayloadCheck = rpc.declare({ object: 'ps5block', method: 'payload_check', params: [ 'target' ], expect: { '': {} } });
var callJbPayloadSave = rpc.declare({ object: 'ps5block', method: 'jb_payload_save', params: [ 'name' ], expect: { '': {} } });
var callJbPayloadDelete = rpc.declare({ object: 'ps5block', method: 'jb_payload_delete', params: [ 'name' ], expect: { '': {} } });
var callJbPayloadSend = rpc.declare({ object: 'ps5block', method: 'jb_payload_send', params: [ 'target', 'name' ], expect: { '': {} } });
var callPldmgrEnsureZh = rpc.declare({ object: 'ps5block', method: 'pldmgr_ensure_zh', params: [ 'target', 'mode' ], expect: { '': {} } });
var callPldmgrEnsureFtp = rpc.declare({ object: 'ps5block', method: 'pldmgr_ensure_ftp', params: [ 'target', 'mode' ], expect: { '': {} } });
var callExtraSend = rpc.declare({ object: 'ps5block', method: 'extra_send', params: [ 'target', 'extra' ], expect: { '': {} } });
var callDiagReport = rpc.declare({ object: 'ps5block', method: 'diag_report', expect: { '': {} } });
var callUpdateCheck = rpc.declare({ object: 'ps5block', method: 'update_check', params: [ 'force' ], expect: { '': {} } });
var callUpdateStart = rpc.declare({ object: 'ps5block', method: 'update_start', expect: { '': {} } });
var callUpdateStatus = rpc.declare({ object: 'ps5block', method: 'update_status', expect: { '': {} } });

var PAYLOAD_PATH = '/tmp/ps5block-payload/upload.bin';

/* Semantic status indicator colors only; surfaces, text and buttons inherit the active LuCI theme. */
var STATE_COLORS = {
	ok: '#2e7d32',
	warn: '#e65100',
	bad: '#c62828',
	info: '#1565c0',
	off: '#757575'
};

var PAGE_CSS = [
	'.ps5jb-page { color: inherit; }',
	'.ps5jb-card { border: 1px solid rgba(128,128,128,.28); border-radius: 8px; padding: 14px 16px; margin-bottom: 14px; background: rgba(128,128,128,.06); }',
	'.ps5jb-hero-top { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }',
	'.ps5jb-hero-title { display: flex; align-items: center; gap: 8px; font-size: 1.25em; font-weight: 700; line-height: 1.3; }',
	'.ps5jb-dot { width: 10px; height: 10px; border-radius: 50%; display: inline-block; flex: 0 0 auto; }',
	'.ps5jb-meta { font-size: .9em; opacity: .75; }',
	'.ps5jb-pills { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 10px; }',
	'.ps5jb-pill { display: inline-flex; align-items: center; gap: 6px; padding: 3px 10px; border-radius: 999px; border: 1px solid rgba(128,128,128,.3); background: rgba(128,128,128,.08); font-size: .88em; }',
	'.ps5jb-actions { display: flex; flex-wrap: wrap; gap: 8px; margin-top: 12px; }',
	'.ps5jb-tip { margin-top: 12px; padding-top: 10px; border-top: 1px solid rgba(128,128,128,.22); font-size: .92em; opacity: .88; line-height: 1.5; }',
	'.ps5jb-tabs { display: flex; flex-wrap: wrap; gap: 4px; margin: 14px 0 12px; }',
	'.ps5jb-pane { display: none; }',
	'.ps5jb-pane.is-active { display: block; }',
	'.ps5jb-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(280px, 1fr)); gap: 12px; margin-top: 8px; }',
	'.ps5jb-console-card { border: 1px solid rgba(128,128,128,.28); border-radius: 8px; padding: 12px 14px; background: rgba(128,128,128,.05); display: flex; flex-direction: column; gap: 8px; }',
	'.ps5jb-console-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; flex-wrap: wrap; }',
	'.ps5jb-console-name { font-size: 1.05em; font-weight: 700; }',
	'.ps5jb-console-meta { font-size: .88em; opacity: .82; display: flex; flex-wrap: wrap; gap: 6px 12px; }',
	'.ps5jb-section-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin-top: 4px; }',
	'.ps5jb-section-title { display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px; }',
	'.ps5jb-probe-row { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding-top: 6px; border-top: 1px dashed rgba(128,128,128,.24); font-size: .88em; }',
	'.ps5jb-probe-inline { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin-top: 8px; font-size: .88em; }',
	'.ps5jb-port-chip { display: inline-flex; align-items: center; gap: 4px; padding: 1px 7px; border-radius: 4px; font-size: .86em; font-family: monospace; border: 1px solid rgba(128,128,128,.32); background: rgba(128,128,128,.1); }',
	'.ps5jb-port-chip.is-open { border-color: rgba(46,125,50,.6); background: rgba(46,125,50,.16); font-weight: 600; }',
	'.ps5jb-port-chip.is-closed { opacity: .62; }',
	'.ps5jb-port-dot { width: 6px; height: 6px; border-radius: 50%; display: inline-block; flex: 0 0 auto; }',
	'.ps5jb-console-btns { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 2px; }',
	'.ps5jb-steps { margin: 8px 0 0 1.2em; padding: 0; line-height: 1.65; }',
	'.ps5jb-steps li { margin-bottom: 4px; }',
	'.ps5jb-field-row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 10px; }',
	'.ps5jb-field-row select, .ps5jb-field-row input[type="text"] { min-width: 220px; max-width: 100%; }',
	'.ps5jb-table-wrap { width: 100%; overflow-x: auto; }',
	'.ps5jb-chip { display: inline-block; padding: 2px 7px; margin: 2px 2px 2px 0; border-radius: 4px; font-size: .86em; font-family: monospace; border: 1px solid rgba(128,128,128,.35); background: rgba(128,128,128,.12); }',
	'.ps5jb-chip.is-accent { border-color: rgba(46,125,50,.55); background: rgba(46,125,50,.18); }',
	'.ps5jb-chip.is-info { border-color: rgba(21,101,192,.55); background: rgba(21,101,192,.18); }',
	'.ps5jb-diag-text { width: 100%; min-height: 360px; font-family: monospace; font-size: 12px; line-height: 1.45; padding: 10px; box-sizing: border-box; border: 1px solid rgba(128,128,128,.35); border-radius: 6px; background: rgba(128,128,128,.06); color: inherit; resize: vertical; }',
	'.ps5jb-upd-log { max-height: 180px; overflow: auto; font-family: monospace; font-size: 12px; line-height: 1.4; padding: 8px 10px; margin: 8px 0 0; border: 1px solid rgba(128,128,128,.3); border-radius: 6px; background: rgba(128,128,128,.06); white-space: pre-wrap; word-break: break-word; }',
	'.ps5jb-progress-track { width: 100%; height: 8px; border-radius: 4px; background: rgba(128,128,128,.2); overflow: hidden; margin-top: 8px; }',
	'.ps5jb-progress-bar { height: 100%; border-radius: 4px; background: #1565c0; transition: width .25s ease; }',
	'.ps5jb-diag-toolbar { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px 14px; }',
	'.ps5jb-diag-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; padding-bottom: 10px; margin-bottom: 10px; border-bottom: 1px solid rgba(128,128,128,.22); }',
	'.ps5jb-diag-head h3 { margin: 0; font-size: 1.06em; }',
	'.ps5jb-diag-table { width: 100%; table-layout: fixed; border-collapse: collapse; margin: 0; }',
	'.ps5jb-diag-table .tr { border-bottom: 1px solid rgba(128,128,128,.16); }',
	'.ps5jb-diag-table .tr:last-child { border-bottom: none; }',
	'.ps5jb-diag-table .th, .ps5jb-diag-table .td { text-align: left !important; vertical-align: top; padding: 9px 10px; line-height: 1.48; }',
	'.ps5jb-diag-table .ps5jb-col-key { width: 24%; font-weight: 600; }',
	'.ps5jb-diag-table .ps5jb-col-state { width: 16%; white-space: nowrap; }',
	'.ps5jb-diag-table .ps5jb-col-detail { width: 60%; word-break: break-word; overflow-wrap: anywhere; }',
	'.ps5jb-code-wrap { display: inline-block; max-width: 100%; word-break: break-word; overflow-wrap: anywhere; white-space: normal; }',
	'.ps5jb-domain-list { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }',
	'.ps5jb-subline { opacity: .82; font-size: 90%; margin-top: 3px; word-break: break-word; overflow-wrap: anywhere; }',
	'.ps5jb-badge-row { display: flex; flex-wrap: wrap; align-items: center; gap: 5px; margin-top: 4px; }',
	'.ps5jb-comp-strip { display: flex; flex-wrap: wrap; gap: 8px 14px; align-items: center; font-size: .92em; }',
	'.ps5jb-pref-row { display: flex; flex-wrap: wrap; align-items: flex-start; gap: 8px 16px; padding: 10px 0; border-top: 1px solid rgba(128,128,128,.18); }',
	'.ps5jb-pref-row:first-of-type { border-top: none; padding-top: 4px; }',
	'.ps5jb-pref-label { flex: 0 0 220px; font-weight: 600; padding-top: 4px; }',
	'.ps5jb-pref-ctrl { flex: 1 1 280px; min-width: 0; }',
	'.ps5jb-pref-check { display: inline-flex; align-items: center; gap: 8px; cursor: pointer; font-weight: 500; }',
	'.ps5jb-mode-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; margin-top: 12px; }',
	'.ps5jb-mode-card { border: 1px solid rgba(128,128,128,.32); border-radius: 8px; padding: 12px 14px; background: rgba(128,128,128,.05); display: flex; flex-direction: column; justify-content: space-between; gap: 8px; }',
	'.ps5jb-mode-card.is-current { border-color: rgba(46,125,50,.65); background: rgba(46,125,50,.09); }',
	'.ps5jb-mode-card.is-current-lan { border-color: rgba(21,101,192,.65); background: rgba(21,101,192,.09); }',
	'.ps5jb-mode-head { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 6px; }',
	'.ps5jb-mode-title { font-size: 1.02em; font-weight: 700; }',
	'.ps5jb-mode-desc { font-size: .88em; opacity: .84; line-height: 1.5; }',
	'@media (max-width: 720px) { .ps5jb-grid, .ps5jb-mode-grid { grid-template-columns: 1fr; } .ps5jb-card { padding: 12px; } .ps5jb-pref-label { flex: 1 1 100%; padding-top: 0; } .ps5jb-diag-table { table-layout: auto; } .ps5jb-diag-table .ps5jb-col-key { width: auto; } .ps5jb-diag-table .ps5jb-col-state { width: auto; } .ps5jb-diag-table .ps5jb-col-detail { width: auto; } }'
].join('\n');

/* HTTP LAN-safe clipboard copy: uses navigator.clipboard on HTTPS and falls back to execCommand('copy') over plain HTTP. */
function copyTextCompat(text) {
	var str = String(text || '');
	function execCopyFallback() {
		try {
			var ta = document.createElement('textarea');
			ta.value = str;
			ta.setAttribute('readonly', 'readonly');
			ta.style.position = 'fixed';
			ta.style.top = '-9999px';
			ta.style.left = '-9999px';
			ta.style.opacity = '0';
			document.body.appendChild(ta);
			ta.focus();
			ta.select();
			try { ta.setSelectionRange(0, str.length); } catch (e) {}
			var ok = document.execCommand && document.execCommand('copy');
			document.body.removeChild(ta);
			return !!ok;
		} catch (e) {
			return false;
		}
	}
	if (window.isSecureContext && navigator.clipboard && navigator.clipboard.writeText) {
		return navigator.clipboard.writeText(str).then(function() { return true; }).catch(function() {
			return execCopyFallback();
		});
	}
	return Promise.resolve(execCopyFallback());
}

function downloadTextFile(filename, text) {
	try {
		var blob = new Blob([ String(text || '') ], { type: 'text/plain;charset=utf-8' });
		var url = URL.createObjectURL(blob);
		var a = document.createElement('a');
		a.href = url;
		a.download = filename;
		document.body.appendChild(a);
		a.click();
		document.body.removeChild(a);
		setTimeout(function() { try { URL.revokeObjectURL(url); } catch (e) {} }, 1000);
		return true;
	} catch (e) {
		return false;
	}
}

function pickUpdateNote(meta) {
	if (!meta) return '';
	var lang = (typeof L !== 'undefined' && L.env && L.env.lang)
		? String(L.env.lang)
		: String((document.documentElement && document.documentElement.lang) || navigator.language || '');
	if (/^zh/i.test(lang)) return meta.notes_zh || meta.notes_en || '';
	return meta.notes_en || meta.notes_zh || '';
}

function fmtKb(kb) {
	kb = Number(kb);
	if (isNaN(kb) || kb < 0) return '-';
	if (kb >= 1024) return (kb / 1024).toFixed(1) + ' MB';
	return kb + ' KB';
}

function tierLabel(tier) {
	return tier === 'core' ? _('Core (-core, blob-free)') : _('Standard (all-in-one)');
}

function badge(kind, text, title) {
	var attrs = {
		'style': 'display:inline-block;padding:2px 8px;border-radius:999px;font-size:85%;white-space:nowrap;color:#fff;background:' + (STATE_COLORS[kind] || STATE_COLORS.off)
	};
	if (title) attrs.title = title;
	return E('span', attrs, text);
}

function pill(kind, label, value) {
	return E('span', { 'class': 'ps5jb-pill' }, [
		E('span', { 'class': 'ps5jb-dot', 'style': 'background:' + (STATE_COLORS[kind] || STATE_COLORS.off) }),
		E('span', { 'style': 'opacity:.78;white-space:nowrap' }, label + ': '),
		E('strong', {}, value)
	]);
}

function fmtTime(ts) {
	if (!ts) return _('never');
	return new Date(ts * 1000).toLocaleString();
}

function fmtClock(ts) {
	if (!ts) return '';
	return new Date(ts * 1000).toLocaleTimeString();
}

function consoleJbState(c) {
	if (!c) return 'offline';
	if (c.jb_state && [ 'jailbroken', 'not_jailbroken', 'offline', 'unknown' ].indexOf(c.jb_state) !== -1)
		return c.jb_state;
	if (c.pldmgr_open || c.elfldr_open || c.ftp_open)
		return 'jailbroken';
	return c.online ? 'not_jailbroken' : 'offline';
}

function jbStateBadge(state, isFast) {
	if (state === 'jailbroken') return badge('ok', _('Jailbroken · Ready'));
	if (state === 'not_jailbroken') return badge('warn', _('Online · Not jailbroken'));
	if (state === 'unknown') return isFast ? badge('info', _('Checking…')) : badge('off', _('Unchecked'));
	return badge('off', _('Offline'));
}

function portChip(label, open, title) {
	var attrs = { 'class': 'ps5jb-port-chip ' + (open ? 'is-open' : 'is-closed') };
	if (title) attrs.title = title;
	return E('span', attrs, [
		E('span', {
			'class': 'ps5jb-port-dot',
			'style': 'background:' + (open ? STATE_COLORS.ok : STATE_COLORS.off)
		}),
		label
	]);
}

function fmtBytes(b) {
	b = Number(b) || 0;
	if (b >= 1048576) return (b / 1048576).toFixed(2) + ' MB';
	if (b >= 1024) return (b / 1024).toFixed(1) + ' KB';
	return b + ' B';
}

var VALID_TABS = [ 'overview', 'payload', 'settings', 'status', 'update' ];

var UPDATE_MIRROR_PRESETS = [
	{ value: '', labelKey: 'direct' },
	{ value: 'https://ghfast.top/', label: 'ghfast.top' },
	{ value: 'https://gh-proxy.com/', label: 'gh-proxy.com' },
	{ value: '__custom__', labelKey: 'custom' }
];

function normalizeMirrorPrefix(raw) {
	var cleaned = String(raw || '').trim();
	while (cleaned.length > 0 && cleaned.charAt(cleaned.length - 1) === '/')
		cleaned = cleaned.slice(0, -1);
	return cleaned;
}

function isValidMirrorPrefix(raw) {
	var cleaned = normalizeMirrorPrefix(raw);
	if (!cleaned) return true;
	if (cleaned.indexOf('..') !== -1) return false;
	return /^https:\/\/[A-Za-z0-9._-]+(:[0-9]+)?(\/[A-Za-z0-9._\/-]*)?$/.test(cleaned);
}

function mirrorPresetState(savedPrefix) {
	var cleaned = normalizeMirrorPrefix(savedPrefix);
	if (!cleaned) return { mode: '', custom: '' };
	for (var i = 0; i < UPDATE_MIRROR_PRESETS.length; i++) {
		var p = UPDATE_MIRROR_PRESETS[i];
		if (p.value && p.value !== '__custom__' && normalizeMirrorPrefix(p.value) === cleaned)
			return { mode: p.value, custom: '' };
	}
	return { mode: '__custom__', custom: savedPrefix };
}

function consoleLabel(c) {
	if (c.name) return c.name;
	if (c.hostname && c.hostname !== '*') return c.hostname;
	return _('PlayStation');
}

/* Collapse dual-NIC entries (e.g. PS5 wired + Wi-Fi bound to the same IP) into one physical console. */
function groupPhysicalConsoles(consoles) {
	var list = consoles || [];
	var byKey = {};
	var order = [];

	list.forEach(function(c, idx) {
		var ip = (c && c.ip && c.ip !== '-') ? String(c.ip).trim() : '';
		var mac = (c && c.mac && c.mac !== '-') ? String(c.mac).trim().toLowerCase() : '';
		var key = ip ? ('ip:' + ip) : (mac ? ('mac:' + mac) : ('idx:' + idx));
		if (!byKey[key]) {
			byKey[key] = { key: key, ip: ip, members: [] };
			order.push(key);
		}
		byKey[key].members.push(c);
	});

	var stateRank = { jailbroken: 3, not_jailbroken: 2, offline: 1, unknown: 0 };

	return order.map(function(key) {
		var bucket = byKey[key];
		var members = bucket.members;
		var primary = members[0];
		for (var i = 0; i < members.length; i++) {
			var cand = members[i];
			var candName = String(cand.name || '');
			var priName = String(primary.name || '');
			var candIsNicAlias = /[-_\s]?nic\d*$/i.test(candName);
			var priIsNicAlias = /[-_\s]?nic\d*$/i.test(priName);
			if (priIsNicAlias && !candIsNicAlias) {
				primary = cand;
			} else if (priIsNicAlias === candIsNicAlias && primary.detected_by === 'manual' && cand.detected_by !== 'manual') {
				primary = cand;
			}
		}

		var macs = [];
		var active = false, manual = false, manualEnabled = false, online = false, arpOnline = false;
		var viaRepeater = false, pldmgrOpen = false, elfldrOpen = false, ftpOpen = false;
		var bestState = 'unknown';

		members.forEach(function(m) {
			var mac = (m.mac && m.mac !== '-') ? String(m.mac).trim().toLowerCase() : '';
			if (mac && macs.indexOf(mac) === -1) macs.push(mac);
			if (m.active) active = true;
			if (m.manual) manual = true;
			if (m.manual_enabled) manualEnabled = true;
			if (m.online) online = true;
			if (m.arp_online) arpOnline = true;
			if (m.via_repeater) viaRepeater = true;
			if (m.pldmgr_open) pldmgrOpen = true;
			if (m.elfldr_open) elfldrOpen = true;
			if (m.ftp_open) ftpOpen = true;
			var stName = consoleJbState(m);
			if ((stateRank[stName] || 0) > (stateRank[bestState] || 0))
				bestState = stName;
		});

		return {
			primary: primary,
			members: members,
			name: consoleLabel(primary),
			ip: bucket.ip,
			mac: macs[0] || '',
			macs: macs,
			active: active,
			manual: manual,
			manual_enabled: manualEnabled,
			online: online,
			arp_online: arpOnline,
			via_repeater: viaRepeater,
			pldmgr_open: pldmgrOpen,
			elfldr_open: elfldrOpen,
			ftp_open: ftpOpen,
			jb_state: bestState
		};
	});
}

function modeLabel(mode) {
	if (mode === 'global') return _('whole network');
	if (mode === 'ip') return _('consoles by IP');
	return _('consoles by MAC');
}

function workModeLabel(wm) {
	if (wm === 'lan_minimal') return _('Pure LAN Minimal (WAN cut)');
	if (wm === 'online') return _('Online Protection + Jailbreak');
	return _('Custom');
}

function certToolLabel(tool) {
	if (tool === 'uhttpd-reuse') return _('Router uhttpd cert (reused)');
	if (!tool || tool === 'none') return _('Missing');
	return tool;
}

function jbModeLabel(m) {
	if (m === 'elnino') return _('ElNino only (14.00–14.42)');
	if (m === 'relapse') return _('Relapse only (≤ 13.60)');
	return _('Auto-detect firmware (ElNino + Relapse)');
}

function jbPayloadModeLabel(pm) {
	if (pm === 'router_dir') return _('Router payload folder (HTTP auto-inject)');
	return _('Built-in PS5 loader (default)');
}

function normalizePayloadFilename(customInput, uploadedName) {
	var raw = String(customInput || '').trim();
	var fallback = String(uploadedName || '').trim().replace(/^.*[\\/]/, '');
	var extMatch = fallback.match(/\.(elf|ELF|bin|BIN)$/);
	var ext = extMatch ? extMatch[0] : '';

	if (raw) {
		raw = raw.replace(/^.*[\\/]/, '');
		if (!/\.(elf|ELF|bin|BIN)$/.test(raw) && ext)
			raw += ext;
	} else {
		raw = fallback.replace(/\s+/g, '_').replace(/[^A-Za-z0-9._+-]/g, '');
	}

	if (!raw || raw.charAt(0) === '.' || raw.indexOf('..') !== -1)
		return '';
	if (!/^[A-Za-z0-9._+-]+\.(elf|ELF|bin|BIN)$/.test(raw))
		return '';
	return raw;
}

function ocModeLabel(m) {
	if (!m) return '-';
	var map = {
		'redir-host': 'Redir-Host',
		'redir-host-tun': 'Redir-Host (TUN)',
		'redir-host-mix': 'Redir-Host (Mix)',
		'fake-ip': 'Fake-IP',
		'fake-ip-tun': 'Fake-IP (TUN)',
		'fake-ip-mix': 'Fake-IP (Mix)'
	};
	return map[m] || m;
}

function ocIpv6ModeLabel(m) {
	var map = {
		'0': _('TPROXY (TCP+UDP)'),
		'1': _('Redirect (TCP) + TPROXY (UDP)'),
		'2': _('Mix (Redirect+TUN)'),
		'3': _('TUN')
	};
	return map[String(m)] || String(m || '-');
}

function ocAclModeLabel(m) {
	if (String(m) === '0') return _('blacklist bypass (lan_ac_mode=0)');
	if (String(m) === '1') return _('whitelist proxy (lan_ac_mode=1)');
	return _('all LAN (no ACL filter)');
}

function isInfoWarning(code) {
	var s = String(code || '');
	return s.indexOf('openclash_console_proxied') === 0 || s.indexOf('ssr_console_proxied') === 0;
}

function warningText(code) {
	var p = String(code).split(':'), arg1 = p[1] || '', arg2 = p.slice(2).join(':');
	switch (p[0]) {
	case 'no_consoles':
		return _('No PS5 console selected yet. Turn on your PS5 or add it from the device list below.');
	case 'no_console_ips':
		return _('No PS5 IP address configured yet. Add your PS5 from the device list below or in Basic Settings.');
	case 'repeater_mac_rewrite':
		return _('Console %s connects through a wireless repeater (%s). Switch Blocking mode to "Consoles only (by IP address)" in Basic Settings.').format(arg1, arg2.toUpperCase());
	case 'repeater_shield_no_mac':
		return _('Temporary repeater shield is enabled, waiting to detect the repeater MAC address.');
	case 'not_applied':
		return _('Rules are not loaded yet. Click "Re-apply rules" in Status & Diagnostics.');
	case 'openclash_dns_bypass':
		return _('OpenClash DNS redirect is set to firewall hijack (mode 2), bypassing router DNS. Switch OpenClash "Redirect Local DNS" to dnsmasq mode (1).');
	case 'openclash_dns_port_collision':
		return _('OpenClash %s DNS hijack is pointing to PS5-only port :%s instead of the router main DNS. Re-apply ps5block rules and restart OpenClash.').format(arg1 || 'IPv4/IPv6', arg2 || '5553');
	case 'ipv6_aaaa_not_blocked':
		return _('Isolated DNS sinkhole did not return NXDOMAIN for PS5 update AAAA lookup. Click "Re-apply rules" in Status & Diagnostics.');
	case 'openclash_bypass_not_loaded':
		return _('Console %s is configured in OpenClash bypass but not yet loaded. Reload OpenClash to apply.').format(arg1);
	case 'openclash_fakeip_console':
		return _('Console %s uses OpenClash Fake-IP mode. Bypass its IP in OpenClash or switch OpenClash to Redir-Host mode.').format(arg1);
	case 'openclash_console_proxied':
		return _('Console %s is routed through OpenClash; PS5 rules still run ahead of OpenClash (-170/-160 vs -150/-100).').format(arg1);
	case 'ssr_console_proxied':
		return _('Console %s is routed through SSR Plus+; PS5 rules still run ahead of SSR Plus+ (-170/-160 vs 0).').format(arg1);
	case 'ip_mode_ipv6_lan':
		return _('LAN IPv6 is enabled, but the L3 IPv6 update IP set (@upd6) is empty (IPv6 DNS guard :5554 still runs). Refresh the list in Status & Diagnostics, or check router WAN/DNS if offline.');
	case 'dns_missing':
		return _('Isolated PS5 DNS sinkhole (:5553) is not running. Click "Re-apply rules" in Status & Diagnostics.');
	case 'l3_empty':
		return _('Update server IP list is empty. Refresh the list in Status & Diagnostics (expected on offline routers; online routers can check WAN DNS or custom resolvers in Basic Settings).');
	case 'jb_host_root_missing':
		return _('Jailbreak static files directory %s is missing index.html. Check the path in Basic Settings.').format(arg1);
	case 'jb_host_missing_cert_tool':
		return _('No TLS certificate tool (openssl, px5g, or /etc/uhttpd.crt) found on this router. Install openssl-util or px5g-mbedtls, then click "Re-apply rules" in Status & Diagnostics.');
	case 'jb_host_not_running':
		return _('One or more jailbreak services (HTTP/HTTPS/DNS) are not running. Click "Re-apply rules" in Status & Diagnostics.');
	case 'jb_payload_dir_empty':
		return _('Router payload folder (%s) is empty. Upload .elf/.bin files in "Payloads & Tools" or copy them to this directory.').format(arg1 || '/etc/ps5block/payloads');
	default:
		return code;
	}
}

function hookChip(text, active, accent) {
	var cls = 'ps5jb-chip' + (active ? (accent ? ' is-accent' : ' is-info') : '');
	return E('span', { 'class': cls }, text);
}

function statusRow(title, stateBadge, lines) {
	return E('tr', { 'class': 'tr' }, [
		E('td', { 'class': 'td ps5jb-col-key' }, E('strong', {}, title)),
		E('td', { 'class': 'td ps5jb-col-state' }, stateBadge),
		E('td', { 'class': 'td ps5jb-col-detail' }, lines)
	]);
}

function layerRow(name, desc, l, details) {
	var state;
	if (!l || !l.enabled) state = badge('off', _('Off'));
	else if (l.pending) state = badge('warn', _('Waiting'));
	else if (l.active) state = badge('ok', _('Active'));
	else state = badge('bad', _('Not loaded'));

	return E('tr', { 'class': 'tr' }, [
		E('td', { 'class': 'td ps5jb-col-key' }, E('strong', {}, name)),
		E('td', { 'class': 'td ps5jb-col-state' }, state),
		E('td', { 'class': 'td ps5jb-col-detail' }, [
			E('div', {}, desc),
			details ? E('div', { 'class': 'ps5jb-subline' }, Array.isArray(details) ? details : [ details ]) : ''
		])
	]);
}

return view.extend({
	activeTab: 'overview',
	payloadTarget: '',
	customIp: '',
	routerUploadName: '',
	lastStatus: null,
	updateCheckData: null,
	updateChecking: false,
	updateRunState: null,
	updatePollTimer: null,
	updateDisconnects: 0,
	updateAutoCheckDraft: false,
	updateMirrorMode: '',
	updateMirrorCustom: '',

	load: function() {
		try {
			var saved = window.sessionStorage.getItem('ps5jb_tab');
			if (saved === 'diagnostics') saved = 'status';
			if (saved && VALID_TABS.indexOf(saved) !== -1)
				this.activeTab = saved;
		} catch (e) {}

		return Promise.all([
			callStatus(true, false).catch(function(e) { return { _error: String(e) }; }),
			uci.load('ps5block')
		]);
	},

	syncPageFooter: function(tabId) {
		var footers = document.querySelectorAll('.cbi-page-actions');
		for (var i = 0; i < footers.length; i++)
			footers[i].style.display = (tabId === 'settings') ? '' : 'none';
	},

	refreshUpdateCardDom: function() {
		var el = document.getElementById('ps5jb-update-card');
		if (el && this.lastStatus)
			dom.content(el, this.renderUpdateCard(this.lastStatus));
		var h = document.getElementById('ps5jb-hero');
		if (h && this.lastStatus)
			dom.content(h, this.renderHero(this.lastStatus));
	},

	openDiagReport: function() {
		return callDiagReport().then(function(reply) {
			if (!reply || !reply.report) {
				ui.addNotification(null, E('p', [ _('Failed to generate diagnostic report.') ]), 'danger');
				return;
			}
			var reportText = String(reply.report);
			var fname = 'ps5block-diag-' + (reply.version || 'report') + '.txt';
			var statusMsg = E('span', { 'class': 'ps5jb-meta' },
				_('%d lines · Tier: %s · Package manager: %s').format(
					reply.line_count || reportText.split('\n').length,
					tierLabel(reply.tier),
					reply.pkg_manager || 'unknown'
				));
			var ta = E('textarea', {
				'id': 'ps5jb-diag-textarea',
				'class': 'ps5jb-diag-text',
				'readonly': 'readonly',
				'spellcheck': 'false'
			}, reportText);

			ui.showModal(_('Sanitized Diagnostic Report'), [
				E('p', { 'style': 'margin:0 0 8px;opacity:.88' },
					_('Public IPv4/IPv6 prefixes have been scrubbed to <PUBLIC_V4>/<PUBLIC_V6> and MAC addresses masked to OUI prefix. No proxy subscriptions, credentials, or full DHCP tables are included.')),
				ta,
				E('div', { 'style': 'margin-top:8px' }, statusMsg),
				E('div', { 'class': 'ps5jb-actions', 'style': 'justify-content:flex-end;margin-top:12px' }, [
					E('button', {
						'class': 'cbi-button cbi-button-apply',
						'click': function(ev) {
							ev.preventDefault();
							copyTextCompat(reportText).then(function(copied) {
								if (copied) {
									ui.addNotification(null, E('p', [ _('Sanitized diagnostic report copied to clipboard.') ]), 'info');
								} else {
									try { ta.focus(); ta.select(); } catch (e) {}
									ui.addNotification(null, E('p', [ _('Browser blocked automatic copy; text is selected for Ctrl+C, or click "Download .txt".') ]), 'warning');
								}
							});
						}
					}, _('Copy Report')),
					E('button', {
						'class': 'cbi-button cbi-button-action',
						'click': function(ev) {
							ev.preventDefault();
							try { ta.focus(); ta.select(); ta.setSelectionRange(0, ta.value.length); } catch (e) {}
						}
					}, _('Select All')),
					E('button', {
						'class': 'cbi-button',
						'click': function(ev) {
							ev.preventDefault();
							downloadTextFile(fname, reportText);
						}
					}, _('Download .txt')),
					E('button', {
						'class': 'cbi-button',
						'click': function(ev) {
							ev.preventDefault();
							ui.hideModal();
						}
					}, _('Close'))
				])
			]);
		}).catch(function(e) {
			ui.addNotification(null, E('p', [ _('Failed to generate diagnostic report: %s').format(String((e && e.message) || e || '?')) ]), 'danger');
		});
	},

	checkForUpdates: function(force) {
		var self = this;
		if (self.updateChecking) return Promise.resolve();
		if (force && self.updateRunState && [ 'done', 'failed' ].indexOf(self.updateRunState.state) !== -1)
			self.updateRunState = null;
		self.updateChecking = true;
		self.refreshUpdateCardDom();
		return callUpdateCheck(!!force).then(function(reply) {
			self.updateChecking = false;
			if (reply && typeof reply === 'object') {
				self.updateCheckData = reply;
				if (force && reply.result !== 0 && reply.error)
					ui.addNotification(null, E('p', [ _('Update check failed: %s').format(reply.error) ]), 'warning');
			}
			self.refreshUpdateCardDom();
		}).catch(function(e) {
			self.updateChecking = false;
			if (force) {
				self.updateCheckData = { result: 1, error: String((e && e.message) || e || 'network error') };
				ui.addNotification(null, E('p', [ _('Update check failed: %s').format(self.updateCheckData.error) ]), 'warning');
			}
			self.refreshUpdateCardDom();
		});
	},

	stopUpdatePolling: function() {
		if (this.updatePollTimer) {
			clearTimeout(this.updatePollTimer);
			this.updatePollTimer = null;
		}
	},

	pollUpdateProgress: function() {
		var self = this;
		self.stopUpdatePolling();
		return callUpdateStatus().then(function(ust) {
			self.updateDisconnects = 0;
			self.updateRunState = ust || null;
			var state = ust && ust.state;
			if (state === 'done') {
				if (self.updateCheckData) self.updateCheckData.update_available = false;
				self.refreshUpdateCardDom();
				ui.addNotification(null, E('p', [ _('Upgrade finished. Please reload this page to load the new LuCI interface.') ]), 'info');
				return;
			}
			if (state === 'failed' || state === 'idle') {
				self.refreshUpdateCardDom();
				return;
			}
			self.refreshUpdateCardDom();
			self.updatePollTimer = setTimeout(function() { self.pollUpdateProgress(); }, 1500);
		}).catch(function() {
			/* Tolerate transient XHR drops while postinst reloads/restarts rpcd (up to ~20s). */
			self.updateDisconnects++;
			self.refreshUpdateCardDom();
			if (self.updateDisconnects <= 10) {
				self.updatePollTimer = setTimeout(function() { self.pollUpdateProgress(); }, 2000);
			} else {
				self.stopUpdatePolling();
				ui.addNotification(null, E('p', [ _('Connection was interrupted while rpcd restarted. Wait a few seconds and reload the page to verify the new version.') ]), 'warning');
			}
		});
	},

	startOneClickUpdate: function() {
		var self = this;
		var meta = self.updateCheckData || {};
		var confirmLines = [
			_('Start background upgrade to v%s?').format(meta.latest_version || '?'),
			'',
			_('• Package tier: %s (%s)').format(tierLabel(meta.tier), meta.pkg_manager || 'opkg'),
			_('• File: %s (%s)').format(meta.asset_name || '-', fmtBytes(meta.asset_size || 0)),
			_('• The router downloads strictly from official whitelisted URLs and verifies SHA-256 before installing.'),
			_('• LuCI / rpcd may briefly reconnect during installation; do not power off the router.')
		];
		if (!window.confirm(confirmLines.join('\n')))
			return Promise.resolve();

		return callUpdateStart().then(function(reply) {
			if (reply && (reply.result === 0 || reply.status === 'busy')) {
				self.updateDisconnects = 0;
				self.updateRunState = {
					state: 'starting',
					progress: 5,
					target_version: meta.latest_version || '',
					message: _('Starting detached background update...')
				};
				self.refreshUpdateCardDom();
				self.updatePollTimer = setTimeout(function() { self.pollUpdateProgress(); }, 800);
				return;
			}
			ui.addNotification(null, E('p', [ _('Unable to start upgrade: %s').format((reply && (reply.error || reply.status)) || '?') ]), 'danger');
		}).catch(function(e) {
			ui.addNotification(null, E('p', [ _('Unable to start upgrade: %s').format(String((e && e.message) || e || '?')) ]), 'danger');
		});
	},

	renderUpdateCard: function(st) {
		var self = this;
		var curVer = (st && st.version) || '?';
		var curTier = (self.updateCheckData && self.updateCheckData.tier) || (st && st.tier) || 'standard';
		var curPm = (self.updateCheckData && self.updateCheckData.pkg_manager) || (st && st.pkg_manager) || 'opkg';
		var checkMeta = self.updateCheckData;
		var runSt = self.updateRunState;
		var runState = (runSt && runSt.state) || 'idle';
		var isRunning = [ 'starting', 'checking', 'downloading', 'verifying', 'installing' ].indexOf(runState) !== -1;

		var stBadge;
		if (isRunning) stBadge = badge('info', _('Upgrading...'));
		else if (runState === 'done') stBadge = badge('ok', _('Upgrade complete'));
		else if (runState === 'failed') stBadge = badge('bad', _('Upgrade failed'));
		else if (self.updateChecking) stBadge = badge('info', _('Checking...'));
		else if (checkMeta && checkMeta.result === 0 && checkMeta.update_available) stBadge = badge('warn', _('New version: v%s').format(checkMeta.latest_version));
		else if (checkMeta && checkMeta.result === 0) stBadge = badge('ok', _('Up to date'));
		else if (checkMeta && checkMeta.result !== 0) stBadge = badge('warn', _('Check failed'));
		else stBadge = badge('off', _('Not checked'));

		var body = [
			E('div', { 'class': 'ps5jb-hero-top' }, [
				E('h3', { 'style': 'margin:0' }, _('Online Version & Upgrade')),
				stBadge
			]),
			E('div', { 'class': 'ps5jb-console-meta', 'style': 'margin-top:8px' }, [
				E('span', {}, [ _('Installed:'), ' ', E('strong', {}, 'v' + curVer) ]),
				E('span', {}, [ _('Package tier:'), ' ', E('strong', {}, tierLabel(curTier)) ]),
				E('span', {}, [ _('Package manager:'), ' ', E('code', {}, curPm) ])
			])
		];

		if (checkMeta && checkMeta.result === 0) {
			var noteText = pickUpdateNote(checkMeta);
			var shortSha = checkMeta.asset_sha256 ? (String(checkMeta.asset_sha256).slice(0, 16) + '…') : '-';
			var spaceLine = _('/tmp free %s (need %s) · /overlay free %s (need %s)').format(
				fmtKb(checkMeta.tmp_free_kb), fmtKb(checkMeta.tmp_need_kb),
				fmtKb(checkMeta.overlay_free_kb), fmtKb(checkMeta.overlay_need_kb)
			);
			body.push(E('div', { 'style': 'margin-top:10px;font-size:.92em;line-height:1.55' }, [
				E('div', {}, [
					_('Latest release:'), ' ', E('strong', {}, 'v' + (checkMeta.latest_version || curVer)),
					checkMeta.cached ? (' · ' + _('cached')) : '',
					checkMeta.checked_at ? (' · ' + fmtTime(checkMeta.checked_at)) : ''
				]),
				noteText ? E('div', { 'style': 'opacity:.88;margin-top:4px' }, noteText) : '',
				checkMeta.asset_name ? E('div', { 'style': 'opacity:.82;font-size:90%;margin-top:4px' }, [
					_('Matched package:'), ' ', E('code', {}, checkMeta.asset_name),
					' (', fmtBytes(checkMeta.asset_size || 0), ' · SHA-256 ', E('code', {}, shortSha), ')'
				]) : '',
				E('div', { 'style': 'opacity:.82;font-size:90%;margin-top:4px' }, [
					spaceLine, ' ',
					checkMeta.space_ok ? badge('ok', _('Space OK')) : badge('bad', _('Low disk space'))
				])
			]));
		} else if (checkMeta && checkMeta.result !== 0 && checkMeta.error) {
			body.push(E('div', { 'class': 'alert-message warning', 'style': 'margin:8px 0 0' }, [ checkMeta.error ]));
		}

		if (isRunning || runState === 'done' || runState === 'failed') {
			var pct = Math.max(0, Math.min(100, Number((runSt && runSt.progress) || 0)));
			var barColor = runState === 'failed' ? STATE_COLORS.bad : (runState === 'done' ? STATE_COLORS.ok : STATE_COLORS.info);
			var msgText = (runSt && runSt.message) || '';
			if (self.updateDisconnects > 0 && isRunning)
				msgText = _('Router rpcd is restarting during upgrade; reconnecting (%d/10)...').format(self.updateDisconnects);
			body.push(E('div', { 'style': 'margin-top:10px' }, [
				E('div', { 'style': 'font-size:.92em' }, [
					E('strong', {}, msgText || runState),
					' (', String(pct), '%)'
				]),
				E('div', { 'class': 'ps5jb-progress-track' }, [
					E('div', { 'class': 'ps5jb-progress-bar', 'style': 'width:' + pct + '%;background:' + barColor })
				]),
				(runState === 'failed' && runSt && runSt.error)
					? E('div', { 'class': 'alert-message error', 'style': 'margin:8px 0 0' }, [ runSt.error ])
					: '',
				(runSt && runSt.log)
					? E('pre', { 'class': 'ps5jb-upd-log' }, [ runSt.log ])
					: ''
			]));
		}

		var btns = [
			E('button', {
				'class': 'cbi-button cbi-button-action',
				'disabled': (self.updateChecking || isRunning) ? 'disabled' : null,
				'click': ui.createHandlerFn(self, function() { return self.checkForUpdates(true); })
			}, self.updateChecking ? _('Checking...') : _('Check for Updates'))
		];
		if (!isRunning && runState !== 'done' && checkMeta && checkMeta.result === 0 && checkMeta.update_available) {
			btns.push(E('button', {
				'class': 'cbi-button cbi-button-apply',
				'disabled': !checkMeta.space_ok ? 'disabled' : null,
				'click': ui.createHandlerFn(self, function() { return self.startOneClickUpdate(); })
			}, _('Upgrade Now')));
		}
		if (runState === 'done') {
			btns.push(E('button', {
				'class': 'cbi-button cbi-button-apply',
				'click': function(ev) {
					ev.preventDefault();
					window.location.href = window.location.pathname + '?_=' + Date.now();
				}
			}, _('Reload Page')));
		}
		if (checkMeta && checkMeta.release_url && /^https:\/\/github\.com\/sumuen\/qwrt-ps5-jailbreak\//.test(String(checkMeta.release_url))) {
			btns.push(E('a', {
				'class': 'cbi-button',
				'href': checkMeta.release_url,
				'target': '_blank',
				'rel': 'noopener'
			}, _('Release Notes')));
		}
		body.push(E('div', { 'class': 'ps5jb-actions' }, btns));

		return E('div', { 'class': 'ps5jb-card', 'style': 'margin-bottom:14px' }, body);
	},

	saveUpdatePrefs: function() {
		var self = this;
		var autoCheckEl = document.getElementById('ps5jb-upd-autocheck');
		var modeEl = document.getElementById('ps5jb-upd-mirror-mode');
		var customEl = document.getElementById('ps5jb-upd-mirror-custom');
		var autoCheck = autoCheckEl ? !!autoCheckEl.checked : !!self.updateAutoCheckDraft;
		var mode = modeEl ? String(modeEl.value || '') : self.updateMirrorMode;
		var rawMirror = (mode === '__custom__')
			? String((customEl ? customEl.value : self.updateMirrorCustom) || '').trim()
			: mode;

		if (mode === '__custom__' && !rawMirror) {
			ui.addNotification(null, E('p', [ _('Enter a custom HTTPS mirror prefix or select GitHub Direct.') ]), 'warning');
			return Promise.resolve();
		}
		if (!isValidMirrorPrefix(rawMirror)) {
			ui.addNotification(null, E('p', [ _('Mirror prefix must be a valid HTTPS URL (for example https://ghfast.top/).') ]), 'warning');
			return Promise.resolve();
		}

		var normalized = normalizeMirrorPrefix(rawMirror);
		var savedVal = normalized ? (normalized + '/') : '';
		uci.set('ps5block', 'main', 'update_auto_check', autoCheck ? '1' : '0');
		if (savedVal)
			uci.set('ps5block', 'main', 'update_mirror_prefix', savedVal);
		else
			uci.unset('ps5block', 'main', 'update_mirror_prefix');

		return uci.save().then(function() {
			return uci.apply();
		}).then(function() {
			self.updateAutoCheckDraft = autoCheck;
			var ms = mirrorPresetState(savedVal);
			self.updateMirrorMode = ms.mode;
			self.updateMirrorCustom = ms.custom;
			if (ui.changes && ui.changes.init)
				ui.changes.init();
			ui.addNotification(null, E('p', [ _('Update preferences saved.') ]), 'info');
		}).catch(function(e) {
			ui.addNotification(null, E('p', [ _('Saving update preferences failed: %s').format(String((e && e.message) || e || '?')) ]), 'danger');
		});
	},

	renderUpdatePrefsCard: function() {
		var self = this;
		var mirrorSelect = E('select', {
			'id': 'ps5jb-upd-mirror-mode',
			'class': 'cbi-input-select',
			'change': function(ev) {
				self.updateMirrorMode = ev.target.value;
				var customEl = document.getElementById('ps5jb-upd-mirror-custom');
				if (customEl)
					customEl.style.display = (self.updateMirrorMode === '__custom__') ? '' : 'none';
			}
		}, UPDATE_MIRROR_PRESETS.map(function(item) {
			var label = item.labelKey === 'direct' ? _('GitHub Direct (default)')
				: (item.labelKey === 'custom' ? _('Custom mirror prefix...') : item.label);
			var opt = E('option', { 'value': item.value }, label);
			if (self.updateMirrorMode === item.value) opt.selected = true;
			return opt;
		}));

		var customInput = E('input', {
			'id': 'ps5jb-upd-mirror-custom',
			'type': 'text',
			'class': 'cbi-input-text',
			'placeholder': 'https://ghfast.top/',
			'value': self.updateMirrorCustom || '',
			'style': (self.updateMirrorMode === '__custom__' ? '' : 'display:none;') + 'margin-top:6px;width:100%;max-width:360px',
			'input': function(ev) { self.updateMirrorCustom = ev.target.value.trim(); }
		});

		var autoCheckInput = E('input', {
			'id': 'ps5jb-upd-autocheck',
			'type': 'checkbox',
			'checked': self.updateAutoCheckDraft ? 'checked' : null,
			'change': function(ev) { self.updateAutoCheckDraft = !!ev.target.checked; }
		});

		return E('div', { 'class': 'ps5jb-card' }, [
			E('div', { 'class': 'ps5jb-diag-head' }, [
				E('h3', {}, _('Update Source & Schedule'))
			]),
			E('div', { 'class': 'ps5jb-pref-row' }, [
				E('div', { 'class': 'ps5jb-pref-label' }, _('Silent update check (24h cache)')),
				E('div', { 'class': 'ps5jb-pref-ctrl' }, [
					E('label', { 'class': 'ps5jb-pref-check' }, [
						autoCheckInput,
						E('span', {}, _('Check for new releases automatically in background'))
					]),
					E('div', { 'class': 'ps5jb-subline' },
						_('Optional (off by default). Silently checks for new releases at most once every 24 hours using a /tmp cache without blocking page rendering.'))
				])
			]),
			E('div', { 'class': 'ps5jb-pref-row' }, [
				E('div', { 'class': 'ps5jb-pref-label' }, _('GitHub download mirror prefix (optional)')),
				E('div', { 'class': 'ps5jb-pref-ctrl' }, [
					E('div', {}, [ mirrorSelect ]),
					customInput,
					E('div', { 'class': 'ps5jb-subline' },
						_('Optional HTTPS proxy prefix (e.g. https://ghfast.top/) prepended only to verified official GitHub Release downloads, with automatic direct fallback.'))
				])
			]),
			E('div', { 'class': 'ps5jb-subline', 'style': 'margin-top:4px' },
				_('Packages are downloaded strictly from official whitelisted release URLs with full SHA-256 verification. Standard and -core packages upgrade strictly within their own tier.')),
			E('div', { 'class': 'ps5jb-actions' }, [
				E('button', {
					'class': 'cbi-button cbi-button-apply',
					'click': ui.createHandlerFn(self, 'saveUpdatePrefs')
				}, _('Save Update Settings'))
			])
		]);
	},

	switchTab: function(tabId) {
		if (tabId === 'diagnostics') tabId = 'status';
		if (VALID_TABS.indexOf(tabId) === -1) tabId = 'overview';
		this.activeTab = tabId;
		try { window.sessionStorage.setItem('ps5jb_tab', tabId); } catch (e) {}

		var tabs = document.querySelectorAll('#ps5jb-tabbar > li');
		for (var i = 0; i < tabs.length; i++) {
			var isCur = tabs[i].getAttribute('data-tab') === tabId;
			tabs[i].className = isCur ? 'cbi-tab' : 'cbi-tab-disabled';
		}
		var panes = document.querySelectorAll('.ps5jb-pane');
		for (var j = 0; j < panes.length; j++) {
			var show = panes[j].getAttribute('data-pane') === tabId;
			panes[j].classList.toggle('is-active', show);
		}
		this.syncPageFooter(tabId);
	},

	checkPort: function(target) {
		if (!target) {
			ui.addNotification(null, E('p', [ _('Select a PS5 or enter its IP address first.') ]), 'warning');
			return Promise.resolve();
		}
		return callPayloadCheck(target).then(function(res) {
			if (!res || !res.status) {
				ui.addNotification(null, E('p', [ _('Port check failed.') ]), 'danger');
				return;
			}
			var port = res.port || 9021, ip = res.ip || target;
			if (res.status === 'open')
				ui.addNotification(null, E('p', [ _('Port %d on %s is open and ready to receive payloads.').format(port, ip) ]), 'info');
			else if (res.status === 'closed')
				ui.addNotification(null, E('p', [ _('Port %d on %s is closed. Run the jailbreak / payload loader on the PS5 first.').format(port, ip) ]), 'warning');
			else
				ui.addNotification(null, E('p', [ _('No IP address found for this PS5; make sure it is powered on and connected.') ]), 'warning');
		});
	},

	sendPayload: function(target, label, port) {
		if (!target) {
			ui.addNotification(null, E('p', [ _('Select a PS5 or enter its IP address first.') ]), 'warning');
			return Promise.resolve();
		}
		port = port || 9021;
		label = label || target;
		return callPayloadPrepare().then(function() {
			return ui.uploadFile(PAYLOAD_PATH);
		}).then(function(info) {
			var size = (info && info.size) || 0;
			return callPayloadSend(target, 'upload.bin').then(function(res) {
				var st = res && res.status;
				if (st === 'sent' || (res && res.result === 0))
					ui.addNotification(null, E('p', [ _('Payload sent to %s (%d bytes) and cleaned up from the router.').format(label, size) ]), 'info');
				else if (st === 'closed')
					ui.addNotification(null, E('p', [ _('Port %d on %s is not listening; nothing was sent. Start the payload loader on your PS5 first.').format(port, target) ]), 'warning');
				else if (st === 'no_ip')
					ui.addNotification(null, E('p', [ _('No IP address found for this PS5; make sure it is powered on and connected.') ]), 'warning');
				else
					ui.addNotification(null, E('p', [ _('Sending payload failed: %s').format((res && (res.error || res.result)) || '?') ]), 'danger');
			});
		}).catch(function(e) {
			var msg = String((e && e.message) || e || '');
			if (!/cancel/i.test(msg))
				ui.addNotification(null, E('p', [ _('Payload upload failed: %s').format(msg) ]), 'danger');
		});
	},

	saveRouterPayload: function(customInput) {
		var self = this;
		var trimmed = String(customInput || '').trim();
		if (trimmed) {
			if (trimmed.charAt(0) === '.' || trimmed.indexOf('..') !== -1 || !/^[A-Za-z0-9._+-]+$/.test(trimmed)) {
				ui.addNotification(null, E('p', [ _('Filename can only contain letters, digits, or . _ + - (no spaces or paths).') ]), 'warning');
				return Promise.resolve();
			}
		}
		return callPayloadPrepare().then(function() {
			return ui.uploadFile(PAYLOAD_PATH);
		}).then(function(uploadMeta) {
			var size = (uploadMeta && uploadMeta.size) || 0;
			var targetName = normalizePayloadFilename(trimmed, uploadMeta && uploadMeta.name);
			if (!targetName) {
				ui.addNotification(null, E('p', [ _('Payload filename must end with .elf or .bin (for example 10-kstuff.elf).') ]), 'warning');
				return;
			}
			return callJbPayloadSave(targetName).then(function(saveReply) {
				if (saveReply && saveReply.result === 0) {
					self.routerUploadName = '';
					ui.addNotification(null, E('p', [ _('Saved %s (%s) to router payload folder.').format(targetName, fmtBytes(size)) ]), 'info');
					return self.updateStatus(true);
				}
				ui.addNotification(null, E('p', [ _('Saving payload failed: %s').format((saveReply && (saveReply.error || saveReply.result)) || '?') ]), 'danger');
			});
		}).catch(function(e) {
			var msg = String((e && e.message) || e || '');
			if (!/cancel/i.test(msg))
				ui.addNotification(null, E('p', [ _('Payload upload failed: %s').format(msg) ]), 'danger');
		});
	},

	sendRouterPayload: function(target, label, filename, port) {
		if (!target) {
			ui.addNotification(null, E('p', [ _('Select a PS5 or enter its IP address first.') ]), 'warning');
			return Promise.resolve();
		}
		port = port || 9021;
		label = label || target;
		return callJbPayloadSend(target, filename).then(function(sendReply) {
			var st = sendReply && sendReply.status;
			if (st === 'sent' || (sendReply && sendReply.result === 0))
				ui.addNotification(null, E('p', [ _('Sent %s from router library to %s.').format(filename, label) ]), 'info');
			else if (st === 'closed')
				ui.addNotification(null, E('p', [ _('Port %d on %s is not listening; nothing was sent. Start the payload loader on your PS5 first.').format(port, target) ]), 'warning');
			else if (st === 'no_ip')
				ui.addNotification(null, E('p', [ _('No IP address found for this PS5; make sure it is powered on and connected.') ]), 'warning');
			else
				ui.addNotification(null, E('p', [ _('Sending payload failed: %s').format((sendReply && (sendReply.error || sendReply.result)) || '?') ]), 'danger');
		});
	},

	deleteRouterPayload: function(filename) {
		var self = this;
		if (!window.confirm(_('Delete %s from the router payload folder?').format(filename)))
			return Promise.resolve();
		return callJbPayloadDelete(filename).then(function(delReply) {
			if (delReply && delReply.result === 0) {
				ui.addNotification(null, E('p', [ _('Deleted %s from router payload folder.').format(filename) ]), 'info');
				return self.updateStatus(true);
			}
			ui.addNotification(null, E('p', [ _('Deleting payload failed: %s').format((delReply && (delReply.error || delReply.result)) || '?') ]), 'danger');
		});
	},

	ensureZhHelper: function(target, label) {
		if (!target) {
			ui.addNotification(null, E('p', [ _('Select a PS5 or enter its IP address first.') ]), 'warning');
			return Promise.resolve();
		}
		label = label || target;
		return callPldmgrEnsureZh(target, 'apply').then(function(reply) {
			var st = reply && reply.status;
			if (st === 'installed') {
				ui.addNotification(null, E('p', [ _('Installed Simplified Chinese patch (ps5-syslang v0.3b) on %s, added it to autoload, and switched system language.').format(label) ]), 'info');
			} else if (st === 'configured') {
				ui.addNotification(null, E('p', [ _('Simplified Chinese patch was already installed on %s; added it to Payload Manager autoload and launched it.').format(label) ]), 'info');
			} else if (st === 'already_ready') {
				ui.addNotification(null, E('p', [ _('Simplified Chinese patch is already installed and enabled in autoload on %s; launched it again.').format(label) ]), 'info');
			} else if (st === 'offline') {
				ui.addNotification(null, E('p', [ _('Payload Manager (:8084) on %s is not reachable. Run jailbreak on the PS5 first.').format(label) ]), 'warning');
			} else if (st === 'missing_asset') {
				ui.addNotification(null, E('p', [ _('Bundled Simplified Chinese payload is not included in the core package. Switch to the full package to use one-click tools.') ]), 'warning');
			} else if (st === 'no_ip') {
				ui.addNotification(null, E('p', [ _('No IP address found for this PS5; make sure it is powered on and connected.') ]), 'warning');
			} else {
				ui.addNotification(null, E('p', [ _('Simplified Chinese helper failed: %s').format((reply && (reply.error || reply.result)) || '?') ]), 'danger');
			}
		}).catch(function(e) {
			ui.addNotification(null, E('p', [ _('Simplified Chinese helper failed: %s').format(String((e && e.message) || e || '?')) ]), 'danger');
		});
	},

	ensureFtpHelper: function(target, label) {
		if (!target) {
			ui.addNotification(null, E('p', [ _('Select a PS5 or enter its IP address first.') ]), 'warning');
			return Promise.resolve();
		}
		label = label || target;
		return callPldmgrEnsureFtp(target, 'apply').then(function(reply) {
			var st = reply && reply.status;
			if (st === 'installed') {
				ui.addNotification(null, E('p', [ _('Installed FTP server (ftpsrv v0.23) on %s, added it to autoload, and started port 2121.').format(label) ]), 'info');
			} else if (st === 'configured') {
				ui.addNotification(null, E('p', [ _('FTP server was already installed on %s; added it to Payload Manager autoload and started it.').format(label) ]), 'info');
			} else if (st === 'already_ready') {
				ui.addNotification(null, E('p', [ _('FTP server is already installed and enabled in autoload on %s; started it again.').format(label) ]), 'info');
			} else if (st === 'offline') {
				ui.addNotification(null, E('p', [ _('Payload Manager (:8084) on %s is not reachable. Run jailbreak on the PS5 first.').format(label) ]), 'warning');
			} else if (st === 'missing_asset') {
				ui.addNotification(null, E('p', [ _('Bundled ftpsrv payload is not included in the core package. Switch to the full package to use one-click tools.') ]), 'warning');
			} else if (st === 'no_ip') {
				ui.addNotification(null, E('p', [ _('No IP address found for this PS5; make sure it is powered on and connected.') ]), 'warning');
			} else {
				ui.addNotification(null, E('p', [ _('FTP helper failed: %s').format((reply && (reply.error || reply.result)) || '?') ]), 'danger');
			}
		}).catch(function(e) {
			ui.addNotification(null, E('p', [ _('FTP helper failed: %s').format(String((e && e.message) || e || '?')) ]), 'danger');
		});
	},

	sendExtraPayload: function(target, label, extraKey, port) {
		if (!target) {
			ui.addNotification(null, E('p', [ _('Select a PS5 or enter its IP address first.') ]), 'warning');
			return Promise.resolve();
		}
		port = port || 9021;
		label = label || target;
		if (extraKey === 'rp_activate') {
			var rpWarn = [
				_('Activate offline Remote Play on the active PS5 user?'),
				'',
				_('• Built for Japan region-locked PS5 (writes registry safely without wiping users on reboot).'),
				_('• IMPORTANT: If this user already has game saves, create a new local user and reboot once first, then activate the new user instead.'),
				_('• Reboot the PS5 once after activation before pairing Remote Play.')
			].join('\n');
			if (!window.confirm(rpWarn))
				return Promise.resolve();
		} else if (extraKey === 'elnino_app') {
			var appWarn = [
				_('Install the offline Media-tab jailbreak app (ELNA00001, FW 14.00–14.42)?'),
				'',
				_('The PS5 will briefly open its browser to cache the offline files. Wait until it finishes, then reboot the PS5 once to see the app under Media.')
			].join('\n');
			if (!window.confirm(appWarn))
				return Promise.resolve();
		}
		return callExtraSend(target, extraKey).then(function(reply) {
			var st = reply && reply.status;
			if (st === 'sent' || (reply && reply.result === 0)) {
				if (extraKey === 'rp_activate')
					ui.addNotification(null, E('p', [ _('Sent safe Remote Play activation payload to %s. Check the PS5 notification, then reboot the PS5 once before pairing.').format(label) ]), 'info');
				else if (extraKey === 'rp_pin')
					ui.addNotification(null, E('p', [ _('Sent Remote Play pairing PIN payload to %s. Read the 8-digit PIN and Base64 Account ID on your PS5 screen (if error 0x80fc1041 appears, reboot once after activation).').format(label) ]), 'info');
				else if (extraKey === 'elnino_app')
					ui.addNotification(null, E('p', [ _('Sent offline Media-tab app installer (ELNA00001) to %s. Wait for the PS5 browser to finish caching, then reboot once.').format(label) ]), 'info');
				else
					ui.addNotification(null, E('p', [ _('Payload sent to %s (%d bytes) and cleaned up from the router.').format(label, (reply && reply.size) || 0) ]), 'info');
			} else if (st === 'closed') {
				ui.addNotification(null, E('p', [ _('Port %d on %s is not listening; nothing was sent. Start the payload loader on your PS5 first.').format(port, target) ]), 'warning');
			} else if (st === 'missing_asset') {
				ui.addNotification(null, E('p', [ _('This built-in tool is not included in the core package. Install the standard all-in-one package to enable it.') ]), 'warning');
			} else if (st === 'no_ip') {
				ui.addNotification(null, E('p', [ _('No IP address found for this PS5; make sure it is powered on and connected.') ]), 'warning');
			} else {
				ui.addNotification(null, E('p', [ _('Sending built-in tool failed: %s').format((reply && (reply.error || reply.result)) || '?') ]), 'danger');
			}
		}).catch(function(e) {
			ui.addNotification(null, E('p', [ _('Sending built-in tool failed: %s').format(String((e && e.message) || e || '?')) ]), 'danger');
		});
	},

	consoleAction: function(mac, ip, action, name) {
		return callConsole(mac || '', ip || '', action, name || '').then(function(res) {
			if (res && res.result !== 0) {
				ui.addNotification(null, E('p', [ _('Operation failed: %s').format(res.error || res.result) ]), 'danger');
				return;
			}
			window.location.reload();
		});
	},

	consoleGroupAction: function(members, action, fallbackName) {
		var list = members || [];
		var seen = {};
		var queue = [];
		list.forEach(function(m) {
			if (action === 'remove' && !m.manual) return;
			var macVal = (m.mac && m.mac !== '-') ? m.mac : '';
			var ipVal = (m.ip && m.ip !== '-') ? m.ip : '';
			var key = macVal + '|' + ipVal;
			if (seen[key]) return;
			seen[key] = true;
			queue.push({ mac: macVal, ip: ipVal, name: consoleLabel(m) || fallbackName || 'PS5' });
		});
		if (!queue.length) return Promise.resolve();

		var chain = Promise.resolve();
		var failed = null;
		queue.forEach(function(item) {
			chain = chain.then(function() {
				if (failed) return;
				return callConsole(item.mac, item.ip, action, action === 'include' ? item.name : '').then(function(res) {
					if (res && res.result !== 0) failed = res.error || res.result;
				});
			});
		});
		return chain.then(function() {
			if (failed) {
				ui.addNotification(null, E('p', [ _('Operation failed: %s').format(failed) ]), 'danger');
				return;
			}
			window.location.reload();
		});
	},

	renderHero: function(st) {
		var self = this;

		if (!st || st._error || st.version === undefined) {
			return E('div', { 'class': 'alert-message warning' }, [
				_('Service status unavailable (%s). Try reloading the page or restarting rpcd on the router.').format(st && st._error ? st._error : 'rpcd')
			]);
		}

		var jb = st.jb_host || {}, R = st.repeater_shield || {}, consoles = st.consoles || [];
		var physicalConsoles = groupPhysicalConsoles(consoles);
		var global = st.mode === 'global';
		var workMode = st.work_mode || ((st.layers && st.layers.lan_only && st.layers.lan_only.enabled && !(st.layers.l3 && st.layers.l3.enabled)) ? 'lan_minimal' : 'online');
		var activeConsoles = physicalConsoles.filter(function(c) { return c.active; }).length;
		var jbLanIp = jb.lan_ip || window.location.hostname || '192.168.1.1';
		var jbHttpPort = jb.http_port || 18080;
		var jbPreviewUrl = 'http://' + jbLanIp + ':' + jbHttpPort + '/';

		var hk, headline;
		if (st.error || (st.enabled && !st.applied) || (st.enabled && jb.enabled && !jb.active)) {
			hk = 'bad';
			headline = _('Jailbreak service needs attention');
		} else if (st.enabled && jb.enabled && jb.active) {
			hk = 'ok';
			headline = _('PS5 Jailbreak is ready');
		} else if (st.enabled) {
			hk = 'warn';
			headline = _('Update protection active (jailbreak host paused)');
		} else {
			hk = 'off';
			headline = _('PS5 Jailbreak is off');
		}

		var jbPillKind = !st.enabled || !jb.enabled ? 'off' : (jb.active ? 'ok' : 'bad');
		var jbPillText = !st.enabled || !jb.enabled ? _('Off') : (jb.active ? _('Running') : _('Service error'));
		var blkPillKind = !st.enabled ? 'off' : ((!st.applied || st.error) ? 'bad' : ((global || activeConsoles > 0 || R.active) ? 'ok' : 'warn'));
		var blkPillText = !st.enabled ? _('Off') : (global ? _('Whole network') : _('%d console(s)').format(activeConsoles));

		var pills = [
			pill(jbPillKind, _('Jailbreak host'), jbPillText),
			pill(blkPillKind, _('Update protection'), blkPillText),
			pill('info', _('Firmware entry'), jbModeLabel(jb.mode))
		];
		if (st.enabled)
			pills.push(pill(workMode === 'lan_minimal' ? 'info' : 'ok', _('Scene mode'), workModeLabel(workMode)));
		if (physicalConsoles.length) {
			var readyCount = 0, waitingCount = 0, unknownCount = 0;
			physicalConsoles.forEach(function(c) {
				var js = c.jb_state;
				if (js === 'jailbroken') readyCount++;
				else if (js === 'not_jailbroken') waitingCount++;
				else if (js === 'unknown') unknownCount++;
			});
			if (readyCount > 0 && waitingCount > 0)
				pills.push(pill('ok', _('PS5 status'), _('%d jailbroken · %d waiting').format(readyCount, waitingCount)));
			else if (readyCount > 0)
				pills.push(pill('ok', _('PS5 status'), _('%d jailbroken').format(readyCount)));
			else if (waitingCount > 0)
				pills.push(pill('warn', _('PS5 status'), _('%d online (not jailbroken)').format(waitingCount)));
			else if (unknownCount === physicalConsoles.length)
				pills.push(pill(st.fast ? 'info' : 'off', _('PS5 status'), st.fast ? _('Checking…') : _('Unchecked')));
			else
				pills.push(pill('off', _('PS5 status'), _('Offline')));
		}
		if (jb.payload_mode === 'router_dir') {
			var plCount = jb.payload_count || 0;
			pills.push(pill(plCount > 0 ? 'ok' : 'warn', _('Autoload'), _('%d payload(s)').format(plCount)));
		}
		if (st.enabled && !global && R.active)
			pills.push(pill('warn', _('Repeater shield'), _('Active')));
		if (st.enabled && !global && workMode !== 'lan_minimal' && st.layers && st.layers.lan_only && st.layers.lan_only.active)
			pills.push(pill('info', _('Pure LAN'), _('WAN cut')));
		if (this.updateCheckData && this.updateCheckData.result === 0 && this.updateCheckData.update_available)
			pills.push(pill('info', _('Update'), 'v' + this.updateCheckData.latest_version));

		var applyPreset = function(modeName) {
			return callPreset(modeName).then(function(res) {
				if (res && res.result !== 0) {
					ui.addNotification(null, E('p', [ _('Operation failed: %s').format(res.error || res.result) ]), 'danger');
					return;
				}
				window.location.reload();
			});
		};

		var actionBtns = [];
		var modeCards = null;
		if (!st.enabled) {
			modeCards = E('div', { 'class': 'ps5jb-mode-grid' }, [
				E('div', { 'class': 'ps5jb-mode-card' }, [
					E('div', {}, [
						E('div', { 'class': 'ps5jb-mode-head' }, [
							E('span', { 'class': 'ps5jb-mode-title' }, _('Online Protection + Jailbreak')),
							badge('ok', _('Main router · Recommended'))
						]),
						E('div', { 'class': 'ps5jb-mode-desc', 'style': 'margin-top:6px' },
							_('Blocks Sony updates via DNS, DoT/DoH, and L3 IPs while keeping internet working for all other LAN devices and OpenClash.'))
					]),
					E('div', {}, [
						E('button', {
							'class': 'cbi-button cbi-button-apply',
							'click': ui.createHandlerFn(this, function() { return applyPreset('online'); })
						}, _('Enable Online Protection & Jailbreak'))
					])
				]),
				E('div', { 'class': 'ps5jb-mode-card' }, [
					E('div', {}, [
						E('div', { 'class': 'ps5jb-mode-head' }, [
							E('span', { 'class': 'ps5jb-mode-title' }, _('Pure LAN Minimal Jailbreak')),
							badge('info', _('Offline / Beginner · Simplest'))
						]),
						E('div', { 'class': 'ps5jb-mode-desc', 'style': 'margin-top:6px' },
							_('Cuts PS5 WAN access directly and answers non-jailbreak DNS with instant NXDOMAIN — no L3 IP polling, faster Payload Manager launch, zero offline warnings.'))
					]),
					E('div', {}, [
						E('button', {
							'class': 'cbi-button cbi-button-action',
							'click': ui.createHandlerFn(this, function() { return applyPreset('lan_minimal'); })
						}, _('Enable Pure LAN Minimal Mode'))
					])
				])
			]);
		} else if (!jb.enabled) {
			actionBtns.push(E('button', {
				'class': 'cbi-button cbi-button-apply',
				'click': ui.createHandlerFn(this, function() {
					return callJbToggle(true).then(function() { window.location.reload(); });
				})
			}, _('Start Jailbreak Host')));
		} else {
			actionBtns.push(E('button', {
				'class': 'cbi-button cbi-button-reset',
				'click': ui.createHandlerFn(this, function() {
					return callJbToggle(false).then(function() { window.location.reload(); });
				})
			}, _('Pause Jailbreak Host')));
		}

		if (jb.http_running) {
			actionBtns.push(E('a', {
				'class': 'cbi-button cbi-button-action',
				'href': jbPreviewUrl,
				'target': '_blank',
				'rel': 'noopener'
			}, _('Open Jailbreak Page')));
		}

		if (st.enabled && !global) {
			if (workMode !== 'lan_minimal') {
				actionBtns.push(E('button', {
					'class': 'cbi-button',
					'click': ui.createHandlerFn(this, function() { return applyPreset('lan_minimal'); })
				}, _('Switch to Pure LAN Minimal')));
			} else {
				actionBtns.push(E('button', {
					'class': 'cbi-button',
					'click': ui.createHandlerFn(this, function() { return applyPreset('online'); })
				}, _('Switch to Online Protection')));
			}
		}

		if (st.enabled) {
			actionBtns.push(E('button', {
				'class': 'cbi-button',
				'click': ui.createHandlerFn(this, function() {
					return callToggle(false).then(function() { window.location.reload(); });
				})
			}, _('Turn Off All')));
		}

		if (st.enabled && !global && R.enabled) {
			actionBtns.push(E('button', {
				'class': 'cbi-button cbi-button-negative',
				'click': ui.createHandlerFn(this, function() {
					return callRepeaterBlock(false).then(function() { window.location.reload(); });
				})
			}, _('Turn Off Repeater Shield')));
		}

		if (this.updateCheckData && this.updateCheckData.result === 0 && this.updateCheckData.update_available) {
			actionBtns.push(E('button', {
				'class': 'cbi-button cbi-button-action',
				'click': function(ev) {
					ev.preventDefault();
					self.switchTab('update');
				}
			}, _('View Update')));
		}

		var cardChildren = [
			E('div', { 'class': 'ps5jb-hero-top' }, [
				E('div', { 'class': 'ps5jb-hero-title' }, [
					E('span', { 'class': 'ps5jb-dot', 'style': 'background:' + STATE_COLORS[hk] }),
					E('span', {}, headline)
				]),
				E('span', { 'class': 'ps5jb-meta' }, 'v' + st.version)
			]),
			E('div', { 'class': 'ps5jb-pills' }, pills)
		];
		if (modeCards)
			cardChildren.push(modeCards);
		if (actionBtns.length)
			cardChildren.push(E('div', { 'class': 'ps5jb-actions' }, actionBtns));

		if (st.enabled && jb.active) {
			cardChildren.push(E('div', { 'class': 'ps5jb-tip' }, [
				E('strong', {}, _('On your PS5:')), ' ',
				_('Open Settings → Guide & Tips, Health & Safety, and Other Information → User\'s Guide, accept the certificate once, then press × to jailbreak.')
			]));
		}

		var out = [ E('div', { 'class': 'ps5jb-card' }, cardChildren) ];

		/* Only show actionable warnings on the main banner; informational proxy notes live in Diagnostics. */
		(st.warnings || []).forEach(function(w) {
			if (isInfoWarning(w)) return;
			out.push(E('div', { 'class': 'alert-message warning', 'style': 'margin:6px 0' }, [ warningText(w) ]));
		});
		if (st.error) {
			out.push(E('div', { 'class': 'alert-message error', 'style': 'margin:6px 0' }, [
				E('strong', {}, _('Firewall error:')),
				E('pre', { 'style': 'white-space:pre-wrap;margin:6px 0 0' }, [ st.error ])
			]));
		}

		return E('div', {}, out);
	},

	renderOverviewLive: function(st) {
		var self = this;
		if (!st || st._error || st.version === undefined)
			return E('div', {});

		var consoles = st.consoles || [], global = st.mode === 'global', ipMode = st.mode === 'ip';
		var physicalConsoles = groupPhysicalConsoles(consoles);
		var showRepeater = uci.get('ps5block', 'main', 'show_repeater_opts') === '1';
		var payloadPort = st.payload_port || 9021;
		var pldmgrPort = st.pldmgr_port || 8084;
		var ftpPort = st.ftp_port || 2121;
		var out = [];

		/* ---- My PS5 Consoles (deduplicated per physical PS5) ---- */
		var cards = [];
		if (!physicalConsoles.length) {
			cards.push(E('div', { 'class': 'ps5jb-card', 'style': 'margin-bottom:0' }, [
				E('em', {}, _('No PS5 consoles found yet. Power on your PS5 on this network or add it from the LAN device list below.'))
			]));
		} else {
			physicalConsoles.forEach(function(c) {
				var ipVal = c.ip || '';
				var jbState = c.jb_state;

				var stateBadge;
				if (!st.enabled) stateBadge = badge('off', _('Service off'));
				else if (global) stateBadge = badge('ok', _('Managed (whole network)'));
				else if (c.active) stateBadge = badge('ok', _('Managed'));
				else if (c.manual && !c.manual_enabled) stateBadge = badge('warn', _('Excluded'));
				else stateBadge = badge('warn', _('Not managed'));

				var metaItems = [
					E('span', {}, [ _('IP:'), ' ', E('strong', {}, ipVal || '—') ])
				];
				if (c.macs.length) {
					metaItems.push(E('span', {}, [
						'MAC: ',
						E('code', {}, c.macs.map(function(m) { return m.toUpperCase(); }).join(' / '))
					]));
				}
				if (c.macs.length > 1)
					metaItems.push(badge('info', _('Dual-NIC')));
				if (showRepeater && c.via_repeater)
					metaItems.push(badge('info', _('Via repeater')));

				var probeItems = [ jbStateBadge(jbState, !!st.fast) ];
				if (jbState === 'jailbroken') {
					probeItems.push(portChip('pldmgr :' + pldmgrPort, !!c.pldmgr_open, _('Payload Manager HTTP API')));
					probeItems.push(portChip('elfldr :' + payloadPort, !!c.elfldr_open, _('ELF Payload Loader TCP port')));
					if (c.ftp_open)
						probeItems.push(portChip('FTP :' + ftpPort, true, _('PS5 FTP server')));
				} else if (jbState === 'not_jailbroken') {
					probeItems.push(E('span', { 'class': 'ps5jb-meta' },
						_('Ports :%d / :%d closed — open User\'s Guide on PS5 to jailbreak').format(pldmgrPort, payloadPort)));
				} else if (jbState === 'offline' && c.arp_online) {
					probeItems.push(E('span', { 'class': 'ps5jb-meta' }, _('No ping reply (ARP cached)')));
				}

				var btns = [];
				if (!global) {
					if (c.active) {
						btns.push(E('button', {
							'class': 'cbi-button cbi-button-negative',
							'click': ui.createHandlerFn(self, 'consoleGroupAction', c.members, 'exclude', c.name)
						}, _('Pause')));
					} else {
						btns.push(E('button', {
							'class': 'cbi-button cbi-button-positive',
							'click': ui.createHandlerFn(self, 'consoleGroupAction', c.members, 'include', c.name)
						}, _('Enable')));
					}
					if (c.manual) {
						btns.push(E('button', {
							'class': 'cbi-button',
							'click': ui.createHandlerFn(self, 'consoleGroupAction', c.members, 'remove', c.name)
						}, _('Remove')));
					}
				}
				if (ipVal && c.pldmgr_open) {
					btns.push(E('a', {
						'class': 'cbi-button cbi-button-apply',
						'href': 'http://' + ipVal + ':' + pldmgrPort + '/',
						'target': '_blank',
						'rel': 'noopener'
					}, _('Open Payload Manager')));
				}
				if (ipVal) {
					btns.push(E('button', {
						'class': 'cbi-button cbi-button-action',
						'click': ui.createHandlerFn(self, 'sendPayload', ipVal, c.name, payloadPort)
					}, _('Send Payload')));
				}

				cards.push(E('div', { 'class': 'ps5jb-console-card' }, [
					E('div', { 'class': 'ps5jb-console-head' }, [
						E('span', { 'class': 'ps5jb-console-name' }, c.name),
						stateBadge
					]),
					E('div', { 'class': 'ps5jb-console-meta' }, metaItems),
					E('div', { 'class': 'ps5jb-probe-row' }, probeItems),
					E('div', { 'class': 'ps5jb-console-btns' }, btns)
				]));
			});
		}

		var titleNodes = [ E('h3', { 'style': 'margin:0' }, _('My PS5 Consoles')) ];
		if (st.probed_at)
			titleNodes.push(E('span', { 'class': 'ps5jb-meta' }, _('Checked %s').format(fmtClock(st.probed_at))));

		out.push(
			E('div', { 'class': 'ps5jb-section-head' }, [
				E('div', { 'class': 'ps5jb-section-title' }, titleNodes),
				E('button', {
					'class': 'cbi-button cbi-button-action',
					'click': ui.createHandlerFn(self, function() { return self.updateStatus(true); })
				}, _('Refresh Status'))
			]),
			E('div', { 'class': 'ps5jb-grid' }, cards)
		);

		/* Keep Overview uncluttered: full IPv6 Anti-Leak Self-Check lives in Status & Diagnostics; only surface an alert here on leak risk. */
		if (st.ipv6_check && st.ipv6_check.overall === 'bad') {
			out.push(E('div', { 'class': 'alert-message error', 'style': 'margin:14px 0 0;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px' }, [
				E('span', {}, _('IPv6 anti-leak self-check detected a potential update leak or DNS port collision.')),
				E('button', {
					'class': 'cbi-button cbi-button-action',
					'click': function(ev) {
						ev.preventDefault();
						self.switchTab('status');
					}
				}, _('View Status & Diagnostics'))
			]));
		}

		/* ---- Add from LAN devices ---- */
		var candidates = (st.clients || []).filter(function(client) {
			return !consoles.some(function(c) {
				if (client.ip && client.ip !== '-' && c.ip === client.ip) return true;
				if (!client.via_repeater && client.mac && client.mac !== '-' && c.mac === client.mac) return true;
				return false;
			});
		});

		if (!global && candidates.length) {
			var rows = [
				E('tr', { 'class': 'tr table-titles' }, [
					E('th', { 'class': 'th' }, _('Device')),
					E('th', { 'class': 'th' }, _('IP address')),
					E('th', { 'class': 'th' }, _('Status')),
					E('th', { 'class': 'th' }, '')
				])
			];
			candidates.forEach(function(client) {
				var label = client.hostname && client.hostname !== '*' ? client.hostname : _('Unnamed device');
				var useMac = (!ipMode && !client.via_repeater && client.mac && client.mac !== '-') ? client.mac : '';
				var useIp = (client.ip && client.ip !== '-') ? client.ip : '';
				if (!useMac && !useIp) return;
				var badges = [ client.online ? badge('ok', _('Online')) : badge('off', _('Offline')) ];
				if (showRepeater && client.via_repeater) badges.push(' ', badge('info', _('Via repeater')));
				rows.push(E('tr', { 'class': 'tr' }, [
					E('td', { 'class': 'td' }, [ label ]),
					E('td', { 'class': 'td' }, [ useIp || '—' ]),
					E('td', { 'class': 'td' }, badges),
					E('td', { 'class': 'td' }, E('button', {
						'class': 'cbi-button cbi-button-positive',
						'click': ui.createHandlerFn(self, 'consoleAction', useMac, useIp, 'include', client.hostname !== '*' ? client.hostname : 'PS5')
					}, _('Add PS5')))
				]));
			});
			out.push(E('details', { 'class': 'ps5jb-card', 'style': 'margin-top:14px' }, [
				E('summary', { 'style': 'cursor:pointer;font-weight:600' }, _('Add PS5 from connected LAN devices (%d)').format(candidates.length)),
				E('div', { 'class': 'ps5jb-table-wrap', 'style': 'margin-top:10px' }, [
					E('table', { 'class': 'table' }, rows)
				])
			]));
		}

		/* ---- Concise 3-step guide ---- */
		out.push(E('div', { 'class': 'ps5jb-card', 'style': 'margin-top:14px' }, [
			E('strong', {}, _('Quick Guide')),
			E('ol', { 'class': 'ps5jb-steps' }, [
				E('li', {}, _('Confirm your PS5 appears above with status "Managed".')),
				E('li', {}, _('On the PS5, set network DNS to Automatic (or this router\'s IP) and turn off automatic system/game downloads.')),
				E('li', {}, _('Open Settings → Guide & Tips, Health & Safety, and Other Information → User\'s Guide, accept the certificate once, and press × to jailbreak.'))
			])
		]));

		return E('div', {}, out);
	},

	renderPayloadLive: function(st) {
		var self = this;
		if (!st || st._error || st.version === undefined)
			return E('div', {});

		var consoles = groupPhysicalConsoles(st.consoles || []).filter(function(c) { return !!c.ip; });
		var port = st.payload_port || 9021;
		var pldmgrPort = st.pldmgr_port || 8084;
		var ftpPort = st.ftp_port || 2121;

		if (!this.payloadTarget && consoles.length)
			this.payloadTarget = consoles[0].ip;

		function buildTargetProbeNodes(targetIp) {
			if (!targetIp || targetIp === '__custom__') return [];
			var found = null;
			for (var i = 0; i < consoles.length; i++) {
				if (consoles[i].ip === targetIp) { found = consoles[i]; break; }
			}
			if (!found) return [];
			var js = found.jb_state;
			var nodes = [
				jbStateBadge(js, !!st.fast),
				portChip('pldmgr :' + pldmgrPort, !!found.pldmgr_open, _('Payload Manager HTTP API')),
				portChip('elfldr :' + port, !!found.elfldr_open, _('ELF Payload Loader TCP port'))
			];
			if (found.ftp_open)
				nodes.push(portChip('FTP :' + ftpPort, true, _('PS5 FTP server')));
			if (found.pldmgr_open) {
				nodes.push(E('a', {
					'class': 'cbi-button cbi-button-action',
					'style': 'padding:2px 8px;font-size:.86em',
					'href': 'http://' + found.ip + ':' + pldmgrPort + '/',
					'target': '_blank',
					'rel': 'noopener'
				}, _('Open Payload Manager')));
			}
			return nodes;
		}

		var selectEl = E('select', {
			'class': 'cbi-input-select',
			'change': function(ev) {
				self.payloadTarget = ev.target.value;
				var ipInput = document.getElementById('ps5jb-custom-ip');
				if (ipInput) ipInput.style.display = (self.payloadTarget === '__custom__') ? '' : 'none';
				var probeWrap = document.getElementById('ps5jb-target-probe');
				if (probeWrap) {
					var nodes = buildTargetProbeNodes(self.payloadTarget);
					dom.content(probeWrap, nodes);
					probeWrap.style.display = nodes.length ? '' : 'none';
				}
			}
		});

		consoles.forEach(function(c) {
			var js = c.jb_state;
			var suffix = js === 'jailbroken' ? (' · ' + _('Jailbroken'))
				: (js === 'not_jailbroken' ? (' · ' + _('Not jailbroken')) : (' · ' + _('Offline')));
			var opt = E('option', { 'value': c.ip }, '%s (%s%s)'.format(
				c.name, c.ip, suffix
			));
			if (self.payloadTarget === c.ip) opt.selected = true;
			selectEl.appendChild(opt);
		});

		var customOpt = E('option', { 'value': '__custom__' }, _('Enter IP address manually...'));
		if (!consoles.length || self.payloadTarget === '__custom__') {
			self.payloadTarget = '__custom__';
			customOpt.selected = true;
		}
		selectEl.appendChild(customOpt);

		var customInput = E('input', {
			'id': 'ps5jb-custom-ip',
			'type': 'text',
			'class': 'cbi-input-text',
			'placeholder': '192.168.1.50',
			'value': self.customIp || '',
			'style': self.payloadTarget === '__custom__' ? '' : 'display:none',
			'input': function(ev) { self.customIp = ev.target.value.trim(); }
		});

		function getTarget() {
			if (self.payloadTarget === '__custom__') {
				var el = document.getElementById('ps5jb-custom-ip');
				return el ? el.value.trim() : (self.customIp || '');
			}
			return self.payloadTarget;
		}

		function getLabel(ip) {
			for (var i = 0; i < consoles.length; i++) {
				if (consoles[i].ip === ip) return consoles[i].name + ' (' + ip + ')';
			}
			return ip;
		}

		var jb = st.jb_host || {};
		var jbLanIp = jb.lan_ip || window.location.hostname || '192.168.1.1';
		var jbHttpPort = jb.http_port || 18080;
		var injectUrl = 'http://' + jbLanIp + ':' + jbHttpPort + '/inject.html';
		var payloadDir = jb.payload_dir || '/etc/ps5block/payloads';
		var delayMs = (jb.payload_delay_ms !== undefined) ? Number(jb.payload_delay_ms) : 20000;
		var delaySec = (delayMs / 1000).toFixed(1);
		var routerPayloads = jb.autoload_payloads || [];
		var routerModeOn = jb.payload_mode === 'router_dir';

		var uploadNameInput = E('input', {
			'id': 'ps5jb-router-upload-name',
			'type': 'text',
			'class': 'cbi-input-text',
			'placeholder': _('e.g. 10-kstuff.elf'),
			'value': self.routerUploadName || '',
			'input': function(ev) { self.routerUploadName = ev.target.value; }
		});

		var libTable = E('table', { 'class': 'table' }, [
			E('tr', { 'class': 'tr table-titles' }, [
				E('th', { 'class': 'th', 'style': 'width:6%' }, '#'),
				E('th', { 'class': 'th' }, _('Filename')),
				E('th', { 'class': 'th', 'style': 'width:14%' }, _('Size')),
				E('th', { 'class': 'th', 'style': 'width:24%' }, _('Served')),
				E('th', { 'class': 'th', 'style': 'width:22%' }, _('Actions'))
			])
		]);

		if (!routerPayloads.length) {
			libTable.appendChild(E('tr', { 'class': 'tr placeholder' }, E('td', { 'class': 'td', 'colspan': 5 },
				E('em', {}, _('No .elf or .bin files in this folder yet. Upload files above or copy them via SCP.')))));
		} else {
			routerPayloads.forEach(function(item, idx) {
				var servedLabel = item.served
					? _('%d time(s) · %s').format(item.served, fmtTime(item.last_served))
					: _('Not served yet');
				libTable.appendChild(E('tr', { 'class': 'tr' }, [
					E('td', { 'class': 'td' }, String(idx + 1)),
					E('td', { 'class': 'td' }, E('code', {}, item.name)),
					E('td', { 'class': 'td' }, fmtBytes(item.size)),
					E('td', { 'class': 'td' }, servedLabel),
					E('td', { 'class': 'td' }, E('div', { 'class': 'ps5jb-console-btns' }, [
						E('button', {
							'class': 'cbi-button cbi-button-action',
							'click': ui.createHandlerFn(self, function() {
								var ip = getTarget();
								return self.sendRouterPayload(ip, getLabel(ip), item.name, port);
							})
						}, _('Push to PS5')),
						E('button', {
							'class': 'cbi-button cbi-button-negative',
							'click': ui.createHandlerFn(self, 'deleteRouterPayload', item.name)
						}, _('Delete'))
					]))
				]));
			});
		}

		var libActions = [
			E('button', {
				'class': 'cbi-button cbi-button-apply',
				'click': ui.createHandlerFn(self, function() {
					var el = document.getElementById('ps5jb-router-upload-name');
					return self.saveRouterPayload(el ? el.value : self.routerUploadName);
				})
			}, _('Upload to Router Folder'))
		];
		if (jb.http_running) {
			libActions.push(E('a', {
				'class': 'cbi-button cbi-button-action',
				'href': injectUrl,
				'target': '_blank',
				'rel': 'noopener'
			}, _('Open Inject Page')));
		}
		if (!routerModeOn) {
			libActions.push(E('button', {
				'class': 'cbi-button',
				'click': function(ev) {
					ev.preventDefault();
					self.switchTab('settings');
				}
			}, _('Enable in Settings')));
		}

		return E('div', {}, [
			E('div', { 'class': 'ps5jb-card' }, [
				E('h3', { 'style': 'margin-top:0' }, _('Send Payload to PS5')),
				E('p', { 'style': 'opacity:.85;margin-top:4px' },
					_('Upload an .elf or .bin payload from your phone or computer and push it directly to your PS5 over port %d. Temporary files are removed from the router right after sending.').format(port)),
				E('div', { 'class': 'ps5jb-field-row' }, [
					E('label', {}, E('strong', {}, _('Target PS5'))),
					selectEl,
					customInput,
					E('span', { 'class': 'ps5jb-meta' }, _('Port: %d').format(port))
				]),
				(function() {
					var initialProbe = buildTargetProbeNodes(self.payloadTarget);
					return E('div', {
						'id': 'ps5jb-target-probe',
						'class': 'ps5jb-probe-inline',
						'style': initialProbe.length ? '' : 'display:none'
					}, initialProbe);
				})(),
				E('div', { 'class': 'ps5jb-actions' }, [
					E('button', {
						'class': 'cbi-button cbi-button-apply',
						'click': ui.createHandlerFn(this, function() {
							var ip = getTarget();
							return self.sendPayload(ip, getLabel(ip), port);
						})
					}, _('Upload & Send Payload')),
					E('button', {
						'class': 'cbi-button cbi-button-action',
						'click': ui.createHandlerFn(this, function() {
							return self.checkPort(getTarget());
						})
					}, _('Check Port'))
				])
			]),
			E('div', { 'class': 'ps5jb-card' }, [
				E('div', { 'class': 'ps5jb-hero-top' }, [
					E('h3', { 'style': 'margin:0' }, _('Router Autoload Payload Folder')),
					routerModeOn ? badge('ok', _('Router folder active')) : badge('off', _('Standby (using PS5 loader)'))
				]),
				E('p', { 'style': 'opacity:.85;margin-top:8px' },
					_('Files here are served in natural filename order (for example 10-kstuff.elf, 20-ps5upload.elf) over HTTP right after jailbreak, with a %ss cooldown after each confirmed download. Updates take effect immediately without restarting.').format(delaySec)),
				E('div', { 'class': 'ps5jb-console-meta', 'style': 'margin-bottom:8px' }, [
					E('span', {}, [ _('Folder:'), ' ', E('code', {}, payloadDir) ]),
					E('span', {}, _('Cooldown: %ss').format(delaySec))
				]),
				E('div', { 'class': 'ps5jb-field-row' }, [
					E('label', { 'for': 'ps5jb-router-upload-name' }, E('strong', {}, _('Save as (optional)'))),
					uploadNameInput
				]),
				E('div', { 'class': 'ps5jb-actions', 'style': 'margin-bottom:12px' }, libActions),
				E('div', { 'class': 'ps5jb-table-wrap' }, [ libTable ])
			]),
			(function() {
				var ex = jb.extras || {};
				var hasZh = (ex.syslang !== undefined) ? !!ex.syslang : !!jb.zh_payload_ready;
				var hasFtp = !!ex.ftpsrv;
				var hasRpAct = !!ex.rp_activate;
				var hasRpPin = !!ex.rp_pin;
				var hasElApp = !!ex.elnino_app;
				var hasAnyExtra = hasZh || hasFtp || hasRpAct || hasRpPin || hasElApp;

				var toolBadges = [];
				if (!hasAnyExtra) {
					toolBadges.push(badge('warn', _('Core build (no bundled ELFs)')));
				} else {
					if (jb.auto_zh_hans) toolBadges.push(badge('ok', _('Auto-ZH on')));
					if (jb.auto_ftpsrv) toolBadges.push(badge('ok', _('Auto-FTP on')));
					if (!jb.auto_zh_hans && !jb.auto_ftpsrv) toolBadges.push(badge('off', _('Manual trigger')));
				}

				var toolBtns = [
					E('button', {
						'class': 'cbi-button cbi-button-apply',
						'disabled': !hasZh ? 'disabled' : null,
						'click': ui.createHandlerFn(self, function() {
							var ip = getTarget();
							return self.ensureZhHelper(ip, getLabel(ip));
						})
					}, _('Install Simplified Chinese & Autoload')),
					E('button', {
						'class': 'cbi-button cbi-button-apply',
						'disabled': !hasFtp ? 'disabled' : null,
						'click': ui.createHandlerFn(self, function() {
							var ip = getTarget();
							return self.ensureFtpHelper(ip, getLabel(ip));
						})
					}, _('Install FTP (:2121) & Autoload')),
					E('button', {
						'class': 'cbi-button cbi-button-action',
						'disabled': !hasRpAct ? 'disabled' : null,
						'click': ui.createHandlerFn(self, function() {
							var ip = getTarget();
							return self.sendExtraPayload(ip, getLabel(ip), 'rp_activate', port);
						})
					}, _('Activate Offline Remote Play (JP-Safe)')),
					E('button', {
						'class': 'cbi-button cbi-button-action',
						'disabled': !hasRpPin ? 'disabled' : null,
						'click': ui.createHandlerFn(self, function() {
							var ip = getTarget();
							return self.sendExtraPayload(ip, getLabel(ip), 'rp_pin', port);
						})
					}, _('Show Remote Play Pairing PIN')),
					E('button', {
						'class': 'cbi-button cbi-button-action',
						'disabled': !hasElApp ? 'disabled' : null,
						'click': ui.createHandlerFn(self, function() {
							var ip = getTarget();
							return self.sendExtraPayload(ip, getLabel(ip), 'elnino_app', port);
						})
					}, _('Install 14.xx Offline Media App'))
				];

				if (hasAnyExtra && (!jb.auto_zh_hans || !jb.auto_ftpsrv)) {
					toolBtns.push(E('button', {
						'class': 'cbi-button',
						'click': function(ev) {
							ev.preventDefault();
							self.switchTab('settings');
						}
					}, _('Auto-Install Settings')));
				}

				return E('div', { 'class': 'ps5jb-card' }, [
					E('div', { 'class': 'ps5jb-hero-top' }, [
						E('h3', { 'style': 'margin:0' }, _('Japan Region-Locked PS5 & Starter Toolbox')),
						E('div', { 'class': 'ps5jb-console-btns', 'style': 'margin-top:0' }, toolBadges)
					]),
					E('p', { 'style': 'opacity:.85;margin-top:8px' },
						_('One-click open-source tools for Japan region-locked PS5 and fresh setups. Language & FTP install via Payload Manager (:8084); Remote Play & Media app push via loader port %d.').format(port)),
					!hasAnyExtra ? E('p', { 'style': 'opacity:.85;margin-top:4px' },
						_('You are running the blob-free core package. Install the standard package or upload payloads manually above.')) : '',
					E('div', { 'class': 'ps5jb-actions' }, toolBtns)
				]);
			})()
		]);
	},

	renderStatusLive: function(st) {
		var self = this;
		if (!st || st._error || st.version === undefined)
			return E('div', {});

		var L = st.layers || {}, R = st.repeater_shield || {}, jb = st.jb_host || {}, I = st.integrations || {};
		var dnsL = L.dns || {}, lanOnlyL = L.lan_only || {};
		var oc = I.openclash || {}, ssr = I.ssrplus || {}, ecm = I.qca_ecm || {};
		var global = st.mode === 'global';
		var showProxyDiag = uci.get('ps5block', 'main', 'show_proxy_diag') === '1';
		var showRepeater = uci.get('ps5block', 'main', 'show_repeater_opts') === '1';
		var out = [];

		/* Informational proxy notes are only shown when proxy diagnostics are enabled */
		if (showProxyDiag) {
			(st.warnings || []).forEach(function(w) {
				if (!isInfoWarning(w)) return;
				out.push(E('div', { 'class': 'alert-message info', 'style': 'margin:0 0 10px' }, [ warningText(w) ]));
			});
		}

		/* ---- 0. Runtime Status Architecture Summary & Maintenance Toolbar ---- */
		var jbLanIp = jb.lan_ip || window.location.hostname || '192.168.1.1';
		var jbHttpPort = jb.http_port || 18080;
		var jbHttpsPort = jb.https_port || 18443;
		var jbDnsPort = dnsL.sinkhole_port || jb.dns_port || 5553;
		var v6GuardPort = dnsL.v6_guard_port || 5554;
		var upstreamTarget = dnsL.upstream_target || ('127.0.0.1#' + (dnsL.main_port || 53));
		var jbPreviewUrl = 'http://' + jbLanIp + ':' + jbHttpPort + '/';
		var jbDomains = (jb.domains && jb.domains.length)
			? jb.domains
			: [ 'manuals.playstation.net', 'support.playstation.com', 'www.playstation.com', 'relapse.home.arpa', 'ena.net.playstation.net' ];

		var archPills = [
			pill(st.applied ? 'ok' : 'bad', _('Kernel hook'), st.applied ? '-170 / -160' : _('Not loaded')),
			pill(dnsL.sinkhole_running ? 'ok' : (st.enabled ? 'warn' : 'off'), _('PS5 DNS :%d').format(jbDnsPort), dnsL.sinkhole_running ? _('Dual-stack') : _('stopped')),
			pill(dnsL.main_dns_clean ? 'ok' : 'warn', _('Main dnsmasq'), dnsL.main_dns_clean ? _('Zero-pollution') : _('Legacy entries'))
		];
		if (st.mode === 'ip') {
			archPills.push(pill(dnsL.v6_guard_running ? 'ok' : (st.enabled ? 'warn' : 'off'),
				_('IPv6 guard :%d').format(v6GuardPort), dnsL.v6_guard_running ? _('Update-only') : _('stopped')));
		}
		archPills.push(pill('info', _('Upstream DNS'), upstreamTarget));
		if (st.enabled && !global && lanOnlyL.active)
			archPills.push(pill('info', _('Pure LAN'), _('WAN cut')));

		var diagActions = [
			E('button', {
				'class': 'cbi-button cbi-button-apply',
				'click': ui.createHandlerFn(this, function() {
					return self.openDiagReport();
				})
			}, _('Export Sanitized Diagnostics')),
			E('button', {
				'class': 'cbi-button cbi-button-action',
				'click': ui.createHandlerFn(this, function() {
					return callApply().then(function() {
						ui.addNotification(null, E('p', _('Rules re-applied.')), 'info');
						return self.updateStatus(true);
					});
				})
			}, _('Re-apply rules')),
			E('button', {
				'class': 'cbi-button',
				'click': ui.createHandlerFn(this, function() {
					return callRefresh().then(function() {
						ui.addNotification(null, E('p', _('Refreshing update server IP list in background.')), 'info');
					});
				})
			}, _('Refresh update IP list')),
			E('button', {
				'class': 'cbi-button',
				'click': ui.createHandlerFn(this, function() {
					return callJbRegenCert().then(function(res) {
						if (res && res.result !== 0)
							ui.addNotification(null, E('p', _('Certificate regeneration failed: %s').format(res.error || res.result)), 'danger');
						else
							ui.addNotification(null, E('p', _('Self-signed TLS certificate regenerated.')), 'info');
						return self.updateStatus(true);
					});
				})
			}, _('Regenerate TLS cert'))
		];
		if (st.enabled && !global) {
			diagActions.push(E('button', {
				'class': 'cbi-button ' + (lanOnlyL.enabled ? 'cbi-button-reset' : ''),
				'click': ui.createHandlerFn(this, function() {
					var next = !lanOnlyL.enabled;
					return callLanOnly(next).then(function() {
						ui.addNotification(null, E('p', next ? _('Pure LAN mode enabled: PS5 WAN traffic cut.') : _('Pure LAN mode disabled: PS5 WAN access restored.')), 'info');
						return self.updateStatus(true);
					});
				})
			}, lanOnlyL.enabled ? _('Disable Pure LAN Mode') : _('Enable Pure LAN Mode')));
		}
		if (st.enabled && !global && (showRepeater || R.enabled)) {
			diagActions.push(E('button', {
				'class': 'cbi-button ' + (R.enabled ? 'cbi-button-negative' : ''),
				'click': ui.createHandlerFn(this, function() {
					var next = !R.enabled;
					return callRepeaterBlock(next).then(function() { window.location.reload(); });
				})
			}, R.enabled ? _('Turn Off Repeater Shield') : _('Shield Repeater Devices')));
		}
		if (ecm.running) {
			diagActions.push(E('button', {
				'class': 'cbi-button',
				'click': ui.createHandlerFn(this, function() {
					return callFlushOffload().then(function() {
						ui.addNotification(null, E('p', _('QCA ECM hardware-offloaded connections flushed.')), 'info');
						return self.updateStatus(true);
					});
				})
			}, _('Flush hardware offload')));
		}

		out.push(E('div', { 'class': 'ps5jb-card' }, [
			E('div', { 'class': 'ps5jb-diag-toolbar' }, [
				E('div', {}, [
					E('strong', { 'style': 'font-size:1.05em' }, _('Diagnostics & Operations')),
					E('div', { 'class': 'ps5jb-pills', 'style': 'margin-top:8px' }, archPills)
				])
			]),
			E('div', { 'class': 'ps5jb-actions', 'style': 'margin-top:12px' }, diagActions)
		]));

		/* ---- 1. IPv6 Anti-Leak Self-Check (4 pure-local live checks) ---- */
		if (st.ipv6_check) {
			var v6 = st.ipv6_check;
			var v6OverallBadge = v6.overall === 'ok' ? badge('ok', _('Protected'))
				: (v6.overall === 'checking' ? badge('info', _('Checking…'))
				: (v6.overall === 'ipv4_only' ? badge('info', _('IPv4 only'))
				: (v6.overall === 'bad' ? badge('bad', _('Leak risk'))
				: (v6.overall === 'warn' ? badge('warn', _('Needs attention')) : badge('off', _('Off'))))));

			var aaaaBadge = v6.aaaa_test === 'blocked' ? badge('ok', _('NXDOMAIN'))
				: (v6.aaaa_test === 'resolves' ? badge('bad', _('Resolves AAAA!'))
				: (v6.aaaa_test === 'nodata' ? badge('bad', _('Not NXDOMAIN!'))
				: (v6.aaaa_test === 'error' ? badge('warn', _('Test failed'))
				: (st.fast ? badge('info', _('Checking…')) : badge('off', _('Skipped'))))));

			var v6RuleLabels = {
				redirect_lan: _('LAN IPv6 → :5554 update-only guard (zero non-PS5 impact)'),
				local_lan: _('LAN local IPv6 → :5554 update-only guard'),
				strict_lan: _('LAN strict drop (dns_strict_v6_lan) + local :5554'),
				redirect: _('Console IPv6 → :5553 isolated sinkhole'),
				local: _('Console local IPv6 → :5553 isolated sinkhole'),
				strict: _('Console strict drop (dns_strict_v6) + local :5553'),
				none: _('Not configured')
			};
			var v6RuleLabel = v6RuleLabels[v6.dns_v6_rule] || v6RuleLabels.none;
			var isStrictV6 = v6.dns_v6_rule === 'strict_lan' || v6.dns_v6_rule === 'strict';
			var isRedirV6 = v6.dns_v6_rule === 'redirect_lan' || v6.dns_v6_rule === 'redirect';
			var v6DnsBadge = !st.enabled ? badge('off', _('Off'))
				: (v6.dns_v6_active ? badge('ok', isStrictV6 ? _('Strict drop') : _('Redirect active')) : badge('warn', _('Not loaded')));
			var v6DnsDetail = isRedirV6
				? _('%s · Hits: %d · Leaked dropped: %d').format(v6RuleLabel, v6.dns_v6_packets || 0, v6.dns_v6_leaked_dropped || 0)
				: _('%s · Hits: %d').format(v6RuleLabel, v6.dns_v6_packets || 0);

			var ocPortCollision = !!(v6.oc_running && (!v6.oc_v6_hijack_ok || !v6.oc_v4_hijack_ok));
			var isLanMinimal = !!(lanOnlyL.active && !(L.l3 && L.l3.enabled));
			var v6L3Badge = ocPortCollision ? badge('bad', _('Port :5553 collision!'))
				: (!st.enabled ? badge('off', _('Off'))
				: (isLanMinimal ? badge('ok', _('Pure LAN WAN cut'))
				: (v6.l3_v6_active ? badge('ok', _('Active'))
				: (v6.l3_v6_rule_loaded ? badge('warn', _('Waiting IPs')) : badge('warn', _('Not loaded'))))));
			var l3RuleName = v6.l3_v6_scope === 'lan' ? 'l3_v6_lan' : 'l3_v6';
			var v6L3Header = isLanMinimal
				? [ E('span', {}, _('Pure LAN minimal mode cuts PS5 WAN egress directly; external L3 IP polling is skipped.')) ]
				: [ E('span', {}, _('Rule: %s · @upd6: %d · Dropped: %d').format(l3RuleName, v6.l3_v6_count || 0, v6.l3_v6_packets || 0)) ];
			if (!isLanMinimal && v6.l3_v6_pure_updates)
				v6L3Header.push(' ', badge('ok', _('Update-only CDN')));
			var v6L3Lines = [ E('div', {}, v6L3Header) ];
			if (v6.oc_running) {
				if (!v6.oc_v4_hijack_ok) {
					v6L3Lines.push(E('div', { 'style': 'margin-top:3px' }, [
						badge('bad', _('OpenClash IPv4 hijack → :%s (Collision!)').format(v6.oc_v4_hijack_port || '5553'))
					]));
				}
				if (!v6.oc_v6_hijack_ok) {
					v6L3Lines.push(E('div', { 'style': 'margin-top:3px' }, [
						badge('bad', _('OpenClash IPv6 hijack → :%s (Collision!)').format(v6.oc_v6_hijack_port || '5553'))
					]));
				} else if (v6.oc_v6_hijack) {
					v6L3Lines.push(E('div', { 'class': 'ps5jb-subline' },
						_('OpenClash IPv6 hijack target: :%s (not :5553, OK)').format(v6.oc_v6_hijack_port || '53')));
				} else {
					v6L3Lines.push(E('div', { 'class': 'ps5jb-subline' },
						_('OpenClash IPv6 hijack: none (OK)')));
				}
			} else {
				v6L3Lines.push(E('div', { 'class': 'ps5jb-subline' },
					_('OpenClash not running (no DNS hijack conflict)')));
			}

			var v6SinkIp = v6.sinkhole_ip || '127.0.0.1';
			var v6SinkPort = v6.sinkhole_port || v6.main_dns_port || 53;
			var v6AaaaDetail = [
				E('div', {}, _('Local probe %s:%d · %s').format(v6SinkIp, v6SinkPort, 'dus01.ps5.update.playstation.net'))
			];
			if (v6.main_dns_clean) {
				v6AaaaDetail.push(E('div', { 'class': 'ps5jb-badge-row' }, [
					badge('ok', _('Main dnsmasq zero-pollution'))
				]));
			}

			var v6Table = E('table', { 'class': 'table ps5jb-diag-table' }, [
				statusRow(
					_('1. LAN IPv6 dual-stack'),
					v6.lan_dual_stack ? badge('info', _('Dual-stack on')) : badge('off', _('IPv4 only')),
					[ E('div', {}, _('RA: %s · DHCPv6: %s').format(v6.lan_ra || 'disabled', v6.lan_dhcpv6 || 'disabled')) ]
				),
				statusRow(
					_('2. Isolated DNS AAAA block'),
					aaaaBadge,
					v6AaaaDetail
				),
				statusRow(
					_('3. LAN IPv6 :53 guard'),
					v6DnsBadge,
					[ E('div', {}, v6DnsDetail) ]
				),
				statusRow(
					_('4. IPv6 L3 shield & OpenClash port'),
					v6L3Badge,
					v6L3Lines
				)
			]);

			out.push(E('div', { 'class': 'ps5jb-card' }, [
				E('div', { 'class': 'ps5jb-diag-head' }, [
					E('h3', {}, _('IPv6 Anti-Leak Self-Check')),
					v6OverallBadge
				]),
				E('div', { 'class': 'ps5jb-table-wrap' }, [ v6Table ])
			]));
		}

		/* ---- 2. Jailbreak Host & Isolated Dual-Stack DNS Engine ---- */
		var dnsEngineBadges = [
			badge(dnsL.sinkhole_running ? 'ok' : (st.enabled ? 'warn' : 'off'), _(':%d PS5 dual-stack').format(jbDnsPort))
		];
		if (lanOnlyL.active)
			dnsEngineBadges.push(badge('info', _('Pure LAN instant NXDOMAIN')));
		if (st.mode === 'ip')
			dnsEngineBadges.push(badge(dnsL.v6_guard_running ? 'ok' : (st.enabled ? 'warn' : 'off'), _(':%d IPv6 update-only').format(v6GuardPort)));
		dnsEngineBadges.push(badge(dnsL.main_dns_clean ? 'ok' : 'warn', dnsL.main_dns_clean ? _('Main dnsmasq zero-pollution') : _('Main dnsmasq has legacy entries')));

		var domainChips = jbDomains.map(function(domName) {
			return E('span', { 'class': 'ps5jb-chip' }, domName);
		});

		var jbTable = E('table', { 'class': 'table ps5jb-diag-table' }, [
			statusRow(_('Services & entry mode'), !jb.enabled ? badge('off', _('Off')) : (jb.active ? badge('ok', _('Active')) : badge('bad', _('Not loaded'))), [
				E('div', {}, _('Mode: %s · LAN IP: %s').format(jbModeLabel(jb.mode), jbLanIp)),
				E('div', { 'class': 'ps5jb-subline' },
					_('HTTP :%d (%s) · HTTPS :%d (%s) · PS5 DNS :%d (%s)').format(
						jbHttpPort, jb.http_running ? _('running') : _('stopped'),
						jbHttpsPort, jb.https_running ? _('running') : _('stopped'),
						jbDnsPort, jb.dns_running ? _('running') : _('stopped')
					))
			]),
			statusRow(_('Isolated DNS engine'), dnsL.sinkhole_running ? badge('ok', _('Active')) : badge(st.enabled ? 'warn' : 'off', _('Stopped')), [
				E('div', {}, [
					_('Zero-cache dual-stack sinkhole · Upstream:'), ' ',
					E('code', { 'class': 'ps5jb-code-wrap' }, upstreamTarget)
				]),
				E('div', { 'class': 'ps5jb-badge-row' }, dnsEngineBadges)
			]),
			statusRow(_('Static assets'), jb.root_ready ? badge('ok', _('Ready')) : badge('bad', _('Missing')), [
				E('div', {}, E('code', { 'class': 'ps5jb-code-wrap' }, jb.root || '/usr/share/ps5block/jb-host/www'))
			]),
			statusRow(
				_('Post-jailbreak autoload'),
				jb.payload_mode === 'router_dir'
					? ((jb.payload_count || 0) > 0 ? badge('ok', _('Router folder')) : badge('warn', _('Folder empty')))
					: badge('info', _('Built-in loader')),
				[
					E('div', {}, _('Mode: %s · Files: %d · Cooldown: %d ms').format(
						jbPayloadModeLabel(jb.payload_mode),
						jb.payload_count || 0,
						jb.payload_delay_ms !== undefined ? jb.payload_delay_ms : 20000
					)),
					E('div', { 'class': 'ps5jb-subline' }, [
						_('Payload folder:'), ' ', E('code', { 'class': 'ps5jb-code-wrap' }, jb.payload_dir || '/etc/ps5block/payloads')
					])
				]
			),
			statusRow(_('Self-signed TLS'), jb.cert_valid ? badge('ok', _('Valid')) : badge(jb.enabled ? 'warn' : 'off', _('Not generated')), [
				E('div', {}, [
					E('code', { 'class': 'ps5jb-code-wrap' }, jb.cert_file || '/etc/ps5block/jb-host.crt'),
					jb.cert_tool ? (' · ' + _('Tool: %s').format(certToolLabel(jb.cert_tool))) : '',
					jb.cert_expiry ? (' · ' + _('Expires: %s').format(jb.cert_expiry)) : ''
				]),
				jb.error ? E('div', { 'class': 'alert-message error', 'style': 'margin:6px 0 0;padding:6px 10px' }, [ jb.error ]) : '',
				E('div', { 'class': 'ps5jb-subline' },
					_('HTTPS :%d redirects to %s over HTTP so PS5 WebKit and elfldr load payloads without TLS errors.').format(jbHttpsPort, jbPreviewUrl))
			]),
			statusRow(_('Transparent redirect'), (st.enabled && jb.enabled && jb.active) ? badge('ok', _('Active')) : badge('off', _('Off')), [
				E('div', {}, _('Hits: HTTP :80→:%d (%d) · HTTPS :443→:%d (%d)').format(
					jbHttpPort, jb.http_packets || 0, jbHttpsPort, jb.https_packets || 0)),
				E('div', { 'class': 'ps5jb-subline' }, _('PS5-only hijacked domains (%d):').format(jbDomains.length)),
				E('div', { 'class': 'ps5jb-domain-list' }, domainChips)
			])
		]);

		out.push(E('div', { 'class': 'ps5jb-card' }, [
			E('div', { 'class': 'ps5jb-diag-head' }, [
				E('h3', {}, _('Jailbreak Host & Isolated DNS Service')),
				jb.active ? badge('ok', _('Ready')) : badge(jb.enabled ? 'warn' : 'off', jb.enabled ? _('Check needed') : _('Off'))
			]),
			E('div', { 'class': 'ps5jb-table-wrap' }, [ jbTable ])
		]));

		/* ---- 3. Three-Layer Orthogonal Update Protection ---- */
		var dnsTest = { blocked: badge('ok', _('System update blocked')), resolves: badge('bad', _('System update resolves!')), error: badge('warn', _('Test failed')), skipped: st.fast ? badge('info', _('Checking…')) : '' }[dnsL.test] || '';
		var aaaaTest = { blocked: badge('ok', _('AAAA NXDOMAIN')), resolves: badge('bad', _('Resolves AAAA!')), nodata: badge('bad', _('Not NXDOMAIN!')), error: badge('warn', _('Test failed')), skipped: '' }[dnsL.aaaa_test] || '';
		var gameTest = { blocked: badge('ok', _('Game update blocked')), resolves: badge('bad', _('Game update resolves!')), error: badge('warn', _('Test failed')), skipped: '' }[dnsL.game_test] || '';
		var dnsDetails = [];
		if (dnsL.probe_target)
			dnsDetails.push(E('div', {}, _('Live probe: %s · Zero main dnsmasq pollution').format(dnsL.probe_target)));
		var dnsBadgeLine = [];
		if (dnsTest) dnsBadgeLine.push(dnsTest);
		if (aaaaTest) dnsBadgeLine.push(aaaaTest);
		if (gameTest) dnsBadgeLine.push(gameTest);
		if (dnsBadgeLine.length)
			dnsDetails.push(E('div', { 'class': 'ps5jb-badge-row' }, dnsBadgeLine));

		var fdServer = (L.force_dns && L.force_dns.server && L.force_dns.server !== 'router')
			? L.force_dns.server
			: _('isolated sinkhole (:%d / :%d)').format(jbDnsPort, v6GuardPort);
		var fdDetails = [
			_('Target: %s · Redirected: %d · Leaked dropped: %d').format(
				fdServer, (L.force_dns || {}).packets || 0, (L.force_dns || {}).leaked_dropped || 0
			)
		];

		var l3BadgeLine = [];
		if (L.l3 && L.l3.v6_lan_shield)
			l3BadgeLine.push(badge('ok', _('LAN IPv6 shield')));
		if (L.l3 && L.l3.v6_pure_updates)
			l3BadgeLine.push(badge('ok', _('Update-only CDN')));
		var l3Details = [
			E('div', {}, _('IPs: %d IPv4, %d IPv6 · Updated: %s · Dropped: %d (v4: %d, v6: %d)').format(
				(L.l3 || {}).v4 || 0, (L.l3 || {}).v6 || 0, fmtTime((L.l3 || {}).refreshed),
				(L.l3 || {}).packets || 0, (L.l3 || {}).v4_packets || 0, (L.l3 || {}).v6_packets || 0
			)),
			l3BadgeLine.length ? E('div', { 'class': 'ps5jb-badge-row' }, l3BadgeLine) : ''
		];

		var lt = E('table', { 'class': 'table ps5jb-diag-table' }, [
			layerRow(_('1. Isolated DNS block'), _('Returns NXDOMAIN for PlayStation update and PSN domains inside :5553/:5554 without polluting main dnsmasq.'), dnsL, dnsDetails.length ? dnsDetails : null),
			layerRow(_('2. Kernel DNS redirect (-160)'), _('Captures PS5 port-53 requests ahead of OpenClash/PassWall/Nikki and steers them to the isolated sinkhole.'), L.force_dns, fdDetails),
			layerRow(_('3. Strict DNS'), _('Drops external port-53 DNS requests directly at priority -170.'), L.dns_strict, _('Dropped: %d').format((L.dns_strict || {}).packets || 0)),
			layerRow(_('4. DoT / DoQ'), _('Drops PS5-scoped encrypted DNS on port 853 (zero impact on phones/PCs).'), L.dot, _('Dropped: %d').format((L.dot || {}).packets || 0)),
			layerRow(_('5. DoH'), _('Drops PS5-scoped connections to public DoH resolvers.'), L.doh,
				_('Resolvers: %d IPv4, %d IPv6 · Dropped: %d').format((L.doh || {}).v4 || 0, (L.doh || {}).v6 || 0, (L.doh || {}).packets || 0)),
			layerRow(_('6. Update servers (L3)'), _('Drops dedicated Sony update CDN IPs outbound and sends inbound TCP RST; excludes shared Cloudflare/Akamai CDNs.'), L.l3, l3Details),
			layerRow(_('7. Pure LAN mode (cut WAN)'), _('Optional: drops PS5 WAN traffic (incl. Fake-IP) at prerouting -155 ahead of proxies while keeping router jb-host and LAN PC access open; behind a MAC-rewriting repeater, IPv4 WAN is cut and IPv6 updates remain blocked by :5554 + @upd6.'), lanOnlyL,
				_('Blocked WAN packets: %d').format(lanOnlyL.packets || 0))
		]);

		out.push(E('div', { 'class': 'ps5jb-card' }, [
			E('div', { 'class': 'ps5jb-diag-head' }, [
				E('h3', {}, _('Update Protection Layers') + ' · ' + _('Mode: %s').format(modeLabel(st.mode))),
				badge('info', _('3-layer orthogonal · zero non-PS5 impact'))
			]),
			E('div', { 'class': 'ps5jb-table-wrap' }, [ lt ])
		]));

		/* ---- 4. Optional Proxy Compatibility (OpenClash / SSR+) ---- */
		if (showProxyDiag) {
			var ocRows = [];
			if (!oc.installed) {
				ocRows.push(statusRow(_('OpenClash'), badge('off', _('Not installed')), [ E('div', {}, _('OpenClash is not installed on this router.')) ]));
			} else if (!oc.running) {
				ocRows.push(statusRow(_('OpenClash'), badge('off', _('Stopped')), [ E('div', {}, _('OpenClash is installed (%s) but not running.').format(ocModeLabel(oc.en_mode))) ]));
			} else {
				ocRows.push(statusRow(
					_('1. Core & proxy mode'),
					oc.fake_ip ? badge('warn', _('Running (Fake-IP)')) : badge('ok', _('Running')),
					[
						E('div', {}, _('Core: %s (%d MiB) · Mode: %s / %s · IPv6: %s').format(
							oc.core || 'clash', oc.rss_mb || 0, ocModeLabel(oc.en_mode),
							oc.proxy_mode || '-', oc.ipv6_enable ? ocIpv6ModeLabel(oc.ipv6_mode) : _('Disabled')
						))
					]
				));
				ocRows.push(statusRow(
					_('2. Firewall hook order'),
					st.applied ? badge('ok', _('ps5block first')) : badge('bad', _('Not loaded')),
					[
						E('div', {}, [
							hookChip('1. ps5block (-170)', !!st.applied, true), ' → ',
							hookChip('2. ps5block DNS (-160)', !!st.applied, true), ' → ',
							hookChip('3. OpenClash UDP (-150)', !!(oc.chain_udp || oc.chain_udp6), false), ' → ',
							hookChip('4. OpenClash TCP (-100)', !!(oc.chain_v4 || oc.chain_v6 || oc.dns_hijack_v4), false), ' → ',
							hookChip('5. forward (-10)', !!st.applied, true)
						])
					]
				));
				var dnsCoopBadge = oc.dns_coop === 'ok' ? badge('ok', _('Cooperating'))
					: (oc.dns_coop === 'checking' ? badge('info', _('Checking…'))
					: (oc.dns_coop === 'port_collision' ? badge('bad', _('Port :5553 collision!'))
					: (oc.dns_coop === 'bypass_risk' ? badge('bad', _('Bypass risk'))
					: (oc.dns_coop === 'disabled' ? badge('off', _('Off')) : badge('warn', _('Check needed'))))));
				var ocV4PortLabel = oc.dns_hijack_v4_port ? (':' + oc.dns_hijack_v4_port) : '-';
				var ocV6PortLabel = oc.dns_hijack_v6_port ? (':' + oc.dns_hijack_v6_port) : '-';
				ocRows.push(statusRow(
					_('3. DNS cooperation'),
					dnsCoopBadge,
					[
						E('div', {}, _('Redirect mode: %s · OpenClash DNS :%s · Hijack v4:%s (%d) / v6:%s (%d)').format(
							String(oc.enable_redirect_dns || '0'), oc.dns_port || '7874',
							ocV4PortLabel, oc.dns_hijack_v4_packets || 0,
							ocV6PortLabel, oc.dns_hijack_v6_packets || 0
						))
					]
				));
				var bypList = oc.bypassed_consoles || [], prxList = oc.proxied_consoles || [], uciOnlyList = oc.uci_only_bypass_consoles || [];
				var aclBadge = uciOnlyList.length ? badge('warn', _('Pending reload'))
					: (bypList.length && !prxList.length ? badge('ok', _('Bypassed'))
					: (prxList.length ? badge(oc.fake_ip ? 'warn' : 'info', _('Via proxy')) : badge('off', _('No consoles'))));
				ocRows.push(statusRow(
					_('4. Console ACL'),
					aclBadge,
					[
						E('div', {}, _('ACL: %s · Bypass packets TCP:%d / UDP:%d').format(
							ocAclModeLabel(oc.lan_ac_mode), oc.bypass_tcp_packets || 0, oc.bypass_udp_packets || 0
						))
					]
				));
				var v6Badge = (!oc.lan_ipv6_on && !oc.ipv6_enable) ? badge('info', _('IPv4 only'))
					: ((oc.v6_lan_shield || st.mode !== 'ip') ? badge('ok', _('Covered')) : badge('warn', _('Inactive')));
				ocRows.push(statusRow(
					_('5. IPv6 protection'),
					v6Badge,
					[ E('div', {}, _('Sony IPv6 addresses: %d · Blocked packets: %d').format((L.l3 || {}).v6 || 0, (L.l3 || {}).v6_packets || 0)) ]
				));
			}
			out.push(E('div', { 'class': 'ps5jb-card' }, [
				E('div', { 'class': 'ps5jb-diag-head' }, [
					E('h3', {}, _('Proxy Compatibility (OpenClash / SSR+)'))
				]),
				E('div', { 'class': 'ps5jb-table-wrap' }, [ E('table', { 'class': 'table ps5jb-diag-table' }, ocRows) ])
			]));
		}

		/* ---- 5. Live activity ---- */
		var activity = st.activity || [];
		var at = E('table', { 'class': 'table ps5jb-diag-table' }, [
			E('tr', { 'class': 'tr table-titles' }, [
				E('th', { 'class': 'th', 'style': 'width:10%' }, _('Protocol')),
				E('th', { 'class': 'th', 'style': 'width:18%' }, _('Console IP')),
				E('th', { 'class': 'th', 'style': 'width:28%' }, _('Destination')),
				E('th', { 'class': 'th', 'style': 'width:20%' }, _('Status')),
				E('th', { 'class': 'th', 'style': 'width:12%' }, _('Packets')),
				E('th', { 'class': 'th', 'style': 'width:12%' }, _('Traffic'))
			])
		]);
		if (!activity.length) {
			at.appendChild(E('tr', { 'class': 'tr placeholder' }, E('td', { 'class': 'td', 'colspan': 6 },
				E('em', {}, st.fast ? _('Checking…') : _('No active external connections or interception records right now.')))));
		} else {
			activity.forEach(function(a) {
				var stBadge = a.redirected ? badge('ok', _('DNS → %s').format(a.reply_src))
					: (a.blocked_ip ? badge('bad', _('Blocked L3')) : badge('off', a.state || '-'));
				at.appendChild(E('tr', { 'class': 'tr' }, [
					E('td', { 'class': 'td' }, String(a.proto || '').toUpperCase()),
					E('td', { 'class': 'td' }, a.src),
					E('td', { 'class': 'td' }, E('code', { 'class': 'ps5jb-code-wrap' }, a.dst + ':' + a.dport)),
					E('td', { 'class': 'td' }, stBadge),
					E('td', { 'class': 'td' }, String(a.packets || 0)),
					E('td', { 'class': 'td' }, fmtBytes(a.bytes))
				]));
			});
		}
		out.push(E('div', { 'class': 'ps5jb-card' }, [
			E('div', { 'class': 'ps5jb-diag-head' }, [
				E('h3', {}, _('Live Console Activity')),
				E('span', { 'class': 'ps5jb-meta' }, _('%d active record(s)').format(activity.length))
			]),
			E('div', { 'class': 'ps5jb-table-wrap' }, [ at ])
		]));

		/* ---- 6. Router components ---- */
		var compItems = [
			E('span', {}, [
				E('strong', {}, _('fw4 persistence')), ': ',
				st.persisted ? badge('ok', _('Active')) : badge('off', _('Off'))
			])
		];
		if (ecm.installed) {
			compItems.push(E('span', {}, [
				E('strong', {}, _('QCA NSS/ECM offload')), ': ',
				ecm.running ? badge('ok', _('running')) : badge('off', _('stopped'))
			]));
		}
		if (showProxyDiag && ssr.installed) {
			compItems.push(E('span', {}, [
				E('strong', {}, 'SSR Plus+'), ': ',
				ssr.running ? badge('ok', _('running')) : badge('off', _('stopped'))
			]));
		}
		out.push(E('div', { 'class': 'ps5jb-card' }, [
			E('div', { 'class': 'ps5jb-diag-head' }, [
				E('h3', {}, _('Router Components'))
			]),
			E('div', { 'class': 'ps5jb-comp-strip' }, compItems)
		]));

		return E('div', {}, out);
	},

	renderPresetCard: function(st) {
		var wm = (st && st.work_mode) || 'custom';
		var en = !!(st && st.enabled);
		var applyPreset = function(modeName) {
			return callPreset(modeName).then(function(res) {
				if (res && res.result !== 0) {
					ui.addNotification(null, E('p', [ _('Operation failed: %s').format(res.error || res.result) ]), 'danger');
					return;
				}
				window.location.reload();
			});
		};
		return E('div', { 'class': 'ps5jb-card' }, [
			E('div', { 'class': 'ps5jb-diag-head' }, [
				E('h3', {}, _('Quick Scenario Presets')),
				badge(en ? (wm === 'lan_minimal' ? 'info' : 'ok') : 'off', en ? workModeLabel(wm) : _('Off'))
			]),
			E('div', { 'class': 'ps5jb-meta' },
				_('Pick one beginner-friendly scenario below to configure all firewall and DNS options automatically. Fine-grained toggles remain available in the form below.')),
			E('div', { 'class': 'ps5jb-mode-grid' }, [
				E('div', { 'class': 'ps5jb-mode-card' + (en && wm === 'online' ? ' is-current' : '') }, [
					E('div', {}, [
						E('div', { 'class': 'ps5jb-mode-head' }, [
							E('span', { 'class': 'ps5jb-mode-title' }, _('Online Protection + Jailbreak')),
							en && wm === 'online' ? badge('ok', _('Active')) : badge('ok', _('Main router · Recommended'))
						]),
						E('div', { 'class': 'ps5jb-mode-desc', 'style': 'margin-top:6px' },
							_('Blocks Sony updates via DNS, DoT/DoH, and L3 IPs while keeping internet working for all other LAN devices and OpenClash.'))
					]),
					E('div', {}, [
						E('button', {
							'class': 'cbi-button cbi-button-apply',
							'click': ui.createHandlerFn(this, function() { return applyPreset('online'); })
						}, en && wm === 'online' ? _('Re-apply Online Protection') : _('Enable Online Protection & Jailbreak'))
					])
				]),
				E('div', { 'class': 'ps5jb-mode-card' + (en && wm === 'lan_minimal' ? ' is-current-lan' : '') }, [
					E('div', {}, [
						E('div', { 'class': 'ps5jb-mode-head' }, [
							E('span', { 'class': 'ps5jb-mode-title' }, _('Pure LAN Minimal Jailbreak')),
							en && wm === 'lan_minimal' ? badge('info', _('Active')) : badge('info', _('Offline / Beginner · Simplest'))
						]),
						E('div', { 'class': 'ps5jb-mode-desc', 'style': 'margin-top:6px' },
							_('Cuts PS5 WAN access directly and answers non-jailbreak DNS with instant NXDOMAIN — no L3 IP polling, faster Payload Manager launch, zero offline warnings.'))
					]),
					E('div', {}, [
						E('button', {
							'class': 'cbi-button cbi-button-action',
							'click': ui.createHandlerFn(this, function() { return applyPreset('lan_minimal'); })
						}, en && wm === 'lan_minimal' ? _('Re-apply Pure LAN Minimal') : _('Enable Pure LAN Minimal Mode'))
					])
				])
			])
		]);
	},

	updateStatus: function(forceRefresh) {
		var self = this;
		if (!forceRefresh && self._statusInFlight)
			return self._statusInFlight;
		var seq = (self._statusSeq || 0) + 1;
		self._statusSeq = seq;
		var p = callStatus(false, !!forceRefresh).then(function(st) {
			if (seq !== self._statusSeq) return st;
			self.lastStatus = st;
			var h = document.getElementById('ps5jb-hero');
			if (h) dom.content(h, self.renderHero(st));
			var ov = document.getElementById('ps5jb-overview-live');
			if (ov) dom.content(ov, self.renderOverviewLive(st));
			var pr = document.getElementById('ps5jb-preset-live');
			if (pr) dom.content(pr, self.renderPresetCard(st));
			var pl = document.getElementById('ps5jb-payload-live');
			var activeEl = document.activeElement;
			var editingPayload = !forceRefresh && pl && activeEl && pl.contains(activeEl) &&
				(activeEl.tagName === 'INPUT' || activeEl.tagName === 'SELECT');
			if (pl && !editingPayload) dom.content(pl, self.renderPayloadLive(st));
			var stEl = document.getElementById('ps5jb-status-live');
			if (stEl) dom.content(stEl, self.renderStatusLive(st));
			var updEl = document.getElementById('ps5jb-update-card');
			if (updEl) dom.content(updEl, self.renderUpdateCard(st));
			return st;
		});
		var cleanup = function() {
			if (self._statusInFlight === p) self._statusInFlight = null;
		};
		p.then(cleanup, cleanup);
		self._statusInFlight = p;
		return p;
	},

	render: function(data) {
		var st = data[0], self = this, m, s, o;
		this.lastStatus = st;
		this.updateAutoCheckDraft = uci.get('ps5block', 'main', 'update_auto_check') === '1';
		var mirrorInit = mirrorPresetState(uci.get('ps5block', 'main', 'update_mirror_prefix') || '');
		this.updateMirrorMode = mirrorInit.mode;
		this.updateMirrorCustom = mirrorInit.custom;

		m = new form.Map('ps5block', null, null);

		/* ---------- settings (single Map to keep all depends() native & bug-free) ---------- */
		s = m.section(form.NamedSection, 'main', 'ps5block', _('Service Configuration'));
		s.addremove = false;
		s.tab('jb_host', _('Jailbreak Host'));
		s.tab('protect', _('Update Protection'));
		s.tab('advanced', _('Advanced Settings'));

		/* 1. Jailbreak Host tab */
		o = s.taboption('jb_host', form.Flag, 'jb_host_enabled', _('Enable offline jailbreak host'),
			_('Serve ElNino (14.00–14.42) and Relapse (≤ 13.60) directly from this router when opening User\'s Guide on PS5.'));
		o.default = '0';
		o.rmempty = false;

		o = s.taboption('jb_host', form.ListValue, 'jb_host_mode', _('Firmware entry mode'),
			_('Auto-detect highlights the matching exploit for your PS5 firmware automatically, or lock the page to a single entry.'));
		o.value('auto', _('Auto-detect firmware (ElNino + Relapse)'));
		o.value('elnino', _('ElNino only (14.00–14.42)'));
		o.value('relapse', _('Relapse only (≤ 13.60)'));
		o.default = 'auto';

		o = s.taboption('jb_host', form.ListValue, 'jb_payload_mode', _('Post-jailbreak payload loading'),
			_('Built-in PS5 loader uses the console\'s own autoload/pldmgr flow. Router payload folder automatically injects .elf/.bin files stored on this router in natural filename order after jailbreak.'));
		o.value('pldmgr', _('Built-in PS5 loader (default)'));
		o.value('router_dir', _('Router payload folder (HTTP auto-inject)'));
		o.default = 'pldmgr';

		o = s.taboption('jb_host', form.Value, 'jb_payload_dir', _('Router payload folder'),
			_('Directory on router storage (or USB/SMB mount) holding .elf/.bin payloads. Changes take effect immediately without restarting services.'));
		o.placeholder = '/etc/ps5block/payloads';
		o.default = '/etc/ps5block/payloads';
		o.depends('jb_payload_mode', 'router_dir');

		o = s.taboption('jb_host', form.Value, 'jb_payload_delay_ms', _('Cooldown between payloads (ms)'),
			_('Wait time after each payload finishes downloading before sending the next one (recommended 15000–25000 ms so kstuff finishes patching without freezing the PS5).'));
		o.datatype = 'range(0,60000)';
		o.placeholder = '20000';
		o.default = '20000';
		o.depends('jb_payload_mode', 'router_dir');

		o = s.taboption('jb_host', form.Flag, 'jb_auto_zh_hans', _('Auto-install Simplified Chinese (Japan region-locked PS5)'),
			_('Optional (off by default). After jailbreak, automatically checks Payload Manager (:8084) and installs bundled ps5-syslang zh-Hans v0.3b into autoload if missing.'));
		o.default = '0';
		o.rmempty = false;

		o = s.taboption('jb_host', form.Flag, 'jb_auto_ftpsrv', _('Auto-install FTP server (ftpsrv v0.23 :2121)'),
			_('Optional (off by default). After jailbreak, automatically checks Payload Manager (:8084) and installs bundled ftpsrv v0.23 into autoload if missing.'));
		o.default = '0';
		o.rmempty = false;

		o = s.taboption('jb_host', form.Value, 'jb_host_http_port', _('HTTP port'),
			_('Local HTTP port serving jailbreak pages (avoids LuCI port 80).'));
		o.datatype = 'range(1024,65535)';
		o.placeholder = '18080';
		o.default = '18080';

		o = s.taboption('jb_host', form.Value, 'jb_host_https_port', _('HTTPS port'),
			_('Local HTTPS port that redirects PS5 User\'s Guide to HTTP (avoids LuCI port 443).'));
		o.datatype = 'range(1024,65535)';
		o.placeholder = '18443';
		o.default = '18443';

		o = s.taboption('jb_host', form.Value, 'jb_host_root', _('Jailbreak web root'),
			_('Directory containing index.html, elnino/, relapse/, and hb.js.'));
		o.placeholder = '/usr/share/ps5block/jb-host/www';
		o.default = '/usr/share/ps5block/jb-host/www';

		/* 2. Update Protection tab */
		o = s.taboption('protect', form.Flag, 'enabled', _('Enable update protection'),
			_('Master switch for PS5 update blocking and transparent jailbreak redirect.'));
		o.rmempty = false;

		o = s.taboption('protect', form.ListValue, 'mode', _('Console matching mode'),
			_('Match PS5 consoles by IP address, MAC address, or apply protection to the whole network.'));
		o.value('ip', _('Consoles only (by IP address, recommended)'));
		o.value('mac', _('Consoles only (by MAC address)'));
		o.value('global', _('Whole network'));
		o.default = 'ip';

		o = s.taboption('protect', form.Flag, 'autodetect', _('Detect PS5 automatically'),
			_('Finds PlayStation consoles by Sony MAC prefix and device name.'));
		o.default = '1';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('protect', form.ListValue, 'blocklist', _('DNS block scope'),
			_('Choose whether to block only system updates or all PlayStation/PSN servers.'));
		o.value('updates', _('System updates only'));
		o.value('all', _('All PSN & update servers (recommended)'));
		o.value('custom', _('Custom domain list only'));
		o.default = 'all';

		o = s.taboption('protect', form.Flag, 'dns_block', _('Isolated DNS block'),
			_('Return NXDOMAIN inside isolated :5553/:5554 sinkhole without polluting main dnsmasq (zero impact on non-PS5 devices, compatible with AdGuardHome/SmartDNS/MosDNS/OpenClash).'));
		o.default = '1';

		o = s.taboption('protect', form.Flag, 'force_dns', _('DNS redirect'), _('Redirect external port-53 DNS requests from the PS5 back to this router.'));
		o.default = '1';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('protect', form.Flag, 'block_dot', _('Block DoT / DoQ'), _('Drop encrypted DNS on port 853.'));
		o.default = '1';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('protect', form.Flag, 'block_doh', _('Block DoH resolvers'), _('Drop connections to public DoH resolvers.'));
		o.default = '1';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('protect', form.Flag, 'l3_block', _('Block update servers by IP (L3)'), _('Drop Sony update/CDN server IP addresses directly.'));
		o.default = '1';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('protect', form.Flag, 'lan_only', _('Pure LAN mode (cut PS5 internet)'),
			_('Optional (off by default). Cuts PS5 IPv4 WAN (and direct PS5 IPv6 WAN) at prerouting -155 ahead of OpenClash/PassWall/Nikki while keeping router jailbreak host and LAN PC access (FTP / Payload) working. Behind a MAC-rewriting repeater, IPv4 WAN is cut and IPv6 updates remain guarded by :5554 + @upd6.'));
		o.default = '0';
		o.rmempty = false;
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('protect', widgets.NetworkSelect, 'lan_iface', _('LAN networks'));
		o.multiple = true;
		o.nocreate = true;
		o.default = 'lan';

		/* whole network mode options */
		o = s.taboption('protect', form.Flag, 'global_force_dns', _('DNS redirect (whole network)'));
		o.default = '1'; o.depends('mode', 'global');
		o = s.taboption('protect', form.Flag, 'global_dns_strict', _('Strict DNS (whole network)'));
		o.default = '0'; o.depends('mode', 'global');
		o = s.taboption('protect', form.Flag, 'global_block_dot', _('Block DoT / DoQ (whole network)'));
		o.default = '0'; o.depends('mode', 'global');
		o = s.taboption('protect', form.Flag, 'global_block_doh', _('Block DoH resolvers (whole network)'));
		o.default = '0'; o.depends('mode', 'global');
		o = s.taboption('protect', form.Flag, 'global_l3_block', _('Block update servers by IP (whole network)'));
		o.default = '0'; o.depends('mode', 'global');

		/* 3. Advanced tab */
		o = s.taboption('advanced', form.Value, 'payload_port', _('Payload port'),
			_('TCP port used by PS5 payload loader (default 9021).'));
		o.datatype = 'port';
		o.placeholder = '9021';
		o.default = '9021';

		o = s.taboption('advanced', form.Value, 'refresh_interval', _('Update IP refresh interval (minutes)'));
		o.datatype = 'range(5,1440)';
		o.default = '20';

		o = s.taboption('advanced', form.DynamicList, 'dns_server', _('Custom DNS server for consoles (optional)'));
		o.datatype = 'ipaddr';
		o.placeholder = _('router (dnsmasq)');
		o.depends('force_dns', '1');

		o = s.taboption('advanced', form.Flag, 'dns_strict', _('Strict DNS (drop external port 53)'));
		o.default = '0';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('advanced', form.DynamicList, 'domain', _('Extra blocked domains'));
		o.datatype = 'hostname';

		o = s.taboption('advanced', form.DynamicList, 'resolver', _('Resolvers for update IP list'),
			_('Optional. Leave empty to auto-probe WAN DNS plus domestic/global fallbacks (223.5.5.5, 119.29.29.29, 1.1.1.1, 8.8.8.8).'));
		o.datatype = 'ipaddr';

		o = s.taboption('advanced', form.Flag, 'show_proxy_diag', _('Show proxy compatibility panel (OpenClash / SSR+)'),
			_('Show OpenClash / SSR Plus+ integration details in Status & Diagnostics. Firewall priority compatibility works automatically even when hidden.'));
		o.default = '0';

		o = s.taboption('advanced', form.Flag, 'show_repeater_opts', _('Show wireless repeater options'),
			_('Enable extra options for consoles connected behind a wireless repeater that rewrites MAC addresses.'));
		o.default = '0';

		o = s.taboption('advanced', form.Flag, 'repeater_block', _('Temporary repeater shield'),
			_('Temporarily block PlayStation updates for every device behind the wireless repeater while setting up a new console.'));
		o.default = '0';
		o.depends('show_repeater_opts', '1');

		o = s.taboption('advanced', form.DynamicList, 'repeater_mac', _('Repeater MAC override (optional)'));
		o.datatype = 'macaddr';
		o.placeholder = _('Auto-detect repeater MAC');
		o.depends('show_repeater_opts', '1');
		(((st && st.repeater_shield && st.repeater_shield.detected_macs) || [])).forEach(function(rm) {
			o.value(rm, String(rm).toUpperCase());
		});

		/* ---------- Manual Consoles Grid ---------- */
		s = m.section(form.GridSection, 'console', _('Manual PS5 List'),
			_('Add a PS5 by fixed IP and/or MAC address, or uncheck Enabled to exclude a console.'));
		s.anonymous = true;
		s.addremove = true;
		s.nodescriptions = true;

		o = s.option(form.Flag, 'enabled', _('Enabled'));
		o.default = '1';
		o.editable = true;
		o.rmempty = false;

		o = s.option(form.Value, 'name', _('Name'));
		o.placeholder = 'PS5';

		o = s.option(form.Value, 'ip', _('IP address'));
		o.datatype = 'ip4addr';
		o.placeholder = '192.168.1.50';
		o.rmempty = true;
		((st && st.clients) || []).forEach(function(c) {
			if (c.ip && c.ip !== '-')
				o.value(c.ip, '%s (%s)'.format(c.ip, c.hostname !== '*' ? c.hostname : _('Unnamed device')));
		});

		o = s.option(form.Value, 'mac', _('MAC address'));
		o.datatype = 'macaddr';
		o.rmempty = true;
		((st && st.consoles) || []).forEach(function(c) {
			if (c.detected_by !== 'manual' && c.mac && c.mac !== '-')
				o.value(c.mac, '%s (%s)'.format(c.mac.toUpperCase(), consoleLabel(c)));
		});

		return m.render().then(function(mapEl) {
			poll.add(function() { return self.updateStatus(false); }, 10);

			/* Non-blocking post-render live probe + DNS refresh so first paint never stalls on offline consoles. */
			setTimeout(function() { self.updateStatus(false).catch(function() {}); }, 50);

			/* Non-blocking post-render hooks: resume active update progress and optionally run 24h cached update check. */
			setTimeout(function() {
				callUpdateStatus().then(function(ust) {
					if (!ust || !ust.state || ust.state === 'idle') return;
					var activeStates = [ 'starting', 'checking', 'downloading', 'verifying', 'installing' ];
					var isActive = activeStates.indexOf(ust.state) !== -1;
					var stillNeedsReload = ust.state === 'done' && ust.target_version && st && st.version && ust.target_version !== st.version;
					if (isActive || ust.state === 'failed' || stillNeedsReload) {
						self.updateRunState = ust;
						self.refreshUpdateCardDom();
						if (isActive) self.pollUpdateProgress();
					}
				}).catch(function() {});
				if (uci.get('ps5block', 'main', 'update_auto_check') === '1')
					self.checkForUpdates(false);
			}, 300);

			var tabDefs = [
				[ 'overview', _('Console Overview') ],
				[ 'payload', _('Payloads & Tools') ],
				[ 'settings', _('Basic Settings') ],
				[ 'status', _('Status & Diagnostics') ],
				[ 'update', _('Software Update') ]
			];

			var tabBar = E('ul', { 'id': 'ps5jb-tabbar', 'class': 'cbi-tabmenu ps5jb-tabs' }, tabDefs.map(function(t) {
				var isCur = self.activeTab === t[0];
				return E('li', {
					'class': isCur ? 'cbi-tab' : 'cbi-tab-disabled',
					'data-tab': t[0]
				}, E('a', {
					'href': '#',
					'click': function(ev) {
						ev.preventDefault();
						self.switchTab(t[0]);
					}
				}, t[1]));
			}));

			var heroEl = E('div', { 'id': 'ps5jb-hero' }, self.renderHero(st));
			var overviewPane = E('div', {
				'class': 'ps5jb-pane' + (self.activeTab === 'overview' ? ' is-active' : ''),
				'data-pane': 'overview'
			}, E('div', { 'id': 'ps5jb-overview-live' }, self.renderOverviewLive(st)));

			var payloadPane = E('div', {
				'class': 'ps5jb-pane' + (self.activeTab === 'payload' ? ' is-active' : ''),
				'data-pane': 'payload'
			}, E('div', { 'id': 'ps5jb-payload-live' }, self.renderPayloadLive(st)));

			var settingsPane = E('div', {
				'class': 'ps5jb-pane' + (self.activeTab === 'settings' ? ' is-active' : ''),
				'data-pane': 'settings'
			}, [
				E('div', { 'id': 'ps5jb-preset-live' }, self.renderPresetCard(st)),
				mapEl
			]);

			var statusPane = E('div', {
				'class': 'ps5jb-pane' + (self.activeTab === 'status' ? ' is-active' : ''),
				'data-pane': 'status'
			}, E('div', { 'id': 'ps5jb-status-live' }, self.renderStatusLive(st)));

			var updatePane = E('div', {
				'class': 'ps5jb-pane' + (self.activeTab === 'update' ? ' is-active' : ''),
				'data-pane': 'update'
			}, [
				E('div', { 'id': 'ps5jb-update-card' }, self.renderUpdateCard(st)),
				self.renderUpdatePrefsCard()
			]);

			/* Hide LuCI's global Save & Apply footer unless Basic Settings is active. */
			setTimeout(function() { self.syncPageFooter(self.activeTab); }, 0);

			return E('div', { 'class': 'ps5jb-page' }, [
				E('style', {}, PAGE_CSS),
				E('h2', {}, _('PS5 Jailbreak')),
				E('div', { 'class': 'cbi-map-descr' }, _('Offline router jailbreak host and update protection for PS5 (≤ 13.60 & 14.00–14.42).')),
				heroEl,
				tabBar,
				overviewPane,
				payloadPane,
				settingsPane,
				statusPane,
				updatePane
			]);
		});
	}
});
