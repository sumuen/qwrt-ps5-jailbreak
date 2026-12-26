#!/usr/bin/env python3
"""Merge new Simplified Chinese translations into LuCI ps5block.zh-cn.lmo and verify 100% coverage."""
import json
import os
import re
import struct

def sfh_hash(data: bytes) -> int:
    if not data:
        return 0
    length = len(data)
    h = length & 0xFFFFFFFF
    rem = length & 3
    n = length >> 2
    idx = 0
    for _ in range(n):
        h = (h + (data[idx] | (data[idx + 1] << 8))) & 0xFFFFFFFF
        tmp = (((data[idx + 2] | (data[idx + 3] << 8)) << 11) ^ h) & 0xFFFFFFFF
        h = (((h << 16) & 0xFFFFFFFF) ^ tmp) & 0xFFFFFFFF
        h = (h + (h >> 11)) & 0xFFFFFFFF
        idx += 4
    if rem == 3:
        h = (h + (data[idx] | (data[idx + 1] << 8))) & 0xFFFFFFFF
        h = (h ^ ((h << 16) & 0xFFFFFFFF)) & 0xFFFFFFFF
        c = data[idx + 2]
        if c >= 128:
            c -= 256
        h = (h ^ ((c << 18) & 0xFFFFFFFF)) & 0xFFFFFFFF
        h = (h + (h >> 11)) & 0xFFFFFFFF
    elif rem == 2:
        h = (h + (data[idx] | (data[idx + 1] << 8))) & 0xFFFFFFFF
        h = (h ^ ((h << 11) & 0xFFFFFFFF)) & 0xFFFFFFFF
        h = (h + (h >> 17)) & 0xFFFFFFFF
    elif rem == 1:
        c = data[idx]
        if c >= 128:
            c -= 256
        h = (h + c) & 0xFFFFFFFF
        h = (h ^ ((h << 10) & 0xFFFFFFFF)) & 0xFFFFFFFF
        h = (h + (h >> 1)) & 0xFFFFFFFF
    h = (h ^ ((h << 3) & 0xFFFFFFFF)) & 0xFFFFFFFF
    h = (h + (h >> 5)) & 0xFFFFFFFF
    h = (h ^ ((h << 4) & 0xFFFFFFFF)) & 0xFFFFFFFF
    h = (h + (h >> 17)) & 0xFFFFFFFF
    h = (h ^ ((h << 25) & 0xFFFFFFFF)) & 0xFFFFFFFF
    h = (h + (h >> 6)) & 0xFFFFFFFF
    return h


