// Minimal Qualcomm DIAG client over the modem SMD "DIAG" rpmsg channel (MSM8916).
// Read-only by default: commands ver | ls <dir> | get <path> | stat <path>.
// Usage: ucode diag.uc <cmd> [arg]
import * as fs from "fs";

const CTRL = "/dev/rpmsg_ctrl2";   // remoteproc0 (modem) edge

function u8(v) { return chr(v & 0xff); }
function u16(v) { return chr(v & 0xff, (v >> 8) & 0xff); }
function u32(v) { return chr(v & 0xff, (v >> 8) & 0xff, (v >> 16) & 0xff, (v >> 24) & 0xff); }
function rd32(s, o) { return ord(s, o) | (ord(s, o + 1) << 8) | (ord(s, o + 2) << 16) | (ord(s, o + 3) << 24); }
function rd32s(s, o) { let v = rd32(s, o); return v >= 0x80000000 ? v - 0x100000000 : v; }

function crc16(s) {
	let crc = 0xffff;
	for (let i = 0; i < length(s); i++) {
		crc ^= ord(s, i);
		for (let b = 0; b < 8; b++)
			crc = (crc & 1) ? ((crc >> 1) ^ 0x8408) : (crc >> 1);
	}
	return (~crc) & 0xffff;
}
function hdlc(p) {
	let raw = p + u16(crc16(p)), out = "";
	for (let i = 0; i < length(raw); i++) {
		let c = ord(raw, i);
		out += (c == 0x7e || c == 0x7d) ? chr(0x7d, c ^ 0x20) : chr(c);
	}
	return out + chr(0x7e);
}
function unhdlc(f) {
	let out = "", esc = false;
	for (let i = 0; i < length(f); i++) {
		let c = ord(f, i);
		if (esc) { out += chr(c ^ 0x20); esc = false; }
		else if (c == 0x7d) esc = true;
		else out += chr(c);
	}
	if (length(out) < 3) return null;
	let body = substr(out, 0, length(out) - 2);
	let crc = ord(out, length(out) - 2) | (ord(out, length(out) - 1) << 8);
	return crc == crc16(body) ? body : null;
}

// --- endpoint setup ---
const CHAN = getenv("CHAN") || "DIAG";
const DEBUG = getenv("DEBUG");
let before = fs.lsdir("/dev");
let ctrl = fs.open(CTRL, "r+");
if (!ctrl) die("open ctrl: " + fs.error());
let name = CHAN; while (length(name) < 32) name += chr(0);
let info = name + u32(0xffffffff) + u32(0xffffffff);
if (ARGV[0] == "destroyall") {
	for (let n in before) if (match(n, /^rpmsg[0-9]+$/)) { let f = fs.open("/dev/" + n, "r+"); if (f) { f.ioctl(fs.IOC_DIR_NONE, 0xb5, 2, 0); f.close(); print("destroyed ", n, "\n"); } }
	exit(0);
}
let have = false;
for (let n in before)
	if (match(n, /^rpmsg[0-9]+$/) && trim(fs.readfile("/sys/class/rpmsg/" + n + "/name") || "") == CHAN) have = true;
if (!have && ctrl.ioctl(fs.IOC_DIR_WRITE, 0xb5, 1, info) == null) die("create ept: " + fs.error());
let dev = null;
for (let n in before)
	if (match(n, /^rpmsg[0-9]+$/) && trim(fs.readfile("/sys/class/rpmsg/" + n + "/name") || "") == CHAN) dev = "/dev/" + n;
for (let t = 0; t < 50 && !dev; t++) {
	for (let n in fs.lsdir("/dev"))
		if (match(n, /^rpmsg[0-9]+$/) && !(n in before)) dev = "/dev/" + n;
	if (!dev) system("usleep 100000 2>/dev/null || sleep 1");
}
if (!dev) die("endpoint node not found");
let ep = fs.open(dev, "r+");
if (!ep) die("open ep: " + fs.error());

let rxbuf = "";
function xfer(req, want) {
	if (DEBUG) warn("tx ", hexenc(hdlc(req)), " via ", dev, "\n");
	ep.write(getenv("HDLC") ? hdlc(req) : req);
	ep.flush();
	for (let tries = 0; tries < 400; tries++) {
		let idx = index(rxbuf, chr(0x7e));
		while (idx >= 0) {
			let fr = substr(rxbuf, 0, idx); rxbuf = substr(rxbuf, idx + 1);
			let p = unhdlc(fr);
			if (p != null && substr(p, 0, length(want)) == want) return p;
			if (p != null && (ord(p, 0) == 0x13 || ord(p, 0) == 0x14 || ord(p, 0) == 0x15 || ord(p, 0) == 0x47))
				return p;  // bad cmd / bad params / bad len / bad mode
			idx = index(rxbuf, chr(0x7e));
		}
		let d = ep.read(chr(0x7e));
		if (d == null || d == "") continue;
		if (DEBUG) { warn("rx ", length(d), ": ", hexenc(substr(d, 0, 64)), "\n"); }
		rxbuf += d;
	}
	return null;
}
function efs(cmd, payload) {
	let hdr = u8(0x4b) + u8(0x13) + u16(cmd);
	let r = xfer(hdr + payload, hdr);
	if (r == null) die("no response for efs cmd " + cmd);
	if (substr(r, 0, 4) != hdr) die("diag error rsp: " + hexenc(r));
	return substr(r, 4);
}
function cleanup() {
	ep.ioctl(fs.IOC_DIR_NONE, 0xb5, 2, 0);  // RPMSG_DESTROY_EPT_IOCTL
	ep.close(); ctrl.close();
}

