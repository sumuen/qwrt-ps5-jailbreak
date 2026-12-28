# 常见问题排障与开发者说明

> 普通用户直接看主页 [**README.md**](../README.md) 的四步教程即可，无需阅读本页。

## 1. 常见排障

- **PS5 打开「用户指南」提示连不上或跳进了索尼官网**：
  1. 确认路由器后台 **服务 → PS5 越狱** 显示「PS5 越狱已就绪」，且你的 PS5 在「我的 PS5 主机」列表中状态为「已接管」（无线中继下请在「设置 → 防升级保护」将匹配方式改为「按 IP 地址」）。
  2. 如需排查详情，直接切到页面内的 **运行状态** 标签页点击 **导出脱敏诊断报告**（或 SSH 运行 `ps5block diag-report`），自动屏蔽公网 IPv4/IPv6 与主机完整 MAC，绝不读取代理订阅或密钥。
  3. 也可 SSH 运行 `/usr/sbin/ps5block status` 查看原始状态，或在同页点击 **检查更新** 做 SHA-256 验签后台升级。
- **路由器后台菜单显示英文**：
  确保路由器已装 `luci-i18n-base-zh-cn`，清理缓存 `rm -rf /tmp/luci-indexcache* /tmp/luci-modulecache/*` 后刷新浏览器。
- **PS5 越狱页面想切换英文 / 中文**：
  在 PS5 浏览器里按手柄 **`△`** 键，或点击右上角语言按钮即可随时切换（会自动记住）。
- **刷新路由器固件时保留自签证书与载荷库（可选）**：
  在路由器 `/etc/sysupgrade.conf` 中添加一行 `/etc/ps5block/`，升级固件后 PS5 无需重新点确认证书，也会保留 `/etc/ps5block/payloads/` 里的自定义载荷。
- **使用路由器目录直推模式（免 U 盘自动注入多个 `.elf` / `.bin`）**：
  1. 进入 **服务 → PS5 越狱 → 设置 → 越狱托管**，将「越狱后载荷加载方式」改为 **路由器载荷目录（HTTP 自动直推）**，按需调整目录路径（默认 `/etc/ps5block/payloads`）与冷却间隔（默认 `20000 ms`）并保存应用。
  2. 切到 **载荷工具** 页在「路由器自动推送载荷库」中上传 `.elf` / `.bin`（或直接 `scp` 拷入该目录，推荐用 `10-kstuff.elf`、`20-ps5upload.elf` 等数字前缀控制注入顺序），无需重启服务即可生效。

## 2. 路由器系统依赖与实测环境

- **防火墙硬性要求**：必须为 **`firewall4`（`fw4` / `nftables ≥ 1.0`）**（OpenWrt `22.03+` / QWRT / ImmortalWrt / iStoreOS 现代 `fw4` 固件），不支持仅含旧版 `firewall3`（`iptables`）的固件。
- **实测路由器**：京东云 BE6500（`JDCloud BE6500`，`ipq53xx` / `aarch64_cortex-a53`），固件 **QWRT `25.12.2`**（`R26.10.3 / QSDK 12.5`，Linux 内核 `5.4.213`），配合 PS5 **FW `13.60`** 与 **FW `14.00.00.39`** 双实机验证通过。
- **必需库与实测参考版本**：
  - `firewall4`（`2023-09-01`）+ `nftables-json` / `nftables`（`1.0.8`，建议 `≥ 1.0`）
  - `uhttpd`（`2025-10-03`）+ `libustream-openssl` / `uhttpd-mod-tls`
  - `openssl-util`（`3.0.22` / `libopenssl3`）**或** `px5g-mbedtls` / `px5g-standalone`（OpenWrt / ImmortalWrt `luci-ssl` 默认内置 `px5g`，二选一即可）
  - `dnsmasq-full` 或 `dnsmasq`（`2.93`，建议 `≥ 2.86`）
  - `luci-base`（`26.274`）+ `rpcd`（`2024-09-17`）+ `uhttpd-mod-ubus`
  - `busybox`（`1.33.2`，OpenWrt 默认内置）
- **存储空间**：标准完整包（约 `5.8 MB`）需 `/overlay` 剩余 ≥ 10 MB；16 MB 小闪存路由可改用 `luci-app-ps5block-core` 精简包（约 `75 KB`，不含内置越狱网页与二进制载荷）。

## 3. 开发者本地构建与固件集成

- **编译简体中文词典并打包 `.ipk` + `.apk`**：
  ```bash
  python3 tools/build_lmo.py
  python3 tools/build_release.py
  ```
- **直接从源码通过 SSH 部署到测试路由**：
  ```bash
  ./deploy.sh root@192.168.1.1
  ```
- **集成进 OpenWrt / QWRT / ImmortalWrt 源码编译（根目录自带标准 `Makefile`，`PKGARCH:=all`）**：
  ```bash
  git clone https://github.com/sumuen/qwrt-ps5-jailbreak.git package/luci-app-ps5block
  make menuconfig   # LuCI -> 3. Applications -> luci-app-ps5block
  make package/luci-app-ps5block/compile V=s
  ```

## 4. 仓库目录结构

```text
.
├── Makefile                                        # 标准 OpenWrt Feed Makefile（单包内置 jb-host）
├── README.md / README_EN.md                        # 中/英四步小白教程
├── docs/{ARCHITECTURE.md,DEPLOY.md}                # 原理说明与排障/开发文档
├── scripts/{postinst,prerm,postrm}                 # 安装/卸载脚本（opkg / apk 共用）
├── tools/{build_lmo.py,build_release.py}           # 中文词典编译与 .ipk/.apk 打包脚本
├── tests/                                          # 纯 Shell CGI / CLI / 前端合约自动化单测
├── src/                                            # OpenWrt / QWRT 插件主体
├── extras-src/                                     # 本项目开源 PS5 C 载荷源码（日版安全远程游玩激活/配对码/注册表诊断）
└── jb-host/                                        # 内置离线越狱网页与可选载荷（标准包打进 /usr/share/ps5block/jb-host/www）
```
