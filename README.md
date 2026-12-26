# QWRT PS5 越狱

**简体中文** | [English](README_EN.md)

为 **QWRT / OpenWrt** 路由器打造的 **PS5 防更新 + 离线透明越狱** 一体化 LuCI 插件。  
零外网依赖、零 Docker/Python，电脑关机也能直接给 PS5 越狱。

## 它能做什么

- **防系统/游戏误升级**：DNS + DoT/DoH + IPv4/IPv6 三重硬拦截，兼容 OpenClash、无线中继（按 IP 拦截）与高通 ECM 硬件加速。
- **路由器离线透明越狱**：PS5 打开「用户指南」即可一键越狱，同时支持 **FW `≤ 13.60`（Relapse）** 与 **FW `14.00–14.42`（ElNino）**。
- **自动拉起 Payload Manager**：13.60 与 14.xx 越狱后均自动拉起 `Payload Manager v0.6.6` 并执行机内自启清单，无需蓝色星球或外网。
- **原生 PS5 风格双语主页 + 防重复越狱**：默认简体中文，按手柄 **`△`** 一键切换英文；内置 `:8084` 防重复加载双层锁，已越狱自动拦截误触。

## 三步上手

1. **去 [Releases](https://github.com/sumuen/qwrt-ps5-jailbreak/releases) 对号下载**（不区分路由器芯片型号，按系统选就行）：

| 你的路由器系统 | 下载并安装 |
| :--- | :--- |
| **QWRT / ImmortalWrt / iStoreOS / OpenWrt ≤ 24.10** | 下 `.ipk` → 后台上传，或 `opkg install *.ipk` |
| **官方 OpenWrt 25.12 及更新版** | 下 `.apk` → `apk add --allow-untrusted *.apk` |
| **PS5 离线越狱网页包（单装插件时必下）** | 下 `jb-host*.tar.gz` → 解压到路由器硬盘，如 `/mnt/storage/ps5/jb-host` |
| **懒人一步到位（不想分两次装）** | 只下 `full*.tar.gz` → 解压后直接跑 `sh install.sh` |

2. **路由器后台开启**：打开 LuCI → **服务 → PS5 更新拦截**，添加 PS5 主机（中继环境选「按 IP 地址」）并开启总开关，再在 **本地透明越狱托管** 标签页开启托管并指向 `jb-host/www`。
3. **PS5 一键越狱**：PS5 网络保持默认自动获取（或 DNS 指向路由器），进入 **设置 → 用户指南与健康安全 → 用户指南**，首次确认自签证书后即可进入「QWRT PS5 越狱」，按 **`×`** 启动。

## 进阶文档

- [部署方式、目录结构与排障](docs/DEPLOY.md)
- [工作原理与网络架构说明](docs/ARCHITECTURE.md)
- [上游开源致谢与许可声明](THIRD_PARTY_NOTICES.md)
