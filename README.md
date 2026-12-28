# QWRT PS5 越狱

[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](LICENSE)

**简体中文** | [English](README_EN.md)

为 **QWRT / OpenWrt（`fw4`）** 路由器打造的 **PS5 防更新 + 离线透明越狱** 一体化插件。装在路由器上，电脑关机也能直接给 PS5 越狱。

## 路由器要求与实测环境

- **防火墙与固件要求**：必须使用 **`firewall4`（`fw4` / `nftables`）**，即 OpenWrt `22.03+` / QWRT / ImmortalWrt / iStoreOS 现代 `fw4` 固件；**不支持**华硕梅林（Asuswrt-Merlin）/ Padavan 等非 OpenWrt 固件，也不支持仅含旧版 `firewall3`（`iptables`）的固件。零 Python、零 Docker，全架构通用（ARM / x86 / MIPS）。
- **实测机器**：
  - 路由器：京东云 BE6500（`JDCloud BE6500`，高通 `ipq53xx` / `aarch64_cortex-a53`），固件 **QWRT `25.12.2`**（`R26.10.3 / QSDK 12.5`，Linux `5.4.213`，`fw4`）
  - PS5：日版 PS5 Slim **FW `13.60`** 与日版锁区 PS5 **FW `14.00.00.39`**
- **空间需求**：标准包约 `5.8 MB`（建议 `/overlay` 剩余 `≥ 10 MB`）；16 MB 小闪存路由可选约 `122 KB` 的零二进制精简包 `luci-app-ps5block-core`。
- **必需依赖库与实测版本**（现代 `fw4` 固件通常已内置，**无需额外安装 `openssl-util`**；缺项用 `opkg` / `apk` 补装）：

| 必需组件 / 依赖库 | 最低建议 | 实测版本（QWRT `25.12.2`） | 用途 |
| :--- | :--- | :--- | :--- |
| `firewall4`（`fw4`）+ `nftables` | `fw4` / `nftables ≥ 1.0` | `firewall4 2023-09-01` / `nftables-json 1.0.8` | 三层防更新、透明引流与规则持久化 |
| `uhttpd` + TLS 后端 | 支持 HTTPS 与 CGI | `uhttpd 2025-10-03` + `libustream-openssl` | 本地双端口离线托管与纯 Shell CGI 载荷直推 |
| 证书工具（自动三级兜底，免手装） | `openssl` / `px5g` / `/etc/uhttpd.crt` 任一即可 | `openssl-util 3.0.22` / `px5g-mbedtls` / 既有证书复用 | 自动签发或复用本机 `:18443` 证书（兼容不含 `openssl-util` 的精简 OpenWrt / ImmortalWrt） |
| `dnsmasq` / `dnsmasq-full` | `dnsmasq ≥ 2.86` | `dnsmasq-full 2.93` | PS5 专用独立 DNS 转发与 5 个用户指南域名劫持 |
| `luci-base` + `rpcd` | OpenWrt `22.03+` LuCI | `luci-base 26.274` / `rpcd 2024-09-17` / `uhttpd-mod-ubus` | LuCI 后台界面与 ubus 接口 |
| `busybox` | OpenWrt 内置 | `BusyBox 1.33.2` | POSIX Shell、`awk`、`nc`、`sha256sum` |

## 界面预览

<table>
  <tr>
    <th align="center">PS5 用户指南越狱首页（按固件自动推荐入口）</th>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/images/zh/ps5-jailbreak.png" alt="PS5 用户指南越狱首页" width="100%" />
    </td>
  </tr>
</table>

<table>
  <tr>
    <th width="64%" align="center">路由器后台 · 主机概览（桌面端）</th>
    <th width="36%" align="center">路由器后台 · 主机概览（手机端）</th>
  </tr>
  <tr>
    <td width="64%" align="center" valign="middle">
      <img src="docs/images/zh/luci-overview-desktop.png" alt="路由器后台（桌面端）" width="100%" />
    </td>
    <td width="36%" align="center" valign="middle">
      <img src="docs/images/zh/luci-overview-mobile.png" alt="路由器后台（手机端）" width="100%" />
    </td>
  </tr>
</table>

