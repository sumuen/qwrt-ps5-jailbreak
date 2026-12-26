'use strict';
'require view';
'require form';
'require rpc';
'require uci';
'require ui';
'require poll';
'require dom';
'require tools.widgets as widgets';

var callStatus = rpc.declare({ object: 'ps5block', method: 'status', expect: { '': {} } });
var callApply = rpc.declare({ object: 'ps5block', method: 'apply', expect: { '': {} } });
var callRefresh = rpc.declare({ object: 'ps5block', method: 'refresh', expect: { '': {} } });
var callFlushOffload = rpc.declare({ object: 'ps5block', method: 'flush_offload', expect: { '': {} } });
var callToggle = rpc.declare({ object: 'ps5block', method: 'toggle', params: [ 'enabled' ], expect: { '': {} } });
var callRepeaterBlock = rpc.declare({ object: 'ps5block', method: 'repeater_block', params: [ 'enabled' ], expect: { '': {} } });
var callJbToggle = rpc.declare({ object: 'ps5block', method: 'jb_toggle', params: [ 'enabled' ], expect: { '': {} } });
var callJbRegenCert = rpc.declare({ object: 'ps5block', method: 'jb_regen_cert', expect: { '': {} } });
var callConsole = rpc.declare({ object: 'ps5block', method: 'console', params: [ 'mac', 'ip', 'action', 'name' ], expect: { '': {} } });
var callPayloadPrepare = rpc.declare({ object: 'ps5block', method: 'payload_prepare', expect: { '': {} } });
var callPayloadSend = rpc.declare({ object: 'ps5block', method: 'payload', params: [ 'target', 'name' ], expect: { '': {} } });
var callPayloadCheck = rpc.declare({ object: 'ps5block', method: 'payload_check', params: [ 'target' ], expect: { '': {} } });

var PAYLOAD_PATH = '/tmp/ps5block-payload/upload.bin';

var COLORS = { ok: '#2e7d32', warn: '#e65100', bad: '#c62828', info: '#1565c0', off: '#757575' };

function badge(kind, text, title) {
	var attrs = {
		'style': 'display:inline-block;padding:1px 8px;border-radius:10px;font-size:90%;white-space:nowrap;color:#fff;background:' + (COLORS[kind] || COLORS.off)
	};
	if (title) attrs.title = title;
	return E('span', attrs, text);
}

function fmtTime(ts) {
	if (!ts) return _('never');
	return new Date(ts * 1000).toLocaleString();
}

function fmtBytes(b) {
	b = Number(b) || 0;
	if (b >= 1048576) return (b / 1048576).toFixed(2) + ' MB';
	if (b >= 1024) return (b / 1024).toFixed(1) + ' KB';
	return b + ' B';
}

function consoleLabel(c) {
	if (c.name) return c.name;
	if (c.hostname && c.hostname !== '*') return c.hostname;
	return _('PlayStation');
}

function modeLabel(mode) {
	if (mode === 'global') return _('whole network');
	if (mode === 'ip') return _('consoles by IP');
	return _('consoles by MAC');
}

function warningText(code) {
	var p = String(code).split(':'), arg1 = p[1] || '', arg2 = p.slice(2).join(':');
	switch (p[0]) {
	case 'no_consoles':
		return _('No consoles to block: none detected and none added. Turn the console on (it must get an address from this router) or add its MAC address in the "Consoles" section below.');
	case 'no_console_ips':
		return _('No console IP addresses to block yet. Add your console IP address (e.g. 192.168.1.50) in the "Consoles added by hand" section below or bind its MAC in DHCP static leases.');
	case 'repeater_mac_rewrite':
		return _('Console %s arrives at this router with wireless repeater MAC %s instead of its own MAC. MAC-based rules cannot match it! Switch "Blocking mode" to "Consoles only (by IP address)".').format(arg1, arg2.toUpperCase());
	case 'repeater_shield_no_mac':
		return _('Temporary repeater shield is enabled, but no shared repeater ARP MAC was detected or configured yet. Connect a device behind the repeater or specify the repeater MAC in "Settings → General".');
	case 'not_applied':
		return _('Blocking is enabled, but the firewall rules are not loaded. Press "Re-apply rules" or check the error below.');
	case 'openclash_dns_bypass':
		return _('OpenClash DNS redirect is set to firewall hijack (mode 2), bypassing dnsmasq! Switch OpenClash "Redirect Local DNS" to dnsmasq upstream (mode 1) so ps5block DNS rules intercept Sony domains first.');
	case 'openclash_bypass_not_loaded':
		return _('Console %s is configured in OpenClash LAN blacklist bypass, but is not yet active in the live kernel nftables set (@lan_ac_black_ips). Reload OpenClash to apply.').format(arg1);
	case 'openclash_fakeip_console':
		return _('Console %s is routed through OpenClash in Fake-IP mode. Add its IP to OpenClash LAN blacklist bypass or switch OpenClash to Redir-Host mode so L3 update-server IP blocking stays accurate.').format(arg1);
	case 'openclash_console_proxied':
		return _('Console %s is currently routed through OpenClash. ps5block runs before OpenClash (priority -170/-160 vs -150/-100), so update blocking still takes effect first.').format(arg1);
	case 'ssr_console_proxied':
		return _('Console %s is currently routed through SSR Plus+. ps5block runs before SSR Plus+ (priority -170/-160 vs 0), so update blocking still takes effect first.').format(arg1);
	case 'ip_mode_ipv6_lan':
		return _('LAN IPv6 RA/DHCPv6 is enabled in IPv4 IP mode, and the LAN IPv6 @upd6 L3 shield is not active yet. Enable L3 blocking and refresh the update server IP list.');
	case 'dns_missing':
		return _('The DNS block entry is missing from dnsmasq. Press "Re-apply rules".');
	case 'l3_empty':
		return _('The update server address list is empty. IP blocking is not protecting the console yet. Refresh the list and check the router DNS resolvers; other enabled layers can still work.');
	case 'jb_host_root_missing':
		return _('Local transparent jailbreak host is enabled, but the static bundle directory %s is missing index.html. Check storage mount or directory path in Settings.').format(arg1);
	case 'jb_host_not_running':
		return _('Local transparent jailbreak host is enabled, but one or more local daemons (HTTP/HTTPS/DNS) are not running. Press "Re-apply rules" to restart them.');
	default:
		return code;
	}
}

