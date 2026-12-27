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

- **防系统/游戏误升级**：DNS + DoT/DoH + IPv4/IPv6 三重拦截，兼容 OpenClash、无线中继（按 IP 拦截）与高通 ECM 硬件加速。
- **路由器离线越狱**：PS5 打开「用户指南」即可一键越狱，支持 **FW `≤ 13.60`（Relapse）** 与 **FW `14.00–14.42`（ElNino）**。
- **自动拉起 Payload Manager（内置默认）**：越狱后自动运行内置的 `Payload Manager v0.6.6` 并执行机内自启清单。
- **路由器目录直推模式（可选）**：可在后台切换为路由器目录直推，直接通过网页或 SCP 把 `.elf` / `.bin` 放入路由器 `/etc/ps5block/payloads/`（如 `10-kstuff.elf`、`20-ps5upload.elf`），越狱后无需插 U 盘自动按顺序逐个注入，带下载回执确认与防死机冷却，增删实时生效。
- **原生 PS5 风格双语界面 + 防重复越狱**：默认简体中文，按手柄 **`△`** 切换英文；已越狱自动拦截误触。

## 安装与使用

1. **下载安装包**（前往 [**Releases**](https://github.com/sumuen/qwrt-ps5-jailbreak/releases)）：
   - **QWRT / ImmortalWrt / iStoreOS / OpenWrt ≤ 24.10** → 下载 **`.ipk`**
   - **官方 OpenWrt 25.12 及更新版** → 下载 **`.apk`**
2. **安装到路由器**：
   - **`.ipk`**：打开路由器后台 **系统 → 软件包 → 上传软件包** 安装。
   - **`.apk`**：SSH 登录路由器执行 `apk add --allow-untrusted luci-app-ps5block-*.apk`。
3. **开启功能**：
   - 打开路由器后台 **服务 → PS5 越狱**，点击 **一键开启越狱与防护**，并确认你的 PS5 出现在主机列表中。
4. **PS5 一键越狱**：
   - PS5 网络保持自动获取（或把 DNS 设为路由器 IP）。
   - 进入 **设置 → 用户指南与健康安全 → 用户指南**，首次确认证书后按 **`×`** 即可越狱。

### 用本地 AI Agent 自动安装（可选）

如果电脑上装了 **Codex / Claude Code** 等本地 AI 智能体，直接把下面提示词填上你的路由器地址和账号密码发给它，让它自动检测路由器是 `opkg` 还是 `apk` 并下载安装对应包：

```text
请查看 https://github.com/sumuen/qwrt-ps5-jailbreak 的最新 Release，通过 SSH 登录我的路由器（地址：<路由器IP>，账号：root，密码：<密码>），自动判断系统使用 opkg 还是 apk，下载校验并安装对应的 .ipk 或 .apk，完成后检查服务状态并告诉我下一步怎么开启。
```

## 更多文档

- [常见问题排障与开发者说明](docs/DEPLOY.md)
- [工作原理与网络架构说明](docs/ARCHITECTURE.md)
- [上游开源致谢与许可声明](THIRD_PARTY_NOTICES.md)
