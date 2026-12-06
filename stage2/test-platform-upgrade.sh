#!/bin/bash
# Test archive validation and write-error propagation using only regular temp files.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
. "$here/../msm89xx/base-files/lib/upgrade/platform.sh"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
mkdir -p "$d/tree/sysupgrade-qhyl-ufi103s"
p="$d/tree/sysupgrade-qhyl-ufi103s"
printf 'BOARD=qhyl-ufi103s\n' > "$p/CONTROL"
printf 'test kernel' > "$p/kernel"
printf 'test root filesystem' > "$p/root"
tar -cf "$d/valid.tar" -C "$d/tree" sysupgrade-qhyl-ufi103s
tar -cf "$d/no-dir.tar" -C "$d/tree" sysupgrade-qhyl-ufi103s/CONTROL sysupgrade-qhyl-ufi103s/kernel sysupgrade-qhyl-ufi103s/root
test "$(platform_image_dir "$d/valid.tar" sysupgrade-qhyl-ufi103s)" = sysupgrade-qhyl-ufi103s
! platform_image_dir "$d/no-dir.tar" sysupgrade-qhyl-ufi103s
! platform_image_dir "$d/valid.tar" sysupgrade-other
cp "$d/valid.tar" "$d/dupe.tar"
tar -rf "$d/dupe.tar" -C "$d/tree" sysupgrade-qhyl-ufi103s/kernel
! platform_image_dir "$d/dupe.tar" sysupgrade-qhyl-ufi103s
: > "$p/root"
tar -cf "$d/zero.tar" -C "$d/tree" sysupgrade-qhyl-ufi103s
! platform_image_dir "$d/zero.tar" sysupgrade-qhyl-ufi103s
find_mmc_part() { printf '%s/%s.img\n' "$d" "$1"; }
sync() { :; }
printf 'old kernel' > "$d/boot.img";printf 'old root' > "$d/rootfs.img"
! platform_do_upgrade "$d/no-dir.tar"
test "$(cat "$d/boot.img")" = 'old kernel'
test "$(cat "$d/rootfs.img")" = 'old root'
platform_do_upgrade "$d/valid.tar"
test "$(cat "$d/boot.img")" = 'test kernel'
test "$(cat "$d/rootfs.img")" = 'test root filesystem'
# Inject a tar extraction error after a successful listing; dd succeeding on
# zero input must not turn an extraction failure into success.
tar() { if [ "$1" = -xOf ];then return 1;else command tar "$@";fi; }
! platform_do_upgrade "$d/valid.tar"
echo 'PASS: archive validation, failed archive non-write, valid regular-file payloads, extraction failure'