<table>
  <tr>
    <th align="center">路由器后台 · 载荷工具（直推载荷 · 路由器自动推送库 · 日版锁区工具箱）</th>
  </tr>
  <tr>
    <td align="center">
      <img src="docs/images/zh/luci-payload.png" alt="载荷工具" width="100%" />
    </td>
  </tr>
</table>

## 功能简介

- **小白友好双场景一键模式**（首页直接二选一，免折腾 20+ 项网络开关）：
  - **联网防更新 + 越狱（主力路由推荐）**：DNS + DoT/DoH + IPv4/IPv6 三层拦截索尼更新，家里其他设备正常上网，兼容 OpenClash、无线中继按 IP 拦截与高通 ECM / 联发科硬件加速。
  - **纯局域网精简越狱（副路由 / 离线 / 小白最省心）**：物理级切断 PS5 外网，隔离 `:5553` 对非越狱域名直接秒回 `NXDOMAIN`（`local=/#/`），彻底免除外网拉取更新 IP 列表与离线告警，大幅加快离线环境下 Payload Manager 的启动响应。
- **日版锁区 PS5 专项优化**：
  - 内置 45 条官方 IEEE Sony 网卡前缀，涵盖新款 Slim / Pro，新机插网线 2 秒自动识别并封死更新。
  - 后台按需开启越狱后自动安装简体中文（`ps5-syslang v0.3b`）与 FTP（`ftpsrv v0.23`），重启自动保持中文、免 U 盘传文件，默认关闭。
  - 内置开源纯注册表远程游玩激活与 8 位配对码弹窗载荷（源码见 [`extras-src/`](extras-src/)），重启不掉账号、不丢存档。
  - 内置 `ELNA00001` 离线安装器，越狱后在路由器后台一键安装 14.xx 媒体栏离线入口，后续无需再进设置翻用户指南。
- **路由器离线越狱**：PS5 打开「用户指南」直接离线越狱，支持 FW `≤ 13.60`（Relapse，引擎 ufm42/wobkot，非阻塞快速拉起 `Payload Manager`）与 FW `14.00–14.42`（ElNino），无需电脑与外网。
- **双模式载荷加载**：默认自动拉起内置 `Payload Manager v0.6.6` 执行机内自启；也可切换路由器目录直推模式，把 `.elf` / `.bin` 放入 `/etc/ps5block/payloads/` 按序免 U 盘自动注入，带下载回执确认与防死机冷却，增删实时生效。
- **原生 PS5 双语界面与防误触**：默认简体中文，按手柄 `△` 切换英文；已越狱自动拦截重复启动。

## 安装与使用