NEW_ZH = {
    "PS5 Update Block": "PS5 更新拦截",
    "consoles by IP": "仅游戏主机（按 IP）",
    'No console IP addresses to block yet. Add your console IP address (e.g. 192.168.1.50) in the "Consoles added by hand" section below or bind its MAC in DHCP static leases.':
        "当前还没有可拦截的主机 IP 地址。请在下方“手动添加的主机”中填写主机 IP（例如 192.168.1.50），或在 DHCP 静态分配中绑定主机 MAC。",
    'Console %s arrives at this router with wireless repeater MAC %s instead of its own MAC. MAC-based rules cannot match it! Switch "Blocking mode" to "Consoles only (by IP address)".':
        "主机 %s 经无线中继连接主路由，到达主路由的源 MAC 已被改写为中继 MAC %s，按 MAC 匹配的规则无法生效！请将“拦截模式”切换为“仅游戏主机（按 IP 地址，无线中继推荐）”。",
    "Console %s is currently routed through SSR Plus+. ps5block runs before SSR Plus+ (priority -170/-160 vs 0), so update blocking still takes effect first.":
        "主机 %s 当前处于 SSR Plus+ 代理范围内。本插件规则在 SSR Plus+ 之前执行（优先级 -170/-160 对比 0），更新拦截仍会优先生效。",
    "LAN IPv6 RA/DHCPv6 is enabled while using IPv4-only IP mode. Disable LAN IPv6 assignment if the console can obtain a global IPv6 address.":
        "当前使用仅匹配 IPv4 的“按 IP 拦截”模式，但局域网开启了 IPv6 RA/DHCPv6 下发。若主机可获取公网 IPv6，建议关闭局域网 IPv6 下发以防绕过。",
    "fw4 persisted": "已持久化到 fw4",
    "Blocked (by IP)": "已拦截（按 IP）",
    "via repeater": "经无线中继",
    "Repeater ARP MAC: %s": "中继 ARP MAC：%s",
    "Add by IP": "按 IP 添加",
    "These devices come from DHCP leases, static bindings, and the ARP table. Match the IP or MAC shown on your PS5, then add that device; devices behind a wireless repeater are marked accordingly.":
        "以下设备来自 DHCP 租约、静态地址绑定与 ARP 表。对照 PS5 上显示的 IP 或 MAC 添加对应设备；经无线中继接入的设备会自动标注，避免误添中继共享 MAC。",
    "game update domain does not resolve": "游戏更新域名已阻断",
    "game update domain still resolves!": "游戏更新域名仍可解析！",
    "Redirected packets: %d": "已重定向请求包：%d",
    "Leaked DNS dropped: %d": "漏网 DNS 丢弃：%d",
    'dnsmasq answers "domain does not exist" for PlayStation update and PSN servers.':
        "由 dnsmasq 对 PlayStation 系统更新、游戏补丁及 PSN 域名直接返回“域名不存在（NXDOMAIN）”。",
    "Any external DNS request (port 53) is forced to the router, and leaked forwarded DNS is dropped in forward guard.":
        "主机发往任何外部服务器（53 端口）的 DNS 请求都会被强行重定向到主路由，并在转发链丢弃任何存量漏网的外部 53 流量。",
    "Drop console DNS requests to external servers directly instead of redirecting them.":
        "直接丢弃主机发往外部服务器的 53 端口 DNS 请求（不做重定向）；仅在主机已设为使用主路由 DNS 时建议开启。",
    "Update and CDN server IP addresses are dropped outbound and TCP-reset inbound.":
        "直接拦截索尼更新与下载 CDN 服务器 IP（出向丢弃、入向发 TCP RST 立即切断存量下载）。",
    "QCA ECM hardware-offloaded connections flushed.": "已刷新高通 QCA ECM 硬件加速连接表。",
    "Flush hardware offload (QCA ECM)": "刷新硬件加速连接（QCA ECM）",
    "Protocol": "协议",
    "Console IP": "主机 IP",
    "Destination": "目标地址",
    "Interception status": "拦截 / 转发状态",
    "Packets": "数据包数",
    "Downstream": "下行流量",
    "No active external connections or DNS interception records for monitored consoles right now.":
        "当前受监控主机暂无活跃的外网连接或 DNS 重定向记录。",
    "DNS redirected → %s": "DNS 已劫持 → %s",
    "Blocked L3 IP": "已命中 L3 黑名单 IP",
    "Live console traffic & interception records": "主机实时连接与拦截记录",
    "whitelist": "白名单模式",
    "blacklist": "黑名单模式",
    "all LAN": "全内网代理",
    "Proxied consoles: %s (ps5block still runs first).": "处于代理名单中的主机：%s（更新拦截仍优先生效）。",
    "No monitored console is routed through SSR Plus+.": "当前受监控主机均未经过 SSR Plus+ 代理。",
    "compatible: ps5block runs before SSR Plus+ (priority -170/-160 vs 0), and dnsmasq block entries override gfw_list. Mode: %s. ":
        "兼容：本插件防火墙优先于 SSR Plus+ 执行（优先级 -170/-160 对比 0），且 dnsmasq 拦截规则优先于 gfw_list。当前访问控制：%s。",
    "QCA NSS/ECM offload": "高通硬件加速（QCA NSS/ECM）",
    "not present": "未启用 / 不存在",
    "compatible: hardware-offloaded flows are flushed automatically on apply and IP refresh so existing downloads cannot bypass nftables.":
        "兼容：应用规则或刷新黑名单 IP 时自动清理硬件加速存量流，防止已在进行的下载绕过防火墙。",
    "Use IP mode behind a wireless repeater": "无线中继环境下使用“按 IP 拦截”模式",
    'If your PS5 connects through a wireless repeater or AP bridge that rewrites client MAC addresses, choose "Consoles only (by IP address)" and bind the console\'s MAC(s) to a fixed IP in DHCP static leases.':
        "如果 PS5 经无线中继或网桥连接主路由（中继会改写下游设备 MAC），请选择“仅游戏主机（按 IP 地址）”模式，并在 DHCP 静态分配中将 PS5 有线/无线 MAC 绑定到固定 IP。",
    'Set DNS to "Automatic" (or router IP)': "将 PS5 的 DNS 设为“自动”（或主路由 IP）",
    "PS5: Settings → Network → Settings → Set Up Internet Connection → your network → Advanced Settings → DNS Settings: Automatic (or set primary DNS to this router's IP). Manual external DNS is also forced back to the router.":
        "PS5 路径：设定 → 网络 → 设定 → 设定互联网连接 → 当前网络 → 高级设定 → DNS 设定选“自动”（或手动填主路由 IP）。即使 PS5 手动填了外部 DNS，主路由也会强制劫持回来。",
    "The router cannot remove files that are already on the console. Delete any paused or partial update in PS5 Downloads/Uploads before it can be installed.":
        "路由器无法删除主机里已下载的文件。若 PS5 之前已拉取部分更新，请先在 PS5“下载/上传”中取消并删除对应任务。",
    'Open "Live console traffic & interception records" above or test system update on the PS5: update checks must fail immediately while local LAN transfers and payloads keep working.':
        "可直接在上方“主机实时连接与拦截记录”查看实时劫持情况，或在 PS5 测试系统更新（应立即报错失败），局域网传游戏与发送载荷不受影响。",
    '<b>Consoles by IP</b>: rules match console IPv4 addresses only (recommended when PS5 connects through a wireless repeater that rewrites MAC addresses). <b>Consoles by MAC</b>: match console MAC directly (direct wired/Wi-Fi to this router). <b>Whole network</b>: apply to every LAN client. Fully compatible with SSR Plus+.':
        "<b>按 IP 拦截（推荐）</b>：仅按主机 IPv4 匹配，专为客厅无线中继改写 MAC 的场景设计，不误伤中继下其它设备。<b>按 MAC 拦截</b>：仅适用于直连主路由的主机。<b>整个网络</b>：对所选局域网所有设备生效。三种模式均完整兼容 SSR Plus+。",
    "Consoles only (by IP address, recommended for repeaters)": "仅游戏主机（按 IP 地址，无线中继推荐）",
    "Finds consoles by the Sony Interactive Entertainment MAC prefix and by device name (DHCP leases, static bindings, and ARP).":
        "根据索尼交互娱乐 MAC 前缀与设备名自动发现主机（同时读取 DHCP 租约、静态绑定与 ARP 表）。",
    'Networks where consoles (or, in "Whole network" mode, all clients) are connected. Usually "lan".':
        "主机所在的局域网接口（全网模式下代表所有客户端所在接口），通常选 lan 即可。",
    "dnsmasq answers NXDOMAIN for the blocked PlayStation domains. Always network-wide and takes priority over SSR Plus+ gfw_list.":
        "由 dnsmasq 对屏蔽列表中的 PlayStation 域名返回 NXDOMAIN（全网生效，且优先级高于 SSR Plus+ 的 gfw_list）。",
    "Answer every external DNS request of the console from the router (plus forward leak drop), even with manual DNS on the console.":
        "将主机发往外部服务器的全部 53 端口 DNS 请求强制重定向至主路由（并附带转发链漏网丢弃），即使主机手动设置了外部 DNS 也能拦截。",
    "Send the console's non-blocked DNS queries to these server(s) instead of the router default. Leave empty to use the router's dnsmasq directly. Blocked domains are always denied.":
        "将主机未被屏蔽的 DNS 查询转发到指定上游服务器；留空则直接使用主路由默认 dnsmasq。黑名单域名始终会被拦截。",
    "Drop external port-53 DNS requests from the console directly instead of redirecting them. Enable only if the console is configured to use the router as DNS.":
        "直接丢弃主机发往外部服务器的 53 端口 DNS 请求，不做重定向。仅当主机已明确使用主路由 DNS 时再开启。",
    "Drop update and CDN server addresses directly (with inbound TCP reset to kill active downloads).":
        "直接按 IP 阻断索尼更新及游戏下载 CDN 服务器（入向返回 TCP RST，立即切断存量下载流）。",
    "Answer every DNS request in the network from the router.":
        "将所选局域网内所有设备的外部 53 端口 DNS 请求强制重定向到主路由。",
    "<b>Updates only</b>: system software update servers; games, the store and PSN keep working. <b>All PSN servers</b>: also blocks game updates, downloads, store, sign-in and social — the console is cut off from Sony. <b>Custom</b>: only the list below.":
        "<b>仅拦截系统更新</b>：仅屏蔽系统固件更新服务器，保留游戏补丁/商店/PSN。<b>屏蔽所有 PSN 服务器</b>：同时屏蔽系统更新、游戏更新下载、商店、登录与社交（彻底断绝索尼服务器）。<b>仅自定义列表</b>：只屏蔽下方填写的域名。",
    'Add a console by IP address and/or MAC address, or exclude a detected console by turning "Block" off. Behind a wireless repeater, fill in the console\'s fixed IP address.':
        "可按 IP 地址和/或 MAC 地址手动添加主机，或取消勾选“拦截”来排除指定主机。若主机接在无线中继后面，请务必填写主机的固定 IP 地址。",
    'OpenClash DNS redirect is set to firewall hijack (mode 2), bypassing dnsmasq! Switch OpenClash "Redirect Local DNS" to dnsmasq upstream (mode 1) so ps5block DNS rules intercept Sony domains first.':
        "OpenClash 的本地 DNS 重定向当前为防火墙直劫模式（mode 2），会绕过 dnsmasq 导致本插件域名屏蔽失效！请将 OpenClash 的“重定向本地 DNS”改为 dnsmasq 上游模式（mode 1）。",
    "Console %s is configured in OpenClash LAN blacklist bypass, but is not yet active in the live kernel nftables set (@lan_ac_black_ips). Reload OpenClash to apply.":
        "主机 %s 已写入 OpenClash 局域网绕过配置，但尚未生效到内核 nftables 集合（@lan_ac_black_ips）。请重载或重启 OpenClash 使其生效。",
    "Console %s is routed through OpenClash in Fake-IP mode. Add its IP to OpenClash LAN blacklist bypass or switch OpenClash to Redir-Host mode so L3 update-server IP blocking stays accurate.":
        "主机 %s 当前在 OpenClash 的 Fake-IP 模式下走代理。建议将该主机 IP 加入 OpenClash 局域网黑名单绕过，或将 OpenClash 切为 Redir-Host 真 IP 模式，以确保 L3 更新服务器 IP 拦截精准生效。",
    "Console %s is currently routed through OpenClash. ps5block runs before OpenClash (priority -170/-160 vs -150/-100), so update blocking still takes effect first.":
        "主机 %s 当前处于 OpenClash 代理范围内。本插件规则先于 OpenClash 执行（优先级 -170/-160 对比 -150/-100），更新拦截仍会优先生效。",
    "LAN IPv6 RA/DHCPv6 is enabled in IPv4 IP mode, and the LAN IPv6 @upd6 L3 shield is not active yet. Enable L3 blocking and refresh the update server IP list.":
        "局域网已开启 IPv6 RA/DHCPv6 下发，当前“按 IP 拦截”模式下尚未加载全 LAN 的 IPv6 @upd6 兜底拦截规则。请启用第 6 层 L3 拦截并刷新更新服务器 IP 列表。",
    "TPROXY (TCP+UDP)": "TPROXY（TCP+UDP）",
    "Redirect (TCP) + TPROXY (UDP)": "Redirect（TCP）+ TPROXY（UDP）",
    "Mix (Redirect+TUN)": "混合（Redirect+TUN）",
    "TUN": "TUN",
    "blacklist bypass (lan_ac_mode=0)": "黑名单绕过（lan_ac_mode=0）",
    "whitelist proxy (lan_ac_mode=1)": "白名单代理（lan_ac_mode=1）",
    "all LAN (no ACL filter)": "全内网代理（未限 ACL）",
    "OpenClash adapted": "OpenClash 适配正常",
    "OpenClash needs attention": "OpenClash 需检查",
    "IPv6 @upd6 shield": "IPv6 @upd6 盾已生效",
    "OC bypassed": "OC 已绕过",
    "Bypassed in OpenClash kernel ACL (@lan_ac_black_ips); IPv4 goes direct without proxy.":
        "已命中 OpenClash 内核黑名单集合（@lan_ac_black_ips），IPv4 流量直连不走代理。",
    "OC bypass pending": "OC 绕过待生效",
    "Configured in OpenClash UCI, not yet active in kernel nftables set.":
        "仅写入了 OpenClash 配置，尚未加载到内核 nftables 集合。",
    "via OpenClash": "经 OC 代理",
    "Routed through OpenClash; ps5block (-170/-160) still runs before OpenClash (-150/-100).":
        "经 OpenClash 代理转发；ps5block（-170/-160）仍先于 OpenClash（-150/-100）完成拦截。",
    "Addresses: %d IPv4, %d IPv6. Updated: %s (every %d min). Dropped: %d (IPv4: %d, IPv6: %d)":
        "已收录地址：%d 个 IPv4，%d 个 IPv6。上次更新：%s（每 %d 分钟）。已拦截：%d（IPv4: %d，IPv6: %d）",
    "LAN IPv6 shield active": "全 LAN IPv6 兜底已开启",
    "In IP mode, @upd6 is enforced across br-lan so consoles cannot bypass via dynamic IPv6.":
        "按 IP 模式下已对整个 br-lan 强制拦截索尼 @upd6 更新地址，防止主机通过动态 IPv6 绕过。",
    "OpenClash adaptation & runtime status": "OpenClash 适配与运行联动",
    "OpenClash status": "OpenClash 状态",
    "Not installed": "未安装",
    "OpenClash is not installed on this router.": "本路由器未安装 OpenClash。",
    "Stopped": "已停止",
    "OpenClash is installed (%s) but not currently running.": "已安装 OpenClash（%s），当前未运行。",
    "1. Core & proxy mode": "1. 核心与代理模式",
    "Running (Fake-IP)": "运行中（Fake-IP）",
    "Running": "运行中",
    "Core: %s (%d MiB) · Mode: %s / %s · IPv6: %s": "内核：%s（%d MiB）· 模式：%s / %s · IPv6：%s",
    "Fake-IP mode active: proxied devices resolve to 198.18.0.0/16. Keep consoles bypassed in OpenClash ACL so L3 IP blocking sees real Sony IPs.":
        "当前为 Fake-IP 模式：代理设备解析为 198.18.0.0/16 假 IP，请确保主机在 OpenClash 访问控制中已绕过，以便 L3 精准匹配真实索尼 IP。",
    "Redir-Host real-IP mode active: destination IPs stay real, so ps5block L3 IP blocking matches Sony update servers accurately.":
        "当前为 Redir-Host 真 IP 模式：目标地址保持真实 IP，ps5block 第 6 层 L3 黑名单可精准拦截索尼更新服务器。",
    "Active fw4 chains: %s": "已加载 fw4 链：%s",
    "2. Firewall hook order": "2. 防火墙钩子执行顺序",
    "ps5block first": "ps5block 优先拦截",
    "ps5block prerouting hooks execute ahead of OpenClash TPROXY/Redirect and DNS hijack, so update traffic is dropped before entering the proxy.":
        "ps5block 的 prerouting 钩子先于 OpenClash 透明代理与 DNS 劫持执行，索尼更新流量在进入代理前即被丢弃。",
    "1. ps5block filter (-170)": "1. ps5block 过滤 (-170)",
    "2. ps5block DNS (-160)": "2. ps5block DNS 劫持 (-160)",
    "3. OpenClash UDP (-150)": "3. OpenClash UDP TPROXY (-150)",
    "4. OpenClash TCP/DNS (-100)": "4. OpenClash TCP/DNS (-100)",
    "5. ps5block forward (-10)": "5. ps5block forward 兜底 (-10)",
    "3. DNS chain cooperation": "3. DNS 链路协同",
    "Cooperating": "协同正常",
    "Bypass risk": "存在绕过风险",
    "DNS redirect off": "未开启 DNS 重定向",
    "Check needed": "需检查",
    "dnsmasq listens on :53 first (blocking Sony domains with NXDOMAIN), then forwards allowed queries to OpenClash :%s (%s).":
        "由 dnsmasq 守 53 端口先拦截索尼域名（返回 NXDOMAIN），非屏蔽域名再转发至 OpenClash :%s（%s）。",
    "upstream verified": "上游链路已核实",
    "upstream not detected": "未检测到上游指向",
    "OpenClash firewall hijack redirects :53 directly to :%s, bypassing dnsmasq! Change OpenClash DNS redirect to dnsmasq mode (1).":
        "OpenClash 防火墙直劫已将 53 端口直接转至 :%s，绕过了 dnsmasq！请改为 dnsmasq 上游模式（1）。",
    "OpenClash local DNS redirect is disabled (mode=%s).": "OpenClash 本地 DNS 重定向未开启（mode=%s）。",
    "OpenClash DNS hijack packets: IPv4 %d / IPv6 %d": "OpenClash DNS 劫持命中：IPv4 %d 包 / IPv6 %d 包",
    "4. Console ACL & bypass": "4. 主机访问控制与绕过",
    "Pending reload": "待重载生效",
    "All bypassed (direct)": "全部已绕过（直连）",
    "Mixed bypass/proxy": "部分绕过 / 部分代理",
    "Routed via proxy": "经代理（拦截仍优先）",
    "No consoles": "无监控主机",
    "ACL mode: %s": "访问控制模式：%s",
    "Bypassed in kernel (@lan_ac_black_ips): %s": "内核集合已绕过（@lan_ac_black_ips）：%s",
    "Configured in UCI only: %s": "仅写入配置未进内核：%s",
    "Proxied consoles: %s (ps5block still runs first)": "经 OpenClash 代理的主机：%s（ps5block 仍优先生效）",
    "Kernel IPv4 bypass hits (@lan_ac_black_ips): TCP %d packets · UDP %d packets":
        "内核 IPv4 绕过放行计数（@lan_ac_black_ips）：TCP %d 包 · UDP %d 包",
    "5. Dual-stack IPv6 protection": "5. 双栈 IPv6 防护协同",
    "IPv4 only": "仅 IPv4",
    "LAN IPv6 and OpenClash IPv6 are disabled.": "局域网 IPv6 与 OpenClash IPv6 均未开启。",
    "Dual-stack covered": "双栈全覆盖",
    "LAN IPv6 RA/DHCPv6 and OpenClash IPv6 are active. ps5block enforces LAN-wide @upd6 drop + TCP RST (%d Sony IPv6 addresses, %d packets blocked) before OpenClash IPv6 chains, blocking PS5 updates without affecting other LAN devices' IPv6.":
        "局域网 IPv6 与 OpenClash IPv6 已启用。ps5block 在 OpenClash IPv6 链之前对 br-lan 强制执行 @upd6 丢弃与入向 TCP RST（收录 %d 个索尼 IPv6 地址，已拦截 %d 包），封死 PS5 借 IPv6 偷更且不影响局域网其他设备正常使用 IPv6。",
    "Active mode (%s) matches IPv6 traffic natively alongside OpenClash IPv6.":
        "当前模式（%s）原生匹配 IPv6 流量，已与 OpenClash IPv6 协同覆盖。",
    "IPv6 shield inactive": "IPv6 兜底未就绪",
    "LAN IPv6 is enabled in IP mode, but the @upd6 IPv6 shield is not active yet. Refresh L3 update server addresses.":
        "局域网已开启 IPv6，但按 IP 模式下的 @upd6 兜底拦截尚未生效，请刷新 L3 更新服务器地址列表。",
    "Other system components": "其他系统组件兼容性",
    "inactive (proxy traffic is currently managed by OpenClash).": "已停用（当前代理已由 OpenClash 接管，无冲突）。",
    '<b>Consoles by IP</b>: rules match console IPv4 addresses plus a LAN-wide IPv6 @upd6 shield (recommended when PS5 connects through a wireless repeater that rewrites MAC addresses). <b>Consoles by MAC</b>: match console MAC directly (direct wired/Wi-Fi to this router). <b>Whole network</b>: apply to every LAN client. Fully compatible with OpenClash and SSR Plus+.':
        "<b>按 IP 拦截（推荐）</b>：按主机 IPv4 匹配并附带全 LAN 索尼 IPv6 @upd6 兜底盾，专为客厅无线中继改写 MAC 的双栈环境设计，不误伤中继下其它设备。<b>按 MAC 拦截</b>：仅适用于直连主路由的主机。<b>整个网络</b>：对所选局域网所有设备生效。三种模式均完整兼容 OpenClash 与 SSR Plus+。",
    "dnsmasq answers NXDOMAIN for the blocked PlayStation domains. Always network-wide and takes priority before OpenClash (:7874) and SSR Plus+ gfw_list.":
        "由 dnsmasq 对屏蔽列表中的 PlayStation 域名返回 NXDOMAIN（全网生效，优先级高于 OpenClash :7874 与 SSR Plus+ 的 gfw_list）。",
    "Blocks PlayStation 5 system and game updates on the router with IP/MAC modes, OpenClash & dual-stack IPv6 adaptation, fw4 persistence, and QCA ECM offload flushing.":
        "在主路由端拦截 PS5 系统与游戏更新，原生支持无线中继按 IP 拦截、OpenClash 与双栈 IPv6 适配展示、fw4 防火墙持久化与高通 ECM 硬件加速自动刷新。",
    'Temporary repeater shield is enabled, but no shared repeater ARP MAC was detected or configured yet. Connect a device behind the repeater or specify the repeater MAC in "Settings → General".':
        "已开启“临时屏蔽中继下全部设备”，但当前尚未检测到共享中继 ARP MAC 也未手动指定。请确保中继下有设备在线，或在“设置 → 常规”中手动指定中继 MAC。",
    "Updates are blocked for %d console(s) + all repeater devices": "已拦截 %d 台主机 + 中继下全部设备的更新",
    "Temporarily block PlayStation updates for every device behind repeater MAC %s regardless of IP (useful before setting a static IP on a newly wired PS5).":
        "临时拦截中继 MAC %s 下全部设备的 PlayStation 更新（不限 IP，适合新插网线但还没配固定 IP 的 PS5）。",
    "Temporarily block PlayStation updates for every device behind wireless repeater(s) regardless of IP.":
        "临时拦截无线中继下全部设备的 PlayStation 更新（不限 IP）。",
    "Temporary repeater shield enabled: all devices behind the repeater are now blocked from PlayStation updates.":
        "已开启临时中继屏蔽：中继下全部设备现已禁止访问 PlayStation 更新服务器。",
    "Temporary repeater shield disabled: restored normal console-only blocking.":
        "已关闭临时中继屏蔽：已恢复仅按主机列表拦截。",
    "Disable repeater shield": "关闭临时中继屏蔽",
    "Shield repeater devices": "临时屏蔽中继设备",
    "Repeater shield ON": "中继全拦开启",
    "Temporary repeater shield is active for MAC %s (%d LAN device(s) behind repeater, %d packets intercepted). Any newly wired PS5 on this repeater is blocked from updates even before setting a static IP. Turn it off once the console IP is configured.":
        "正在对中继 MAC %s 生效（检测到中继下 %d 台局域网设备，已拦截 %d 包）。此时新插网线到中继的 PS5 即使还没配固定 IP 也不会偷更；配好固定 IP 后点击右侧关闭即可。",
    "Temporary repeater shield is turned on, waiting for a repeater ARP MAC to load into firewall rules.":
        "已开启临时中继屏蔽，正在等待检测或加载中继 ARP MAC 到防火墙规则。",
    "Temporary repeater shield ON: ": "临时中继全拦已开启：",
    "Turn off repeater shield": "一键关闭中继屏蔽",
    "Temporary repeater shield (block all devices behind repeater)": "临时屏蔽中继下全部设备",
    "Temporarily applies all enabled blocking layers (DNS redirect, DoT/DoH, L3 IPv4/IPv6) to every device behind the wireless repeater by matching its Proxy-ARP MAC before OpenClash, without leaving IP mode. Ideal when plugging a new PS5 into the repeater via Ethernet before setting a fixed IP; turn off afterward.":
        "保持“按 IP 拦截”模式不变，在 OpenClash 之前按中继器的 Proxy-ARP MAC 对中继下全部设备临时启用各拦截层（DNS 劫持、DoT/DoH、L3 IPv4/IPv6）。适合新插网线连中继且尚未配固定 IP 时防偷更，配好 IP 后关闭即可。",
    "Repeater ARP MAC override (optional)": "指定中继 ARP MAC（可选）",
    "Leave empty to auto-detect shared repeater ARP MAC(s) from the router ARP table. Specify MAC(s) manually only if you want to pin a repeater even when fewer than 2 devices are online behind it.":
        "留空则自动从主路由 ARP 表识别共享中继 MAC；仅当希望中继下在线设备不足 2 台时仍锁定指定中继才需手动填写。",
    "Auto-detect shared repeater ARP MAC": "自动识别共享中继 ARP MAC",
    "auto-detected repeater ARP MAC": "自动识别的中继 ARP MAC",
    "Local transparent jailbreak host is enabled, but the static bundle directory %s is missing index.html. Check storage mount or directory path in Settings.":
        "已开启本地透明越狱托管，但静态资产目录 %s 下未找到 index.html。请检查存储挂载或下方设置中的目录路径。",
    "Local transparent jailbreak host is enabled, but one or more local daemons (HTTP/HTTPS/DNS) are not running. Press \"Re-apply rules\" to restart them.":
        "已开启本地透明越狱托管，但部分本地服务（HTTP / HTTPS / PS5 专用 DNS）未运行。请点击“重新应用规则”重启服务。",
    "ElNino only (14.00–14.42)": "仅 ElNino（14.00–14.42）",
    "Relapse only (≤ 13.60)": "仅 Relapse（≤ 13.60）",
    "Auto-detect firmware (ElNino + Relapse)": "自动识别固件（ElNino + Relapse）",
    "Local JB host ON": "本地越狱托管运行中",
    "Local JB host needs attention": "本地越狱托管异常",
    "Ready": "已就绪",
    "Missing": "缺失",
    "Valid": "有效",
    "Not generated": "未生成",
    "1. Host service & mode": "1. 托管服务与入口模式",
    "Default entry mode: %s · Router LAN IP: %s": "默认入口模式：%s · 路由器内网 IP：%s",
    "HTTP :%d (%s) · HTTPS :%d (%s) · PS5 DNS :%d (%s)": "HTTP :%d（%s）· HTTPS :%d（%s）· PS5 专用 DNS :%d（%s）",
    "2. Static bundle directory": "2. 静态资产目录",
    "Zero-dependency offline bundle served directly from router storage (ElNino 14.00–14.42 + Relapse ≤ 13.60).":
        "完全离线运行于路由器本地存储的零依赖静态包（支持 14.00–14.42 ElNino 与 ≤ 13.60 Relapse）。",
    "3. Self-signed TLS & downgrade": "3. 自签 TLS 证书与降级策略",
    "Expires: %s": "到期时间：%s",
    "HTTPS :%d replies 302 Found to %s (preserving /elnino and /relapse paths) so PS5 WebKit and elfldr fetch payloads over plain HTTP without TLS errors.":
        "HTTPS :%d 对所有劫持请求直接返回 302 跳转至 %s（保留 /elnino 与 /relapse 路径），将 PS5 浏览器降级至明文 HTTP，避免自签证书阻断 /hb.js 与 autoload.elf 拉取。",
    "4. Transparent redirect & DNS hijack": "4. 透明引流与域名劫持",
    "nftables prerouting (-160) hits: HTTP :80→:%d (%d packets) · HTTPS :443→:%d (%d packets)":
        "nftables 透明引流（prerouting -160）命中：HTTP :80→:%d（%d 包）· HTTPS :443→:%d（%d 包）",
    "PS5-only hijacked domains (5): ": "仅对 PS5 生效的 5 个劫持域名：",
    "All other Sony update/CDN domains remain blocked; non-PS5 LAN devices are unaffected.":
        "其余所有索尼更新/下载域名继续严格封锁，局域网内非 PS5 设备零影响。",
    "Local transparent jailbreak host enabled.": "已开启本地透明越狱托管。",
    "Local transparent jailbreak host disabled.": "已关闭本地透明越狱托管。",
    "Disable local JB host": "关闭本地越狱托管",
    "Enable local JB host": "开启本地越狱托管",
    "Certificate regeneration failed: %s": "重新签发证书失败：%s",
    "Self-signed TLS certificate regenerated and HTTPS service reloaded.": "自签 TLS 证书已重新签发，HTTPS 托管服务已重载。",
    "Regenerate TLS cert": "重新签发证书",
    "Open preview page": "打开预览页",
    "Local transparent jailbreak host": "本地透明越狱托管",
    "Local JB host": "本地越狱托管",
    "Enable local transparent jailbreak host": "开启本地透明越狱托管",
    "Host ElNino (14.00–14.42) and Relapse (≤ 13.60) directly on QWRT using lightweight uhttpd + PS5-only DNS (:5553) + nftables transparent redirect. Open PS5 User's Guide directly without external servers.":
        "在 QWRT 路由器本机通过轻量 uhttpd + PS5 专用 DNS（:5553）+ nftables 透明引流直接托管 ElNino（14.00–14.42）与 Relapse（≤ 13.60），在 PS5 打开“用户指南”即可离线引导，无需任何外部主机。",
    "Default entry mode": "默认入口模式",
    "<b>Auto-detect</b>: highlights ElNino for 14.xx or Relapse for ≤ 13.60 automatically by PS5 User-Agent. <b>ElNino only</b> / <b>Relapse only</b>: lock the landing page to a single exploit entry.":
        "<b>自动识别固件</b>：根据 PS5 浏览器 UA 自动高亮 14.xx ElNino 或 ≤ 13.60 Relapse。<b>仅 ElNino</b> / <b>仅 Relapse</b>：锁定落地页仅显示单一入口。",
    "Static assets directory": "静态资产目录",
    "Directory on router storage containing index.html, elnino/, relapse/, and hb.js.":
        "路由器存储上存放 index.html、elnino/、relapse/ 与 hb.js 的静态根目录。",
    "HTTP service port": "HTTP 托管端口",
    "High port on router LAN IP serving static jailbreak assets and connectivity checks (/netstart/icst, /networktest/*). Avoids LuCI port 80.":
        "绑定在路由器内网 IP 的高位 HTTP 端口，用于提供静态越狱资产与联网检测响应（/netstart/icst、/networktest/*），不冲突 LuCI 80 端口。",
    "HTTPS downgrade port": "HTTPS 降级端口",
    "High port on router LAN IP with self-signed TLS that 302-redirects PS5 HTTPS User's Guide requests to plain HTTP. Avoids LuCI port 443.":
        "绑定在路由器内网 IP 的高位 HTTPS 端口（自签证书），将 PS5 用户指南 HTTPS 请求 302 降级到明文 HTTP，不冲突 LuCI 443 端口。",
}

