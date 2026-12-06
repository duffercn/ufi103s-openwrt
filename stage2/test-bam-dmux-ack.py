#!/usr/bin/env python3
"""Host-only deterministic regression tests of the patched ACK wait helper.

Usage: python3 test-bam-dmux-ack.py <fully patched qcom_bam_dmux.c>
No target traffic, device access or kernel modification.
"""
from pathlib import Path
import subprocess
import sys
import tempfile

src = Path(sys.argv[1]).read_text()
start = src.index("static bool bam_dmux_ack_changed(")
end = src.index("/* Read-only evidence:", start)
helper = src[start:end]
prefix = r'''
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#include <limits.h>
#define BAM_DMUX_REMOTE_TIMEOUT 2000UL
#define IRQCHIP_STATE_LINE_LEVEL 0
#define msecs_to_jiffies(v) (v)
#define READ_ONCE(v) (v)
#define time_after_eq(a,b) ((long)((a)-(b))>=0)
struct bam_dmux {
    bool vote_pending, vote_enable, pc_state;
    int vote_result, vote_ack_before, pc_ack_irq, pc_irq;
    int pc_ack_completion, pc_wait;
    void *dev;
};
static unsigned long jiffies, toggle_at, irq_at;
static bool initial_level, fail_read, pc_level, fail_pc_read;
static int warnings;
static int irq_get_irqchip_state(int irq, int type, bool *level) {
    (void)type;
    if (irq == 2) { if (fail_pc_read) return -1; *level = pc_level; return 0; }
    if (fail_read) return -1;
    *level = initial_level ^ (jiffies >= toggle_at);
    return 0;
}
#define completion_done(c) ((void)(c), jiffies >= irq_at)
#define dev_warn_ratelimited(dev, ...) ((void)(dev), ++warnings)
#define reinit_completion(c) do { (void)(c); if (jiffies >= irq_at) irq_at = ULONG_MAX; } while (0)
#define wait_for_completion_timeout(c,timeout) ({ \
    unsigned long end = jiffies + (timeout); \
    while (jiffies < end && !completion_done(c)) ++jiffies; \
    completion_done(c); })
'''
suffix = r'''
static struct bam_dmux reset(bool baseline, unsigned long toggle, unsigned long irq) {
    jiffies=0; toggle_at=toggle; irq_at=irq; initial_level=baseline;
    fail_read=false; fail_pc_read=false; pc_level=true; warnings=0;
    return (struct bam_dmux){.vote_pending=true,.vote_ack_before=baseline, .pc_ack_irq=1, .pc_irq=2, .pc_state=true};
}
int main(void) {
    struct bam_dmux d;
    d=reset(false, 10, 10);
    d.vote_pending=false;
    assert(bam_dmux_wait_for_ack(&d) && jiffies==0);
    d=reset(false, 10, 10);
    assert(bam_dmux_wait_for_ack(&d) && !d.vote_pending && !warnings);
    d=reset(true, 15, ULONG_MAX);
    assert(bam_dmux_wait_for_ack(&d) && !d.vote_pending && warnings==1 && jiffies==2000);
    d=reset(false, 80, 2); /* unrelated earlier wakeup does not validate ACK */
    assert(bam_dmux_wait_for_ack(&d) && jiffies>=80);
    d=reset(true, ULONG_MAX, 2);
    assert(!bam_dmux_wait_for_ack(&d) && d.vote_pending && jiffies==2000);
    d=reset(false, ULONG_MAX, ULONG_MAX);
    assert(!bam_dmux_wait_for_ack(&d) && jiffies==2000);
    d=reset(false, 1, 1); d.vote_result=-5;
    assert(!bam_dmux_wait_for_ack(&d) && jiffies==0);
    d=reset(false, 10, 10); fail_read=true;
    assert(!bam_dmux_wait_for_ack(&d) && jiffies==2000);
    d=reset(false, ULONG_MAX, 20); d.vote_ack_before=-1;
    assert(bam_dmux_wait_for_ack(&d) && jiffies==20);
    d=reset(false, ULONG_MAX, ULONG_MAX); d.vote_ack_before=-1;
    assert(!bam_dmux_wait_for_ack(&d) && jiffies==2000);
    d=reset(false, 15, ULONG_MAX); pc_level=false;
    assert(!bam_dmux_wait_for_ack(&d) && d.vote_pending && !warnings);
    d=reset(false, 15, ULONG_MAX); fail_pc_read=true;
    assert(!bam_dmux_wait_for_ack(&d) && d.vote_pending && !warnings);
    puts("12 ACK-state regression checks passed");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    c = Path(tmp, "test.c")
    exe = Path(tmp, "test")
    c.write_text(prefix + helper + suffix)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror", str(c), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
