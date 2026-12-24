// SPDX-License-Identifier: GPL-2.0-or-later
/*
 * imsdcm-lite: minimal AP-side IMS data connection service (QMI service 770,
 * "IMS DCM") for MSM8916 basebands running IMS in hybrid mode
 * (/nv/item_files/ims/ims_hybrid_enable = 1).
 *
 * Protocol follows baiyunquan/msm8916-openwrt packages/ufi-voice/files/imsdcm
 * (itself after postmarketOS 81voltd). The PDN itself is brought up by an
 * external helper script (no ModemManager bearer), which prints the address.
 *
 *   imsdcm-lite flags <3gpp-profile-index>   set IMCN=1, PCSCF-via-PCO=1 (WDS 0x28) and verify
 *   imsdcm-lite serve <pdn-script>           publish service 770 and serve requests
 *
 * pdn-script is called as:  <script> up <apn> <family 0|1> <wds-profile>   (stdout: address)
 *                           <script> down
 */
#include <errno.h>
#include <stdarg.h>
#include <poll.h>
#include <sys/wait.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <time.h>
#include <unistd.h>

#ifndef AF_QIPCRTR
#define AF_QIPCRTR 42
#endif
struct sockaddr_qrtr { unsigned short sq_family; uint32_t sq_node; uint32_t sq_port; };
#define QRTR_PORT_CTRL 0xfffffffeu
enum { QRTR_TYPE_DATA = 1, QRTR_TYPE_NEW_SERVER = 4, QRTR_TYPE_DEL_SERVER = 5,
       QRTR_TYPE_DEL_CLIENT = 6, QRTR_TYPE_NEW_LOOKUP = 10 };

#define SVC_DCM 770
#define SVC_WDS 1

static void logm(const char *fmt, ...) __attribute__((format(printf, 1, 2)));
static void logm(const char *fmt, ...)
{
	char ts[16]; time_t t = time(NULL); va_list ap;
	strftime(ts, sizeof ts, "%H:%M:%S", localtime(&t));
	printf("%s ", ts);
	va_start(ap, fmt); vprintf(fmt, ap); va_end(ap);
	putchar('\n'); fflush(stdout);
}

static void hexlog(const char *tag, const uint8_t *b, size_t n)
{
	char s[2 * 512 + 1]; size_t i;
	if (n > 512) n = 512;
	for (i = 0; i < n; i++) sprintf(s + 2 * i, "%02x", b[i]);
	s[2 * n] = 0;
	logm("%s %s", tag, s);
}

/* ---- TLV helpers ---- */
struct buf { uint8_t d[1024]; size_t n; };
static void put(struct buf *b, const void *p, size_t n) { memcpy(b->d + b->n, p, n); b->n += n; }
static void put8(struct buf *b, uint8_t v) { put(b, &v, 1); }
static void put16(struct buf *b, uint16_t v) { uint8_t x[2] = { v, v >> 8 }; put(b, x, 2); }
static void put32(struct buf *b, uint32_t v) { uint8_t x[4] = { v, v >> 8, v >> 16, v >> 24 }; put(b, x, 4); }
static void tlv_hdr(struct buf *b, uint8_t t, uint16_t len) { put8(b, t); put16(b, len); }
static void tlv_u8(struct buf *b, uint8_t t, uint8_t v) { tlv_hdr(b, t, 1); put8(b, v); }
static void tlv_u32(struct buf *b, uint8_t t, uint32_t v) { tlv_hdr(b, t, 4); put32(b, v); }
static void tlv_res(struct buf *b, uint16_t result, uint16_t err) { tlv_hdr(b, 2, 4); put16(b, result); put16(b, err); }
static uint16_t rd16(const uint8_t *p) { return p[0] | p[1] << 8; }
static uint32_t rd32(const uint8_t *p) { return p[0] | p[1] << 8 | p[2] << 16 | (uint32_t)p[3] << 24; }

/* find TLV t in body; returns pointer and sets *len, or NULL */
static const uint8_t *tlv_find(const uint8_t *body, size_t n, uint8_t t, uint16_t *len)
{
	size_t p = 0;
	while (p + 3 <= n) {
		uint16_t l = rd16(body + p + 1);
		if (p + 3 + l > n) break;
		if (body[p] == t) { *len = l; return body + p + 3; }
		p += 3 + l;
	}
	return NULL;
}

