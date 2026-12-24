#!/usr/bin/env python3
"""Replace only the appended DTB of an Android v0 boot image (gzip(Image)+DTB).
Usage: repack-boot-dtb.py boot.img new.dtb out.img
Keeps the gzip kernel stream byte-identical, header addresses and cmdline;
recomputes kernel_size and the SHA1 id."""
import sys, struct, zlib, hashlib
src, dtbf, out = sys.argv[1:4]
b = open(src, 'rb').read()
assert b[:8] == b'ANDROID!'
ks, ka, rs, ra, ss, sa, ta, ps = struct.unpack('<8I', b[8:40])
assert rs == 0 and ss == 0, "ramdisk/second not supported"
blob = b[ps:ps + ks]
d = zlib.decompressobj(16 + 15); kimg = d.decompress(blob); old_dtb = d.unused_data
assert old_dtb[:4] == b'\xd0\x0d\xfe\xed', "no appended DTB"
gz = blob[:len(blob) - len(old_dtb)]
dtb = open(dtbf, 'rb').read(); assert dtb[:4] == b'\xd0\x0d\xfe\xed'
payload = gz + dtb
nks = len(payload)
h = hashlib.sha1(); h.update(payload); h.update(struct.pack('<I', nks))
h.update(b''); h.update(struct.pack('<I', 0)); h.update(b''); h.update(struct.pack('<I', 0))
hdr = bytearray(b[:ps])
struct.pack_into('<I', hdr, 8, nks)
hdr[576:608] = h.digest() + b'\0' * 12
pad = (-nks) % ps
open(out, 'wb').write(bytes(hdr) + payload + b'\0' * pad)
o = open(out, 'rb').read(); d2 = zlib.decompressobj(16 + 15)
assert d2.decompress(o[ps:ps + nks]) == kimg and d2.unused_data == dtb
print(f"ok kernel_size={nks} total={len(o)} sha1id={h.hexdigest()} sha256={hashlib.sha256(o).hexdigest()}")
