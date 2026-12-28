# 工作原理与网络架构说明

本文档面向希望了解 `qwrt-ps5-jailbreak`（`luci-app-ps5block 2.4.0`）内部机制、防火墙优先级及二次开发细节的用户。

## 1. 三重防更新防线与代理协同

插件在 `nftables`（`fw4`）中建立独立表 `table inet ps5block`，并通过 `/usr/share/nftables.d/ruleset-post/98-ps5block.nft` 实现 `fw4` 重载与重启持久化：

- **Hook 优先级**：`prerouting -170`（拦截规则）与 `-160`（DNS/HTTP/HTTPS 透明重定向），严格早于 OpenClash（`mangle -150` / `dstnat -100`）、`fw4 dstnat`（`-100`）与 SSR Plus+（`0`），保证无论主机是否走代理，防更新与透明托管都优先生效。
- **Layer 1（DNS 黑洞）**：对所有索尼系统/游戏更新域名返回 `NXDOMAIN`；开启 `force_dns` 后，受控 PS5 发往外部 53 端口的 DNS 均被重定向回路由器。
- **Layer 2（DoT / DoH 阻断）**：直接丢弃受控 PS5 发往 853 端口与常见 DoH 服务器列表的流量。
- **Layer 3（IPv4/IPv6 更新 CDN 阻断）**：先并发预检路由器 WAN 上游 DNS（`resolv.conf.auto`）与国内外双区解析池（自动剔除超时与 Fake-IP 解析器），再以有界并发解析索尼更新与下载 CDN 域名为 IP 集合（`@upd4` / `@upd6`），出向丢弃、入向发 `TCP RST` 立即切断存量下载；自动刷新高通 QCA ECM 硬件加速表，并在开启 `flow_offloading` 且存在 `conntrack` 工具时按主机 IP 精准清理存量流表（不影响家庭其他设备）。
- **无线中继适配（`mode=ip`）**：针对无线中继 / Mesh 改写下游设备二层源 MAC 的场景，默认推荐按 IPv4 地址精确匹配主机，同时支持一键「临时屏蔽中继下全部设备」作为极端兜底。

## 2. 路由器离线透明越狱托管（`jb-host`）

开启 `jb_host_enabled=1` 后，路由器仅使用原生 `dnsmasq`、`uhttpd` 与证书自动三级兜底（`openssl` → `px5g` → 复用本机既有 `/etc/uhttpd.crt` + `/etc/uhttpd.key`）搭起零冲突透明通道：

1. **PS5 专属定向 DNS 转发器（`:5553`）**：
   - 仅针对受控主机集合（`@console_ips` / `@consoles`）把以下 5 个用户指南与连通性域名解析为路由器内网 IP，并从黑洞列表中精准豁免，**其余索尼更新域名继续死封，且家里非 PS5 设备零影响**（在纯局域网精简模式 `lan_only=1` 下自动启用 `local=/#/`，所有非越狱域名 <1ms 秒回 `NXDOMAIN`，避免 `Payload Manager` 启动时同步刷新仓库卡 15–30 秒超时）：
     - `manuals.playstation.net`
     - `support.playstation.com`
     - `www.playstation.com`
     - `relapse.home.arpa`
     - `ena.net.playstation.net`
2. **双高位端口 `uhttpd` + HTTPS → HTTP 302 降级**：
   - **HTTP（默认 `:18080`）**：直服静态目录（`elnino/`、`relapse/`、`hb.js`、`index.html`），并由 `/usr/libexec/ps5block/jb-http` 接管 `/netstart/icst`（返回 `Success`）、`/networktest/*`（返回 `OK`）以及任意 `/document/...` 用户指南路径回退；
   - **HTTPS（默认 `:18443`）**：由 `openssl` → `px5g` → 复用既有 `/etc/uhttpd.crt` 自动准备自签证书（`/etc/ps5block/jb-host.{crt,key}`）；`/usr/libexec/ps5block/jb-https` 对任何请求返回 **`302 Found → http://<路由器IP>:18080/...`**，将 PS5 浏览器降级到明文 HTTP，确保后续 WebKit 与 `elfldr` 的 `sceHttp` 拉取载荷不因自签证书报错。
3. **`nftables` 透明引流**：
   - 仅把受控 PS5 发往路由器 LAN IP 的 `tcp/80` 与 `tcp/443` 透明重定向到 `:18080` / `:18443`，完全不占用路由器 LuCI 正常 `80`/`443` 管理端口。

## 3. 自动拉起 Payload Manager 与 `:8084` 双层防重复锁

- **自动交接机制**：
  - `13.60 Relapse`（`jb-host/www/relapse/src/main.js`，内核/用户态引擎为 `ufm42/wobkot` + `ufm42/kexp`）在启动 `elfldr`（`127.0.0.1:9021`）后等待 0.6 秒，通过非阻塞 `fetch('http://127.0.0.1:9021/?uri=...')` 拉起本地托管的官方 `Payload Manager v0.6.6` 并轮询 `:8084` 就绪（不抢占用户指南窗口，超时 6 秒自动回退顶层导航），进而执行 PS5 机内 `/data/pldmgr/autoload.txt`。
  - `14.xx ElNino`（`jb-host/www/elnino/src/main.js`）采用同样机制自动交接至 `autoload.elf`（读 USB 或 `/data/ps5_autoloader/autoload.txt`，无清单回退 Payload Manager）。
  - 调试参数：URL 支持 `?noautoload=1`（跳过自动交接）、`?autoloaddelay=<ms>`（调整延迟）、`?forceautoload=1`（跳过 `:8084` 防重拉检查）。