static int qrtr_open(uint32_t *node, uint32_t *port)
{
	struct sockaddr_qrtr sq; socklen_t sl = sizeof sq;
	int fd = socket(AF_QIPCRTR, SOCK_DGRAM | SOCK_CLOEXEC, 0);
	if (fd < 0) { perror("socket(AF_QIPCRTR)"); return -1; }
	if (getsockname(fd, (struct sockaddr *)&sq, &sl) < 0) { perror("getsockname"); close(fd); return -1; }
	*node = sq.sq_node; *port = sq.sq_port;
	return fd;
}

static int send_to(int fd, uint32_t node, uint32_t port, const void *d, size_t n)
{
	struct sockaddr_qrtr sq = { AF_QIPCRTR, node, port };
	return sendto(fd, d, n, 0, (struct sockaddr *)&sq, sizeof sq);
}

/* QMI-over-QRTR message: u8 type, u16 txn, u16 msg, u16 len, TLVs */
static size_t qmi_msg(uint8_t *out, uint8_t type, uint16_t txn, uint16_t msg, const struct buf *body)
{
	out[0] = type; out[1] = txn; out[2] = txn >> 8; out[3] = msg; out[4] = msg >> 8;
	out[5] = body->n; out[6] = body->n >> 8;
	memcpy(out + 7, body->d, body->n);
	return 7 + body->n;
}

/* ---- client side: find a service and do one request/response ---- */
static int lookup(int fd, uint32_t mynode, uint32_t svc, uint32_t *snode, uint32_t *sport)
{
	uint32_t pkt[5] = { QRTR_TYPE_NEW_LOOKUP, svc, 0, 0, 0 };  /* full qrtr_ctrl_pkt: in-kernel ns drops short packets */
	uint8_t rb[256]; struct pollfd pf = { fd, POLLIN, 0 };
	if (send_to(fd, mynode, QRTR_PORT_CTRL, pkt, sizeof pkt) < 0) return -1;
	while (poll(&pf, 1, 3000) > 0) {
		struct sockaddr_qrtr sq; socklen_t sl = sizeof sq;
		ssize_t n = recvfrom(fd, rb, sizeof rb, 0, (struct sockaddr *)&sq, &sl);
		if (n >= 20 && rd32(rb) == QRTR_TYPE_NEW_SERVER && rd32(rb + 4) == svc) {
			*snode = rd32(rb + 12); *sport = rd32(rb + 16);
			return 0;
		}
	}
	return -1;
}

static int request(int fd, uint32_t n, uint32_t p, uint16_t msg, const struct buf *body, uint8_t *rsp, size_t *rlen)
{
	static uint16_t txn = 1;
	uint8_t out[1100]; size_t ol = qmi_msg(out, 0, ++txn, msg, body);
	struct pollfd pf = { fd, POLLIN, 0 };
	if (send_to(fd, n, p, out, ol) < 0) return -1;
	while (poll(&pf, 1, 5000) > 0) {
		struct sockaddr_qrtr sq; socklen_t sl = sizeof sq;
		ssize_t r = recvfrom(fd, rsp, 2048, 0, (struct sockaddr *)&sq, &sl);
		if (r >= 7 && sq.sq_port == p && rsp[0] == 2 && rd16(rsp + 1) == txn && rd16(rsp + 3) == msg) {
			*rlen = r; return 0;
		}
	}
	return -1;
}

static int profile_flags(int idx)
{
	uint32_t node, port, sn, sp; uint8_t rsp[2048]; size_t rl; uint16_t l;
	int fd = qrtr_open(&node, &port), ok = 0;
	if (fd < 0 || lookup(fd, node, SVC_WDS, &sn, &sp) < 0) { fprintf(stderr, "WDS lookup failed\n"); return 1; }
	struct buf b = { .n = 0 };
	tlv_hdr(&b, 0x01, 2); put8(&b, 0); put8(&b, idx);   /* 3GPP profile idx */
	tlv_u8(&b, 0x1f, 1);                                   /* IM CN flag */
	tlv_u8(&b, 0x22, 1);                                   /* P-CSCF address via PCO */
	if (request(fd, sn, sp, 0x28, &b, rsp, &rl) < 0) { fprintf(stderr, "modify profile: no response\n"); return 1; }
	const uint8_t *r = tlv_find(rsp + 7, rl - 7, 0x02, &l);
	printf("modify result=%u error=%u\n", r ? rd16(r) : 9, r ? rd16(r + 2) : 0);
	b.n = 0; tlv_hdr(&b, 0x01, 2); put8(&b, 0); put8(&b, idx);
	if (request(fd, sn, sp, 0x2b, &b, rsp, &rl) < 0) { fprintf(stderr, "get profile: no response\n"); return 1; }
	const uint8_t *im = tlv_find(rsp + 7, rl - 7, 0x1f, &l), *pc = tlv_find(rsp + 7, rl - 7, 0x22, &l);
	printf("profile %d IMCN=%d PCSCF_PCO=%d\n", idx, im ? im[0] : -1, pc ? pc[0] : -1);
	ok = im && pc && im[0] == 1 && pc[0] == 1;
	close(fd);
	return ok ? 0 : 2;
}

