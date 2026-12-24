#!/bin/sh
L=/root/dongle-diagnostics/flash-ramoops.log
NEW=/tmp/boot-ramoops.img; NEWSHA=769d476043a7bd2ae1cdc7f909bdb34d3c2f0e22d45472a94e517df5248d1323
OLDSHA=f731c1b9fc45835f6f9347ffe1946c93a862efff027d68122b3e8391b5807e23
BK=/root/dongle-diagnostics/p12-boot.tsens-fix-f731c1b9.img
SZ=6371328
log(){ echo "$(date +%T) $*" >> $L; sync; }
P=""; for d in /sys/class/block/mmcblk0p*; do [ "$(grep PARTNAME $d/uevent | cut -d= -f2)" = boot ] && P=$(basename $d); done
[ "$P" = mmcblk0p12 ] || { log "boot partition not p12: $P"; exit 1; }
[ "$(sha256sum $NEW | cut -d" " -f1)" = $NEWSHA ] || { log "new image hash mismatch"; exit 1; }
cur=$(head -c $SZ /dev/$P | sha256sum | cut -d" " -f1)
[ "$cur" = $OLDSHA ] || { log "current p12 unexpected $cur"; exit 1; }
[ -f $BK ] || head -c $SZ /dev/$P > $BK
[ "$(sha256sum $BK | cut -d" " -f1)" = $OLDSHA ] || { log "backup bad"; rm -f $BK; exit 1; }
log "waiting for 20s without Wi-Fi clients"
quiet=0; n=0
while [ $quiet -lt 20 ]; do
  if [ "$(iw dev wlan0 station dump 2>/dev/null | grep -c Station)" = 0 ]; then quiet=$((quiet+2)); else quiet=0; fi
  sleep 2; n=$((n+2)); [ $n -lt 1800 ] || { log "timeout waiting for quiet"; exit 1; }
done
log "flashing (temps $(cat /sys/class/thermal/thermal_zone*/temp | tr "\n" " "))"
dd if=$NEW of=/dev/$P bs=1M conv=fsync 2>>$L; sync; echo 3 > /proc/sys/vm/drop_caches
rb=$(head -c $SZ /dev/$P | sha256sum | cut -d" " -f1); log "readback $rb"
if [ "$rb" != $NEWSHA ]; then
  log "MISMATCH -> restoring backup"; dd if=$BK of=/dev/$P bs=1M conv=fsync 2>>$L; sync; echo 3 > /proc/sys/vm/drop_caches
  log "restore readback $(head -c $SZ /dev/$P | sha256sum | cut -d" " -f1)"; exit 1
fi
log "OK, rebooting"; sleep 2; reboot
