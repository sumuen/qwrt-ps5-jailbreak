# QWRT PS5 越狱 (`qwrt-ps5-jailbreak`)

**简体中文** | [English](README_EN.md)

专为国内 **QWRT / OpenWrt（`fw4` / `nftables`）** 玩家打造的一体化 **PS5 防更新 + 路由器离线透明越狱** LuCI 插件。

全程**零 Python、零 Docker、零外网依赖**，完全基于路由器原生 `uhttpd` + `openssl` + `dnsmasq` + `nftables` 运行。电脑关机、拔掉外网线，PS5 打开「用户指南」照样秒进越狱并自动拉起 `Payload Manager`。

---

## 核心特性

- **原生中文优先，一键切换英文**：
  - **PS5 电视端主页**：默认简体中文，采用原生 PS5 深邃蓝黑圆角卡片与亮白焦点外框（100% 扁平纯色零渐变），支持 DualSense 方向键 2D 空间寻焦、`L1/R1` 翻选、`×` 确认、`○` 取消与 **`△` 键 / 点击一键切换中英文**；
  - **LuCI 路由器后台**：内置 `325/325` 100% 覆盖简体中文词典（附自动编译与覆盖率校验脚本 `tools/build_lmo.py`），随 LuCI 语言自动无缝切换中/英。
- **双固件路线离线托管 + 自动拉起 Payload Manager**：
  - **FW `≤ 13.60`（Relapse）**：纯静态 `ntfargo/Relapse-Exploit`，越狱起好 `elfldr`（`:9021`）后等待 2.5 秒自动顶层跳转拉起路由器本地托管的官方最新版 **`Payload Manager v0.6.6`**，自动衔接机内 `/data/pldmgr/autoload.txt` 自启清单；
  - **FW `14.00–14.42`（ElNino）**：纯静态 `BreadJS/elnino` + `eymenhuda/elnino-autoloader v1.0.5`，优先读 USB 或 `/data/ps5_autoloader/autoload.txt`，无清单自动回退 Payload Manager。
- **防重复加载双层安全锁（`:8084`）**：
  - **入口锁**：PS5 打开「用户指南」时自动秒测本机 `:8084`，若已越狱则顶部绿灯提示、默认焦点切至「打开 Payload Manager 控制台」，其余越狱按钮置灰并需原地二次按 `×` 确认（按 `○` 取消）；
  - **跳转前刹车锁**：`Relapse` 与 `ElNino` 自动拉起前再次检测 `:8084`，已在线即自动跳过，防止二次拉起重复加载 `kstuff`（调试可加 `?forceautoload=1` 覆盖）。
- **深度适配国内家庭网络环境（QWRT + OpenClash + 无线中继 + 高通 ECM）**：
  - **三重防更新硬拦截**：DNS 黑洞 + DoT/DoH 阻断 + L3 IPv4/IPv6 更新 CDN 阻断与入向 `TCP RST`，`nftables` 优先级排在 OpenClash / `fw4` / SSR Plus+ 之前（`prerouting -170/-160`），`fw4` 重载自动持久化；
  - **按 IP 拦截模式（`mode=ip`）**：绕开无线中继/Mesh 改写下游源 MAC 的常见痛点，同时附带「临时屏蔽中继下全部设备」与高通 QCA ECM 硬件加速连接表自动刷新；
  - **零冲突透明引流**：仅对受控 PS5 定向劫持 5 个用户指南/连通性域名，高位端口 `uhttpd`（`:18443` 自签 HTTPS 自动 `302` 降级到 `:18080` 明文 HTTP），**完全不占 LuCI 80/443，不影响家里其他设备，也不放行任何索尼更新域名**。

---

## 目录结构