/* ---- server side ---- */
struct conn { int used; uint8_t fam; uint32_t conn, sub; };
static struct conn conns[8];
static uint16_t ind_txn = 1;

static void reply(int fd, uint32_t n, uint32_t p, uint16_t txn, uint16_t msg, const struct buf *b)
{
	uint8_t out[1100]; size_t ol = qmi_msg(out, 2, txn, msg, b);
	hexlog("TX", out, ol);
	send_to(fd, n, p, out, ol);
}

static void indicate(int fd, uint32_t n, uint32_t p, int local, const char *addr)
{
	struct buf b = { .n = 0 }; uint8_t out[1100];
	if (addr && *addr) tlv_res(&b, 0, 0); else tlv_res(&b, 0, 13);
	tlv_u8(&b, 0x01, local);
	tlv_u32(&b, 0x10, conns[local].conn);
	if (addr && *addr) {
		size_t al = strlen(addr);
		tlv_hdr(&b, 0x11, 5 + al); put32(&b, conns[local].fam); put8(&b, al); put(&b, addr, al);
	}
	tlv_u32(&b, 0x12, conns[local].sub);
	size_t ol = qmi_msg(out, 4, ind_txn++, 0x20, &b);
	hexlog("IND", out, ol);
	send_to(fd, n, p, out, ol);
}

/* Run "<script> <args>" with a hard 45 s limit: a hung qmicli must never
 * block the service loop (the modem would then never get its answer). */
static int run_script(const char *script, const char *args, char *out, size_t outsz)
{
	char cmd[512]; int pfd[2], st = -1; size_t n = 0; pid_t pid;
	snprintf(cmd, sizeof cmd, "%s %s", script, args);
	logm("exec %s", cmd);
	if (pipe(pfd) < 0) return -1;
	pid = fork();
	if (pid < 0) { close(pfd[0]); close(pfd[1]); return -1; }
	if (pid == 0) {
		setpgid(0, 0);
		dup2(pfd[1], 1); close(pfd[0]); close(pfd[1]);
		execl("/bin/sh", "sh", "-c", cmd, (char *)NULL);
		_exit(127);
	}
	close(pfd[1]);
	time_t end = time(NULL) + 45;
	for (;;) {
		struct pollfd pf = { pfd[0], POLLIN, 0 };
		int left = (int)(end - time(NULL));
		if (left <= 0) { logm("script timeout, killing"); kill(-pid, SIGKILL); break; }
		if (poll(&pf, 1, left * 1000) <= 0) continue;
		char buf[256]; ssize_t r = read(pfd[0], buf, sizeof buf);
		if (r <= 0) break;
		if (out && n + 1 < outsz) { size_t c = (size_t)r < outsz - 1 - n ? (size_t)r : outsz - 1 - n; memcpy(out + n, buf, c); n += c; }
	}
	close(pfd[0]);
	if (waitpid(pid, &st, 0) < 0) st = -1;
	if (out) { out[n] = 0; while (n && (out[n - 1] == '\n' || out[n - 1] == ' ')) out[--n] = 0; }
	return st;
}