1. **下载安装包**（前往 [**Releases**](https://github.com/sumuen/qwrt-ps5-jailbreak/releases)，默认选约 `5.8 MB` 的标准包）：
   - QWRT / ImmortalWrt / iStoreOS / OpenWrt `22.03–24.10`（`fw4`）→ 下载 `luci-app-ps5block_*_all.ipk`
   - 官方 OpenWrt `25.12+`（`fw4`）→ 下载 `luci-app-ps5block-*.apk`
   - 16 MB 小闪存路由器或纯代码审计用户，可选同页约 `122 KB` 的零二进制精简包 `luci-app-ps5block-core`。
2. **安装到路由器**：
   - `.ipk`：打开路由器后台 **系统 → 软件包 → 上传软件包** 安装。
   - `.apk`：SSH 登录路由器执行 `apk add --allow-untrusted luci-app-ps5block-*.apk`。
3. **开启功能**：
   - 打开路由器后台 **服务 → PS5 越狱**，按需一键点击 **「一键开启：联网防更新 + 越狱」**（主力路由）或 **「一键开启：纯局域网精简越狱」**（副路由/纯离线），确认 PS5 在主机列表中显示「已接管」。
4. **PS5 越狱与装机**：
   - PS5 网络保持自动获取，或将 DNS 设为路由器 IP。
   - 进入 **设置 → 用户指南与健康安全 → 用户指南**，首次确认证书后按 `×` 离线越狱。
   - 日版锁区机越狱后，在路由器后台 **载荷工具 → 日版锁区 PS5 与装机一键工具箱** 按需一键完成简中、FTP、远程游玩激活与媒体栏 App 安装。

### 用本地 AI Agent 自动安装与配置（可选）

如果电脑装了 **Codex / Claude Code / OpenClaw / Cursor / Antigravity** 等本地 AI 智能体，填上路由器地址和账号密码直接发送，会自动核查 `fw4` 与依赖库、判断 `opkg`/`apk`、检查剩余空间、验签安装并完成初始化：

```text
请帮我部署 https://github.com/sumuen/qwrt-ps5-jailbreak 的最新 Release 到我的路由器：
- SSH 地址：<路由器IP>（端口：22）
- 账号：root，密码：<路由器密码>

请按以下步骤执行：
1. 登录路由器确认防火墙为 firewall4 (fw4) / nftables（执行 command -v fw4 && nft --version），检查 uhttpd、dnsmasq、openssl/px5g 是否就绪，并检测包管理器（opkg 或 apk）以及 /overlay 剩余空间（df -m /overlay）。若为旧版 fw3/iptables 请立刻停止并告知我。
2. 空间 >= 10 MB 时下载标准完整包（luci-app-ps5block_*_all.ipk 或 luci-app-ps5block-*.apk）；若为小闪存（< 10 MB）请先告知我并改用精简包 luci-app-ps5block-core。
3. 同步下载 Release 里的 SHA256SUMS.txt 核验安装包哈希，校验通过后再安装并清理 LuCI 缓存。
4. 启用防更新与离线越狱托管（ps5block enable && ps5block jb-host on），运行 ps5block detect 和 ps5block status 确认服务正常并查看是否已识别到局域网里的 PS5。
5. （如我用的是日版锁区 PS5，请帮我一并开启越狱后自动安装简中与 FTP：uci set ps5block.main.jb_auto_zh_hans=1 && uci set ps5block.main.jb_auto_ftpsrv=1 && uci commit ps5block && ps5block apply。）
6. 完成后用简明中文告诉我后台访问地址、PS5 下一步操作和注意事项。
```

## 故障排查与一键环境体检

- **已安装插件时**：在路由器后台 **服务 → PS5 越狱 → 运行状态** 点击 **导出脱敏诊断报告**（或 SSH 执行 `ps5block diag-report`），一键复制/下载不含公网 IP、完整 MAC 或代理订阅信息的 40–60 行纯文本报告，发帖或提 Issue 贴上即可快速定位。插件升级请前往独立的 **服务 → PS5 越狱 → 软件更新** 页（支持一键检查更新、配置 GitHub 加速镜像并在后台验签升级，自动匹配标准包或 `-core` 精简包）。
- **DNS 共存说明**：插件使用独立隔离的 `:5553` / `:5554` 引擎，绝不污染主 `dnsmasq`，兼容 OpenClash / PassWall / Nikki / AdGuardHome / SmartDNS / MosDNS；即使主 `:53` 已交给 AdGuardHome 或 SmartDNS，也请保留系统轻量 `dnsmasq` 二进制供隔离引擎使用（若启动失败将自动拒载重定向，避免断网黑洞）。
- **还没装上或装包报错时（SSH 一行预检命令）**：如果连后台都打不开或安装直接报错，SSH 登录路由器执行下面一行命令（纯只读、不含任何隐私或外网请求），把输出贴出来即可一眼判断固件架构、`fw4`、依赖库与 `/overlay` 剩余空间：

```sh
sh -c 'echo "=== Pre-check ==="; grep -E "DISTRIB_(ID|RELEASE|TARGET|ARCH)" /etc/openwrt_release 2>/dev/null || uname -a; cat /tmp/sysinfo/model 2>/dev/null; echo "fw4=$(command -v fw4 || echo MISSING) nft=$(nft --version 2>/dev/null || echo MISSING) pkgmgr=$(command -v apk || command -v opkg || echo MISSING)"; echo "uhttpd=$(command -v uhttpd || echo MISSING) openssl=$(openssl version 2>/dev/null || echo MISSING) px5g=$(command -v px5g || [ -x /usr/sbin/px5g ] && echo /usr/sbin/px5g || echo MISSING) dnsmasq=$(dnsmasq --version 2>/dev/null | head -n1 || echo MISSING)"; df -h /overlay /tmp 2>/dev/null'
```

## 更多文档

- [常见问题排障与开发者说明](docs/DEPLOY.md)
- [工作原理与网络架构说明](docs/ARCHITECTURE.md)
- [许可协议（MITNC-1.1）](LICENSE) 与 [上游开源致谢](THIRD_PARTY_NOTICES.md)
