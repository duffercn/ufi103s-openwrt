#!/usr/bin/env python3
"""Host-only tests of the actual patched PC transition and ACK wait helpers."""
from pathlib import Path
import subprocess
import sys
import tempfile

src = Path(sys.argv[1]).read_text()
ack = src[src.index("static bool bam_dmux_ack_changed("):src.index("/* Read-only evidence:")]
ack_write = src[src.index("static bool bam_dmux_pc_ack("):src.index("static bool bam_dmux_skb_dma_map(")]
pc = src[src.index("/* pc_lock held:"):src.index("static irqreturn_t bam_dmux_pc_ack_irq(")]
prefix = r'''
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#include <limits.h>
#define BAM_DMUX_REMOTE_TIMEOUT 2000UL
#define IRQCHIP_STATE_LINE_LEVEL 0
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v,x) ((v)=(x))
#define time_after_eq(a,b) ((long)((a)-(b))>=0)
typedef int irqreturn_t;
#define IRQ_HANDLED 1
struct bam_dmux {
    bool vote_pending, vote_enable, pc_state, pc_ack_state;
    int vote_result, vote_ack_before, pc_ack_irq, pc_irq;
    int pc_ack_completion, pc_wait, pc_lock;
    void *dev, *rx, *tx, *pc_ack;
    unsigned pc_ack_mask;
};
static unsigned long jiffies, toggle_at, irq_at;
static bool initial_level, pc_level, fail_pc_read, fail_ack_read, fail_ack_write, fail_power_on;
static int warnings, off, on, acked;
static int irq_get_irqchip_state(int irq, int type, bool *level) {
    (void)type;
    if (irq == 2) { if (fail_pc_read) return -1; *level = pc_level; return 0; }
    if (fail_ack_read) return -1;
    *level = initial_level ^ (jiffies >= toggle_at);
    return 0;
}
#define completion_done(c) ((void)(c), jiffies >= irq_at)
#define dev_warn_ratelimited(dev, ...) ((void)(dev), ++warnings)
#define dev_dbg(dev, ...) ((void)(dev))
#define dev_err(dev, ...) ((void)(dev), ++warnings)
#define wake_up_all(p) ((void)(p))
#define mutex_lock(p) do { assert(!*(p)); ++*(p); } while (0)
#define mutex_unlock(p) do { assert(*(p)==1); --*(p); } while (0)
#define reinit_completion(c) do { (void)(c); if (jiffies >= irq_at) irq_at = ULONG_MAX; } while (0)
#define wait_for_completion_timeout(c,timeout) ({ \
    unsigned long end = jiffies + (timeout); \
    while (jiffies < end && !completion_done(c)) ++jiffies; \
    completion_done(c); })
static void bam_dmux_power_off(struct bam_dmux *d) {
    assert(d->pc_lock); ++off; d->rx=d->tx=NULL;
}
static bool bam_dmux_power_on(struct bam_dmux *d) {
    assert(d->pc_lock); ++on; if (fail_power_on) return false; d->rx=d; return true;
}
static int qcom_smem_state_update_bits(void *state, unsigned mask, unsigned val) {
    (void)state; assert(mask==1); assert(val==0 || val==1);
    if (fail_ack_write) return -1;
    ++acked; return 0;
}
'''
suffix = r'''
static struct bam_dmux reset(void) {
    jiffies=0; toggle_at=15; irq_at=ULONG_MAX; initial_level=true;
    pc_level=false; fail_pc_read=fail_ack_read=fail_ack_write=fail_power_on=false;
    warnings=off=on=acked=0;
    return (struct bam_dmux){.vote_pending=true,.vote_ack_before=true,
        .pc_ack_irq=1,.pc_irq=2,.pc_state=true,.rx=(void*)1,.tx=(void*)2,.pc_ack_mask=1};
}
int main(void) {
    struct bam_dmux d;
    d=reset(); /* exact observed state: ACK 1->0, real PC low, cached high */
    assert(bam_dmux_wait_for_ack(&d) && !d.vote_pending && !d.pc_state);
    assert(!d.rx && !d.tx && off==1 && acked==1 && warnings==2 && d.pc_ack_state);
    assert(bam_dmux_pc_irq(2,&d)==IRQ_HANDLED && off==1 && acked==1);
    pc_level=true; /* subsequent real up edge must still function */
    assert(bam_dmux_pc_irq(2,&d)==IRQ_HANDLED && d.pc_state && on==1 && acked==2 && !d.pc_ack_state);
    assert(bam_dmux_pc_irq(2,&d)==IRQ_HANDLED && on==1 && acked==2);
    d=reset(); d.vote_enable=true; /* never release for power-up vote */
    assert(!bam_dmux_wait_for_ack(&d) && off==0 && acked==0);
    d=reset(); toggle_at=ULONG_MAX; /* no ACK toggle: real PC low, cached high */
    assert(!bam_dmux_wait_for_ack(&d) && !d.pc_state && !d.rx && !d.tx && off==1 && acked==1);
    d=reset(); fail_pc_read=true;
    assert(!bam_dmux_wait_for_ack(&d) && !off && !acked);
    d=reset(); fail_ack_read=true;
    assert(!bam_dmux_wait_for_ack(&d) && !off && !acked);
    d=reset(); d.vote_result=-1;
    assert(!bam_dmux_wait_for_ack(&d) && !off && !acked);
    d=reset(); pc_level=true; /* historical ACK-only loss */
    assert(bam_dmux_wait_for_ack(&d) && !off && !acked && warnings==1);
    d=reset(); d.pc_state=false; d.rx=d.tx=NULL;
    assert(bam_dmux_wait_for_ack(&d) && !off && !acked);
    d=reset(); d.pc_state=false; pc_level=true;
    assert(!bam_dmux_wait_for_ack(&d) && !off && !acked);
    d=reset(); assert(bam_dmux_pc_irq(2,&d)==IRQ_HANDLED);
    assert(!d.pc_state && off==1 && acked==1);
    assert(bam_dmux_wait_for_ack(&d) && off==1 && acked==1);
    d=reset(); fail_ack_write=true;
    assert(!bam_dmux_wait_for_ack(&d) && d.pc_state && off==1 && !acked && !d.pc_ack_state);
    d=reset(); irq_at=10; toggle_at=10;
    assert(bam_dmux_wait_for_ack(&d) && !off && !acked);
    d=reset(); irq_at=2; toggle_at=80;
    assert(bam_dmux_wait_for_ack(&d) && jiffies>=80 && off==1);
    puts("15 PC reconciliation and IRQ checks passed");
}
'''
if "static bool bam_dmux_reconcile_pc(" in src:
    suffix = suffix.replace('    puts("15 PC reconciliation and IRQ checks passed");', r''' 
    /* Exact observed mirror case: up ACK 0->1, real PC high, cached low. */
    d=reset(); d.vote_enable=true; initial_level=false; d.vote_ack_before=false;
    pc_level=true; d.pc_state=false; d.rx=d.tx=NULL;
    assert(bam_dmux_wait_for_ack(&d) && !d.vote_pending && d.pc_state && d.rx);
    assert(on==1 && acked==1 && off==0);
    assert(bam_dmux_pc_irq(2,&d)==IRQ_HANDLED && on==1 && acked==1);
    d=reset(); d.vote_enable=true; pc_level=true; d.pc_state=false; d.rx=d.tx=NULL;
    fail_power_on=true;
    assert(!bam_dmux_wait_for_ack(&d) && d.vote_pending && !d.pc_state && !d.rx && !acked);
    d=reset(); d.vote_enable=true; pc_level=true; d.pc_state=false; d.rx=d.tx=NULL;
    fail_ack_write=true;
    assert(!bam_dmux_wait_for_ack(&d) && !d.pc_state && !d.rx && !acked);
    d=reset(); d.vote_enable=true; pc_level=true; d.pc_state=false;
    assert(!bam_dmux_wait_for_ack(&d) && !on && !acked); /* duplicate channels */
    d=reset(); d.vote_enable=false; pc_level=true; d.pc_state=false; d.rx=d.tx=NULL;
    assert(!bam_dmux_wait_for_ack(&d) && !on && !acked); /* mismatched vote */
    d=reset(); d.vote_enable=true; pc_level=true; d.pc_state=false; d.rx=d.tx=NULL;
    toggle_at=ULONG_MAX;
    assert(!bam_dmux_wait_for_ack(&d) && !on && !acked);
    d=reset(); d.vote_enable=true; pc_level=false; d.pc_state=false; d.rx=d.tx=NULL;
    irq_at=10; toggle_at=10;
    assert(bam_dmux_wait_for_ack(&d) && !d.vote_pending && !d.pc_state);
    pc_level=true; /* ACK IRQ arrived, subsequent PC IRQ did not */
    assert(bam_dmux_reconcile_pc(&d,false) && d.pc_state && d.rx && on==1 && acked==1);
    assert(bam_dmux_pc_irq(2,&d)==IRQ_HANDLED && on==1 && acked==1);
    d=reset(); d.vote_enable=false; pc_level=false; d.vote_pending=false;
    jiffies=20; /* no post-ACK down recovery interface */
    assert(!bam_dmux_reconcile_pc(&d,false) && !off && !acked);
    /* Exact observed case: up ACK never toggles (0->0), real PC low, cached high. */
    d=reset(); d.vote_enable=true; initial_level=false; d.vote_ack_before=false;
    toggle_at=ULONG_MAX; pc_level=false;
    assert(!bam_dmux_wait_for_ack(&d) && !d.pc_state && !d.rx && !d.tx && off==1 && acked==1);
    /* A stuck ACK with a consistent pin must not tear anything down. */
    d=reset(); d.vote_enable=true; initial_level=false; d.vote_ack_before=false;
    toggle_at=ULONG_MAX; pc_level=true;
    assert(!bam_dmux_wait_for_ack(&d) && d.pc_state && off==0 && acked==0);
    /* Stuck ACK with the remote really up: never allocate channels unacknowledged. */
    d=reset(); d.vote_enable=true; initial_level=false; d.vote_ack_before=false;
    toggle_at=ULONG_MAX; pc_level=true; d.pc_state=false; d.rx=d.tx=NULL;
    assert(!bam_dmux_wait_for_ack(&d) && !d.pc_state && !d.rx && !on && !acked);
    puts("26 PC reconciliation and IRQ checks passed");

''')
with tempfile.TemporaryDirectory() as tmp:
    c = Path(tmp, "test.c")
    exe = Path(tmp, "test")
    c.write_text(prefix + ack + ack_write + pc + suffix)
    subprocess.run(["cc", "-std=gnu11", "-Wall", "-Wextra", "-Werror",
                    "-Wno-unused-parameter", str(c), "-o", str(exe)], check=True)
    subprocess.run([str(exe)], check=True)
