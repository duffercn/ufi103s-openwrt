#!/bin/sh
# apply_feed_patches.sh [openwrt-dir]
# Patches for packages that live in the feeds. Run after
# "./scripts/feeds update -a" (apply_patches.sh runs before the feeds exist).
set -e
OPENWRT_DIR="${1:-openwrt}"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MM="$OPENWRT_DIR/feeds/packages/net/modemmanager"
[ -f "$MM/Makefile" ] || { echo "Error: $MM not found, run feeds update first" >&2; exit 1; }
mkdir -p "$MM/patches"
# 990: list SMS stored on the SIM on basebands that use the old WMS TLV ids.
# 991: do not fail a reconnect when the data port is already bound.
for p in 990-qmi-wms-list-messages-legacy-tlv 991-bearer-qmi-bind-data-port-no-effect; do
	cp "$SCRIPT_DIR/stage2/modemmanager-$p.patch" "$MM/patches/$p.patch"
done
echo "ModemManager patches installed"
