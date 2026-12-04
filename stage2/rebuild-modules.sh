#!/bin/sh
# Run inside the existing OpenWrt build container after target/linux/compile succeeds.
# No device writes and no bootloader/GPT generation.
set -eu
cd /home/builder/openwrt
KDIR=$(find build_dir -path '*/linux-msm89xx_msm8916/linux-6.12.112' -type d | head -n1)
[ -n "$KDIR" ] && grep -qx 'CONFIG_IP_MULTIPLE_TABLES=y' "$KDIR/.config"
[ -s "$KDIR/arch/arm64/boot/Image" ]
cp /repo/stage2/450-wcn36xx-experimental-dual-ap.patch package/kernel/mac80211/patches/ath/
make package/kernel/linux/compile -j2 V=s
make package/kernel/mac80211/clean -j2 V=s
make package/kernel/mac80211/compile -j2 V=s
make package/install -j2 V=s
echo 'Matching kernel and module packages built. Do not deploy until verified.'
