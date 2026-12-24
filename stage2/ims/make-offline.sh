#!/bin/sh
# Run inside owrt-build as builder, after compiling modemmanager and
# ufi103s-ims-sms. Produces stage2/ims/ims-sms-offline.tar.gz (no device data).
set -e
W=/home/builder/openwrt/build_dir/target-aarch64_generic_musl
R=/repo/stage2/ims; O=$R/ims-sms-offline
MM=$W/modemmanager-1.24.0/ipkg-aarch64_generic/modemmanager/usr/sbin/ModemManager
grep -q "data port already bound" "$MM"; grep -q "legacy TLV layout" "$MM"
rm -rf $O; mkdir -p $O/root
cp -a $W/ufi103s-ims-sms-1.0/ipkg-aarch64_generic/ufi103s-ims-sms/. $O/root/
rm -rf $O/root/lib/apk $O/root/CONTROL
install -m755 $MM $O/root/usr/sbin/ModemManager
install -m755 /repo/packages/rmtfs/files/rmtfs.init $O/root/etc/init.d/rmtfs
install -m755 $R/offline-install.sh $O/install.sh
cd $O; find root install.sh -type f | sort | xargs sha256sum > SHA256SUMS
cd $R; tar czf ims-sms-offline.tar.gz ims-sms-offline; sha256sum ims-sms-offline.tar.gz
