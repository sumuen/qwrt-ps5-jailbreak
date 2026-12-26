# 部署方式、目录结构与排障

## 1. 路由器前置依赖（OpenWrt / QWRT 25.12+）

- `nftables`（`fw4`）、`dnsmasq`、`uhttpd`、`openssl-util`、`luci-base`、`rpcd`（QWRT 固件通常已默认内置）。

## 2. 安装方式（全架构通用，不区分 ARM / MIPS / x86 型号）

### 方式 A：QWRT / ImmortalWrt / OpenWrt ≤ 24.10（`opkg` `.ipk`）

1. 在 [Releases](https://github.com/sumuen/qwrt-ps5-jailbreak/releases) 下载 `luci-app-ps5block_2.0.0-r1_all.ipk` 与 `qwrt-ps5-jailbreak-jb-host_v2.0.0.tar.gz`。
2. 安装插件（LuCI **系统 → 软件包 → 上传软件包**，或 SSH 执行）：
   ```sh
   opkg install luci-app-ps5block_2.0.0-r1_all.ipk
   ```
   > 升级安装会自动保留现有的 `/etc/config/ps5block`。
3. 解压静态越狱包到路由器外置存储（或 U 盘）并校验完整性：
   ```sh
   mkdir -p /mnt/storage/ps5/jb-host
   tar -xzf qwrt-ps5-jailbreak-jb-host_v2.0.0.tar.gz -C /mnt/storage/ps5/jb-host
   cd /mnt/storage/ps5/jb-host && sha256sum -c SHA256SUMS.txt
   ```

### 方式 B：官方 OpenWrt 25.12+ / Snapshot（`apk` `.apk`）

```sh
apk add --allow-untrusted luci-app-ps5block-2.0.0-r1.apk
```

再按方式 A 第 3 步解压 `qwrt-ps5-jailbreak-jb-host_v2.0.0.tar.gz` 即可。

### 方式 C：离线全量包 / 源码一键 SSH / 集成进固件源码编译

- **离线全量包（无需联网或包管理器）**：
  ```sh
  tar -xzf qwrt-ps5-jailbreak-full_v2.0.0.tar.gz -C /tmp/qwrt-ps5-jb
  sh /tmp/qwrt-ps5-jb/install.sh /mnt/storage/ps5/jb-host
  ```
- **源码克隆一键 SSH 部署**：
  ```bash
  git clone https://github.com/sumuen/qwrt-ps5-jailbreak.git
  cd qwrt-ps5-jailbreak
  ./deploy.sh root@192.168.1.1 --with-jb-host --jb-remote-dir /mnt/storage/ps5/jb-host
  ```
- **固件作者集成编译（根目录提供标准 OpenWrt `Makefile`，`PKGARCH:=all`）**：
  ```bash
  git clone https://github.com/sumuen/qwrt-ps5-jailbreak.git package/luci-app-ps5block
  make menuconfig   # LuCI -> 3. Applications -> luci-app-ps5block
  make package/luci-app-ps5block/compile V=s
  ```

## 3. 刷机保留配置建议

在路由器的 `/etc/sysupgrade.conf` 中加入：

```text
/etc/ps5block/
```

这样固件升级时会自动保留已签发的自签证书，PS5 无需重新确认证书。

## 4. 仓库目录结构

```text
.
├── README.md / README_EN.md                        # 中/英简明上手说明
├── docs/{ARCHITECTURE.md,DEPLOY.md}                # 架构原理与进阶部署文档
├── THIRD_PARTY_NOTICES.md / LICENSE                # 上游开源声明与 MIT 协议
├── deploy.sh                                       # 本地语法/LMO 校验 + SSH 一键部署
├── tools/
│   ├── build_lmo.py                                # 重建 100% 覆盖简体中文 .lmo 词典
│   ├── orig-ps5block.zh-cn.lmo                     # 上游 1.5.1-r2 中文基线词典
│   └── build_release.py                            # 打包 .ipk / .tar.gz / SHA256SUMS.txt
├── src/                                            # OpenWrt / QWRT rootfs 覆盖树
│   ├── etc/{config,hotplug.d,init.d}/
│   ├── usr/{lib/lua/luci/i18n,libexec,sbin,share}/
│   └── www/luci-static/resources/view/ps5block/main.js
└── jb-host/                                        # 纯静态验签越狱托管包（89 文件）
    ├── UPSTREAM.json / ELNINO.json / SHA256SUMS.txt
    └── www/{index.html,hb.js,netstart,elnino,relapse}
```

## 5. 开发与重新打包

```bash
# 重新编译简体中文 LMO 并校验 100% 词条覆盖
python3 tools/build_lmo.py

# 本地生成 Release 产物（dist/*.ipk, dist/*.tar.gz, dist/SHA256SUMS.txt）
python3 tools/build_release.py
```

## 6. 常见排障

- **PS5 打开用户指南提示连不上或跳官网**：确认 LuCI 中已启用总开关与「本地透明越狱托管」，且 PS5 的 IP 已加入受控主机列表；执行 `/usr/sbin/ps5block status` 确认 `JB Host: active=true`、`http/https/dns/cert` 均为 `true`。
- **LuCI 界面显示英文**：确保已安装 `luci-i18n-base-zh-cn` 并在 LuCI「系统 → 语言和界面」选择简体中文，清理浏览器缓存并执行 `rm -rf /tmp/luci-indexcache* /tmp/luci-modulecache/*`。
- **PS5 浏览器界面想切英文**：按 DualSense **`△`** 键、点击右上角语言按钮，或访问 `http://<路由器IP>:18080/?lang=en`。
