#!/usr/bin/env bash
# Validate and deploy luci-app-ps5block (2.0.0-qwrt) to an OpenWrt / QWRT router over SSH.
# Usage:
#   ./deploy.sh [root@192.168.1.1] [--with-jb-host] [--jb-remote-dir /mnt/storage/ps5/jb-host]
set -euo pipefail

DIR="$(cd "$(dirname "$0")" && pwd)"
SRC="$DIR/src"
ROUTER="root@192.168.1.1"
WITH_JB_HOST=0
JB_REMOTE_DIR="/mnt/storage/ps5/jb-host"

while [ $# -gt 0 ]; do
  case "$1" in
    --with-jb-host)
      WITH_JB_HOST=1
      shift
      ;;
    --jb-remote-dir)
      JB_REMOTE_DIR="${2:?missing path after --jb-remote-dir}"
      shift 2
      ;;
    -h|--help)
      sed -n '2,4p' "$0"
      exit 0
      ;;
    *)
      ROUTER="$1"
      shift
      ;;
  esac
done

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

echo "==> Deploying luci-app-ps5block 2.0.0-qwrt to $ROUTER (preserving existing /etc/config/ps5block)..."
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
  mkdir -p /usr/libexec/ps5block /etc/ps5block
  tar -xzf - -C /
  if [ ! -f /etc/config/ps5block ]; then
    cp /usr/share/ps5block/ps5block.default /etc/config/ps5block
  fi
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

if [ "$WITH_JB_HOST" = "1" ]; then
  echo "==> Verifying local jb-host SHA-256 sums before upload..."
  (cd "$DIR/jb-host" && sha256sum -c SHA256SUMS.txt >/dev/null)
  echo "==> Deploying static jb-host bundle to $ROUTER:$JB_REMOTE_DIR ..."
  ssh -o BatchMode=yes "$ROUTER" "mkdir -p '$JB_REMOTE_DIR'"
  tar -czf - -C "$DIR/jb-host" . | \
    ssh -o BatchMode=yes "$ROUTER" "tar -xzf - -C '$JB_REMOTE_DIR' && cd '$JB_REMOTE_DIR' && sha256sum -c SHA256SUMS.txt >/dev/null"
  echo "==> Remote jb-host SHA-256 verification passed."
fi

echo "==> Done."
