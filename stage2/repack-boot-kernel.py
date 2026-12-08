#!/usr/bin/env python3
"""Replace only the gzip(Image)+DTB payload of an Android v0 boot image.
Usage: repack-boot-kernel.py live-boot.img new-Image out.img
Keeps header addresses/cmdline, keeps the original appended DTB, recomputes
kernel_size and the SHA1 id. Output is the image proper (no partition tail)."""
import sys, struct, gzip, zlib, hashlib
live, image, out = sys.argv[1:4]
b = open(live, 'rb').read()
assert b[:8] == b'ANDROID!'
ks, ka, rs, ra, ss, sa, ta, ps = struct.unpack('<8I', b[8:40])
assert rs == 0 and ss == 0, "ramdisk/second not supported"
d = zlib.decompressobj(16 + 15); d.decompress(b[ps:ps + ks]); dtb = d.unused_data
assert dtb[:4] == b'\xd0\x0d\xfe\xed', "no appended DTB"
payload = gzip.compress(open(image, 'rb').read(), compresslevel=9, mtime=0) + dtb
nks = len(payload)
h = hashlib.sha1(); h.update(payload); h.update(struct.pack('<I', nks))
h.update(b''); h.update(struct.pack('<I', 0)); h.update(b''); h.update(struct.pack('<I', 0))
hdr = bytearray(b[:ps])
struct.pack_into('<I', hdr, 8, nks)
hdr[576:608] = h.digest() + b'\0' * 12
pad = (-nks) % ps
open(out, 'wb').write(bytes(hdr) + payload + b'\0' * pad)
# self-check
o = open(out, 'rb').read(); d2 = zlib.decompressobj(16 + 15)
img2 = d2.decompress(o[ps:ps + nks])
assert img2 == open(image, 'rb').read() and d2.unused_data == dtb
print(f"ok kernel_size={nks} total={len(o)} sha1id={h.hexdigest()} sha256={hashlib.sha256(o).hexdigest()}")