```text
.
├── README.md                                       # 简体中文文档（默认）
├── README_EN.md                                    # English documentation
├── THIRD_PARTY_NOTICES.md                          # 上游开源组件许可证与 SHA-256 声明
├── LICENSE                                         # MIT 协议（针对本仓自研与修改部分）
├── deploy.sh                                       # 本地语法/LMO 校验 + SSH 一键部署脚本
├── tools/
│   ├── build_lmo.py                                # 重建 100% 覆盖的简体中文 .lmo 词典
│   └── orig-ps5block.zh-cn.lmo                     # 上游 1.5.1-r2 中文基线词典
├── src/                                            # OpenWrt / QWRT rootfs 覆盖树（2.0.0-qwrt）
│   ├── etc/
│   │   ├── config/ps5block                         # 脱敏默认 UCI 配置（首次部署若不存在则复制）
│   │   ├── hotplug.d/{dhcp,iface}/90-ps5block      # DHCP 续租 / LAN 重建即时同步
│   │   └── init.d/ps5block                         # procd 自启与 UCI 重载触发器
│   ├── usr/
│   │   ├── lib/lua/luci/i18n/ps5block.zh-cn.lmo    # 编译好的 100% 简体中文词典
│   │   ├── libexec/ps5block/{jb-http,jb-https}     # 高位端口 HTTP/HTTPS 302 降级 CGI
│   │   ├── libexec/rpcd/ps5block                   # LuCI ubus/rpcd 后端接口
│   │   ├── sbin/ps5block                           # 核心引擎（nftables/dnsmasq/OpenClash/uhttpd）
│   │   └── share/                                  # LuCI 菜单、ACL、ucitrack 与域名预设表
│   └── www/luci-static/resources/view/ps5block/main.js  # LuCI 前端管理页
└── jb-host/                                        # 纯静态验签越狱托管包（89 文件，约 8.5 MiB）
    ├── UPSTREAM.json / ELNINO.json                 # 上游文件 SHA-256 清单
    ├── SHA256SUMS.txt                              # 全包 89 文件校验清单
    └── www/
        ├── index.html                              # 原生 PS5 风格双语主页（默认中文，△ 切英文）
        ├── hb.js & netstart/icst                   # 离线心跳与 PS5 连通性回执
        ├── elnino/                                 # ElNino 14.00–14.42 + eymenhuda autoload.elf
        └── relapse/                                # Relapse ≤13.60 + payloads/pldmgr.elf (v0.6.6)
```

---

## 快速部署（OpenWrt / QWRT 25.12+）

### 路由器依赖
- `nftables`（`fw4`）、`dnsmasq`、`uhttpd`、`openssl-util`、`luci-base`、`rpcd`（QWRT 默认已全部内置）

### 一键部署插件 + 静态越狱包

```bash
# 将 192.168.1.1 替换为你的路由器管理 IP
# 仅安装/更新 LuCI 插件（自动校验脚本与词典，保留现有 /etc/config/ps5block）
./deploy.sh root@192.168.1.1

# 同时推送并远端 SHA-256 验签部署静态 jb-host 包（建议放 U 盘或外置存储，如 /mnt/storage/ps5/jb-host）
./deploy.sh root@192.168.1.1 --with-jb-host --jb-remote-dir /mnt/storage/ps5/jb-host
```

> 建议把 `/etc/ps5block/` 加入路由器 `/etc/sysupgrade.conf`，刷机升级固件时自动保留自签证书。

### 启用与使用

1. 登录路由器 LuCI → **服务 → PS5 更新拦截**：
   - 添加你的 PS5 主机（经无线中继/Mesh 连接请选「按 IP 地址」模式），开启总开关；
   - 切到 **本地透明越狱托管** 标签页，开启托管总开关，确认静态根目录指向 `jb-host/www`；
2. 电脑或手机打开 `http://<路由器IP>:18080/` 可直接预览 **QWRT PS5 越狱** 主页；
3. PS5 保持默认自动获取网络（或 DNS 指向路由器），进入 **设置 → 用户指南与健康安全 → 用户指南**：
   - 首次接受一次路由器自签证书确认框后，自动进入「QWRT PS5 越狱」主页并高亮匹配固件；
   - 按 **`×`** 一键越狱并自动拉起 `Payload Manager`（已越狱态会自动绿灯拦截防误触）；按 **`△`** 随时切换中/英文。

---

## 工作原理简介

1. **PS5 专属定向 DNS（`:5553`）**：仅对受控 PS5 把 `manuals.playstation.net`、`support.playstation.com`、`www.playstation.com`、`relapse.home.arpa`、`ena.net.playstation.net` 指向路由器内网 IP，并从黑洞列表精准豁免，其余索尼更新域名继续死封；
2. **高位端口 `uhttpd` + HTTPS 302 降级**：`inet ps5block` `prerouting -160` 仅将受控 PS5 发往路由器的 `80/443` 透明引流至 `:18080`/`:18443`；`:18443` 收到请求后返回 `302 → http://<路由器IP>:18080/`，确保后续 WebKit 与 `elfldr` `sceHttp` 拉取载荷全程明文 HTTP、不报自签证书错误；
3. **浏览器顶层跳转交接**：越狱成功并拉起本机 `elfldr`（`:9021`）后，前端先检测 `:8084` 是否已在线，未在线则自动向本机 `elfldr` 传递本地托管的 `pldmgr.elf` / `autoload.elf` 地址，实现全离线一键自动拉起。

---

## 致谢与合规声明

本项目核心框架与静态托管包基于多个优秀的开源社区作品整合改造，完整许可证、上游源码链接与文件 SHA-256 清单请见 **[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)**。本项目仅供自购主机离线研究与防误升级保护使用，请勿用于任何侵权用途。
