# 常见问题排障与开发者说明

> 普通用户直接看主页 [**README.md**](../README.md) 的四步教程即可，无需阅读本页。

## 1. 常见排障

- **PS5 打开「用户指南」提示连不上或跳进了索尼官网**：
  1. 确认路由器后台 **服务 → PS5 更新拦截** 里已打开总开关，且 PS5 已在受控主机列表中（二级无线中继下请将拦截模式改为「按 IP 地址」）。
  2. 确认 **本地透明越狱托管** 标签页已开启并点击「保存并应用」。
  3. 如需 SSH 自查，运行 `/usr/sbin/ps5block status`，确认 `JB Host: active=true` 且 `http/https/dns/cert` 均为 `true`。
- **路由器后台菜单显示英文**：
  确保路由器已装 `luci-i18n-base-zh-cn`，清理缓存 `rm -rf /tmp/luci-indexcache* /tmp/luci-modulecache/*` 后刷新浏览器。
- **PS5 越狱页面想切换英文 / 中文**：
  在 PS5 浏览器里按手柄 **`△`** 键，或点击右上角语言按钮即可随时切换（会自动记住）。
- **刷新路由器固件时保留自签证书（可选）**：
  在路由器 `/etc/sysupgrade.conf` 中添加一行 `/etc/ps5block/`，升级固件后 PS5 无需重新点确认证书。

## 2. 路由器系统依赖

`nftables`（`fw4`）、`dnsmasq`、`uhttpd`、`openssl-util`、`luci-base`、`rpcd`（QWRT / 主流 OpenWrt 固件通常已默认内置），机身剩余存储约需 6 MB。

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
├── src/                                            # OpenWrt / QWRT 插件主体
└── jb-host/                                        # 内置离线越狱网页（打包时自动打进 /usr/share/ps5block/jb-host/www）
```
