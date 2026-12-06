#!/usr/bin/env python3
"""Compile the exact patched AP beacon block against a small HAL contract mock.

This verifies the host driver's add/update/error decision only, not RF or the
closed firmware. The real device must still be tested with both BSS contexts.
"""
import argparse
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument("source", type=Path, help="actual main.c with earlier patches")
parser.add_argument("--patched", action="store_true", help="source already includes BSS update patch")
args = parser.parse_args()
patch_file = Path(__file__).with_name("wcn36xx-ap-bss-update.patch").resolve()
with tempfile.TemporaryDirectory() as tmpdir:
    tmp = Path(tmpdir)
    source = tmp / "main.c"
    source.write_bytes(args.source.read_bytes())
    if not args.patched:
        subprocess.run(["patch", "--batch", "--silent", str(source), str(patch_file)], check=True)
    code = source.read_text()
    start = code.index("\tif (changed & BSS_CHANGED_BEACON_ENABLED ||")
    end = code.index("\nout:", start)
    block = code[start:end]
    stub = r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
typedef uint8_t u8;
typedef uint16_t u16;
#define NL80211_IFTYPE_AP 1
#define NL80211_IFTYPE_ADHOC 2
#define NL80211_IFTYPE_MESH_POINT 3
#define RF_IRIS_WCN3620 4
#define WCN36XX_HAL_BSS_INVALID_IDX 255
#define WCN36XX_HAL_LINK_IBSS_STATE 1
#define WCN36XX_HAL_LINK_AP_STATE 2
#define WCN36XX_HAL_LINK_IDLE_STATE 3
#define BSS_CHANGED_BEACON_ENABLED 1
#define BSS_CHANGED_BEACON 2
#define WCN36XX_DBG_MAC 0
#define WCN36XX_DBG_HAL 0
#define wcn36xx_dbg(...) ((void)0)
#define wcn36xx_err(...) ((void)0)
struct sk_buff { int unused; };
struct ieee80211_bss_conf { bool enable_beacon; int dtim_period; };
struct vif_priv { u8 bss_index; int dtim_period; };
struct ieee80211_vif { int type; u8 addr[6]; struct vif_priv data; };
struct wcn36xx { int rf_id; };
static bool ufi = true;
static int used, adds, updates, sent, links, frees, update_error, add_error, beacon_error, disable, last_action;
static struct sk_buff frame;
static bool of_machine_is_compatible(const char *name) { (void)name; return ufi; }
static int wcn36xx_smd_config_bss(struct wcn36xx *w, struct ieee80211_vif *v, void *sta, const u8 *addr, bool update) {
    (void)w; (void)sta; (void)addr; last_action = update;
    if (update) {
        updates++;
        assert(v->data.bss_index != WCN36XX_HAL_BSS_INVALID_IDX);
        return update_error;
    }
    adds++;
    assert(v->data.bss_index == WCN36XX_HAL_BSS_INVALID_IDX);
    if(add_error || used >= 2) return -1;
    v->data.bss_index = used++;
    return 0;
}
static struct sk_buff *ieee80211_beacon_get_tim(void *hw, struct ieee80211_vif *v, u16 *off, u16 *len, int link) {
    (void)hw; (void)v; (void)off; (void)len; (void)link; return &frame;
}
static int wcn36xx_smd_send_beacon(struct wcn36xx *w, struct ieee80211_vif *v, struct sk_buff *s, u16 off, int x) {
    (void)w; (void)v; (void)s; (void)off; (void)x; sent++; return beacon_error;
}
static void dev_kfree_skb(struct sk_buff *s) { (void)s; frees++; }
static void wcn36xx_smd_set_link_st(struct wcn36xx *w, const u8 *a, const u8 *b, int state) {
    (void)w; (void)a; (void)b; (void)state; links++;
}
static void wcn36xx_smd_delete_bss(struct wcn36xx *w, struct ieee80211_vif *v) {
    (void)w; disable++; v->data.bss_index=WCN36XX_HAL_BSS_INVALID_IDX; used--;
}
static void changed(struct wcn36xx *wcn, struct ieee80211_vif *vif, struct ieee80211_bss_conf *bss_conf, unsigned flags) {
    struct vif_priv *vif_priv=&vif->data;
    struct sk_buff *skb=NULL;
    u16 tim_off=0, tim_len=0;
    int link_state;
    unsigned changed=flags;
    void *hw=NULL;
'''
    tests = r'''
out:
    return;
}
static void reset(void) { used=adds=updates=sent=links=frees=update_error=add_error=beacon_error=disable=last_action=0; ufi=true; }
int main(void) {
    struct wcn36xx w={.rf_id=RF_IRIS_WCN3620};
    struct ieee80211_bss_conf b={.enable_beacon=true,.dtim_period=2};
    struct ieee80211_vif a={.type=NL80211_IFTYPE_AP,.data={.bss_index=255}}, c=a;
    reset();
    changed(&w,&a,&b,BSS_CHANGED_BEACON_ENABLED|BSS_CHANGED_BEACON);
    changed(&w,&c,&b,BSS_CHANGED_BEACON_ENABLED);
    assert(adds==2 && updates==0 && used==2 && a.data.bss_index!=c.data.bss_index);
    u8 ai=a.data.bss_index, ci=c.data.bss_index;
    for(int i=0;i<5;i++){changed(&w,&a,&b,BSS_CHANGED_BEACON); changed(&w,&c,&b,BSS_CHANGED_BEACON);}
    assert(adds==2 && updates==10 && used==2 && a.data.bss_index==ai && c.data.bss_index==ci);
    assert(sent==12 && links==12 && frees==12 && a.data.dtim_period==2);
    puts("PASS: two independent BSS contexts; ten template updates, no re-add");
    update_error=-1;
    changed(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(updates==11 && sent==12 && links==12 && a.data.bss_index==ai);
    puts("PASS: failed update preserves existing handle, no follow-on beacon/link call");
    update_error=0; beacon_error=-1;
    changed(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(sent==13 && frees==13 && links==12);
    puts("PASS: failed beacon frees skb and does not advance link state");
    reset(); a.data.bss_index=255; add_error=-1;
    changed(&w,&a,&b,BSS_CHANGED_BEACON_ENABLED);
    assert(adds==1 && updates==0 && sent==0 && links==0 && a.data.bss_index==255);
    puts("PASS: failed initial add does not advance beacon/link state");
    reset(); a.data.bss_index=255;
    changed(&w,&a,&b,BSS_CHANGED_BEACON_ENABLED);
    b.enable_beacon=false; changed(&w,&a,&b,BSS_CHANGED_BEACON_ENABLED);
    assert(disable==1 && used==0 && a.data.bss_index==255);
    b.enable_beacon=true; changed(&w,&a,&b,BSS_CHANGED_BEACON_ENABLED);
    assert(adds==2 && updates==0 && used==1);
    puts("PASS: disable/re-enable performs real add after deletion");
    reset(); ufi=false; a.data.bss_index=42;
    changed(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(adds==1 && updates==0 && last_action==0 && sent==1 && links==1);
    reset(); a.type=NL80211_IFTYPE_MESH_POINT; a.data.bss_index=42;
    changed(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(adds==1 && updates==0 && sent==1 && links==1);
    puts("PASS: non-UFI and non-AP behavior unchanged");
    return 0;
}
'''
    test = tmp / "test.c"
    test.write_text(stub + block + tests)
    binary = tmp / "test"
    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",str(test),"-o",str(binary)],check=True)
    subprocess.run([str(binary)],check=True)