function jbModeLabel(m) {
	if (m === 'elnino') return _('ElNino only (14.00–14.42)');
	if (m === 'relapse') return _('Relapse only (≤ 13.60)');
	return _('Auto-detect firmware (ElNino + Relapse)');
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

function hookChip(text, active, accent) {
	var bg = !active ? '#eceff1' : (accent ? '#e8f5e9' : '#e3f2fd');
	var fg = !active ? '#607d8b' : (accent ? '#1b5e20' : '#0d47a1');
	var bd = !active ? '#cfd8dc' : (accent ? '#81c784' : '#90caf9');
	return E('span', {
		'style': 'display:inline-block;padding:1px 6px;margin:2px 2px 2px 0;border:1px solid ' + bd + ';border-radius:4px;font-size:88%;font-family:monospace;background:' + bg + ';color:' + fg
	}, text);
}

function layerRow(name, desc, l, details) {
	var state;
	if (!l || !l.enabled) state = badge('off', _('Off'));
	else if (l.pending) state = badge('warn', _('Waiting for addresses'));
	else if (l.active) state = badge('ok', _('Active'));
	else state = badge('bad', _('Not loaded'));

	return E('tr', { 'class': 'tr' }, [
		E('td', { 'class': 'td', 'style': 'width:22%' }, E('strong', {}, name)),
		E('td', { 'class': 'td', 'style': 'width:12%' }, state),
		E('td', { 'class': 'td' }, [ E('div', {}, desc), details ? E('div', { 'style': 'opacity:.85;font-size:90%;margin-top:2px' }, Array.isArray(details) ? details : [ details ]) : '' ])
	]);
}

return view.extend({
	load: function() {
		return Promise.all([
			callStatus().catch(function(e) { return { _error: String(e) }; }),
			uci.load('ps5block')
		]);
	},

	checkPort: function(target) {
		return callPayloadCheck(target).then(function(res) {
			if (!res || !res.status) {
				ui.addNotification(null, E('p', [ _('Port check failed.') ]), 'danger');
				return;
			}
			var port = res.port || 9021, ip = res.ip || target;
			if (res.status === 'open')
				ui.addNotification(null, E('p', [ _('Port %d on %s is open: the payload loader is ready.').format(port, ip) ]), 'info');
			else if (res.status === 'closed')
				ui.addNotification(null, E('p', [ _('Port %d on %s is closed. Start the payload loader on the console first.').format(port, ip) ]), 'warning');
			else
				ui.addNotification(null, E('p', [ _('No IP address for this console; turn it on and connect it to this router.') ]), 'warning');
		});
	},

	sendPayload: function(target, label, port) {
		port = port || 9021;
		return callPayloadPrepare().then(function() {
			return ui.uploadFile(PAYLOAD_PATH);
		}).then(function(info) {
			var size = (info && info.size) || 0;
			return callPayloadSend(target, 'upload.bin').then(function(res) {
				var st = res && res.status;
				if (st === 'sent' || (res && res.result === 0))
					ui.addNotification(null, E('p', [ _('Payload sent to %s (%d bytes) and deleted from the router.').format(label, size) ]), 'info');
				else if (st === 'closed')
					ui.addNotification(null, E('p', [ _('The payload loader is not listening on port %d of %s; nothing was sent. Start the loader on the console and try again.').format(port, target) ]), 'warning');
				else if (st === 'no_ip')
					ui.addNotification(null, E('p', [ _('No IP address for this console; turn it on and connect it to this router.') ]), 'warning');
				else
					ui.addNotification(null, E('p', [ _('Sending the payload failed: %s').format((res && (res.error || res.result)) || '?') ]), 'danger');
			});
		}).catch(function(e) {
			var msg = String((e && e.message) || e || '');
			if (!/cancel/i.test(msg))
				ui.addNotification(null, E('p', [ _('Payload upload failed: %s').format(msg) ]), 'danger');
		});
	},

	consoleAction: function(mac, ip, action, name) {
		return callConsole(mac || '', ip || '', action, name || '').then(function(res) {
			if (res && res.result !== 0) {
				ui.addNotification(null, E('p', [ _('Failed: %s').format(res.error || res.result) ]), 'danger');
				return;
			}
			window.location.reload();
		});
	},

	renderStatus: function(st) {
		var self = this;

		if (!st || st._error || st.version === undefined)
			return E('div', { 'class': 'alert-message warning' }, [
				_('Status is not available (%s). Try reloading the page; if it persists, run "/etc/init.d/rpcd restart" on the router.').format(st && st._error ? st._error : 'rpcd') ]);

		var L = st.layers || {}, R = st.repeater_shield || {}, jb = st.jb_host || {}, consoles = st.consoles || [], global = st.mode === 'global', ipMode = st.mode === 'ip';
		var blocked = consoles.filter(function(c) { return c.active; }).length;
		var repMacList = (R.macs && R.macs.length) ? R.macs : (R.detected_macs || []);
		var repMacText = repMacList.map(function(m) { return String(m).toUpperCase(); }).join(', ');

		/* ---- headline ---- */
		var headline, hk;
		if (!st.enabled) { hk = 'off'; headline = _('Blocking is disabled'); }
		else if (!st.applied || st.error) { hk = 'bad'; headline = _('Error: rules are not loaded'); }
		else if (global) { hk = 'ok'; headline = _('Updates are blocked for the whole network'); }
		else if (R.active) { hk = 'ok'; headline = _('Updates are blocked for %d console(s) + all repeater devices').format(blocked); }
		else if (blocked > 0) { hk = 'ok'; headline = _('Updates are blocked for %d console(s)').format(blocked); }
		else { hk = 'warn'; headline = _('Enabled, but no console is selected yet'); }

		var toggleBtn = E('button', {
			'class': 'cbi-button ' + (st.enabled ? 'cbi-button-reset' : 'cbi-button-apply'),
			'click': ui.createHandlerFn(this, function() {
				return callToggle(!st.enabled).then(function() { window.location.reload(); });
			})
		}, st.enabled ? _('Disable blocking') : _('Enable blocking'));

		var headItems = [
			E('span', { 'style': 'font-size:130%;font-weight:bold;color:' + COLORS[hk] }, '● ' + headline),
			toggleBtn,
			E('button', { 'class': 'cbi-button cbi-button-action', 'click': ui.createHandlerFn(this, function() {
				return callApply().then(function() { ui.addNotification(null, E('p', _('Rules re-applied.')), 'info'); return self.updateStatus(); });
			}) }, _('Re-apply rules'))
		];
		if (st.enabled && !global) {
			headItems.push(E('button', {
				'class': 'cbi-button ' + (R.enabled ? 'cbi-button-negative' : 'cbi-button-action'),
				'title': repMacText
					? _('Temporarily block PlayStation updates for every device behind repeater MAC %s regardless of IP (useful before setting a static IP on a newly wired PS5).').format(repMacText)
					: _('Temporarily block PlayStation updates for every device behind wireless repeater(s) regardless of IP.'),
				'click': ui.createHandlerFn(this, function() {
					var next = !R.enabled;
					return callRepeaterBlock(next).then(function() {
						ui.addNotification(null, E('p', next
							? _('Temporary repeater shield enabled: all devices behind the repeater are now blocked from PlayStation updates.')
							: _('Temporary repeater shield disabled: restored normal console-only blocking.')), 'info');
						window.location.reload();
					});
				})
			}, R.enabled ? _('Disable repeater shield') : _('Shield repeater devices')));
		}
		headItems.push(E('span', { 'style': 'opacity:.75' }, [ _('Mode: %s').format(modeLabel(st.mode)) + ' · v' + st.version ]));
		var I = st.integrations || {}, oc = I.openclash || {};
		if (st.enabled && st.persisted)
			headItems.push(badge('info', _('fw4 persisted')));
		if (st.enabled && !global && R.active)
			headItems.push(badge('warn', _('Repeater shield ON')));
		if (oc.running) {
			if (oc.health === 'ok')
				headItems.push(badge('ok', _('OpenClash adapted')));
			else if (oc.health === 'warn')
				headItems.push(badge('warn', _('OpenClash needs attention')));
		}
		if (st.enabled && L.l3 && L.l3.v6_lan_shield)
			headItems.push(badge('ok', _('IPv6 @upd6 shield')));
		if (st.enabled && jb.active)
			headItems.push(badge('ok', _('Local JB host ON')));
		else if (st.enabled && jb.enabled)
			headItems.push(badge('warn', _('Local JB host needs attention')));

		var head = E('div', { 'style': 'display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin-bottom:12px' }, headItems);
		var out = [ head ];

		/* ---- active temporary repeater shield callout ---- */
		if (st.enabled && !global && R.enabled) {
			var repBannerDesc = R.active
				? _('Temporary repeater shield is active for MAC %s (%d LAN device(s) behind repeater, %d packets intercepted). Any newly wired PS5 on this repeater is blocked from updates even before setting a static IP. Turn it off once the console IP is configured.').format(
					repMacText || '-', R.clients_count || 0, R.packets || 0)
				: _('Temporary repeater shield is turned on, waiting for a repeater ARP MAC to load into firewall rules.');
			out.push(E('div', { 'class': 'alert-message warning', 'style': 'margin:6px 0;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:10px' }, [
				E('span', {}, [ E('strong', {}, _('Temporary repeater shield ON: ')), repBannerDesc ]),
				E('button', {
					'class': 'cbi-button cbi-button-negative',
					'click': ui.createHandlerFn(this, function() {
						return callRepeaterBlock(false).then(function() { window.location.reload(); });
					})
				}, _('Turn off repeater shield'))
			]));
		}

		/* ---- warnings ---- */
		(st.warnings || []).forEach(function(w) {
			var info = String(w).indexOf('ssr_console_proxied') === 0 || String(w).indexOf('openclash_console_proxied') === 0;
			out.push(E('div', { 'class': 'alert-message ' + (info ? 'info' : 'warning'), 'style': 'margin:6px 0' }, [ warningText(w) ]));
		});
		if (st.error)
			out.push(E('div', { 'class': 'alert-message error' }, [ E('strong', {}, _('nftables error:')), E('pre', { 'style': 'white-space:pre-wrap' }, [ st.error ]) ]));

		/* ---- consoles ---- */
		var ct = E('table', { 'class': 'table' }, [
			E('tr', { 'class': 'tr table-titles' }, [
				E('th', { 'class': 'th' }, _('Console')), E('th', { 'class': 'th' }, _('MAC address')),
				E('th', { 'class': 'th' }, _('IP address')), E('th', { 'class': 'th' }, _('Network')),
				E('th', { 'class': 'th' }, _('Found by')), E('th', { 'class': 'th' }, _('Update block')),
				E('th', { 'class': 'th' }, '')
			])
		]);

		if (!consoles.length)
			ct.appendChild(E('tr', { 'class': 'tr placeholder' }, E('td', { 'class': 'td', 'colspan': 7 },
				E('em', {}, _('No PlayStation consoles found. Turn the console on and connect it to this router, then wait a few seconds.')))));

		consoles.forEach(function(c) {
			var how = { oui: _('MAC vendor (Sony)'), hostname: _('device name'), manual: _('added by hand') }[c.detected_by] || c.detected_by;
			var state, actions = [];
			var macVal = (c.mac && c.mac !== '-') ? c.mac : '';
			var ipVal = (c.ip && c.ip !== '-') ? c.ip : '';

			if (!st.enabled) state = badge('off', _('Disabled'));
			else if (global) state = badge('ok', _('Blocked (whole network)'));
			else if (c.active && ipMode) state = badge('ok', _('Blocked (by IP)'));
			else if (c.active) state = badge('ok', _('Blocked'));
			else if (c.manual && !c.manual_enabled) state = badge('warn', _('Excluded'));
			else state = badge('warn', _('Not blocked'));

			if (!global) {
				if (c.active)
					actions.push(E('button', { 'class': 'cbi-button cbi-button-negative', 'click': ui.createHandlerFn(self, 'consoleAction', macVal, ipVal, 'exclude', '') }, _('Exclude')));
				else
					actions.push(E('button', { 'class': 'cbi-button cbi-button-positive', 'click': ui.createHandlerFn(self, 'consoleAction', macVal, ipVal, 'include', consoleLabel(c)) }, _('Block')));
				if (c.manual)
					actions.push(' ', E('button', { 'class': 'cbi-button', 'title': _('Remove from the list of manually added consoles'), 'click': ui.createHandlerFn(self, 'consoleAction', macVal, ipVal, 'remove', '') }, _('Forget')));
			}

			if (ipVal) {
				actions.push(' ', E('button', {
					'class': 'cbi-button',
					'title': _('Check whether the console is listening for payloads on port %d (one-shot loaders may treat the check as a connection).').format(st.payload_port || 9021),
					'click': ui.createHandlerFn(self, 'checkPort', ipVal)
				}, _('Check port')));
				actions.push(' ', E('button', {
					'class': 'cbi-button cbi-button-action',
					'title': _('Upload a homebrew payload (ELF/bin) and send it to this console on port %d. The console must already run a payload loader. The file is deleted from the router right after sending.').format(st.payload_port || 9021),
					'click': ui.createHandlerFn(self, 'sendPayload', ipVal, consoleLabel(c), st.payload_port || 9021)
				}, _('Send payload')));
			}

			var netBadges = [ c.online ? badge('ok', _('online')) : badge('off', _('offline')) ];
			if (c.via_repeater) {
				netBadges.push(' ', badge('info', _('via repeater'), c.arp_mac && c.arp_mac !== '-' ? _('Repeater ARP MAC: %s').format(c.arp_mac.toUpperCase()) : ''));
			}
			if (c.openclash_status === 'bypassed') {
				netBadges.push(' ', badge('ok', _('OC bypassed'), _('Bypassed in OpenClash kernel ACL (@lan_ac_black_ips); IPv4 goes direct without proxy.')));
			} else if (c.openclash_status === 'bypassed_uci_only') {
				netBadges.push(' ', badge('warn', _('OC bypass pending'), _('Configured in OpenClash UCI, not yet active in kernel nftables set.')));
			} else if (c.openclash_status === 'proxied') {
				netBadges.push(' ', badge('info', _('via OpenClash'), _('Routed through OpenClash; ps5block (-170/-160) still runs before OpenClash (-150/-100).')));
			}

			ct.appendChild(E('tr', { 'class': 'tr' }, [
				E('td', { 'class': 'td' }, E('strong', {}, [ consoleLabel(c) ])),
				E('td', { 'class': 'td' }, [ macVal ? E('code', {}, [ macVal.toUpperCase() ]) : '—' ]),
				E('td', { 'class': 'td' }, [ ipVal || '—' ]),
				E('td', { 'class': 'td' }, netBadges),
				E('td', { 'class': 'td' }, [ how ]),
				E('td', { 'class': 'td' }, state),
				E('td', { 'class': 'td' }, actions)
			]));
		});

		var detTitle = _('Consoles');
		if (st.detected > 1) detTitle += ' — ' + _('%d detected').format(st.detected);
		out.push(E('h3', {}, detTitle), ct);

		/* ---- explicit selection for devices not recognized as PlayStation ---- */
		var candidates = (st.clients || []).filter(function(client) {
			return !consoles.some(function(c) {
				if (client.ip && client.ip !== '-' && c.ip === client.ip) return true;
				if (!client.via_repeater && client.mac && client.mac !== '-' && c.mac === client.mac) return true;
				return false;
			});
		});
		if (!global && candidates.length) {
			var clientTable = E('table', { 'class': 'table' }, [
				E('tr', { 'class': 'tr table-titles' }, [
					E('th', { 'class': 'th' }, _('Device name')),
					E('th', { 'class': 'th' }, _('MAC address')),
					E('th', { 'class': 'th' }, _('IP address')),
					E('th', { 'class': 'th' }, _('Network')),
					E('th', { 'class': 'th' }, '')
				])
			]);
			candidates.forEach(function(client) {
				var label = client.hostname && client.hostname !== '*' ? client.hostname : _('Unnamed device');
				var cNet = [ client.online ? badge('ok', _('online')) : badge('off', _('offline')) ];
				if (client.via_repeater) cNet.push(' ', badge('info', _('via repeater')));
				/* Avoid adding a shared repeater MAC: in IP mode or when MAC equals shared ARP MAC, add by IP */
				var useMac = (!ipMode && !client.via_repeater && client.mac && client.mac !== '-') ? client.mac : '';
				var useIp = (client.ip && client.ip !== '-') ? client.ip : '';
				if (!useMac && !useIp) return;
				clientTable.appendChild(E('tr', { 'class': 'tr' }, [
					E('td', { 'class': 'td' }, [ label ]),
					E('td', { 'class': 'td' }, [ (client.mac && client.mac !== '-') ? E('code', {}, [ client.mac.toUpperCase() ]) : '—' ]),
					E('td', { 'class': 'td' }, [ useIp || '—' ]),
					E('td', { 'class': 'td' }, cNet),
					E('td', { 'class': 'td' }, E('button', {
						'class': 'cbi-button cbi-button-positive',
						'click': ui.createHandlerFn(self, 'consoleAction', useMac, useIp, 'include', client.hostname !== '*' ? client.hostname : 'PS5')
					}, ipMode ? _('Add by IP') : _('Add as console')))
				]));
			});
			out.push(E('details', { 'style': 'margin-top:8px' }, [
				E('summary', {}, _('Add from known LAN devices')),
				E('p', {}, _('These devices come from DHCP leases, static bindings, and the ARP table. Match the IP or MAC shown on your PS5, then add that device; devices behind a wireless repeater are marked accordingly.')),
				clientTable
			]));
		}

		/* ---- local transparent jailbreak host (2.0-qwrt) ---- */
		function jbStatusRow(title, stateBadge, lines) {
			return E('tr', { 'class': 'tr' }, [
				E('td', { 'class': 'td', 'style': 'width:22%' }, E('strong', {}, title)),
				E('td', { 'class': 'td', 'style': 'width:14%' }, stateBadge),
				E('td', { 'class': 'td' }, lines)
			]);
		}
		var jbLanIp = jb.lan_ip || '192.168.1.1';
		var jbHttpPort = jb.http_port || 18080;
		var jbHttpsPort = jb.https_port || 18443;
		var jbDnsPort = jb.dns_port || 5553;
		var jbPreviewUrl = 'http://' + jbLanIp + ':' + jbHttpPort + '/';
		var jbSvcBadge = !jb.enabled ? badge('off', _('Off')) : (jb.active ? badge('ok', _('Active')) : badge('bad', _('Not loaded')));
		var jbRootBadge = jb.root_ready ? badge('ok', _('Ready')) : badge('bad', _('Missing'));
		var jbCertBadge = jb.cert_valid ? badge('ok', _('Valid')) : badge(jb.enabled ? 'warn' : 'off', _('Not generated'));
		var jbNftBadge = (st.enabled && jb.enabled && jb.active) ? badge('ok', _('Active')) : badge('off', _('Off'));
		var jbDomainsText = (jb.domains && jb.domains.length) ? jb.domains.join(', ') : 'manuals.playstation.net, support.playstation.com, www.playstation.com, relapse.home.arpa, ena.net.playstation.net';

		var jbTable = E('table', { 'class': 'table' }, [
			jbStatusRow(_('1. Host service & mode'), jbSvcBadge, [
				E('div', {}, _('Default entry mode: %s · Router LAN IP: %s').format(jbModeLabel(jb.mode), jbLanIp)),
				E('div', { 'style': 'opacity:.85;font-size:90%;margin-top:2px' }, [
					_('HTTP :%d (%s) · HTTPS :%d (%s) · PS5 DNS :%d (%s)').format(
						jbHttpPort, jb.http_running ? _('running') : _('stopped'),
						jbHttpsPort, jb.https_running ? _('running') : _('stopped'),
						jbDnsPort, jb.dns_running ? _('running') : _('stopped')
					)
				])
			]),
			jbStatusRow(_('2. Static bundle directory'), jbRootBadge, [
				E('div', {}, [ E('code', {}, jb.root || '/usr/share/ps5block/jb-host/www') ]),
				E('div', { 'style': 'opacity:.85;font-size:90%;margin-top:2px' },
					_('Zero-dependency offline bundle served directly from router storage (ElNino 14.00–14.42 + Relapse ≤ 13.60).'))
			]),
			jbStatusRow(_('3. Self-signed TLS & downgrade'), jbCertBadge, [
				E('div', {}, [
					E('code', {}, jb.cert_file || '/etc/ps5block/jb-host.crt'),
					jb.cert_expiry ? (' · ' + _('Expires: %s').format(jb.cert_expiry)) : ''
				]),
				E('div', { 'style': 'opacity:.85;font-size:90%;margin-top:2px' },
					_('HTTPS :%d replies 302 Found to %s (preserving /elnino and /relapse paths) so PS5 WebKit and elfldr fetch payloads over plain HTTP without TLS errors.').format(jbHttpsPort, jbPreviewUrl))
			]),
			jbStatusRow(_('4. Transparent redirect & DNS hijack'), jbNftBadge, [
				E('div', {}, _('nftables prerouting (-160) hits: HTTP :80→:%d (%d packets) · HTTPS :443→:%d (%d packets)').format(
					jbHttpPort, jb.http_packets || 0, jbHttpsPort, jb.https_packets || 0)),
				E('div', { 'style': 'opacity:.85;font-size:90%;margin-top:2px' }, [
					_('PS5-only hijacked domains (5): '),
					E('code', {}, jbDomainsText),
					' · ',
					_('All other Sony update/CDN domains remain blocked; non-PS5 LAN devices are unaffected.')
				])
			])
		]);

		var jbActions = [
			E('button', {
				'class': 'cbi-button ' + (jb.enabled ? 'cbi-button-reset' : 'cbi-button-apply'),
				'click': ui.createHandlerFn(this, function() {
					var next = !jb.enabled;
					return callJbToggle(next).then(function() {
						ui.addNotification(null, E('p', next
							? _('Local transparent jailbreak host enabled.')
							: _('Local transparent jailbreak host disabled.')), 'info');
						window.location.reload();
					});
				})
			}, jb.enabled ? _('Disable local JB host') : _('Enable local JB host')),
			' ',
			E('button', {
				'class': 'cbi-button cbi-button-action',
				'click': ui.createHandlerFn(this, function() {
					return callJbRegenCert().then(function(res) {
						if (res && res.result !== 0)
							ui.addNotification(null, E('p', _('Certificate regeneration failed: %s').format(res.error || res.result)), 'danger');
						else
							ui.addNotification(null, E('p', _('Self-signed TLS certificate regenerated and HTTPS service reloaded.')), 'info');
						return self.updateStatus();
					});
				})
			}, _('Regenerate TLS cert'))
		];
		if (jb.http_running) {
			jbActions.push(' ', E('a', {
				'class': 'cbi-button',
				'href': jbPreviewUrl,
				'target': '_blank',
				'rel': 'noopener'
			}, _('Open preview page')));
		}

		out.push(
			E('h3', {}, _('Local transparent jailbreak host')),
			jbTable,
			E('div', { 'class': 'cbi-page-actions', 'style': 'text-align:left' }, jbActions)
		);

		/* ---- protection layers ---- */
		var dnsTest = { blocked: badge('ok', _('update domain does not resolve')), resolves: badge('bad', _('update domain still resolves!')), error: badge('warn', _('test failed')), skipped: '' }[L.dns && L.dns.test] || '';
		var gameTest = { blocked: badge('ok', _('game update domain does not resolve')), resolves: badge('bad', _('game update domain still resolves!')), error: badge('warn', _('test failed')), skipped: '' }[L.dns && L.dns.game_test] || '';
		var dnsDetails = [];
		if (dnsTest) dnsDetails.push(_('Check on the router: '), dnsTest);
		if (gameTest) dnsDetails.push(' ', gameTest);

		var fdDetails = [
			(L.force_dns && L.force_dns.server && L.force_dns.server !== 'router') ? _('Forced to %s. ').format(L.force_dns.server) : _('Forced to the router. '),
			_('Redirected packets: %d').format((L.force_dns || {}).packets || 0),
			' · ',
			_('Leaked DNS dropped: %d').format((L.force_dns || {}).leaked_dropped || 0)
		];

		var l3Details = [
			_('Addresses: %d IPv4, %d IPv6. Updated: %s (every %d min). Dropped: %d (IPv4: %d, IPv6: %d)').format(
				(L.l3 || {}).v4 || 0, (L.l3 || {}).v6 || 0, fmtTime((L.l3 || {}).refreshed), (L.l3 || {}).interval || 20,
				(L.l3 || {}).packets || 0, (L.l3 || {}).v4_packets || 0, (L.l3 || {}).v6_packets || 0
			)
		];
		if (L.l3 && L.l3.v6_lan_shield) {
			l3Details.push(' ', badge('ok', _('LAN IPv6 shield active'), _('In IP mode, @upd6 is enforced across br-lan so consoles cannot bypass via dynamic IPv6.')));
		}

		var lt = E('table', { 'class': 'table' }, [
			layerRow(_('1. DNS block'), _('dnsmasq answers "domain does not exist" for PlayStation update and PSN servers.'), L.dns, dnsDetails.length ? dnsDetails : null),
			layerRow(_('2. DNS redirect'), _('Any external DNS request (port 53) is forced to the router, and leaked forwarded DNS is dropped in forward guard.'), L.force_dns, fdDetails),
			layerRow(_('3. Strict DNS'), _('Drop console DNS requests to external servers directly instead of redirecting them.'), L.dns_strict, _('Dropped: %d').format((L.dns_strict || {}).packets || 0)),
			layerRow(_('4. DoT / DoQ'), _('Encrypted DNS on port 853 is dropped.'), L.dot, _('Dropped: %d').format((L.dot || {}).packets || 0)),
			layerRow(_('5. DoH'), _('Connections to well-known public DNS/DoH resolvers are dropped (port 53 is redirected instead).'), L.doh,
				_('Resolvers in the list: %d IPv4, %d IPv6. Dropped: %d').format((L.doh || {}).v4 || 0, (L.doh || {}).v6 || 0, (L.doh || {}).packets || 0)),
			layerRow(_('6. Update servers (L3)'), _('Update and CDN server IP addresses are dropped outbound and TCP-reset inbound.'), L.l3, l3Details)
		]);

		out.push(E('h3', {}, _('Protection layers')), lt);

		var layerBtns = [
			E('button', { 'class': 'cbi-button cbi-button-action', 'click': ui.createHandlerFn(this, function() {
				return callRefresh().then(function() { ui.addNotification(null, E('p', _('Refreshing the update server list in the background. The counters update in a few seconds.')), 'info'); });
			}) }, _('Refresh update server list now'))
		];
		if (I.qca_ecm && I.qca_ecm.running) {
			layerBtns.push(' ', E('button', { 'class': 'cbi-button', 'click': ui.createHandlerFn(this, function() {
				return callFlushOffload().then(function() {
					ui.addNotification(null, E('p', _('QCA ECM hardware-offloaded connections flushed.')), 'info');
					return self.updateStatus();
				});
			}) }, _('Flush hardware offload (QCA ECM)')));
		}
		out.push(E('div', { 'class': 'cbi-page-actions', 'style': 'text-align:left' }, layerBtns));

		/* ---- OpenClash adaptation & runtime cooperation ---- */
		var ocRows = [];
		function statusRow(title, stateBadge, lines) {
			return E('tr', { 'class': 'tr' }, [
				E('td', { 'class': 'td', 'style': 'width:22%' }, E('strong', {}, title)),
				E('td', { 'class': 'td', 'style': 'width:14%' }, stateBadge),
				E('td', { 'class': 'td' }, lines)
			]);
		}

		if (!oc.installed) {
			ocRows.push(statusRow(_('OpenClash status'), badge('off', _('Not installed')), [
				E('div', {}, _('OpenClash is not installed on this router.'))
			]));
		} else if (!oc.running) {
			ocRows.push(statusRow(_('OpenClash status'), badge('off', _('Stopped')), [
				E('div', {}, _('OpenClash is installed (%s) but not currently running.').format(ocModeLabel(oc.en_mode)))
			]));
		} else {
			/* 1. Core & proxy mode */
			var chainTags = [];
			if (oc.chain_v4) chainTags.push('openclash (IPv4 TCP)');
			if (oc.chain_udp) chainTags.push('openclash_mangle (IPv4 UDP)');
			if (oc.chain_v6) chainTags.push('openclash_v6 (IPv6 TCP)');
			if (oc.chain_udp6) chainTags.push('openclash_mangle_v6 (IPv6 UDP)');

			var modeDesc = oc.fake_ip
				? _('Fake-IP mode active: proxied devices resolve to 198.18.0.0/16. Keep consoles bypassed in OpenClash ACL so L3 IP blocking sees real Sony IPs.')
				: _('Redir-Host real-IP mode active: destination IPs stay real, so ps5block L3 IP blocking matches Sony update servers accurately.');

			ocRows.push(statusRow(
				_('1. Core & proxy mode'),
				oc.fake_ip ? badge('warn', _('Running (Fake-IP)')) : badge('ok', _('Running')),
				[
					E('div', {}, [
						_('Core: %s (%d MiB) · Mode: %s / %s · IPv6: %s').format(
							oc.core || 'clash',
							oc.rss_mb || 0,
							ocModeLabel(oc.en_mode),
							oc.proxy_mode || '-',
							oc.ipv6_enable ? ocIpv6ModeLabel(oc.ipv6_mode) : _('Disabled')
						)
					]),
					E('div', { 'style': 'opacity:.85;font-size:90%;margin-top:2px' }, [
						modeDesc,
						chainTags.length ? (' · ' + _('Active fw4 chains: %s').format(chainTags.join(', '))) : ''
					])
				]
			));

			/* 2. Hook execution order */
			var hookBadge = st.applied ? badge('ok', _('ps5block first')) : badge('bad', _('Not loaded'));
			var chainFlow = E('div', { 'style': 'margin-top:2px' }, [
				hookChip(_('1. ps5block filter (-170)'), !!st.applied, true), ' → ',
				hookChip(_('2. ps5block DNS (-160)'), !!st.applied, true), ' → ',
				hookChip(_('3. OpenClash UDP (-150)'), !!(oc.chain_udp || oc.chain_udp6), false), ' → ',
				hookChip(_('4. OpenClash TCP/DNS (-100)'), !!(oc.chain_v4 || oc.chain_v6 || oc.dns_hijack_v4), false), ' → ',
				hookChip(_('5. ps5block forward (-10)'), !!st.applied, true)
			]);
			ocRows.push(statusRow(
				_('2. Firewall hook order'),
				hookBadge,
				[
					E('div', {}, _('ps5block prerouting hooks execute ahead of OpenClash TPROXY/Redirect and DNS hijack, so update traffic is dropped before entering the proxy.')),
					chainFlow
				]
			));

			/* 3. DNS chain cooperation */
			var dnsCoopBadge;
			if (oc.dns_coop === 'ok') dnsCoopBadge = badge('ok', _('Cooperating'));
			else if (oc.dns_coop === 'bypass_risk') dnsCoopBadge = badge('bad', _('Bypass risk'));
			else if (oc.dns_coop === 'disabled') dnsCoopBadge = badge('off', _('DNS redirect off'));
			else dnsCoopBadge = badge('warn', _('Check needed'));

			var dnsCoopLine;
			if (String(oc.enable_redirect_dns) === '1') {
				dnsCoopLine = _('dnsmasq listens on :53 first (blocking Sony domains with NXDOMAIN), then forwards allowed queries to OpenClash :%s (%s).').format(
					oc.dns_port || '7874',
					oc.dnsmasq_upstream ? _('upstream verified') : _('upstream not detected')
				);
			} else if (String(oc.enable_redirect_dns) === '2') {
				dnsCoopLine = _('OpenClash firewall hijack redirects :53 directly to :%s, bypassing dnsmasq! Change OpenClash DNS redirect to dnsmasq mode (1).').format(oc.dns_port || '7874');
			} else {
				dnsCoopLine = _('OpenClash local DNS redirect is disabled (mode=%s).').format(oc.enable_redirect_dns || '0');
			}
			ocRows.push(statusRow(
				_('3. DNS chain cooperation'),
				dnsCoopBadge,
				[
					E('div', {}, dnsCoopLine),
					E('div', { 'style': 'opacity:.85;font-size:90%;margin-top:2px' }, [
						_('OpenClash DNS hijack packets: IPv4 %d / IPv6 %d').format(oc.dns_hijack_v4_packets || 0, oc.dns_hijack_v6_packets || 0),
						dnsTest ? ' · ' : '', dnsTest,
						gameTest ? ' ' : '', gameTest
					])
				]
			));

			/* 4. Console ACL & bypass */
			var bypList = oc.bypassed_consoles || [];
			var prxList = oc.proxied_consoles || [];
			var uciOnlyList = oc.uci_only_bypass_consoles || [];
			var aclBadge;
			if (uciOnlyList.length) aclBadge = badge('warn', _('Pending reload'));
			else if (bypList.length && !prxList.length) aclBadge = badge('ok', _('All bypassed (direct)'));
			else if (bypList.length && prxList.length) aclBadge = badge('info', _('Mixed bypass/proxy'));
			else if (prxList.length) aclBadge = badge(oc.fake_ip ? 'warn' : 'info', _('Routed via proxy'));
			else aclBadge = badge('off', _('No consoles'));

			var aclParts = [ _('ACL mode: %s').format(ocAclModeLabel(oc.lan_ac_mode)) ];
			if (bypList.length) aclParts.push(_('Bypassed in kernel (@lan_ac_black_ips): %s').format(bypList.join(', ')));
			if (uciOnlyList.length) aclParts.push(_('Configured in UCI only: %s').format(uciOnlyList.join(', ')));
			if (prxList.length) aclParts.push(_('Proxied consoles: %s (ps5block still runs first)').format(prxList.join(', ')));

			ocRows.push(statusRow(
				_('4. Console ACL & bypass'),
				aclBadge,
				[
					E('div', {}, aclParts.join(' · ')),
					E('div', { 'style': 'opacity:.85;font-size:90%;margin-top:2px' },
						_('Kernel IPv4 bypass hits (@lan_ac_black_ips): TCP %d packets · UDP %d packets').format(oc.bypass_tcp_packets || 0, oc.bypass_udp_packets || 0))
				]
			));

			/* 5. Dual-stack IPv6 protection */
			var v6Badge, v6Desc;
			if (!oc.lan_ipv6_on && !oc.ipv6_enable) {
				v6Badge = badge('info', _('IPv4 only'));
				v6Desc = _('LAN IPv6 and OpenClash IPv6 are disabled.');
			} else if (oc.v6_lan_shield) {
				v6Badge = badge('ok', _('Dual-stack covered'));
				v6Desc = _('LAN IPv6 RA/DHCPv6 and OpenClash IPv6 are active. ps5block enforces LAN-wide @upd6 drop + TCP RST (%d Sony IPv6 addresses, %d packets blocked) before OpenClash IPv6 chains, blocking PS5 updates without affecting other LAN devices\' IPv6.').format(
					(L.l3 || {}).v6 || 0, (L.l3 || {}).v6_packets || 0
				);
			} else if (st.mode !== 'ip') {
				v6Badge = badge('ok', _('Dual-stack covered'));
				v6Desc = _('Active mode (%s) matches IPv6 traffic natively alongside OpenClash IPv6.').format(modeLabel(st.mode));
			} else {
				v6Badge = badge('warn', _('IPv6 shield inactive'));
				v6Desc = _('LAN IPv6 is enabled in IP mode, but the @upd6 IPv6 shield is not active yet. Refresh L3 update server addresses.');
			}
			ocRows.push(statusRow(
				_('5. Dual-stack IPv6 protection'),
				v6Badge,
				[ E('div', {}, v6Desc) ]
			));
		}

		out.push(E('h3', {}, _('OpenClash adaptation & runtime status')), E('table', { 'class': 'table' }, ocRows));

		/* ---- live activity / interception records ---- */
		var activity = st.activity || [];
		var at = E('table', { 'class': 'table' }, [
			E('tr', { 'class': 'tr table-titles' }, [
				E('th', { 'class': 'th' }, _('Protocol')),
				E('th', { 'class': 'th' }, _('Console IP')),
				E('th', { 'class': 'th' }, _('Destination')),
				E('th', { 'class': 'th' }, _('Interception status')),
				E('th', { 'class': 'th' }, _('Packets')),
				E('th', { 'class': 'th' }, _('Downstream'))
			])
		]);
		if (!activity.length) {
			at.appendChild(E('tr', { 'class': 'tr placeholder' }, E('td', { 'class': 'td', 'colspan': 6 },
				E('em', {}, _('No active external connections or DNS interception records for monitored consoles right now.')))));
		} else {
			activity.forEach(function(a) {
				var stBadge;
				if (a.redirected)
					stBadge = badge('ok', _('DNS redirected → %s').format(a.reply_src));
				else if (a.blocked_ip)
					stBadge = badge('bad', _('Blocked L3 IP'));
				else
					stBadge = badge('off', a.state || '-');
				at.appendChild(E('tr', { 'class': 'tr' }, [
					E('td', { 'class': 'td' }, [ String(a.proto || '').toUpperCase() ]),
					E('td', { 'class': 'td' }, [ a.src ]),
					E('td', { 'class': 'td' }, [ E('code', {}, [ a.dst + ':' + a.dport ]) ]),
					E('td', { 'class': 'td' }, [ stBadge ]),
					E('td', { 'class': 'td' }, [ String(a.packets || 0) ]),
					E('td', { 'class': 'td' }, [ fmtBytes(a.bytes) ])
				]));
			});
		}
		out.push(E('h3', {}, _('Live console traffic & interception records')), at);

		/* ---- other system components: QCA ECM & legacy SSR Plus+ ---- */
		var ssr = I.ssrplus || {}, ecm = I.qca_ecm || {};
		var ssrModeMap = { w: _('whitelist'), b: _('blacklist'), all: _('all LAN') };
		var compItems = [];
		var ecmNote = !ecm.installed
			? E('li', {}, [ E('strong', {}, _('QCA NSS/ECM offload')), ': ', _('not present') ])
			: E('li', {}, [
				E('strong', {}, _('QCA NSS/ECM offload')), ': ',
				ecm.running ? badge('ok', _('running')) : badge('off', _('stopped')),
				' — ',
				_('compatible: hardware-offloaded flows are flushed automatically on apply and IP refresh so existing downloads cannot bypass nftables.')
			]);
		compItems.push(ecmNote);
		if (ssr.installed) {
			var ssrNote;
			if (!ssr.running && oc.running) {
				ssrNote = E('li', {}, [
					E('strong', {}, 'SSR Plus+'), ': ',
					badge('off', _('stopped')),
					' — ',
					_('inactive (proxy traffic is currently managed by OpenClash).')
				]);
			} else {
				var pList = (ssr.proxied_consoles || []);
				var ssrExtra = pList.length
					? _('Proxied consoles: %s (ps5block still runs first).').format(pList.join(', '))
					: _('No monitored console is routed through SSR Plus+.');
				ssrNote = E('li', {}, [
					E('strong', {}, 'SSR Plus+'), ': ',
					ssr.running ? badge('ok', _('running')) : badge('off', _('stopped')),
					' — ',
					_('compatible: ps5block runs before SSR Plus+ (priority -170/-160 vs 0), and dnsmasq block entries override gfw_list. Mode: %s. ').format(ssrModeMap[ssr.lan_mode] || ssr.lan_mode || '-'),
					ssrExtra
				]);
			}
			compItems.push(ssrNote);
		}
		out.push(E('h3', {}, _('Other system components')), E('ul', {}, compItems));

		return E('div', {}, out);
	},

	updateStatus: function() {
		var self = this;
		return callStatus().then(function(st) {
			var node = document.getElementById('ps5block-status');
			if (node) dom.content(node, self.renderStatus(st));
		});
	},

	renderHelp: function() {
		var steps = [
			[ _('Use IP mode behind a wireless repeater'), _('If your PS5 connects through a wireless repeater or AP bridge that rewrites client MAC addresses, choose "Consoles only (by IP address)" and bind the console\'s MAC(s) to a fixed IP in DHCP static leases.') ],
			[ _('Set DNS to "Automatic" (or router IP)'), _('PS5: Settings → Network → Settings → Set Up Internet Connection → your network → Advanced Settings → DNS Settings: Automatic (or set primary DNS to this router\'s IP). Manual external DNS is also forced back to the router.') ],
			[ _('Turn off automatic updates'), _('PS5: Settings → System → System Software → System Software Update and Settings → turn off "Download Update Files Automatically" and "Install Update Files Automatically".') ],
			[ _('Delete an update that was already downloaded'), _('The router cannot remove files that are already on the console. Delete any paused or partial update in PS5 Downloads/Uploads before it can be installed.') ],
			[ _('Check'), _('Open "Live console traffic & interception records" above or test system update on the PS5: update checks must fail immediately while local LAN transfers and payloads keep working.') ]
		];

		return E('div', { 'class': 'cbi-section' }, [
			E('h3', {}, _('How to set up the console')),
			E('ol', { 'style': 'margin-left:1.5em' }, steps.map(function(s) {
				return E('li', { 'style': 'margin-bottom:6px' }, [ E('strong', {}, s[0]), E('br'), s[1] ]);
			})),
			E('p', { 'style': 'opacity:.8' }, _('Limits: a console connected to another network (phone hotspot, another router) or updated from a USB drive is not covered by the router.'))
		]);
	},

	render: function(data) {
		var st = data[0], self = this, m, s, o;

		m = new form.Map('ps5block', null, null);

		/* ---------- settings ---------- */
		s = m.section(form.NamedSection, 'main', 'ps5block', _('Settings'));
		s.addremove = false;
		s.tab('general', _('General'));
		s.tab('jb_host', _('Local JB host'));
		s.tab('layers', _('Protection layers'));
		s.tab('advanced', _('Advanced'));

		o = s.taboption('general', form.Flag, 'enabled', _('Enable blocking'));
		o.rmempty = false;

		o = s.taboption('general', form.ListValue, 'mode', _('Blocking mode'),
			_('<b>Consoles by IP</b>: rules match console IPv4 addresses plus a LAN-wide IPv6 @upd6 shield (recommended when PS5 connects through a wireless repeater that rewrites MAC addresses). <b>Consoles by MAC</b>: match console MAC directly (direct wired/Wi-Fi to this router). <b>Whole network</b>: apply to every LAN client. Fully compatible with OpenClash and SSR Plus+.'));
		o.value('ip', _('Consoles only (by IP address, recommended for repeaters)'));
		o.value('mac', _('Consoles only (by MAC address)'));
		o.value('global', _('Whole network'));
		o.default = 'ip';

		o = s.taboption('general', form.Flag, 'autodetect', _('Detect consoles automatically'),
			_('Finds consoles by the Sony Interactive Entertainment MAC prefix and by device name (DHCP leases, static bindings, and ARP).'));
		o.default = '1';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('general', form.Flag, 'repeater_block', _('Temporary repeater shield (block all devices behind repeater)'),
			_('Temporarily applies all enabled blocking layers (DNS redirect, DoT/DoH, L3 IPv4/IPv6) to every device behind the wireless repeater by matching its Proxy-ARP MAC before OpenClash, without leaving IP mode. Ideal when plugging a new PS5 into the repeater via Ethernet before setting a fixed IP; turn off afterward.'));
		o.default = '0';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('general', form.DynamicList, 'repeater_mac', _('Repeater ARP MAC override (optional)'),
			_('Leave empty to auto-detect shared repeater ARP MAC(s) from the router ARP table. Specify MAC(s) manually only if you want to pin a repeater even when fewer than 2 devices are online behind it.'));
		o.datatype = 'macaddr';
		o.placeholder = _('Auto-detect shared repeater ARP MAC');
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');
		(((st && st.repeater_shield && st.repeater_shield.detected_macs) || [])).forEach(function(rm) {
			o.value(rm, '%s (%s)'.format(String(rm).toUpperCase(), _('auto-detected repeater ARP MAC')));
		});

		o = s.taboption('general', widgets.NetworkSelect, 'lan_iface', _('Networks'), _('Networks where consoles (or, in "Whole network" mode, all clients) are connected. Usually "lan".'));
		o.multiple = true;
		o.nocreate = true;
		o.default = 'lan';

		/* local transparent jailbreak host */
		o = s.taboption('jb_host', form.Flag, 'jb_host_enabled', _('Enable local transparent jailbreak host'),
			_('Host ElNino (14.00–14.42) and Relapse (≤ 13.60) directly on QWRT using lightweight uhttpd + PS5-only DNS (:5553) + nftables transparent redirect. Open PS5 User\'s Guide directly without external servers.'));
		o.default = '0';
		o.rmempty = false;

		o = s.taboption('jb_host', form.ListValue, 'jb_host_mode', _('Default entry mode'),
			_('<b>Auto-detect</b>: highlights ElNino for 14.xx or Relapse for ≤ 13.60 automatically by PS5 User-Agent. <b>ElNino only</b> / <b>Relapse only</b>: lock the landing page to a single exploit entry.'));
		o.value('auto', _('Auto-detect firmware (ElNino + Relapse)'));
		o.value('elnino', _('ElNino only (14.00–14.42)'));
		o.value('relapse', _('Relapse only (≤ 13.60)'));
		o.default = 'auto';

		o = s.taboption('jb_host', form.Value, 'jb_host_root', _('Static assets directory'),
			_('Directory on router storage containing index.html, elnino/, relapse/, and hb.js.'));
		o.placeholder = '/usr/share/ps5block/jb-host/www';
		o.default = '/usr/share/ps5block/jb-host/www';

		o = s.taboption('jb_host', form.Value, 'jb_host_http_port', _('HTTP service port'),
			_('High port on router LAN IP serving static jailbreak assets and connectivity checks (/netstart/icst, /networktest/*). Avoids LuCI port 80.'));
		o.datatype = 'range(1024,65535)';
		o.placeholder = '18080';
		o.default = '18080';

		o = s.taboption('jb_host', form.Value, 'jb_host_https_port', _('HTTPS downgrade port'),
			_('High port on router LAN IP with self-signed TLS that 302-redirects PS5 HTTPS User\'s Guide requests to plain HTTP. Avoids LuCI port 443.'));
		o.datatype = 'range(1024,65535)';
		o.placeholder = '18443';
		o.default = '18443';

		/* layers - console modes (ip / mac) */
		o = s.taboption('layers', form.Flag, 'dns_block', _('DNS block'), _('dnsmasq answers NXDOMAIN for the blocked PlayStation domains. Always network-wide and takes priority before OpenClash (:7874) and SSR Plus+ gfw_list.'));
		o.default = '1';

		o = s.taboption('layers', form.Flag, 'force_dns', _('DNS redirect'), _('Answer every external DNS request of the console from the router (plus forward leak drop), even with manual DNS on the console.'));
		o.default = '1';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('layers', form.DynamicList, 'dns_server', _('Force DNS to this server'),
			_('Send the console\'s non-blocked DNS queries to these server(s) instead of the router default. Leave empty to use the router\'s dnsmasq directly. Blocked domains are always denied.'));
		o.datatype = 'ipaddr';
		o.placeholder = _('router (dnsmasq)');
		o.depends('force_dns', '1');

		o = s.taboption('layers', form.Flag, 'dns_strict', _('Strict DNS'), _('Drop external port-53 DNS requests from the console directly instead of redirecting them. Enable only if the console is configured to use the router as DNS.'));
		o.default = '0';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('layers', form.Flag, 'block_dot', _('Block DoT / DoQ'), _('Drop encrypted DNS on port 853.'));
		o.default = '1';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('layers', form.Flag, 'block_doh', _('Block DoH resolvers'), _('Drop connections to well-known public DNS-over-HTTPS resolvers.'));
		o.default = '1';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		o = s.taboption('layers', form.Flag, 'l3_block', _('Block update servers by IP (L3)'), _('Drop update and CDN server addresses directly (with inbound TCP reset to kill active downloads).'));
		o.default = '1';
		o.depends('mode', 'ip');
		o.depends('mode', 'mac');

		/* layers - whole network mode */
		o = s.taboption('layers', form.Flag, 'global_force_dns', _('DNS redirect'), _('Answer every DNS request in the network from the router.'));
		o.default = '1'; o.depends('mode', 'global');
		o = s.taboption('layers', form.Flag, 'global_dns_strict', _('Strict DNS'), _('Drop DNS requests to external servers for every client. Devices with manual DNS lose name resolution; enable only if needed.'));
		o.default = '0'; o.depends('mode', 'global');
		o = s.taboption('layers', form.Flag, 'global_block_dot', _('Block DoT / DoQ'), _('Drop port 853 for every client. Browsers and phones with "Private DNS" fall back to normal DNS.'));
		o.default = '0'; o.depends('mode', 'global');
		o = s.taboption('layers', form.Flag, 'global_block_doh', _('Block DoH resolvers'), _('Drop connections to public DoH resolvers for every client. Some apps may show DNS errors before falling back.'));
		o.default = '0'; o.depends('mode', 'global');
		o = s.taboption('layers', form.Flag, 'global_l3_block', _('Block update servers by IP (L3)'), _('Update servers share CDN addresses with other sites; for the whole network this can block unrelated content. Off by default.'));
		o.default = '0'; o.depends('mode', 'global');

		/* advanced */
		o = s.taboption('advanced', form.Value, 'refresh_interval', _('Refresh interval (minutes)'), _('How often the update server address list and the console list are refreshed.'));
		o.datatype = 'range(5,1440)';
		o.default = '20';

		o = s.taboption('advanced', form.Value, 'payload_port', _('Payload port'), _('TCP port the console\'s homebrew payload loader listens on. Default 9021. Used by the "Send payload" button in the console list.'));
		o.datatype = 'port';
		o.placeholder = '9021';
		o.default = '9021';

		o = s.taboption('advanced', form.ListValue, 'blocklist', _('What to block (DNS)'),
			_('<b>Updates only</b>: system software update servers; games, the store and PSN keep working. <b>All PSN servers</b>: also blocks game updates, downloads, store, sign-in and social — the console is cut off from Sony. <b>Custom</b>: only the list below.'));
		o.value('updates', _('Updates only (recommended)'));
		o.value('all', _('All PSN servers'));
		o.value('custom', _('Custom list only'));
		o.default = 'all';

		o = s.taboption('advanced', form.DynamicList, 'domain', _('Extra blocked domains'), _('Blocked together with all subdomains, on top of the preset above (for "Custom", this is the whole list).'));
		o.datatype = 'hostname';

		o = s.taboption('advanced', form.DynamicList, 'resolver', _('Resolvers for the address list'), _('Public DNS servers the router asks for update server addresses.'));
		o.datatype = 'ipaddr';

		/* ---------- consoles ---------- */
		s = m.section(form.GridSection, 'console', _('Consoles added by hand'),
			_('Add a console by IP address and/or MAC address, or exclude a detected console by turning "Block" off. Behind a wireless repeater, fill in the console\'s fixed IP address.'));
		s.anonymous = true;
		s.addremove = true;
		s.nodescriptions = true;

		o = s.option(form.Flag, 'enabled', _('Block'));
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
				o.value(c.ip, '%s (%s%s)'.format(c.ip, c.hostname !== '*' ? c.hostname : _('Unnamed device'), c.via_repeater ? ', ' + _('via repeater') : ''));
		});

		o = s.option(form.Value, 'mac', _('MAC address'));
		o.datatype = 'macaddr';
		o.rmempty = true;
		((st && st.consoles) || []).forEach(function(c) {
			if (c.detected_by !== 'manual' && c.mac && c.mac !== '-')
				o.value(c.mac, '%s (%s, %s)'.format(c.mac.toUpperCase(), consoleLabel(c), c.ip));
		});
		((st && st.clients) || []).forEach(function(c) {
			if (!c.via_repeater && c.mac && c.mac !== '-' && !((st && st.consoles) || []).some(function(console) { return console.mac === c.mac; }))
				o.value(c.mac, '%s (%s, %s)'.format(c.mac.toUpperCase(), c.hostname !== '*' ? c.hostname : _('Unnamed device'), c.ip));
		});

		return m.render().then(function(mapEl) {
			var statusNode = E('div', { 'id': 'ps5block-status', 'class': 'cbi-section' }, self.renderStatus(st));
			poll.add(function() { return self.updateStatus(); }, 10);

			return E([], [
				E('h2', {}, _('PS5 Update Block')),
				E('div', { 'class': 'cbi-map-descr' }, _('Blocks PlayStation 5 system and game updates on the router with IP/MAC modes, OpenClash & dual-stack IPv6 adaptation, fw4 persistence, and QCA ECM offload flushing.')),
				statusNode,
				mapEl,
				self.renderHelp()
			]);
		});
	}
});