static int serve(const char *script)
{
	uint32_t node, port; uint8_t rb[4096];
	int fd = qrtr_open(&node, &port);
	if (fd < 0) return 1;
	uint32_t pub[5] = { QRTR_TYPE_NEW_SERVER, SVC_DCM, (0 << 8) | 1, node, port };
	if (send_to(fd, node, QRTR_PORT_CTRL, pub, sizeof pub) < 0) { perror("publish"); return 1; }
	logm("published service %d v1 i0 at %u:%u", SVC_DCM, node, port);
	for (;;) {
		struct sockaddr_qrtr sq; socklen_t sl = sizeof sq;
		ssize_t n = recvfrom(fd, rb, sizeof rb, 0, (struct sockaddr *)&sq, &sl);
		if (n < 0) { if (errno == EINTR) continue; perror("recvfrom"); return 1; }
		if (sq.sq_port == QRTR_PORT_CTRL) {
			if (n >= 12 && rd32(rb) == QRTR_TYPE_DEL_CLIENT) logm("client gone %u:%u", rd32(rb + 4), rd32(rb + 8));
			continue;
		}
		hexlog("RX", rb, n);
		if (n < 7) continue;
		uint16_t txn = rd16(rb + 1), msg = rd16(rb + 3), ln = rd16(rb + 5), l;
		const uint8_t *body = rb + 7; if (7 + ln > n) ln = n - 7;
		struct buf b = { .n = 0 };
		if (msg == 0x20) {
			const uint8_t *spec = tlv_find(body, ln, 0x01, &l);
			char apn[128] = "ims"; uint32_t apn_type = 0, rat = 0, fam = 1, prof = 0, cn = 0, sub = 0;
			if (spec && l >= 1) {
				uint8_t al = spec[0];
				if (al < sizeof apn && 1 + al <= l) { memcpy(apn, spec + 1, al); apn[al] = 0; }
				if (1 + al + 16 <= l) { apn_type = rd32(spec + 1 + al); rat = rd32(spec + 5 + al); fam = rd32(spec + 9 + al); prof = rd32(spec + 13 + al); }
			}
			const uint8_t *t;
			if ((t = tlv_find(body, ln, 0x10, &l)) && l >= 4) cn = rd32(t);
			if ((t = tlv_find(body, ln, 0x13, &l)) && l >= 4) sub = rd32(t);
			logm("start_connection apn=%s apn_type=%u rat=%u fam=%u wds_profile=%u conn=%u sub=%u", apn, apn_type, rat, fam, prof, cn, sub);
			int local = 1;
			while (local < 8 && conns[local].used) local++;
			if (local >= 8) { tlv_res(&b, 1, 5); reply(fd, sq.sq_node, sq.sq_port, txn, msg, &b); continue; }
			char args[200], addr[128] = "";
			snprintf(args, sizeof args, "up %s %u %u", apn, fam, prof);
			int rc = run_script(script, args, addr, sizeof addr);
			if (rc != 0 || !addr[0]) {
				logm("pdn up failed rc=%d", rc);
				tlv_res(&b, 1, 1); reply(fd, sq.sq_node, sq.sq_port, txn, msg, &b);
				continue;
			}
			conns[local] = (struct conn){ 1, fam, cn, sub };
			tlv_res(&b, 0, 0); tlv_u8(&b, 0x10, local); tlv_u32(&b, 0x11, cn); tlv_u32(&b, 0x12, sub);
			reply(fd, sq.sq_node, sq.sq_port, txn, msg, &b);
			logm("pdn up local=%d addr=%s", local, addr);
			indicate(fd, sq.sq_node, sq.sq_port, local, addr);
		} else if (msg == 0x21) {
			const uint8_t *t; int local = 0xff; uint32_t echo = 0;
			if ((t = tlv_find(body, ln, 0x01, &l)) && l >= 1) local = t[0];
			if ((t = tlv_find(body, ln, 0x10, &l)) && l >= 4) echo = rd32(t);
			logm("stop_connection local=%d echo=%u", local, echo);
			int known = local > 0 && local < 8 && conns[local].used;
			if (known) run_script(script, "down", NULL, 0);
			tlv_res(&b, 0, 0); tlv_u8(&b, 0x10, local); tlv_u32(&b, 0x11, echo);
			reply(fd, sq.sq_node, sq.sq_port, txn, msg, &b);
			if (known) { indicate(fd, sq.sq_node, sq.sq_port, local, NULL); conns[local].used = 0; }
		} else {
			logm("msg 0x%02x: plain success", msg);
			tlv_res(&b, 0, 0); reply(fd, sq.sq_node, sq.sq_port, txn, msg, &b);
		}
	}
}

int main(int argc, char **argv)
{
	if (argc == 3 && !strcmp(argv[1], "flags")) return profile_flags(atoi(argv[2]));
	if (argc == 3 && !strcmp(argv[1], "serve")) return serve(argv[2]);
	fprintf(stderr, "usage: %s flags <idx> | serve <pdn-script>\n", argv[0]);
	return 2;
}
