#!/bin/sh
# MSM8916 eMMC sysupgrade - kernel (Android boot image) + rootfs (squashfs)

PART_NAME=firmware
REQUIRE_IMAGE_METADATA=1
RAMFS_COPY_DATA="/lib/functions.sh /lib/upgrade/common.sh /lib/upgrade/fwtool.sh /lib/upgrade/luci-add-conffiles.sh /lib/upgrade/platform.sh /lib/upgrade/tar.sh"

# Validate the exact archive shape before platform_pre_upgrade can change overlay.
# tar listing order is not significant, but the legacy directory entry is required.
platform_image_dir() {
    local image="$1" expected="$2" entries
    entries=$(tar tvf "$image" 2>/dev/null) || return 1
    printf '%s\n' "$entries" | awk -v expected="$expected" '
        $NF ~ /^sysupgrade-[A-Za-z0-9._+-]+\/$/ && substr($1,1,1)=="d" {
            dir=$NF; sub(/\/$/,"",dir); dirs++
        }
        { members[$NF]++ }
        substr($1,1,1)=="-" && $3+0>0 { files[$NF]++ }
        END {
            if (dirs!=1 || (expected!="" && dir!=expected) ||
                members[dir "/CONTROL"]!=1 || members[dir "/kernel"]!=1 ||
                members[dir "/root"]!=1 || files[dir "/CONTROL"]!=1 ||
                files[dir "/kernel"]!=1 || files[dir "/root"]!=1) exit 1
            print dir
        }'
}

platform_check_image() {
    local fw_image="$1" boardname
    read boardname </tmp/sysinfo/board_name || return 1
    boardname=${boardname//-/}
    boardname=${boardname//,/-}
    platform_image_dir "$fw_image" "sysupgrade-$boardname" >/dev/null || {
        echo "Invalid sysupgrade archive layout or missing payload: $fw_image"
        return 1
    }
}

platform_do_upgrade() {
    local tar_file="$1"
    local boot_part rootfs_part
    local board_dir
    board_dir=$(platform_image_dir "$tar_file" "") || {
        echo "sysupgrade: invalid archive or missing payload"
        return 1
    }

    # Locate partitions by GPT label
    boot_part=$(find_mmc_part "boot")
    rootfs_part=$(find_mmc_part "rootfs")

    [ -z "$boot_part" ] && { echo "sysupgrade: cannot find 'boot' partition"; return 1; }
    [ -z "$rootfs_part" ] && { echo "sysupgrade: cannot find 'rootfs' partition"; return 1; }

    echo "sysupgrade: writing kernel to $boot_part"
    ( set -o pipefail; tar -xOf "$tar_file" "$board_dir/kernel" |
        dd of="$boot_part" bs=4096 conv=fsync ) || return 1

    echo "sysupgrade: writing rootfs to $rootfs_part"
    ( set -o pipefail; tar -xOf "$tar_file" "$board_dir/root" |
        dd of="$rootfs_part" bs=4096 conv=fsync ) || return 1

    sync
}

platform_pre_upgrade() {
    # Never erase the old overlay before the validated image is written.
    if [ -f "$UPGRADE_BACKUP" ]; then
        cp -f "$UPGRADE_BACKUP" "/overlay/upper/$BACKUP_FILE" || return 1
    fi
    return 0
}