base = os.path.dirname(os.path.abspath(__file__))
orig_lmo = f"{base}/orig-ps5block.zh-cn.lmo"
repo_root = os.path.dirname(base)
out_lmo = os.path.join(repo_root, "src/usr/lib/lua/luci/i18n/ps5block.zh-cn.lmo")

blob = open(orig_lmo, "rb").read()
idx_off = struct.unpack(">I", blob[-4:])[0]
n = (len(blob) - 4 - idx_off) // 16

entries = {}  # (key_id, val_id) -> bytes
for i in range(n):
    kh, vh, off, ln = struct.unpack(">IIII", blob[idx_off + i * 16 : idx_off + (i + 1) * 16])
    entries[(kh, vh)] = blob[off : off + ln]

for en, zh in NEW_ZH.items():
    kh = sfh_hash(en.encode("utf-8"))
    entries[(kh, 1)] = zh.encode("utf-8")

# Build new LMO binary (4-byte aligned values, index sorted by (kh, vh))
data_buf = bytearray()
index_rows = []
for (kh, vh) in sorted(entries.keys()):
    val = entries[(kh, vh)]
    off = len(data_buf)
    data_buf.extend(val)
    pad = (4 - (len(val) % 4)) % 4
    if pad:
        data_buf.extend(b"\x00" * pad)
    index_rows.append((kh, vh, off, len(val)))

