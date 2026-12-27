# QWRT PS5 越狱

**简体中文** | [English](README_EN.md)

为 **QWRT / OpenWrt** 路由器打造的 **PS5 防更新 + 离线透明越狱** 一体化插件。  
装在路由器上，电脑关机也能直接给 PS5 越狱。

## 界面预览

| PS5 用户指南越狱首页 | 路由器后台（桌面端） |
| :---: | :---: |
| ![PS5 越狱首页](docs/images/zh/ps5-jailbreak.png) | ![LuCI 越狱总览](docs/images/zh/luci-overview-desktop.png) |

| 路由器后台（手机端） | 推送载荷（Payload） |
| :---: | :---: |
| <img src="docs/images/zh/luci-overview-mobile.png" width="260" alt="LuCI 手机端" /> | ![推送载荷](docs/images/zh/luci-payload.png) |

## 功能简介

- **专为国内玩家买的日版锁区 PS5 深度优化（核心特色）**：很多玩家会入手性价比更高的日版锁区主机，出厂限定日语且联网即催升级。本插件从入网到日常使用一气呵成：
  - **插网线即自动接管**：内置 45 条官方 IEEE Sony MAC 前缀（涵盖 2025–2026 新款 PS5 Slim / Pro），新机一插网线 2 秒自动识别并封死系统更新，不给弹窗机会。
  - **越狱后一键简中 + FTP 自启**：内置官方 `ps5-syslang v0.3b` 与 `ftpsrv v0.23`，可在后台按需开启「越狱后自动检测安装」，重启后自动保持简体中文与免 U 盘 FTP 传文件（默认全关闭，不越权改动机内配置）。
  - **安全激活离线远程游玩 + 弹窗配对码**：内置本项目开源 C 载荷（源码见 [`extras-src/`](extras-src/)），针对日版锁区机走纯系统注册表安全写入，**彻底避免传统改文件方式导致重启后掉账号/丢存档**，并提供一键在 PS5 屏幕弹窗显示 8 位配对码与 Base64 账号 ID。
  - **一键装 14.xx 媒体栏离线越狱 App**：内置官方 `ELNA00001` 离线安装器，越狱后在路由器后台点一下即可装进 PS5「媒体」栏，之后重启无需再进设置翻用户指南。
- **三层防系统/游戏误升级**：DNS + DoT/DoH + IPv4/IPv6 全链路拦截，兼容 OpenClash、无线中继（按 IP 拦截）与高通 ECM 硬件加速。
- **路由器离线越狱**：PS5 打开「用户指南」即可一键越狱，支持 **FW `≤ 13.60`（Relapse）** 与 **FW `14.00–14.42`（ElNino）**，全程无需电脑与外网。
- **双模式载荷加载**：默认自动拉起内置 `Payload Manager v0.6.6` 执行机内自启；也可切换为**路由器目录直推模式**，直接把 `.elf` / `.bin` 放入 `/etc/ps5block/payloads/`（如 `10-kstuff.elf`、`20-ps5upload.elf`），越狱后免 U 盘按序自动注入，带下载回执与防死机冷却，增删实时生效。
- **原生 PS5 风格双语界面 + 防重复越狱**：默认简体中文，按手柄 **`△`** 切换英文；已越狱自动拦截误触。

## 安装与使用

1. **下载安装包**（前往 [**Releases**](https://github.com/sumuen/qwrt-ps5-jailbreak/releases)，默认推荐标准完整包约 5.8 MB）：
   - **QWRT / ImmortalWrt / iStoreOS / OpenWrt ≤ 24.10** → 下载 **`luci-app-ps5block_*_all.ipk`**
   - **官方 OpenWrt 25.12 及更新版** → 下载 **`luci-app-ps5block-*.apk`**
   - *小闪存（16 MB）路由器或纯代码审计用户，可选 Releases 中约 75 KB 的零二进制精简包 `luci-app-ps5block-core`。*
2. **安装到路由器**：
   - **`.ipk`**：打开路由器后台 **系统 → 软件包 → 上传软件包** 安装。
   - **`.apk`**：SSH 登录路由器执行 `apk add --allow-untrusted luci-app-ps5block-*.apk`。
3. **开启功能**：
   - 打开路由器后台 **服务 → PS5 越狱**，点击 **一键开启越狱与防护**，确认你的 PS5 出现在主机列表中显示「已接管」。
4. **PS5 一键越狱（日版新机可直接一站式开荒）**：
   - PS5 网络保持自动获取（或把 DNS 设为路由器 IP）。
   - 进入 **设置 → 用户指南与健康安全 → 用户指南**，首次确认证书后按 **`×`** 即可离线越狱。
   - 日版锁区机越狱后，在路由器后台 **推送载荷 → 日版锁区 PS5 与装机一键工具箱** 按需一键完成简中、FTP、远程游玩激活与媒体栏 App 安装。

### 用本地 AI Agent 自动安装与配置（可选）

如果电脑上装了 **Codex / Claude Code / OpenClaw / Cursor / Antigravity** 等本地 AI 智能体，把下面提示词填上你的路由器地址和账号密码直接发给它，它会自动识别 `opkg`/`apk`、检查路由器剩余空间、验签安装并帮你完成初始化：

```text
请帮我部署 https://github.com/sumuen/qwrt-ps5-jailbreak 的最新 Release 到我的路由器：
- SSH 地址：<路由器IP>（端口：22）
- 账号：root，密码：<路由器密码>

请按以下步骤执行：
1. 登录路由器检测包管理器（opkg 或 apk）以及 /overlay 剩余空间（df -m /overlay）。
2. 空间 >= 10 MB 时下载标准完整包（luci-app-ps5block_*_all.ipk 或 luci-app-ps5block-*.apk）；若为小闪存（< 10 MB）请先告知我并改用精简包 luci-app-ps5block-core。
3. 同步下载 Release 里的 SHA256SUMS.txt 核验安装包哈希，校验通过后再安装并清理 LuCI 缓存。
4. 启用防更新与离线越狱托管（ps5block enable && ps5block jb-host on），运行 ps5block detect 和 ps5block status 确认服务正常并查看是否已识别到局域网里的 PS5。
5. （如我用的是日版锁区 PS5，请帮我一并开启越狱后自动安装简中与 FTP：uci set ps5block.main.jb_auto_zh_hans=1 && uci set ps5block.main.jb_auto_ftpsrv=1 && uci commit ps5block && ps5block apply。）
6. 完成后用简明中文告诉我后台访问地址、PS5 下一步操作和注意事项。
```

## 更多文档

- [常见问题排障与开发者说明](docs/DEPLOY.md)
- [工作原理与网络架构说明](docs/ARCHITECTURE.md)
- [上游开源致谢与许可声明](THIRD_PARTY_NOTICES.md)
