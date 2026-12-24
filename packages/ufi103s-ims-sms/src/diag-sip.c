// SPDX-License-Identifier: GPL-2.0-only
/*
 * diag-sip - capture the MSM8916 modem's IMS log packets (SIP messages,
 * registration state) over the SMD DIAG channel, with a narrow log mask.
 *
 * Only log codes 0x1560..0x15ff and 0x1830..0x18ff (equip 1, IMS area) are
 * enabled, so the modem is not flooded with LTE PHY logs.  The mask is sent
 * both as DIAG_LOG_CONFIG_F on the data channel and as a DIAG_CTRL_MSG_LOG_MASK
 * on DIAG_CNTL (whichever this firmware honours), and is disabled again on exit.
 *
 * Usage: diag-sip <seconds> [rawdump-file]
 * Prints "code len text..." for each log packet; SIP text is printed as-is.
 * Output contains IMSI/IMPU/IMEI/addresses: keep it private.
 */
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>
#include <dirent.h>

#define CTRL_DEV "/dev/rpmsg_ctrl2"
struct rpmsg_endpoint_info { char name[32]; uint32_t src, dst; };
#define RPMSG_CREATE_EPT_IOCTL _IOW(0xb5, 0x1, struct rpmsg_endpoint_info)
#define RPMSG_DESTROY_EPT_IOCTL _IO(0xb5, 0x2)

#define EQUIP 1
#define NITEMS 0x900                 /* items 0..0x8ff of equip 1 */
#define MASKSZ ((NITEMS + 7) / 8)

static volatile int stop;
static void on_sig(int s) { (void)s; stop = 1; }

static int find_ep(const char *name)
{
	DIR *d = opendir("/sys/class/rpmsg"); struct dirent *e; char p[300], b[64];
	int n = -1;
	if (!d) return -1;
	while ((e = readdir(d))) {
		if (strncmp(e->d_name, "rpmsg", 5) || !strcmp(e->d_name, "rpmsg_ctrl") || strstr(e->d_name, "ctrl")) continue;
		snprintf(p, sizeof p, "/sys/class/rpmsg/%s/name", e->d_name);
		FILE *f = fopen(p, "r"); if (!f) continue;
		if (fgets(b, sizeof b, f)) { b[strcspn(b, "\n")] = 0; if (!strcmp(b, name)) n = atoi(e->d_name + 5); }
		fclose(f);
	}
	closedir(d);
	return n;
}

static int open_ep(int ctrl, const char *name, int *created)
{
	int n = find_ep(name); char p[64];
	*created = 0;
	if (n < 0) {
		struct rpmsg_endpoint_info i; memset(&i, 0, sizeof i);
		strncpy(i.name, name, 31); i.src = i.dst = 0xffffffff;
		if (ioctl(ctrl, RPMSG_CREATE_EPT_IOCTL, &i) < 0) { perror("create ept"); return -1; }
		*created = 1;
		for (int t = 0; t < 50 && (n = find_ep(name)) < 0; t++) usleep(100000);
		usleep(200000);
	}
	if (n < 0) return -1;
	snprintf(p, sizeof p, "/dev/rpmsg%d", n);
	return open(p, O_RDWR);
}

static void put32(uint8_t *p, uint32_t v) { p[0] = v; p[1] = v >> 8; p[2] = v >> 16; p[3] = v >> 24; }

static void setmask(uint8_t *m, int lo, int hi) { for (int i = lo; i <= hi; i++) m[i / 8] |= 1 << (i % 8); }

static uint16_t crc16(const uint8_t *p, size_t n)
{
	uint16_t c = 0xffff;
	while (n--) { c ^= *p++; for (int b = 0; b < 8; b++) c = (c & 1) ? (c >> 1) ^ 0x8408 : c >> 1; }
	return ~c;
}

static void handle(const uint8_t *p, size_t n, FILE *raw)
{
	if (raw) { uint32_t l = n; fwrite(&l, 4, 1, raw); fwrite(p, 1, n, raw); fflush(raw); }
	if (n < 16 || p[0] != 0x10) {
		if (n && p[0] != 0x10) {
			printf("pkt cmd=0x%02x len=%zu:", p[0], n);
			for (size_t i = 0; i < n && i < 24; i++) printf(" %02x", p[i]);
			printf("\n");
		}
		return;
	}
	uint16_t code = p[6] | p[7] << 8;
	time_t now = time(NULL); struct tm tm; gmtime_r(&now, &tm);
	printf("%02d:%02d:%02d LOG 0x%04x len %zu\n", tm.tm_hour, tm.tm_min, tm.tm_sec, code, n - 16);
	/* print printable runs (SIP text is ASCII) */
	size_t i = 16;
	while (i < n) {
		size_t j = i;
		while (j < n && (p[j] == '\r' || p[j] == '\n' || p[j] == '\t' || (p[j] >= 0x20 && p[j] < 0x7f))) j++;
		if (j - i >= 6) { fwrite(p + i, 1, j - i, stdout); printf("\n"); }
		i = j + 1;
	}
	fflush(stdout);
}