function hello() {
	let w = u32(0x100000) + u32(0x100000) + u32(0x100000) + u32(0x100000) + u32(0x100000) + u32(0x100000);
	let r = efs(0, w + u32(1) + u32(1) + u32(1) + u32(0xffffffff));
	if (DEBUG) warn("hello rsp ", hexenc(r), "\n");
}
let cmd = ARGV[0], arg = ARGV[1];
if (getenv("HELLO")) hello();
if (cmd == "ver") {
	let r = xfer(u8(0x7c), u8(0x7c));  // extended build id
	print("extbuildid: ", r ? hexenc(r) : "none", "\n");
	if (r) print("strings: ", join(" | ", filter(split(substr(r, 12), chr(0)), x => x != "")), "\n");
} else if (cmd == "ls") {
	let r = efs(11, arg + chr(0));   // OPENDIR
	let dirp = rd32(r, 0), err = rd32s(r, 4);
	if (err != 0) { print("opendir errno ", err, "\n"); cleanup(); exit(1); }
	for (let seq = 1; seq < 500; seq++) {
		let e = efs(12, u32(dirp) + u32(seq));  // READDIR
		let derr = rd32s(e, 8), etype = rd32(e, 12), mode = rd32(e, 16), size = rd32(e, 20);
		let nm = substr(e, 36); nm = split(nm, chr(0))[0];
		if (derr != 0 || nm == "") break;
		printf("%s\t%d\t%o\t%s\n", etype == 1 ? "d" : (etype == 2 ? "l" : "f"), size, mode, nm);
	}
	efs(13, u32(dirp));  // CLOSEDIR
} else if (cmd == "stat") {
	let r = efs(15, arg + chr(0));
	print("errno ", rd32s(r, 0), " mode ", sprintf("%o", rd32(r, 4)), " size ", rd32(r, 8), "\n");
} else if (cmd == "get") {
	let r = efs(2, u32(0) + u32(0) + arg + chr(0));  // OPEN O_RDONLY
	let fd = rd32s(r, 0), err = rd32s(r, 4);
	if (fd < 0) { print("open errno ", err, "\n"); cleanup(); exit(1); }
	let data = "";
	for (let off = 0; off < 65536; ) {
		let rr = efs(4, u32(fd) + u32(512) + u32(off));  // READ
		let n = rd32s(rr, 8);
		if (n <= 0) break;
		data += substr(rr, 16, n); off += n;
	}
	efs(3, u32(fd));
	print(length(data), " bytes: ", hexenc(data), "\n");
} else if (cmd == "put" && getenv("ALLOW_WRITE") == "1") {
	// put <local file> <efs path>: create/truncate and write, then read back and compare
	let data = fs.readfile(arg);
	let path = ARGV[2];
	if (data == null || !path) die("put: need local file and efs path");
	let r = efs(2, u32(0x241) + u32(0x1ff) + path + chr(0));  // O_WRONLY|O_CREAT|O_TRUNC, 0777
	let fd = rd32s(r, 0), err = rd32s(r, 4);
	if (fd < 0) { print("open-w errno ", err, " ", path, "\n"); cleanup(); exit(1); }
	for (let off = 0; off < length(data); ) {
		let chunk = substr(data, off, 256);
		let w = efs(5, u32(fd) + u32(off) + chunk);
		let n = rd32s(w, 8);
		if (n <= 0) { print("write err ", rd32s(w, 12), " ", path, "\n"); efs(3, u32(fd)); cleanup(); exit(1); }
		off += n;
	}
	efs(3, u32(fd));
	let r2 = efs(2, u32(0) + u32(0) + path + chr(0));
	let fd2 = rd32s(r2, 0), back = "";
	if (fd2 >= 0) {
		for (let off = 0; off < 65536; ) {
			let rr = efs(4, u32(fd2) + u32(512) + u32(off));
			let n = rd32s(rr, 8); if (n <= 0) break;
			back += substr(rr, 16, n); off += n;
		}
		efs(3, u32(fd2));
	}
	print(back == data ? "OK " : "MISMATCH ", length(data), " ", path, "\n");
} else if (cmd == "mkdir" && getenv("ALLOW_WRITE") == "1") {
	let r = efs(9, u16(0x1ff) + arg + chr(0));
	print("mkdir errno ", rd32s(r, 0), " ", arg, "\n");
} else if (cmd == "sync" && getenv("ALLOW_WRITE") == "1") {
	let r = efs(48, u16(1) + "/" + chr(0));  // EFS2_DIAG_SYNC_NO_WAIT
	print("sync rsp ", hexenc(r), "\n");
} else {
	print("usage: ver | ls <dir> | stat <path> | get <path>\n");
}
cleanup();
