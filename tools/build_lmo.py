#!/usr/bin/env python3
"""Merge new Simplified Chinese translations into LuCI ps5block.zh-cn.lmo and verify 100% coverage."""
import json
import os
import re
import struct

def luci_trimws(text: str) -> str:
    """Match LuCI cbi.js trimws(s): trim edges and collapse ASCII space/tab/newline runs."""
    return re.sub(r"[ \t\n]+", " ", str(text).strip())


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

    # v2.1.0 Jailbreak-first UI strings
    "PS5 Jailbreak": "PS5 越狱",
    "Offline router jailbreak host and update protection for PS5 (≤ 13.60 & 14.00–14.42).":
        "路由器离线一键越狱与防升级保护，支持 PS5 ≤ 13.60 与 14.00–14.42。",
    "Jailbreak Overview": "越狱总览",
    "Send Payload": "推送载荷",
    "Diagnostics": "系统诊断",
    "PS5 Jailbreak is ready": "PS5 越狱已就绪",
    "Jailbreak service needs attention": "越狱服务异常，请检查状态",
    "Update protection active (jailbreak host paused)": "防升级运行中（越狱托管已暂停）",
    "PS5 Jailbreak is off": "PS5 越狱已关闭",
    "Jailbreak host": "越狱托管",
    "Update protection": "防升级保护",
    "Firmware entry": "固件入口",
    "Repeater shield": "中继应急屏蔽",
    "Error": "异常",
    "%d console(s)": "%d 台主机",
    "Enable Jailbreak & Protection": "一键开启越狱与防护",
    "Start Jailbreak Host": "开启越狱托管",
    "Pause Jailbreak Host": "暂停越狱托管",
    "Open Jailbreak Page": "预览越狱页",
    "Turn Off All": "全部关闭",
    "Turn Off Repeater Shield": "关闭中继屏蔽",
    "Shield Repeater Devices": "临时屏蔽中继设备",
    "On your PS5: ": "PS5 操作：",
    "Open Settings → Guide & Tips, Health & Safety, and Other Information → User's Guide, accept the certificate once, then press × to jailbreak.":
        "进入「设置 → 用户指南与健康安全 → 用户指南」，首次确认证书后按 × 即可一键越狱。",
    "Open Settings → Guide & Tips, Health & Safety, and Other Information → User's Guide, accept the certificate once, and press × to jailbreak.":
        "进入「设置 → 用户指南与健康安全 → 用户指南」，首次确认证书后按 × 即可一键越狱。",
    "Firewall error:": "防火墙错误：",
    "Service status unavailable (%s). Try reloading the page or restarting rpcd on the router.":
        "无法读取服务状态（%s）。请刷新页面，或在路由器上重启 rpcd。",
    "No PS5 console selected yet. Turn on your PS5 or add it from the device list below.":
        "尚未添加 PS5 主机。请开启 PS5 并连入当前网络，或在下方设备列表中直接添加。",
    "No PS5 IP address configured yet. Add your PS5 from the device list below or in Settings.":
        "尚未配置 PS5 的 IP 地址。请在下方设备列表或「设置」中添加你的 PS5。",
    'Console %s connects through a wireless repeater (%s). Switch Blocking mode to "Consoles only (by IP address)" in Settings.':
        "主机 %s 经无线中继（%s）接入，请在「设置 → 防升级保护」中将匹配模式切换为「仅游戏主机（按 IP 地址）」。",
    "Temporary repeater shield is enabled, waiting to detect the repeater MAC address.":
        "中继应急屏蔽已开启，正在等待识别中继 MAC 地址。",
    'Rules are not loaded yet. Click "Re-apply rules" in Diagnostics.':
        "规则尚未生效，请前往「系统诊断」点击「重新应用规则」。",
    'OpenClash DNS redirect is set to firewall hijack (mode 2), bypassing router DNS. Switch OpenClash "Redirect Local DNS" to dnsmasq mode (1).':
        "OpenClash 当前使用防火墙直劫 DNS（模式 2），会绕过路由器规则。请在 OpenClash 中将「重定向本地 DNS」改为 dnsmasq 模式（1）。",
    "Console %s is configured in OpenClash bypass but not yet loaded. Reload OpenClash to apply.":
        "主机 %s 已加入 OpenClash 绕过名单但尚未生效，请重载 OpenClash。",
    "Console %s uses OpenClash Fake-IP mode. Bypass its IP in OpenClash or switch OpenClash to Redir-Host mode.":
        "主机 %s 处于 OpenClash Fake-IP 模式，建议在 OpenClash 绕过其 IP 或切换为 Redir-Host 模式。",
    "Console %s is routed through OpenClash; PS5 rules still run ahead of OpenClash (-170/-160 vs -150/-100).":
        "主机 %s 走 OpenClash 代理；本插件规则先于 OpenClash 执行（-170/-160 对比 -150/-100），防护与越狱仍优先生效。",
    "Console %s is routed through SSR Plus+; PS5 rules still run ahead of SSR Plus+ (-170/-160 vs 0).":
        "主机 %s 走 SSR Plus+ 代理；本插件规则先于 SSR Plus+ 执行（-170/-160 对比 0），防护与越狱仍优先生效。",
    "LAN IPv6 is enabled without the IPv6 update shield loaded. Refresh the update server list in Diagnostics.":
        "局域网已开启 IPv6 但 IPv6 更新拦截尚未加载，请在「系统诊断」点击「刷新更新服务器 IP」。",
    'DNS block rules are missing from dnsmasq. Click "Re-apply rules" in Diagnostics.':
        "dnsmasq 屏蔽规则缺失，请在「系统诊断」点击「重新应用规则」。",
    "Update server IP list is empty. Refresh the list in Diagnostics.":
        "更新服务器 IP 列表为空，请在「系统诊断」点击「刷新更新服务器 IP」。",
    "Jailbreak static files directory %s is missing index.html. Check the path in Settings.":
        "越狱网页目录 %s 缺少 index.html，请在「设置」检查目录路径。",
    'One or more jailbreak services (HTTP/HTTPS/DNS) are not running. Click "Re-apply rules" in Diagnostics.':
        "部分越狱托管服务（HTTP/HTTPS/DNS）未运行，请在「系统诊断」点击「重新应用规则」。",
    "Waiting": "等待中",
    "My PS5 Consoles": "我的 PS5 主机",
    "No PS5 consoles found yet. Power on your PS5 on this network or add it from the LAN device list below.":
        "暂未发现 PS5 主机。请打开 PS5 连入当前网络，或从下方局域网设备列表中一键添加。",
    "Service off": "服务已关闭",
    "Managed (whole network)": "已接管（全网）",
    "Managed": "已接管",
    "Not managed": "未接管",
    "IP: ": "IP：",
    "Online": "在线",
    "Offline": "离线",
    "Via repeater": "经无线中继",
    "Pause": "暂停",
    "Enable": "启用",
    "Enabled": "启用",
    "Remove": "移除",
    "Device": "设备名称",
    "Status": "状态",
    "Add PS5": "添加为 PS5",
    "Add PS5 from connected LAN devices (%d)": "从已连接的局域网设备中添加 PS5（%d 台）",
    "Quick Guide": "使用指引",
    'Confirm your PS5 appears above with status "Managed" (behind a wireless repeater, keep "Consoles by IP" mode enabled).':
        "确认上方已出现你的 PS5 且状态为「已接管」（连在无线中继下请保持「按 IP 地址」模式）。",
    "On the PS5, set network DNS to Automatic (or this router's IP) and turn off automatic system/game downloads.":
        "在 PS5 网络设置中将 DNS 设为「自动」（或路由器 IP），并关闭系统与游戏自动下载更新。",
    "Select a PS5 or enter its IP address first.": "请先选择一台 PS5 或输入其 IP 地址。",
    "Port %d on %s is open and ready to receive payloads.": "%s 的 %d 端口已开启，可以直接推送载荷。",
    "Port %d on %s is closed. Run the jailbreak / payload loader on the PS5 first.":
        "%s 的 %d 端口未开启，请先在 PS5 上完成越狱并运行载荷接收器。",
    "No IP address found for this PS5; make sure it is powered on and connected.":
        "未找到该 PS5 的 IP 地址，请确认主机已开机并连入路由器。",
    "Payload sent to %s (%d bytes) and cleaned up from the router.":
        "已向 %s 推送载荷（%d 字节），并已自动清理路由器临时文件。",
    "Port %d on %s is not listening; nothing was sent. Start the payload loader on your PS5 first.":
        "%s 的 %d 端口未监听，未发送文件。请先在 PS5 启动载荷接收器。",
    "Sending payload failed: %s": "推送载荷失败：%s",
    "Operation failed: %s": "操作失败：%s",
    "Enter IP address manually...": "手动输入 IP 地址...",
    "Send Payload to PS5": "向 PS5 推送载荷",
    "Upload an .elf or .bin payload from your phone or computer and push it directly to your PS5 over port %d. Temporary files are removed from the router right after sending.":
        "直接从手机或电脑选择 .elf / .bin 载荷文件，通过 %d 端口推送到 PS5，发送完成后自动删除路由器上的临时文件。",
    "Target PS5": "目标 PS5",
    "Port: %d": "端口：%d",
    "Upload & Send Payload": "选择并推送载荷",
    "Check Port": "检测端口",
    "Jailbreak Host Service": "越狱托管服务",
    "Services & entry mode": "服务与入口模式",
    "Mode: %s · LAN IP: %s": "入口：%s · 路由器 IP：%s",
    "Static assets": "越狱网页目录",
    "Self-signed TLS": "自签证书",
    "HTTPS :%d redirects to %s over HTTP so PS5 WebKit and elfldr load payloads without TLS errors.":
        "HTTPS :%d 自动 302 跳转至明文 HTTP（%s），避免 PS5 浏览器和 elfldr 报证书错误。",
    "Transparent redirect": "透明引流",
    "Hits: HTTP :80→:%d (%d) · HTTPS :443→:%d (%d)": "命中：HTTP :80→:%d（%d）· HTTPS :443→:%d（%d）",
    "PS5-only domains (5): ": "仅对 PS5 劫持的 5 个域名：",
    "Self-signed TLS certificate regenerated.": "已重新签发自签证书并重载服务。",
    "Refreshing update server IP list in background.": "正在后台刷新索尼更新服务器 IP 列表。",
    "Refresh update IP list": "刷新更新服务器 IP",
    "Flush hardware offload": "刷新硬件加速流",
    "Update Protection Layers": "防升级拦截状态",
    "System update blocked": "系统更新已阻断",
    "System update resolves!": "系统更新域名仍可解析！",
    "Game update blocked": "游戏更新已阻断",
    "Game update resolves!": "游戏更新域名仍可解析！",
    "Test failed": "检测失败",
    "Forced to %s · ": "强制转发至 %s · ",
    "Forced to router · ": "强制转发至路由器 · ",
    "Redirected: %d · Leaked dropped: %d": "已劫持：%d · 漏网丢弃：%d",
    "IPs: %d IPv4, %d IPv6 · Updated: %s · Dropped: %d (v4: %d, v6: %d)":
        "IP 数：%d IPv4 / %d IPv6 · 更新时间：%s · 已拦截：%d（v4: %d, v6: %d）",
    "LAN IPv6 shield": "LAN IPv6 防护已生效",
    "Returns NXDOMAIN for PlayStation update and PSN domains.": "对 PlayStation 更新与 PSN 域名直接返回不存在（NXDOMAIN）。",
    "Forces external port-53 DNS requests back to the router.": "将主机发往外部 53 端口的 DNS 请求强制拉回路由器。",
    "Drops external port-53 DNS requests directly.": "直接丢弃主机发往外部 53 端口的 DNS 请求。",
    "Drops encrypted DNS on port 853.": "丢弃 853 端口加密 DNS（DoT/DoQ）。",
    "Drops connections to public DoH resolvers.": "丢弃主流公共 DoH 加密解析服务器连接。",
    "Resolvers: %d IPv4, %d IPv6 · Dropped: %d": "已收录：%d IPv4 / %d IPv6 · 已拦截：%d",
    "Drops Sony update/CDN server IPs outbound and resets inbound.": "直接阻断索尼更新/CDN 服务器 IP，入向发 TCP RST 切断下载。",
    "OpenClash & System Integration": "OpenClash 与系统协同",
    "OpenClash": "OpenClash",
    "OpenClash is installed (%s) but not running.": "已安装 OpenClash（%s），当前未运行。",
    "3. DNS cooperation": "3. DNS 协同",
    "Redirect mode: %s · OpenClash DNS :%s · Hijack packets v4:%d / v6:%d":
        "重定向模式：%s · OpenClash DNS :%s · 劫持包 v4:%d / v6:%d",
    "Bypassed": "已绕过（直连）",
    "Via proxy": "走代理（规则优先）",
    "4. Console ACL": "4. 主机访问控制",
    "ACL: %s · Bypass packets TCP:%d / UDP:%d": "模式：%s · 绕过命中 TCP:%d / UDP:%d",
    "5. IPv6 protection": "5. IPv6 双栈防护",
    "Covered": "已覆盖",
    "Inactive": "未生效",
    "Sony IPv6 addresses: %d · Blocked packets: %d": "索尼 IPv6 地址数：%d · 已拦截：%d",
    "Live Console Activity": "主机实时连接与拦截记录",
    "Traffic": "流量",
    "No active external connections or interception records right now.": "当前暂无受管主机的活跃外网连接或拦截记录。",
    "DNS → %s": "DNS 劫持 → %s",
    "Blocked L3": "已拦 L3 IP",
    "Router Components": "路由器组件状态",
    "Not present": "未安装",
    "fw4 persistence": "fw4 持久化",
    "Configuration": "基础与高级配置",
    "Jailbreak Host": "越狱托管",
    "Update Protection": "防升级保护",
    "Enable offline jailbreak host": "启用离线越狱托管",
    "Serve ElNino (14.00–14.42) and Relapse (≤ 13.60) directly from this router when opening User's Guide on PS5.":
        "在 PS5 打开「用户指南」时由路由器直接提供 ElNino（14.00–14.42）与 Relapse（≤ 13.60）离线越狱页。",
    "Firmware entry mode": "固件入口模式",
    "Auto-detect highlights the matching exploit for your PS5 firmware automatically, or lock the page to a single entry.":
        "自动识别会根据 PS5 浏览器自动高亮对应越狱入口，也可锁定为单一入口。",
    "HTTP port": "HTTP 端口",
    "Local HTTP port serving jailbreak pages (avoids LuCI port 80).": "提供越狱网页的本地 HTTP 端口（避开 LuCI 80 端口）。",
    "HTTPS port": "HTTPS 端口",
    "Local HTTPS port that redirects PS5 User's Guide to HTTP (avoids LuCI port 443).":
        "将 PS5 用户指南重定向到 HTTP 的本地 HTTPS 端口（避开 LuCI 443 端口）。",
    "Jailbreak web root": "越狱网页目录",
    "Directory containing index.html, elnino/, relapse/, and hb.js.": "存放 index.html、elnino/、relapse/ 与 hb.js 的目录。",
    "Enable update protection": "启用防升级保护",
    "Master switch for PS5 update blocking and transparent jailbreak redirect.": "PS5 防更新拦截与透明越狱引流的总开关。",
    "Console matching mode": "主机匹配方式",
    'Use "Consoles only (by IP address)" if your PS5 connects through a wireless repeater.':
        "如果 PS5 通过无线中继连接主路由，请选择「仅游戏主机（按 IP 地址）」。",
    "Detect PS5 automatically": "自动发现 PS5",
    "Finds PlayStation consoles by Sony MAC prefix and device name.": "根据索尼 MAC 前缀和设备名称自动识别局域网中的 PS5。",
    "DNS block scope": "域名屏蔽范围",
    "Choose whether to block only system updates or all PlayStation/PSN servers.": "选择仅拦截系统更新，或同时拦截游戏更新/商店/PSN 全部服务器。",
    "System updates only": "仅拦截系统更新",
    "All PSN & update servers (recommended)": "拦截全部 PSN 与更新服务器（推荐）",
    "Custom domain list only": "仅使用下方自定义域名",
    "Return NXDOMAIN for blocked PlayStation domains.": "对屏蔽列表中的 PlayStation 域名返回不存在（NXDOMAIN）。",
    "Redirect external port-53 DNS requests from the PS5 back to this router.": "将 PS5 发往外部 53 端口的 DNS 请求强制拉回路由器。",
    "Drop connections to public DoH resolvers.": "拦截访问主流公共 DoH 加密解析服务器的连接。",
    "Drop Sony update/CDN server IP addresses directly.": "直接按 IP 拦截索尼更新与下载服务器。",
    "Temporary repeater shield": "临时屏蔽无线中继全部设备",
    "Temporarily block PlayStation updates for every device behind the wireless repeater while setting up a new console.":
        "给刚接入无线中继的新 PS5 尚未固定 IP 时临时兜底使用，配置完成后即可关闭。",
    "Repeater MAC override (optional)": "手动指定中继 MAC（可选）",
    "Auto-detect repeater MAC": "自动识别中继 MAC",
    "LAN networks": "生效的局域网接口",
    "DNS redirect (whole network)": "DNS 强制重定向（全网）",
    "Strict DNS (whole network)": "严格 DNS 丢弃（全网）",
    "Block DoT / DoQ (whole network)": "拦截 DoT / DoQ（全网）",
    "Block DoH resolvers (whole network)": "拦截 DoH 解析器（全网）",
    "Block update servers by IP (whole network)": "按 IP 拦截更新服务器（全网）",
    "TCP port used by PS5 payload loader (default 9021).": "PS5 载荷接收器监听的 TCP 端口（默认 9021）。",
    "Update IP refresh interval (minutes)": "更新服务器 IP 刷新间隔（分钟）",
    "Custom DNS server for consoles (optional)": "主机自定义上游 DNS（可选）",
    "Strict DNS (drop external port 53)": "严格 DNS（直接丢弃外部 53 端口）",
    "Resolvers for update IP list": "解析更新服务器 IP 所用的上游 DNS",
    "Manual PS5 List": "手动管理 PS5 列表",
    "Add a PS5 by fixed IP and/or MAC address, or uncheck Enabled to exclude a console.":
        "按固定 IP 和/或 MAC 手动添加 PS5，或取消勾选「启用」将其排除。",
    'Confirm your PS5 appears above with status "Managed".':
        "确认上方已出现你的 PS5 且状态为「已接管」。",
    "Proxy Compatibility (OpenClash / SSR+)": "代理兼容诊断（OpenClash / SSR+）",
    "Match PS5 consoles by IP address, MAC address, or apply protection to the whole network.":
        "可按主机 IP、MAC 地址精准匹配 PS5，或对整个局域网生效。",
    "Consoles only (by IP address, recommended)": "仅游戏主机（按 IP 地址，推荐）",
    "Show proxy compatibility panel (OpenClash / SSR+)": "显示代理兼容诊断（OpenClash / SSR+）",
    "Show OpenClash / SSR Plus+ integration details in Diagnostics. Firewall priority compatibility works automatically even when hidden.":
        "开启后在「系统诊断」中展示 OpenClash / SSR Plus+ 协同详情；不开启时防火墙优先级兼容依然自动生效。",
    "Show wireless repeater options": "显示无线中继兼容选项",
    "Enable extra options for consoles connected behind a wireless repeater that rewrites MAC addresses.":
        "开启后显示无线中继应急屏蔽与中继 MAC 选项（仅主机接在改写 MAC 的无线中继下时需要）。",

    # v2.2.0 Router autoload payload directory strings
    "Router payload folder (HTTP auto-inject)": "路由器载荷目录（HTTP 自动直推）",
    "Built-in PS5 loader (default)": "内置 PS5 加载器（默认）",
    'Router payload folder (%s) is empty. Upload .elf/.bin files in "Send Payload" or copy them to this directory.':
        "路由器载荷目录（%s）为空。请在「推送载荷」上传 .elf/.bin 文件，或直接拷入该目录。",
    "Autoload": "自动载荷",
    "%d payload(s)": "%d 个载荷",
    "Filename can only contain letters, digits, or . _ + - (no spaces or paths).":
        "文件名仅支持字母、数字及 . _ + -（不能含空格或路径）。",
    "Payload filename must end with .elf or .bin (for example 10-kstuff.elf).":
        "载荷文件名必须以 .elf 或 .bin 结尾（例如 10-kstuff.elf）。",
    "Saved %s (%s) to router payload folder.": "已保存 %s（%s）到路由器载荷目录。",
    "Saving payload failed: %s": "保存载荷失败：%s",
    "Delete %s from the router payload folder?": "确定从路由器载荷目录删除 %s 吗？",
    "Deleted %s from router payload folder.": "已从路由器载荷目录删除 %s。",
    "Deleting payload failed: %s": "删除载荷失败：%s",
    "Sent %s from router library to %s.": "已从路由器载荷库推送 %s 到 %s。",
    "Router Autoload Payload Folder": "路由器自动推送载荷库",
    "Router folder active": "目录直推已启用",
    "Standby (using PS5 loader)": "待命（当前走 PS5 内置加载）",
    "Files here are served in natural filename order (for example 10-kstuff.elf, 20-ps5upload.elf) over HTTP right after jailbreak, with a %ss cooldown after each confirmed download. Updates take effect immediately without restarting.":
        "越狱成功后会按文件名自然顺序（例如 10-kstuff.elf、20-ps5upload.elf）经 HTTP 自动逐个注入，每次确认下载后冷却 %s 秒。增删文件实时生效，无需重启服务。",
    "Folder: ": "目录：",
    "Cooldown: %ss": "冷却：%s 秒",
    "Open Inject Page": "打开自动注入页",
    "Enable in Settings": "前往设置启用",
    "Save as (optional)": "保存文件名（可选）",
    "e.g. 10-kstuff.elf": "例如 10-kstuff.elf",
    "Upload to Router Folder": "上传到路由器目录",
    "Filename": "文件名",
    "Size": "大小",
    "Served": "下载回执",
    "Actions": "操作",
    "No .elf or .bin files in this folder yet. Upload files above or copy them via SCP.":
        "目录内暂无 .elf / .bin 载荷。可直接点上方上传，或通过 SCP 拷入。",
    "%d time(s) · %s": "%d 次 · %s",
    "Never": "未下载",
    "Push to PS5": "立即推送",
    "Delete": "删除",
    "Post-jailbreak autoload": "越狱后自动载荷",
    "Router folder": "路由器目录直推",
    "Folder empty": "目录为空",
    "Built-in loader": "内置加载器",
    "Mode: %s · Files: %d · Cooldown: %d ms": "模式：%s · 载荷数：%d · 冷却：%d ms",
    "Post-jailbreak payload loading": "越狱后载荷加载方式",
    "Built-in PS5 loader uses the console's own autoload/pldmgr flow. Router payload folder automatically injects .elf/.bin files stored on this router in natural filename order after jailbreak.":
        "「内置 PS5 加载器」沿用 PS5 自带 autoload/pldmgr 流程；「路由器载荷目录」会在越狱后按文件名自然顺序自动逐个注入路由器目录内的 .elf/.bin 载荷。",
    "Router payload folder": "路由器载荷目录",
    "Directory on router storage (or USB/SMB mount) holding .elf/.bin payloads. Changes take effect immediately without restarting services.":
        "路由器本机（或 U 盘 / 存储挂载点）存放 .elf/.bin 载荷的目录，增删文件实时生效无需重启。",
    "Cooldown between payloads (ms)": "载荷间冷却间隔（毫秒）",
    "Wait time after each payload finishes downloading before sending the next one (recommended 15000–25000 ms so kstuff finishes patching without freezing the PS5).":
        "每个载荷下载确认后的等待时间，再发送下一个（建议 15000–25000 毫秒，给 kstuff 留足打补丁时间防死机）。",
    "Installed Simplified Chinese patch (ps5-syslang v0.3b) on %s, added it to autoload, and switched system language.":
        "已在 %s 安装简体中文补丁（ps5-syslang v0.3b）、写入自动加载并已触发切换中文。",
    "Simplified Chinese patch was already installed on %s; added it to Payload Manager autoload and launched it.":
        "%s 已安装简体中文补丁，已自动补入 Payload Manager 自动加载并执行。",
    "Simplified Chinese patch is already installed and enabled in autoload on %s; launched it again.":
        "%s 的简体中文补丁已安装并在自动加载中，已重新触发执行。",
    "Payload Manager (:8084) on %s is not reachable. Run jailbreak on the PS5 first.":
        "%s 的 Payload Manager（:8084）未在线，请先在 PS5 上执行一次越狱。",
    "Simplified Chinese helper failed: %s": "简体中文助手执行失败：%s",
    "Simplified Chinese Helper (Japan Region-Locked PS5)": "日版锁区简体中文助手（ps5-syslang v0.3b）",
    "Auto-detect on": "已开启自动检测",
    "Manual only": "仅手动触发",
    "Checks Payload Manager (:8084) on the target PS5 for ps5-syslang. If missing, automatically uploads bundled syslang-zh-Hans v0.3b (FW ≤ 14.42), adds it to AUTOLOAD_LIST, and switches the system UI to Simplified Chinese.":
        "检测目标 PS5 的 Payload Manager（:8084）是否已装 ps5-syslang；若缺失，自动推送内置 syslang-zh-Hans v0.3b（支持至 14.42）、写入自动加载列表并切换系统语言为简体中文。",
    "Detect, Install & Add to Autoload": "检测安装简中并加入自启",
    "Enable Auto-Detect in Settings": "去设置开启自动检测",
    "Auto-install Simplified Chinese (Japan region-locked PS5)": "自动检测并安装简体中文（日版锁区 PS5）",
    "Optional (off by default). After jailbreak, automatically checks Payload Manager (:8084) and installs bundled ps5-syslang zh-Hans v0.3b into autoload if missing.":
        "可选开关（默认关闭）。越狱后自动检测 PS5 的 Payload Manager（:8084），若缺失中文补丁则自动安装内置 ps5-syslang v0.3b 并加入自动加载。",

    # v2.3.0 Japan region-locked & starter toolbox + dual-tier (-core) strings
    "Bundled Simplified Chinese payload is not included in the core package. Switch to the full package to use one-click tools.":
        "当前为精简代码包（-core），未内置简体中文载荷。如需一键工具箱请安装标准完整包。",
    "Installed FTP server (ftpsrv v0.23) on %s, added it to autoload, and started port 2121.":
        "已在 %s 安装 FTP 服务（ftpsrv v0.23）、写入自动加载并启动 2121 端口。",
    "FTP server was already installed on %s; added it to Payload Manager autoload and started it.":
        "%s 已安装 FTP 服务，已补入 Payload Manager 自动加载并启动。",
    "FTP server is already installed and enabled in autoload on %s; started it again.":
        "%s 的 FTP 服务已安装并在自动加载中，已重新触发启动。",
    "Bundled ftpsrv payload is not included in the core package. Switch to the full package to use one-click tools.":
        "当前为精简代码包（-core），未内置 ftpsrv 载荷。如需一键工具箱请安装标准完整包。",
    "FTP helper failed: %s": "FTP 助手执行失败：%s",
    "Activate offline Remote Play on the active PS5 user?": "确定为当前登录的 PS5 用户激活离线远程游玩（Remote Play）吗？",
    "• Built for Japan region-locked PS5 (writes registry safely without wiping users on reboot).":
        "• 专为日版锁区 PS5 设计（纯注册表安全写入，重启不丢账号）。",
    "• IMPORTANT: If this user already has game saves, create a new local user and reboot once first, then activate the new user instead.":
        "• 重要提示：如果当前账号已有游戏存档，请先新建本地用户并重启一次 PS5，再切到新账号执行激活。",
    "• Reboot the PS5 once after activation before pairing Remote Play.":
        "• 激活完成后请先重启一次 PS5，再获取远程游玩配对码。",
    "Install the offline Media-tab jailbreak app (ELNA00001, FW 14.00–14.42)?":
        "确定为 PS5（14.00–14.42）安装媒体栏离线越狱 App（ELNA00001）吗？",
    "The PS5 will briefly open its browser to cache the offline files. Wait until it finishes, then reboot the PS5 once to see the app under Media.":
        "发送后 PS5 会自动弹出浏览器缓存离线文件，请耐心等待完成提示后重启一次 PS5，即可在「媒体」栏直接点击越狱。",
    "Sent safe Remote Play activation payload to %s. Check the PS5 notification, then reboot the PS5 once before pairing.":
        "已向 %s 推送安全远程游玩激活载荷。请查看 PS5 左上角提示，完成后先重启一次 PS5 再配对。",
    "Sent Remote Play pairing PIN payload to %s. Read the 8-digit PIN and Base64 Account ID on your PS5 screen (if error 0x80fc1041 appears, reboot once after activation).":
        "已向 %s 推送远程游玩配对码载荷。请查看 PS5 屏幕弹窗显示的 8 位 PIN 码与 Base64 账号 ID（若提示 0x80fc1041，请先重启一次 PS5 再试）。",
    "Sent offline Media-tab app installer (ELNA00001) to %s. Wait for the PS5 browser to finish caching, then reboot once.":
        "已向 %s 推送媒体栏离线 App 安装器（ELNA00001）。请等待 PS5 浏览器缓存完毕后重启一次。",
    "This built-in tool is not included in the core package. Install the standard all-in-one package to enable it.":
        "当前为精简代码包（-core），未内置该工具载荷。安装标准完整包即可一键使用。",
    "Sending built-in tool failed: %s": "推送内置工具失败：%s",
    "Japan Region-Locked PS5 & Starter Toolbox": "日版锁区 PS5 与装机一键工具箱",
    "Core build (no bundled ELFs)": "精简包（未内置载荷）",
    "Auto-ZH on": "自动简中已开",
    "Auto-FTP on": "自动 FTP 已开",
    "Manual trigger": "按需手动触发",
    "One-click open-source tools for Japan region-locked PS5 and fresh setups. Language & FTP install via Payload Manager (:8084); Remote Play & Media app push via loader port %d.":
        "面向日版锁区 PS5 与新机开荒的一键开源工具箱：简体中文与 FTP 自动写入 Payload Manager（:8084）自启；远程游玩与媒体栏离线 App 经 %d 端口推送。",
    "You are running the blob-free core package. Install the standard package or upload payloads manually above.":
        "当前安装的是纯代码精简包（-core），未内置二进制载荷；如需一键使用请换装标准完整包，或在上方手动上传推送。",
    "Install Simplified Chinese & Autoload": "安装简体中文并自启",
    "Install FTP (:2121) & Autoload": "安装 FTP（:2121）并自启",
    "Activate Offline Remote Play (JP-Safe)": "安全激活离线远程游玩（日版防丢号）",
    "Show Remote Play Pairing PIN": "弹出远程游玩配对码（PIN）",
    "Install 14.xx Offline Media App": "安装 14.xx 媒体栏离线越狱 App",
    "Auto-Install Settings": "设置越狱后自动安装",
    "Auto-install FTP server (ftpsrv v0.23 :2121)": "越狱后自动安装 FTP 服务（ftpsrv v0.23 :2121）",
    "Optional (off by default). After jailbreak, automatically checks Payload Manager (:8084) and installs bundled ftpsrv v0.23 into autoload if missing.":
        "可选开关（默认关闭）。越狱后自动检测 PS5 的 Payload Manager（:8084），若缺失 FTP 服务则自动安装内置 ftpsrv v0.23 并加入自动加载。",

    # Live console status monitoring strings
    "Jailbroken · Ready": "已越狱就绪",
    "Online · Not jailbroken": "已开机 · 未越狱",
    "Unchecked": "未检测",
    "PS5 status": "主机状态",
    "%d jailbroken · %d waiting": "%d 台已越狱 · %d 台待越狱",
    "%d jailbroken": "%d 台已越狱",
    "%d online (not jailbroken)": "%d 台已开机（未越狱）",
    "Checked %s": "最近检测 %s",
    "Refresh Status": "立即检测",
    "Payload Manager HTTP API": "Payload Manager 网页管理端口",
    "ELF Payload Loader TCP port": "ELF 载荷接收器端口",
    "PS5 FTP server": "PS5 FTP 文件服务端口",
    "Ports :%d / :%d closed — open User's Guide on PS5 to jailbreak":
        ":%d / :%d 未开启，请在 PS5 打开用户指南执行越狱",
    "No ping reply (ARP cached)": "未响应 Ping（仅残留 ARP 缓存）",
    "Open Payload Manager": "打开 Payload Manager",
    "Jailbroken": "已越狱",
    "Not jailbroken": "未越狱",

    # v2.3.1 IPv6 anti-leak self-check & OpenClash DNS hijack port collision checks
    "OpenClash %s DNS hijack is pointing to PS5-only port :%s instead of the router main DNS. Re-apply ps5block rules and restart OpenClash.":
        "检测到 OpenClash %s DNS 劫持错指向了 PS5 专用端口 :%s（非路由器主 DNS）。请先重新应用 ps5block 规则，再重启一次 OpenClash。",
    "Main router DNS did not return NXDOMAIN for PS5 update AAAA lookup. Click \"Re-apply rules\" in Diagnostics.":
        "路由器主 DNS 查询 PS5 更新域名 AAAA 未返回 NXDOMAIN，请在「诊断」中点击「重新应用规则」。",
    "IPv6 Anti-Leak Self-Check": "IPv6 防偷跑自检",
    "Protected": "已严密防护",
    "Leak risk": "存在偷跑风险",
    "Needs attention": "需检查",
    "1. LAN IPv6 dual-stack": "1. LAN IPv6 双栈状态",
    "Dual-stack on": "双栈已启用",
    "RA: %s · DHCPv6: %s": "RA：%s · DHCPv6：%s",
    "2. Main dnsmasq AAAA block": "2. 主 dnsmasq AAAA 拦截实测",
    "NXDOMAIN": "已拦截（NXDOMAIN）",
    "Resolves AAAA!": "解析出了 IPv6！",
    "Not NXDOMAIN!": "未返回 NXDOMAIN！",
    "Skipped": "已跳过",
    "Local query 127.0.0.1:%d · %s": "本机实测 127.0.0.1:%d · %s",
    "3. LAN external IPv6 :53 guard": "3. 全 LAN 外网 IPv6 :53 防护",
    "LAN redirect (force_dns_v6_lan)": "全 LAN 重定向（force_dns_v6_lan）",
    "LAN strict drop (dns_strict_v6_lan)": "全 LAN 严格丢弃（dns_strict_v6_lan）",
    "Console redirect (force_dns_v6)": "主机重定向（force_dns_v6）",
    "Console strict drop (dns_strict_v6)": "主机严格丢弃（dns_strict_v6）",
    "Not configured": "未启用规则",
    "Strict drop": "严格丢弃生效",
    "Redirect active": "重定向生效",
    "%s · Hits: %d · Leaked dropped: %d": "%s · 命中：%d · 拦截逃逸：%d",
    "%s · Hits: %d": "%s · 命中：%d",
    "4. IPv6 L3 shield & OpenClash port": "4. IPv6 L3 盾与 OpenClash 端口校验",
    "Port :5553 collision!": "误指 :5553 冲突！",
    "Waiting IPs": "等待刷新列表",
    "Rule: %s · @upd6: %d · Dropped: %d": "规则：%s · @upd6 数量：%d · 已拦截：%d",
    "OpenClash IPv4 hijack → :%s (Collision!)": "OpenClash IPv4 劫持指向 :%s（冲突！）",
    "OpenClash IPv6 hijack → :%s (Collision!)": "OpenClash IPv6 劫持指向 :%s（冲突！）",
    "OpenClash IPv6 hijack target: :%s (not :5553, OK)": "OpenClash IPv6 劫持目标：:%s（非 :5553，正常）",
    "OpenClash IPv6 hijack: none (OK)": "OpenClash 未启用 IPv6 DNS 劫持（正常）",
    "OpenClash not running (no DNS hijack conflict)": "OpenClash 未运行（无 DNS 劫持冲突）",
    "AAAA NXDOMAIN": "AAAA 已拦截",
    "Redirect mode: %s · OpenClash DNS :%s · Hijack v4:%s (%d) / v6:%s (%d)":
        "劫持模式：%s · OpenClash DNS :%s · 劫持 v4:%s（%d）/ v6:%s（%d）",

    # v2.3.2 Sanitized diagnostic export & LuCI auto-update check / detached background upgrade
    "Core (-core, blob-free)": "精简包（-core，零二进制）",
    "Standard (all-in-one)": "标准完整包",
    "Failed to generate diagnostic report.": "生成诊断报告失败。",
    "%d lines · Tier: %s · Package manager: %s": "共 %d 行 · 版本档位：%s · 包管理器：%s",
    "Sanitized Diagnostic Report": "脱敏诊断报告",
    "Public IPv4/IPv6 prefixes have been scrubbed to <PUBLIC_V4>/<PUBLIC_V6> and MAC addresses masked to OUI prefix. No proxy subscriptions, credentials, or full DHCP tables are included.":
        "已自动将全部公网 IPv4/IPv6 前缀替换为 <PUBLIC_V4>/<PUBLIC_V6>，MAC 仅保留前 3 字节厂商前缀；绝不包含代理订阅、密钥凭据或完整 DHCP 客户端列表。",
    "Sanitized diagnostic report copied to clipboard.": "已将脱敏诊断报告复制到剪贴板。",
    'Browser blocked automatic copy; text is selected for Ctrl+C, or click "Download .txt".':
        "当前浏览器拦截了自动复制，已为你全选文本可直接按 Ctrl+C 复制，或点击「下载 .txt」。",
    "Copy Report": "一键复制",
    "Select All": "全选文本",
    "Download .txt": "下载 .txt",
    "Close": "关闭",
    "Failed to generate diagnostic report: %s": "生成诊断报告失败：%s",
    "Update check failed: %s": "检查更新失败：%s",
    "Upgrade finished. Please reload this page to load the new LuCI interface.":
        "后台升级已完成，请强制刷新页面加载新版 LuCI 界面。",
    "Connection was interrupted while rpcd restarted. Wait a few seconds and reload the page to verify the new version.":
        "升级过程中 rpcd 重启导致连接暂时断开，请等待几秒后强制刷新页面确认新版本。",
    "Start background upgrade to v%s?": "确定在后台一键升级到 v%s 吗？",
    "• Package tier: %s (%s)": "• 匹配档位：%s（%s）",
    "• File: %s (%s)": "• 安装包：%s（%s）",
    "• The router downloads strictly from official whitelisted URLs and verifies SHA-256 before installing.":
        "• 路由器仅从内置官方白名单源拉取安装包，并在安装前强制核验完整 SHA-256 哈希。",
    "• LuCI / rpcd may briefly reconnect during installation; do not power off the router.":
        "• 安装期间 LuCI / rpcd 会短暂重载断连 1–2 次，属正常现象，请勿断电。",
    "Starting detached background update...": "正在启动后台独立升级任务...",
    "Unable to start upgrade: %s": "启动后台升级失败：%s",
    "Upgrading...": "正在后台升级...",
    "Upgrade complete": "升级完成",
    "Upgrade failed": "升级失败",
    "Checking...": "正在检查...",
    "New version: v%s": "发现新版：v%s",
    "Up to date": "已是最新版",
    "Check failed": "检查失败",
    "Not checked": "未检查",
    "Software Update": "软件更新",
    "Installed: ": "当前版本：",
    "Package tier: ": "已装档位：",
    "Package manager: ": "包管理器：",
    "/tmp free %s (need %s) · /overlay free %s (need %s)":
        "/tmp 可用 %s（需 %s）· /overlay 可用 %s（需 %s）",
    "Latest release: ": "最新正式版：",
    "cached": "24h 缓存",
    "Matched package: ": "匹配安装包：",
    "Space OK": "空间充足",
    "Low disk space": "剩余空间不足",
    "Router rpcd is restarting during upgrade; reconnecting (%d/10)...":
        "安装脚本正在重载路由器 rpcd，自动重连中（%d/10）...",
    "Check for Updates": "检查更新",
    "Upgrade Now": "一键后台更新",
    "Reload Page": "强制刷新页面",
    "Release Notes": "更新说明",
    "Update": "有新版本",
    "View Update": "查看更新",
    "Export Sanitized Diagnostics": "导出脱敏诊断报告",
    "Silent update check (24h cache)": "后台静默检查更新（24 小时缓存）",
    "Optional (off by default). Silently checks for new releases at most once every 24 hours using a /tmp cache without blocking page rendering.":
        "可选开关（默认关闭）。打开后台后在后台利用 /tmp 24 小时缓存静默检查新版本，网络不通时零阻塞页面渲染。",
    "GitHub download mirror prefix (optional)": "GitHub 下载加速镜像前缀（可选）",
    "Optional HTTPS proxy prefix (e.g. https://ghfast.top/) prepended only to verified official GitHub Release downloads, with automatic direct fallback.":
        "可选的 HTTPS 镜像前缀（如 https://ghfast.top/），仅用于加速拉取官方白名单 Release 安装包，失败时自动回退直连 GitHub，且全程强制 SHA-256 验签。",

    # v2.3.3 Three-layer orthogonal DNS refactor & redesigned Diagnostics UI
    'Isolated DNS sinkhole did not return NXDOMAIN for PS5 update AAAA lookup. Click "Re-apply rules" in Diagnostics.':
        "隔离 DNS 引擎未对 PS5 更新域 AAAA 查询返回 NXDOMAIN，请在「网络诊断」点击「重新应用规则」。",
    'Isolated PS5 DNS sinkhole (:5553) is not running. Click "Re-apply rules" in Diagnostics.':
        "PS5 专属隔离 DNS 引擎（:5553）未运行，请在「网络诊断」点击「重新应用规则」。",
    "Pure LAN": "纯局域网",
    "WAN cut": "已断外网",
    "LAN IPv6 → :5554 update-only guard (zero non-PS5 impact)":
        "全 LAN IPv6 → :5554 纯更新盾（非 PS5 零误伤）",
    "LAN local IPv6 → :5554 update-only guard":
        "全 LAN 本机 IPv6 → :5554 纯更新盾",
    "LAN strict drop (dns_strict_v6_lan) + local :5554":
        "全 LAN 严格丢弃外网（dns_strict_v6_lan）+ 本机 :5554",
    "Console IPv6 → :5553 isolated sinkhole":
        "主机 IPv6 → :5553 双栈隔离解析",
    "Console local IPv6 → :5553 isolated sinkhole":
        "主机本机 IPv6 → :5553 双栈隔离解析",
    "Console strict drop (dns_strict_v6) + local :5553":
        "主机严格丢弃外网（dns_strict_v6）+ 本机 :5553",
    "Update-only CDN": "纯更新 CDN（零误伤）",
    "Local probe %s:%d · %s": "本机实测 %s:%d · %s",
    "Main dnsmasq zero-pollution": "主 dnsmasq 零污染",
    "2. Isolated DNS AAAA block": "2. 隔离 DNS AAAA 拦截实测",
    "3. LAN IPv6 :53 guard": "3. 全 LAN IPv6 :53 防护",
    "Kernel hook": "内核优先级",
    "PS5 DNS :%d": "PS5 DNS :%d",
    "Dual-stack": "双栈运行中",
    "Main dnsmasq": "主 dnsmasq",
    "Zero-pollution": "零污染",
    "Legacy entries": "含旧规则",
    "IPv6 guard :%d": "IPv6 盾 :%d",
    "Update-only": "纯更新运行中",
    "Upstream DNS": "自动上游",
    "Pure LAN mode enabled: PS5 WAN traffic cut.": "已开启纯局域网模式：PS5 外网已切断（局域网推载荷/FTP 正常）。",
    "Pure LAN mode disabled: PS5 WAN access restored.": "已关闭纯局域网模式：PS5 外网访问已恢复（仍受防更新保护）。",
    "Disable Pure LAN Mode": "关闭纯局域网模式",
    "Enable Pure LAN Mode": "开启纯局域网（断外网）",
    "Diagnostics & Operations": "运行总览与快捷维护",
    ":%d PS5 dual-stack": ":%d PS5 双栈隔离",
    ":%d IPv6 update-only": ":%d 全 LAN 纯更新 IPv6 盾",
    "Main dnsmasq has legacy entries": "主 dnsmasq 残留旧规则",
    "Isolated DNS engine": "隔离 DNS 引擎",
    "Zero-cache dual-stack sinkhole · Upstream: ": "零缓存双栈隔离解析 · 上游转发：",
    "Payload folder: ": "载荷目录：",
    "PS5-only hijacked domains (%d):": "仅对 PS5 劫持的域名（%d 个）：",
    "Jailbreak Host & Isolated DNS Service": "越狱托管与隔离 DNS 服务",
    "Live probe: %s · Zero main dnsmasq pollution": "实时探测：%s · 主 dnsmasq 零污染",
    "isolated sinkhole (:%d / :%d)": "隔离解析引擎（:%d / :%d）",
    "Target: %s · Redirected: %d · Leaked dropped: %d": "重定向目标：%s · 已劫持：%d · 漏网丢弃：%d",
    "1. Isolated DNS block": "1. 隔离 DNS 域名拦截",
    "Returns NXDOMAIN for PlayStation update and PSN domains inside :5553/:5554 without polluting main dnsmasq.":
        "在独立 :5553/:5554 引擎内返回 NXDOMAIN，不污染路由器主 dnsmasq，兼容 OpenClash/AdGuardHome/SmartDNS/MosDNS。",
    "2. Kernel DNS redirect (-160)": "2. 内核 DNS 重定向 (-160)",
    "Captures PS5 port-53 requests ahead of OpenClash/PassWall/Nikki and steers them to the isolated sinkhole.":
        "在 OpenClash/PassWall/Nikki 之前抢先接管 53 端口请求并导入隔离解析引擎。",
    "Drops external port-53 DNS requests directly at priority -170.":
        "在内核 -170 优先级直接丢弃外网 53 端口明文 DNS 请求。",
    "Drops PS5-scoped encrypted DNS on port 853 (zero impact on phones/PCs).":
        "仅丢弃 PS5 主机的 853 端口加密 DNS（DoT/DoQ），不影响手机与电脑。",
    "Drops PS5-scoped connections to public DoH resolvers.":
        "仅丢弃 PS5 主机访问主流公共 DoH 加密解析服务器的连接。",
    "Drops dedicated Sony update CDN IPs outbound and sends inbound TCP RST; excludes shared Cloudflare/Akamai CDNs.":
        "仅阻断索尼专用更新/下载 CDN IP 并入向发 TCP RST，排除 Cloudflare/Akamai 共享节点避免误伤。",
    "7. Pure LAN mode (cut WAN)": "7. 纯局域网模式（切断外网）",
    "Optional: drops PS5 WAN traffic (incl. Fake-IP) at prerouting -155 ahead of proxies while keeping router jb-host and LAN PC access open; behind a MAC-rewriting repeater, IPv4 WAN is cut and IPv6 updates remain blocked by :5554 + @upd6.":
        "可选：在 prerouting -155（早于 OpenClash/PassWall/Nikki）直接切断 PS5 外网与 Fake-IP，保留越狱页与局域网 PC（FTP/推载荷）；无线中继改 MAC 场景下切断 IPv4 外网、IPv6 更新仍由 :5554 + @upd6 兜底。",
    "Blocked WAN packets: %d": "已拦截外网包：%d",
    "3-layer orthogonal · zero non-PS5 impact": "三层正交 · 非 PS5 零误伤",
    "%d active record(s)": "共 %d 条活跃记录",
    "Isolated DNS block": "隔离 DNS 域名拦截",
    "Return NXDOMAIN inside isolated :5553/:5554 sinkhole without polluting main dnsmasq (zero impact on non-PS5 devices, compatible with AdGuardHome/SmartDNS/MosDNS/OpenClash).":
        "在独立双栈 :5553/:5554 内返回 NXDOMAIN，绝不污染主 dnsmasq，对非 PS5 设备零误伤并兼容 AdGuardHome/SmartDNS/MosDNS/OpenClash。",
    "Pure LAN mode (cut PS5 internet)": "纯局域网模式（切断 PS5 外网）",
    "Optional (off by default). Cuts PS5 IPv4 WAN (and direct PS5 IPv6 WAN) at prerouting -155 ahead of OpenClash/PassWall/Nikki while keeping router jailbreak host and LAN PC access (FTP / Payload) working. Behind a MAC-rewriting repeater, IPv4 WAN is cut and IPv6 updates remain guarded by :5554 + @upd6.":
        "可选（默认关闭）。在 prerouting -155（早于 OpenClash/PassWall/Nikki）直接切断 PS5 的 IPv4 与直连 IPv6 外网，保留路由器离线越狱页与局域网电脑（FTP/推载荷）通信；无线中继改 MAC 场景下切断 IPv4 外网，IPv6 更新仍由 :5554 + @upd6 兜底。",
    "Checking…": "检测中…",

    # v2.3.5 Redesigned 5-tab LuCI IA (SSR Plus+-inspired), dual-NIC grouping & update preferences
    "Console Overview": "主机概览",
    "Payloads & Tools": "载荷工具",
    "Basic Settings": "基本设置",
    "Status & Diagnostics": "运行状态",
    "Advanced Settings": "高级设置",
    "Service Configuration": "服务配置",
    "Service error": "异常",
    "Not served yet": "尚未下载",
    "Dual-NIC": "双网卡",
    "Online Version & Upgrade": "版本检测与在线升级",
    "Update Source & Schedule": "更新源与自动检查设置",
    "Check for new releases automatically in background": "打开页面时在后台自动静默检查新版本",
    "GitHub Direct (default)": "GitHub 直连（默认）",
    "Custom mirror prefix...": "自定义镜像前缀...",
    "Enter a custom HTTPS mirror prefix or select GitHub Direct.": "请输入自定义 HTTPS 镜像前缀，或切回「GitHub 直连」。",
    "Mirror prefix must be a valid HTTPS URL (for example https://ghfast.top/).": "镜像前缀必须是合法的 HTTPS 地址（例如 https://ghfast.top/）。",
    "Update preferences saved.": "更新设置已保存。",
    "Saving update preferences failed: %s": "保存更新设置失败：%s",
    "Packages are downloaded strictly from official whitelisted release URLs with full SHA-256 verification. Standard and -core packages upgrade strictly within their own tier.":
        "安装包严格从官方白名单 Release 源下载并在安装前校验完整 SHA-256；标准完整包与精简包（-core）仅在各自档位内升级，互不越界。",
    "Save Update Settings": "保存更新设置",
    "IPv6 anti-leak self-check detected a potential update leak or DNS port collision.":
        "IPv6 防偷跑自检发现潜在更新泄漏或 DNS 端口冲突，请立即检查。",
    "View Status & Diagnostics": "查看运行状态",
    "No PS5 IP address configured yet. Add your PS5 from the device list below or in Basic Settings.":
        "尚未配置 PS5 的 IP 地址。请在下方设备列表或「基本设置」中添加你的 PS5。",
    'Console %s connects through a wireless repeater (%s). Switch Blocking mode to "Consoles only (by IP address)" in Basic Settings.':
        "主机 %s 经无线中继（%s）接入，请在「基本设置 → 防升级保护」中将匹配模式切换为「仅游戏主机（按 IP 地址）」。",
    'Rules are not loaded yet. Click "Re-apply rules" in Status & Diagnostics.':
        "规则尚未生效，请前往「运行状态」点击「重新应用规则」。",
    'Isolated DNS sinkhole did not return NXDOMAIN for PS5 update AAAA lookup. Click "Re-apply rules" in Status & Diagnostics.':
        "隔离 DNS 引擎未对 PS5 更新域 AAAA 查询返回 NXDOMAIN，请在「运行状态」点击「重新应用规则」。",
    "LAN IPv6 is enabled without the IPv6 update shield loaded. Refresh the update server list in Status & Diagnostics.":
        "局域网已开启 IPv6 但 IPv6 更新拦截尚未加载，请在「运行状态」点击「刷新更新服务器 IP」。",
    'Isolated PS5 DNS sinkhole (:5553) is not running. Click "Re-apply rules" in Status & Diagnostics.':
        "PS5 专属隔离 DNS 引擎（:5553）未运行，请在「运行状态」点击「重新应用规则」。",
    "Update server IP list is empty. Refresh the list in Status & Diagnostics.":
        "更新服务器 IP 列表为空，请在「运行状态」点击「刷新更新服务器 IP」。",
    "Jailbreak static files directory %s is missing index.html. Check the path in Basic Settings.":
        "越狱网页目录 %s 缺少 index.html，请在「基本设置」检查目录路径。",
    'One or more jailbreak services (HTTP/HTTPS/DNS) are not running. Click "Re-apply rules" in Status & Diagnostics.':
        "部分越狱托管服务（HTTP/HTTPS/DNS）未运行，请在「运行状态」点击「重新应用规则」。",
    'Router payload folder (%s) is empty. Upload .elf/.bin files in "Payloads & Tools" or copy them to this directory.':
        "路由器载荷目录（%s）为空。请在「载荷工具」上传 .elf/.bin 文件，或直接拷入该目录。",
    "Show OpenClash / SSR Plus+ integration details in Status & Diagnostics. Firewall priority compatibility works automatically even when hidden.":
        "开启后在「运行状态」中展示 OpenClash / SSR Plus+ 协同详情；不开启时防火墙优先级兼容依然自动生效。",

    # v2.3.7 px5g cert fallback, smart dual-region resolver & clearer diagnostics
    "LAN IPv6 is enabled, but the L3 IPv6 update IP set (@upd6) is empty (IPv6 DNS guard :5554 still runs). Refresh the list in Status & Diagnostics, or check router WAN/DNS if offline.":
        "局域网已开启 IPv6，目前仅 L3 IPv6 更新 IP 集合（@upd6）为空（:5554 IPv6 DNS 拦截仍在运行）。联网路由请在「运行状态」刷新列表，纯离线路由可忽略。",
    "Update server IP list is empty. Refresh the list in Status & Diagnostics (expected on offline routers; online routers can check WAN DNS or custom resolvers in Basic Settings).":
        "更新服务器 IP 列表为空（离线路由属正常现象；联网路由请在「运行状态」点击「刷新更新服务器 IP」，或在「基本设置 → 高级设置」检查解析 DNS）。",
    'No TLS certificate tool (openssl or px5g) found on this router. Install openssl-util or px5g-mbedtls, then click "Re-apply rules" in Status & Diagnostics.':
        "路由器缺少 TLS 证书生成工具（openssl 与 px5g 均未安装），离线越狱 HTTPS 服务无法启动。请安装 openssl-util 或 px5g-mbedtls 后在「运行状态」点击「重新应用规则」。",
    "Tool: %s": "签发工具：%s",
    "Optional. Leave empty to auto-probe WAN DNS plus domestic/global fallbacks (223.5.5.5, 119.29.29.29, 1.1.1.1, 8.8.8.8).":
        "可选。留空将自动探测路由器 WAN 上游 DNS 及国内外公共 DNS（223.5.5.5、119.29.29.29、1.1.1.1、8.8.8.8）并跳过超时节点。",
    'No TLS certificate tool (openssl, px5g, or /etc/uhttpd.crt) found on this router. Install openssl-util or px5g-mbedtls, then click "Re-apply rules" in Status & Diagnostics.':
        "路由器缺少 TLS 证书工具（openssl、px5g 与本机 /etc/uhttpd.crt 均不可用），离线越狱 HTTPS 服务无法启动。请安装 openssl-util 或 px5g-mbedtls 后在「运行状态」点击「重新应用规则」。",
    "Pure LAN Minimal (WAN cut)": "纯局域网精简（断外网）",
    "Pure LAN Minimal Jailbreak": "纯局域网精简越狱",
    "Online Protection + Jailbreak": "联网防更新 + 越狱",
    "Custom": "自定义",
    "Router uhttpd cert (reused)": "复用路由既有证书",
    "Scene mode": "场景模式",
    "Main router · Recommended": "主力路由推荐",
    "Offline / Beginner · Simplest": "副路由 / 小白最省心",
    "Blocks Sony updates via DNS, DoT/DoH, and L3 IPs while keeping internet working for all other LAN devices and OpenClash.":
        "通过 DNS / DoT / DoH / L3 三层拦截索尼更新，家里其他设备正常上网且兼容 OpenClash。",
    "Cuts PS5 WAN access directly and answers non-jailbreak DNS with instant NXDOMAIN — no L3 IP polling, faster Payload Manager launch, zero offline warnings.":
        "直接切断 PS5 外网并对非越狱域名秒回 NXDOMAIN，免拉更新 IP 列表、Payload Manager 拉起更快、彻底零离线告警。",
    "Enable Online Protection & Jailbreak": "一键开启：联网防更新 + 越狱",
    "Enable Pure LAN Minimal Mode": "一键开启：纯局域网精简越狱",
    "Switch to Pure LAN Minimal": "切换纯局域网精简",
    "Switch to Online Protection": "切换联网防更新",
    "Pure LAN WAN cut": "纯局域网已断外网",
    "Pure LAN minimal mode cuts PS5 WAN egress directly; external L3 IP polling is skipped.":
        "纯局域网精简模式已直接切断 PS5 外网出站，免除 L3 外网更新 IP 轮询与离线超时。",
    "Pure LAN instant NXDOMAIN": "纯局域网秒回 NXDOMAIN",
    "Quick Scenario Presets": "一键场景模式（小白推荐）",
    "Pick one beginner-friendly scenario below to configure all firewall and DNS options automatically. Fine-grained toggles remain available in the form below.":
        "直接按使用场景二选一即可自动配好全部防火墙与 DNS 项；进阶玩家仍可在下方表单逐项微调。",
    "Re-apply Online Protection": "重新应用联网防更新",
    "Re-apply Pure LAN Minimal": "重新应用纯局域网精简",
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
    # Hash with exact LuCI cbi.js trimws() normalization so runtime _(s) lookup never misses.
    kh = sfh_hash(luci_trimws(en).encode("utf-8"))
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

# Verify 100% of strings in main.js and menu.d resolve cleanly via LuCI trimws()!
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
for m in re.finditer(r'_\("((?:\\.|[^"\\])*)"\)', js):
    s = m.group(1).replace('\\"', '"').replace("\\\\", "\\")
    if s not in strs:
        strs.append(s)
if "PS5 Jailbreak" not in strs:
    strs.append("PS5 Jailbreak")

ws_bad = [s for s in strs if s != luci_trimws(s)]
if ws_bad:
    for s in ws_bad:
        print("  WHITESPACE KEY:", repr(s))
    raise SystemExit(1)

missing = [s for s in strs if (sfh_hash(luci_trimws(s).encode("utf-8")), 1) not in v_map]
print(f"Built {out_lmo}: {len(verify_blob)} bytes, {v_n} entries.")
print(f"Coverage check: {len(strs) - len(missing)}/{len(strs)} strings translated (missing={len(missing)}).")
if missing:
    for s in missing:
        print("  MISSING:", repr(s))
    raise SystemExit(1)