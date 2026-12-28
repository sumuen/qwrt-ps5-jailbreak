# SPDX-License-Identifier: LicenseRef-MITNC-1.1
# Rights-Reserved: TDM reserved under EU 2019/790 Art. 4(3), subject to LICENSE
#
# Standard OpenWrt / QWRT / ImmortalWrt buildroot package Makefile for QWRT PS5 Jailbreak.
# Usage inside an OpenWrt SDK or buildroot:
#   git clone https://github.com/sumuen/qwrt-ps5-jailbreak.git package/luci-app-ps5block
#   make menuconfig   # LuCI -> 3. Applications -> luci-app-ps5block
#   make package/luci-app-ps5block/compile V=s

include $(TOPDIR)/rules.mk

PKG_NAME:=luci-app-ps5block
PKG_VERSION:=2.4.0
PKG_RELEASE:=1

PKG_LICENSE:=LicenseRef-MITNC-1.1
PKG_LICENSE_FILES:=LICENSE
PKG_MAINTAINER:=sumuen <sumuen@users.noreply.github.com>
PKG_URL:=https://github.com/sumuen/qwrt-ps5-jailbreak

include $(INCLUDE_DIR)/package.mk

# Preserve bundled PS5 FreeBSD ELF payloads byte-for-byte during OpenWrt SDK/buildroot packaging.
# Without RSTRIP:=:, OpenWrt's scripts/rstrip.sh strips ELF sections and alters SHA-256 digests.
RSTRIP:=:
STRIP:=:

define Package/luci-app-ps5block
  SECTION:=luci
  CATEGORY:=LuCI
  SUBMENU:=3. Applications
  TITLE:=PS5 Update Blocker & Offline Transparent Jailbreak Host (QWRT / OpenWrt)
  URL:=$(PKG_URL)
  PKGARCH:=all
  DEPENDS:=+luci-base +firewall4 +uhttpd
endef

define Package/luci-app-ps5block/description
  All-in-one PS5 system/game update blocker, offline transparent jailbreak host
  (ElNino 14.00-14.42 + Relapse <=13.60 + Payload Manager v0.6.6), and optional
  Japan region-locked starter toolbox for QWRT / OpenWrt routers (ZH/EN).
endef

define Build/Prepare
	mkdir -p $(PKG_BUILD_DIR)
endef

define Build/Configure
endef

define Build/Compile
endef

define Package/luci-app-ps5block/install
	$(INSTALL_DIR) $(1)/etc/init.d
	$(INSTALL_BIN) ./src/etc/init.d/ps5block $(1)/etc/init.d/ps5block

	$(INSTALL_DIR) $(1)/etc/hotplug.d/dhcp
	$(INSTALL_BIN) ./src/etc/hotplug.d/dhcp/90-ps5block $(1)/etc/hotplug.d/dhcp/90-ps5block

	$(INSTALL_DIR) $(1)/etc/hotplug.d/iface
	$(INSTALL_BIN) ./src/etc/hotplug.d/iface/90-ps5block $(1)/etc/hotplug.d/iface/90-ps5block

	$(INSTALL_DIR) $(1)/usr/sbin
	$(INSTALL_BIN) ./src/usr/sbin/ps5block $(1)/usr/sbin/ps5block

	$(INSTALL_DIR) $(1)/usr/libexec/ps5block
	$(INSTALL_BIN) ./src/usr/libexec/ps5block/jb-http $(1)/usr/libexec/ps5block/jb-http
	$(INSTALL_BIN) ./src/usr/libexec/ps5block/jb-https $(1)/usr/libexec/ps5block/jb-https

	$(INSTALL_DIR) $(1)/usr/libexec/rpcd
	$(INSTALL_BIN) ./src/usr/libexec/rpcd/ps5block $(1)/usr/libexec/rpcd/ps5block

	$(INSTALL_DIR) $(1)/usr/share/ps5block
	$(INSTALL_DATA) ./src/usr/share/ps5block/domains.all $(1)/usr/share/ps5block/domains.all
	$(INSTALL_DATA) ./src/usr/share/ps5block/domains.updates $(1)/usr/share/ps5block/domains.updates
	$(INSTALL_DATA) ./src/usr/share/ps5block/oui.txt $(1)/usr/share/ps5block/oui.txt
	$(INSTALL_DATA) ./src/usr/share/ps5block/ps5block.default $(1)/usr/share/ps5block/ps5block.default

	$(INSTALL_DIR) $(1)/usr/share/ps5block/jb-host/www
	$(CP) ./jb-host/www/. $(1)/usr/share/ps5block/jb-host/www/

	$(INSTALL_DIR) $(1)/usr/share/luci/menu.d
	$(INSTALL_DATA) ./src/usr/share/luci/menu.d/luci-app-ps5block.json $(1)/usr/share/luci/menu.d/luci-app-ps5block.json

	$(INSTALL_DIR) $(1)/usr/share/rpcd/acl.d
	$(INSTALL_DATA) ./src/usr/share/rpcd/acl.d/luci-app-ps5block.json $(1)/usr/share/rpcd/acl.d/luci-app-ps5block.json

	$(INSTALL_DIR) $(1)/usr/share/ucitrack
	$(INSTALL_DATA) ./src/usr/share/ucitrack/luci-app-ps5block.json $(1)/usr/share/ucitrack/luci-app-ps5block.json

	$(INSTALL_DIR) $(1)/usr/lib/lua/luci/i18n
	$(INSTALL_DATA) ./src/usr/lib/lua/luci/i18n/ps5block.zh-cn.lmo $(1)/usr/lib/lua/luci/i18n/ps5block.zh-cn.lmo

	$(INSTALL_DIR) $(1)/www/luci-static/resources/view/ps5block
	$(INSTALL_DATA) ./src/www/luci-static/resources/view/ps5block/main.js $(1)/www/luci-static/resources/view/ps5block/main.js
endef

define Package/luci-app-ps5block/postinst
#!/bin/sh
[ -n "$${IPKG_INSTROOT}" ] && exit 0
mkdir -p /etc/ps5block /etc/ps5block/payloads
if [ -d /usr/share/nftables.d ] || command -v fw4 >/dev/null 2>&1; then
	mkdir -p /usr/share/nftables.d/ruleset-post 2>/dev/null || true
fi
[ -f /etc/config/ps5block ] || cp /usr/share/ps5block/ps5block.default /etc/config/ps5block
/etc/init.d/rpcd reload >/dev/null 2>&1 || /etc/init.d/rpcd restart >/dev/null 2>&1
/etc/init.d/ps5block enable >/dev/null 2>&1
/etc/init.d/ps5block restart >/dev/null 2>&1
rm -f /tmp/luci-indexcache* 2>/dev/null
rm -rf /tmp/luci-modulecache/* 2>/dev/null
exit 0
endef

define Package/luci-app-ps5block/prerm
#!/bin/sh
[ -n "$${IPKG_INSTROOT}" ] && exit 0
[ "$$1" = "upgrade" ] && exit 0
[ -x /usr/sbin/ps5block ] && /usr/sbin/ps5block teardown >/dev/null 2>&1
/etc/init.d/ps5block disable >/dev/null 2>&1
exit 0
endef

define Package/luci-app-ps5block/postrm
#!/bin/sh
[ -n "$${IPKG_INSTROOT}" ] && exit 0
rm -f /tmp/luci-indexcache* 2>/dev/null
rm -rf /tmp/luci-modulecache/* 2>/dev/null
exit 0
endef

$(eval $(call BuildPackage,luci-app-ps5block))