new_idx_off = len(data_buf)
for kh, vh, off, ln in index_rows:
    data_buf.extend(struct.pack(">IIII", kh, vh, off, ln))
data_buf.extend(struct.pack(">I", new_idx_off))

with open(out_lmo, "wb") as f:
    f.write(data_buf)

# Verify 100% of strings in main.js and menu.d resolve cleanly!
verify_blob = open(out_lmo, "rb").read()
v_idx = struct.unpack(">I", verify_blob[-4:])[0]
v_n = (len(verify_blob) - 4 - v_idx) // 16
v_map = {}
for i in range(v_n):
    kh, vh, off, ln = struct.unpack(">IIII", verify_blob[v_idx + i * 16 : v_idx + (i + 1) * 16])
    v_map[(kh, vh)] = verify_blob[off : off + ln].decode("utf-8")

js = open(os.path.join(repo_root, "src/www/luci-static/resources/view/ps5block/main.js")).read()
strs = []
for m in re.finditer(r"_\('((?:\\.|[^'\\])*)'\)", js):
    s = m.group(1).replace("\\'", "'").replace("\\\\", "\\")
    if s not in strs:
        strs.append(s)
if "PS5 Update Block" not in strs:
    strs.append("PS5 Update Block")

missing = [s for s in strs if (sfh_hash(s.encode("utf-8")), 1) not in v_map]
print(f"Built {out_lmo}: {len(verify_blob)} bytes, {v_n} entries.")
print(f"Coverage check: {len(strs) - len(missing)}/{len(strs)} strings translated (missing={len(missing)}).")
if missing:
    for s in missing:
        print("  MISSING:", repr(s))
    raise SystemExit(1)