- **防重复加载双层锁**：
  - **第一道锁（首页 `index.html`）**：检测到 PS5 UA 时向本机 `:8084/favicon.svg`（665 字节，900ms 超时）发起无副作用探测（不碰 `:9021`）。若在线则亮绿提示已越狱、默认焦点移至「打开 Payload Manager 控制台」，其余越狱卡片置灰且需原地两次按 `×` 确认（按 `○` 立即取消）。
  - **第二道锁（跳转前刹车）**：`Relapse` 与 `ElNino` 在自动交接前再次探测本机 `:8084`，若已运行则直接中止交接并记录日志。

## 4. 路由器目录直推模式（`jb_payload_mode=router_dir`，零 Python）

针对希望免插 U 盘、把 `.elf` / `.bin` 载荷统一存放在路由器端并按顺序自动注入的场景，插件提供可选的**路由器目录直推模式**（默认仍保持 `pldmgr` 内置加载器）：

- **纯 POSIX Shell CGI + 原生 `uhttpd`**：由 `/usr/libexec/ps5block/jb-http` 实时扫描 `jb_payload_dir`（默认 `/etc/ps5block/payloads`，也可指向路由器 U 盘或存储挂载点），零 Python 依赖，增删文件无需重启服务：
  - `GET /payloads/list`：按 BusyBox `awk` 长度前缀自然排序（`2-a.elf < 10-kstuff.elf < 20-ps5upload.elf`）返回合法 `.elf`/`.bin` 清单、大小、模式、冷却时间与下载回执计数（自动忽略隐藏文件、子目录与校验文本）。
  - `GET /payloads/<name>`：严格按 `elfldr` 的 `sceHttp` 要求返回 `200 OK`、`Content-Type: application/octet-stream`、未压缩精确 `Content-Length`，并校验路径与符号链接防逃逸；仅在完整 `GET` 输出后原子递增 `/var/run/ps5block/served/<name>.state`（`HEAD` 探测不误记）。
- **下载回执 + 防死机冷却（`jb-host/www/inject.html`）**：
  - `ElNino` 与 `Relapse` 在越狱完成后查询 `/payloads/list`，若为 `router_dir` 模式则自动跳转至 `/inject.html#auto`（1.5 秒自动倒计时，无需依赖 PS5 浏览器不触发的 `R2` 按键）。
  - 每次向 `127.0.0.1:9021` 发起 `/?uri=`（兼容旧版 `elfldr` 无 CORS 头并防双发）后，轮询 `/payloads/list` 等待路由器确认 `served > baseline`，再倒计时 `jb_payload_delay_ms`（默认 `20000 ms`）发送下一个载荷，为 `kstuff` 等异步补丁留足执行时间，避免连续注入卡死。
- **LuCI 载荷库管理**：在「服务 → PS5 越狱 → 载荷工具」中可直接上传（支持可选自定义顺序文件名）、查看下载回执次数、一键手动推送至 PS5（保留库内原文件）或删除。

## 5. 官方 Sony IEEE OUI 自动入网、日版锁区工具箱与双档位打包（`v2.3.0`）

- **45 条官方 IEEE MA-L Sony OUI 同步**：`src/usr/share/ps5block/oui.txt` 与 Wireshark IEEE `manuf`（Sony Interactive Entertainment Inc.）保持 45 条全量同步，覆盖 2025–2026 新款 PS5 Slim / Pro（含 `54:e6:fd`、`b4:1f:4d`、`c0:15:1b` 等新前缀），配合 `/etc/hotplug.d/dhcp/90-ps5block` 实现插网线即 2 秒自动捕获防护；并由 `UPSTREAM_MANIFEST.json`（`wireshark_oui`）纳入持续上游漂移追踪。
- **日版锁区 PS5 与装机一键工具箱（全部默认关闭/按需触发）**：
  - **自动可选（Payload Manager `:8084`）**：`jb_auto_zh_hans`（`owendswang/ps5-syslang v0.3b`）与 `jb_auto_ftpsrv`（`ps5-payload-dev/ftpsrv v0.23 :2121`）默认均为 `0`。勾选后越狱完成触发 `/pldmgr/post-jb`（兼容 `/pldmgr/ensure-zh`），由纯 POSIX Shell（`curl` 优先、无 `curl` 自动回退 `nc` 裸 HTTP/1.1）幂等查询 PS5 `:8084` 并保留既有自启顺序追加缺失项。
  - **显式手动触发（`elfldr :9021`）**：`extras-src/` 开源纯注册表安全远程游玩激活（`rp_fg_activate_v4.elf`，零 `config.dat` 改写、附既有存档建新号提醒）、远程游玩 8 位配对码 + RFC 4648 单 `=` Base64 弹窗（`rp_pin_notify.elf`），以及官方 14.00–14.42 媒体栏离线越狱 App 安装器（`eymenhuda-elninoautoloader.elf` / `ELNA00001`）。
- **双档位可复现打包（`tools/build_release.py`）**：
  - 标准完整包 `luci-app-ps5block`（约 5.8 MB）：包含全部离线越狱页与工具箱；
  - 零二进制精简包 `luci-app-ps5block-core`（约 122 KB，`Conflicts/Provides: luci-app-ps5block`）：仅打包纯脚本与 LuCI，不含任何 `.elf`/`.bin` 或 `jb-host` 静态资源；LuCI 通过 `status-json` 中的 `jb_host.extras` 标志自动降级禁用未内置按钮。
