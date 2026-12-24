#!/bin/sh
# Offline installer for an already flashed UFI103S (OpenWrt 25.12.6).
# Run on the device from the unpacked directory, then: ims-sms-setup enable
set -e
cd "$(dirname "$0")"
[ "$(uname -m)" = aarch64 ] || { echo "wrong architecture"; exit 1; }
sha256sum -c SHA256SUMS >/dev/null || { echo "bundle damaged"; exit 1; }
case "$(ModemManager --version 2>/dev/null | head -1)" in *1.24.0*) ;; *) echo "ModemManager 1.24.0 expected"; exit 1;; esac
for c in qmicli ucode mmcli rmtfs; do command -v $c >/dev/null || { echo "$c missing"; exit 1; }; done
B=/root/ims-sms-backup; mkdir -p $B
(cd root && find . -type f) | while read -r f; do
	f=${f#./}
	[ -e "/$f" ] && [ ! -e "$B/$f" ] && { mkdir -p "$B/$(dirname "$f")"; cp -p "/$f" "$B/$f"; }
	mkdir -p "/$(dirname "$f")"
	# copy + rename: never write into a running executable
	cp -p "root/$f" "/$f.ims-new"; chown root:root "/$f.ims-new"; mv "/$f.ims-new" "/$f"
done
/etc/init.d/ims-dcm-lite enable
/etc/init.d/ims-sms-setup enable
sync
echo "installed (previous files in $B). Next: ims-sms-setup enable"