int main(int argc, char **argv)
{
	int secs = argc > 1 ? atoi(argv[1]) : 60, cd, cc;
	FILE *raw = argc > 2 ? fopen(argv[2], "wb") : NULL;
	int ctrl = open(CTRL_DEV, O_RDWR);
	if (ctrl < 0) { perror(CTRL_DEV); return 1; }
	int dfd = open_ep(ctrl, "DIAG", &cd);
	int cfd = open_ep(ctrl, "DIAG_CNTL", &cc);
	if (dfd < 0) { fprintf(stderr, "no DIAG endpoint\n"); return 1; }
	if (cfd < 0) fprintf(stderr, "no DIAG_CNTL endpoint (continuing)\n");
	signal(SIGINT, on_sig); signal(SIGTERM, on_sig);

	uint8_t mask[MASKSZ]; memset(mask, 0, sizeof mask);
	setmask(mask, 0x560, 0x5ff); setmask(mask, 0x830, 0x8ff);

	/* DIAG_LOG_CONFIG_F set mask on the data channel (raw request) */
	uint8_t req[16 + MASKSZ]; memset(req, 0, sizeof req);
	req[0] = 0x73; put32(req + 4, 3); put32(req + 8, EQUIP); put32(req + 12, NITEMS);
	memcpy(req + 16, mask, MASKSZ);
	if (write(dfd, req, sizeof req) < 0) perror("write 0x73");

	/* DIAG_CTRL_MSG_LOG_MASK (status VALID) on DIAG_CNTL */
	if (cfd >= 0) {
		uint8_t c[19 + MASKSZ]; memset(c, 0, sizeof c);
		put32(c, 9); put32(c + 4, 11 + MASKSZ);
		c[8] = 1; c[9] = 3; c[10] = EQUIP; put32(c + 11, NITEMS); put32(c + 15, MASKSZ);
		memcpy(c + 19, mask, MASKSZ);
		if (write(cfd, c, sizeof c) < 0) perror("write cntl");
	}

	uint8_t buf[8192], fr[16384]; size_t fl = 0; int esc = 0;
	time_t end = time(NULL) + secs;
	struct pollfd pf[2] = { { dfd, POLLIN, 0 }, { cfd, POLLIN, 0 } };
	while (!stop && time(NULL) < end) {
		if (poll(pf, cfd >= 0 ? 2 : 1, 1000) <= 0) continue;
		if (cfd >= 0 && (pf[1].revents & POLLIN)) {
			ssize_t r = read(cfd, buf, sizeof buf);
			if (r > 0) { printf("CNTL rx %zd:", r); for (ssize_t i = 0; i < r && i < 24; i++) printf(" %02x", buf[i]); printf("\n"); }
		}
		if (!(pf[0].revents & POLLIN)) continue;
		ssize_t r = read(dfd, buf, sizeof buf);
		if (r <= 0) { if (r < 0 && errno != EINTR) { perror("read"); break; } continue; }
		for (ssize_t i = 0; i < r; i++) {
			uint8_t ch = buf[i];
			if (ch == 0x7e) {
				if (fl >= 3 && crc16(fr, fl - 2) == (fr[fl - 2] | fr[fl - 1] << 8)) handle(fr, fl - 2, raw);
				else if (fl) printf("bad frame len %zu\n", fl);
				fl = 0; esc = 0; continue;
			}
			if (esc) { ch ^= 0x20; esc = 0; } else if (ch == 0x7d) { esc = 1; continue; }
			if (fl < sizeof fr) fr[fl++] = ch;
		}
	}

	/* disable: 0x73 op 0, and CNTL all-disabled */
	uint8_t dis[8] = { 0x73, 0, 0, 0, 0, 0, 0, 0 };
	if (write(dfd, dis, sizeof dis) < 0) perror("write disable");
	if (cfd >= 0) {
		uint8_t c[19]; memset(c, 0, sizeof c);
		put32(c, 9); put32(c + 4, 11); c[8] = 1; c[9] = 1;
		if (write(cfd, c, sizeof c) < 0) perror("write cntl disable");
	}
	usleep(300000);
	if (cd) ioctl(dfd, RPMSG_DESTROY_EPT_IOCTL);
	if (cc && cfd >= 0) ioctl(cfd, RPMSG_DESTROY_EPT_IOCTL);
	close(dfd); if (cfd >= 0) close(cfd); close(ctrl);
	if (raw) fclose(raw);
	return 0;
}
