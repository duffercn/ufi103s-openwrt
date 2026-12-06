#!/bin/sh
# Mock only the label and completeness helpers; never mount a real device.
set -eu
s=packages/msm-firmware-dumper/files/msm-firmware-dumper.sh
w=$(mktemp -d)
trap 'rm -rf "$w"' EXIT
sed -n '/^find_partition_label() {/,/^}/p' "$s" > "$w/helpers"
sed -n '/^validate_core() {/,/^}/p' "$s" >> "$w/helpers"
. "$w/helpers"
mkdir -p "$w/sys/mmcblk0p3" "$w/sys/mmcblk0p6" "$w/sys/mmcblk0p1"
printf 'DEVNAME=mmcblk0p3\nPARTNAME=rpm\n' > "$w/sys/mmcblk0p3/uevent"
printf 'DEVNAME=mmcblk0p6\nPARTNAME=sec\n' > "$w/sys/mmcblk0p6/uevent"
! find_partition_label "$w/sys" modem
! find_partition_label "$w/sys" persist
printf 'DEVNAME=mmcblk0p1\nPARTNAME=modem\n' > "$w/sys/mmcblk0p1/uevent"
[ "$(find_partition_label "$w/sys" modem)" = mmcblk0p1 ]
printf 'DEVNAME=mmcblk0p3\nPARTNAME=modem\n' > "$w/sys/mmcblk0p3/uevent"
! find_partition_label "$w/sys" modem
mkdir -p "$w/fw/wlan/prima"
! validate_core "$w/fw" 1
for f in modem.mdt mba.mbn wcnss.mdt;do printf x > "$w/fw/$f";done
for n in 00 01 02 03 04 05 08 10 11 13 14 15 16 17 18 19 22 23 24 25;do printf x > "$w/fw/modem.b$n";done
for n in 00 01 02 04 06 09 10 11;do printf x > "$w/fw/wcnss.b$n";done
truncate -s 29816 "$w/fw/wlan/prima/WCNSS_qcom_wlan_nv.bin"
validate_core "$w/fw" 1
rm "$w/fw/wcnss.b06"
! validate_core "$w/fw" 1
! grep -q '/dev/mmcblk0p[36]' "$s"
! grep -Eq 'mkfs|reboot -f' msm89xx/base-files/lib/preinit/79-format-rootfs-data
sh -n "$s"
echo 'PASS: community GPT refused, label uniqueness, complete UFI103S set, no guessed raw formatting'
