#!/usr/bin/env bash
# Validate and deploy luci-app-ps5block (plugin + built-in jb-host) to an OpenWrt / QWRT router over SSH.
# Usage: ./deploy.sh [root@192.168.1.1]
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
SRC="$DIR/src"
ROUTER="${1:-root@192.168.1.1}"

echo "==> Rebuilding Simplified Chinese LMO catalog & verifying syntax..."
python3 "$DIR/tools/build_lmo.py"
sh -n "$SRC/usr/sbin/ps5block"
sh -n "$SRC/usr/libexec/ps5block/jb-http"
sh -n "$SRC/usr/libexec/ps5block/jb-https"
sh -n "$SRC/usr/libexec/rpcd/ps5block"
sh -n "$SRC/etc/init.d/ps5block"
sh -n "$SRC/etc/hotplug.d/dhcp/90-ps5block"
sh -n "$SRC/etc/hotplug.d/iface/90-ps5block"
node --check "$SRC/www/luci-static/resources/view/ps5block/main.js"
python3 -m json.tool "$SRC/usr/share/rpcd/acl.d/luci-app-ps5block.json" >/dev/null
python3 -m json.tool "$SRC/usr/share/luci/menu.d/luci-app-ps5block.json" >/dev/null
python3 -m json.tool "$SRC/usr/share/ucitrack/luci-app-ps5block.json" >/dev/null
(cd "$DIR/jb-host" && sha256sum -c SHA256SUMS.txt >/dev/null)

echo "==> Deploying all-in-one luci-app-ps5block to $ROUTER (preserving existing /etc/config/ps5block)..."
tar -czf - -C "$SRC" \
  etc/init.d/ps5block \
  etc/hotplug.d/dhcp/90-ps5block \
  etc/hotplug.d/iface/90-ps5block \
  usr/sbin/ps5block \
  usr/libexec/ps5block/jb-http \
  usr/libexec/ps5block/jb-https \
  usr/libexec/rpcd/ps5block \
  usr/share/rpcd/acl.d/luci-app-ps5block.json \
  usr/share/luci/menu.d/luci-app-ps5block.json \
  usr/share/ucitrack/luci-app-ps5block.json \
  usr/share/ps5block/domains.all \
  usr/share/ps5block/domains.updates \
  usr/share/ps5block/oui.txt \
  usr/share/ps5block/ps5block.default \
  usr/lib/lua/luci/i18n/ps5block.zh-cn.lmo \
  www/luci-static/resources/view/ps5block/main.js | \
ssh -o BatchMode=yes "$ROUTER" '
  mkdir -p /usr/libexec/ps5block /etc/ps5block /usr/share/ps5block/jb-host/www
  tar -xzf - -C /
  if [ ! -f /etc/config/ps5block ]; then
    cp /usr/share/ps5block/ps5block.default /etc/config/ps5block
  fi
'

tar -czf - -C "$DIR/jb-host/www" . | \
ssh -o BatchMode=yes "$ROUTER" '
  tar -xzf - -C /usr/share/ps5block/jb-host/www
  chown -R root:root \
    /etc/init.d/ps5block \
    /etc/hotplug.d/dhcp/90-ps5block \
    /etc/hotplug.d/iface/90-ps5block \
    /usr/sbin/ps5block \
    /usr/libexec/ps5block \
    /usr/libexec/rpcd/ps5block \
    /usr/share/rpcd/acl.d/luci-app-ps5block.json \
    /usr/share/luci/menu.d/luci-app-ps5block.json \
    /usr/share/ucitrack/luci-app-ps5block.json \
    /usr/share/ps5block \
    /usr/lib/lua/luci/i18n/ps5block.zh-cn.lmo \
    /www/luci-static/resources/view/ps5block
  chmod 755 \
    /etc/init.d/ps5block \
    /etc/hotplug.d/dhcp/90-ps5block \
    /etc/hotplug.d/iface/90-ps5block \
    /usr/sbin/ps5block \
    /usr/libexec/ps5block/jb-http \
    /usr/libexec/ps5block/jb-https \
    /usr/libexec/rpcd/ps5block
  /etc/init.d/ps5block enable
  rm -rf /tmp/luci-indexcache* /tmp/luci-modulecache/*
  /etc/init.d/rpcd restart
  /usr/sbin/ps5block apply
  fw4 check
  /usr/sbin/ps5block status
'

echo "==> Done."
