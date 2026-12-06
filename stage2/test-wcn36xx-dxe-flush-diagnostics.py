#!/usr/bin/env python3
"""Compile exact diagnostic code from the patched driver against a small mock ring."""
from pathlib import Path
import argparse, subprocess, tempfile
p=argparse.ArgumentParser()
p.add_argument("source",type=Path)
p.add_argument("--patched",action="store_true")
args=p.parse_args()
with tempfile.TemporaryDirectory() as td:
    td=Path(td); src=td/"dxe.c"; src.write_bytes(args.source.read_bytes())
    if not args.patched:
        subprocess.run(["patch","--batch","--silent",str(src),str(Path(__file__).with_name("wcn36xx-dxe-flush-diagnostics.patch").resolve())],check=True)
    s=src.read_text();a=s.index("static void wcn36xx_dxe_report_pending(");b=s.index("\nint wcn36xx_dxe_tx_flush",a)
    stub=r'''
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
typedef uint32_t u32;
#define WCN36xx_DXE_CTRL_VLD 1u
#define WCN36xx_DXE_CTRL_EOP 2u
#define READ_ONCE(x) (x)
static int held;
#define spin_lock_irqsave(lock,flags) do { (void)(lock); (flags)=0; assert(!held);held=1; } while(0)
#define spin_unlock_irqrestore(lock,flags) do { (void)(lock);(void)(flags);assert(held);held=0; } while(0)
static char report[256];
#define wcn36xx_warn(...) snprintf(report,sizeof(report),__VA_ARGS__)
struct desc {u32 ctrl;};
struct wcn36xx_dxe_ctl {struct wcn36xx_dxe_ctl *next;struct desc *desc;void *skb;};
struct wcn36xx_dxe_ch {int lock;struct wcn36xx_dxe_ctl *head_blk_ctl,*tail_blk_ctl;};
'''
    test=r'''
int main(void) {
    struct desc d[8]={{0},{1|2},{0},{2},{0},{0},{0},{0}};
    struct wcn36xx_dxe_ctl c[8]={0};
    int skb=1;
    for(int i=0;i<8;i++){c[i].next=&c[(i+1)%8];c[i].desc=&d[i];}
    c[1].skb=c[3].skb=c[5].skb=&skb;
    struct wcn36xx_dxe_ch ch={.head_blk_ctl=&c[0],.tail_blk_ctl=&c[1]};
    wcn36xx_dxe_report_pending(&ch,"low");
    assert(strstr(report,"pending=3 valid=1 done=2 eop=2 tail_valid=1"));
    assert(c[1].skb==&skb && c[3].skb==&skb && c[5].skb==&skb);
    assert(d[1].ctrl==3 && d[3].ctrl==2 && d[5].ctrl==0 && !held);
    puts("PASS: pending ownership counts; no skb or descriptor mutation");
    c[1].skb=c[3].skb=c[5].skb=NULL;ch.tail_blk_ctl=&c[0];
    wcn36xx_dxe_report_pending(&ch,"high");
    assert(strstr(report,"pending=0 valid=0 done=0 eop=0 tail_valid=0"));
    puts("PASS: empty ring");
    return 0;
}
'''
    c=td/"test.c";c.write_text(stub+s[a:b]+test)
    exe=td/"test";subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(c),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
