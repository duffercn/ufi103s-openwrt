#!/usr/bin/env python3
"""Exercise actual AP beacon notification block against HAL contract mock."""
from pathlib import Path
import subprocess,sys,tempfile
s=Path(sys.argv[1]).read_text()
start=s.index("\tif (changed & BSS_CHANGED_BEACON_ENABLED ||")
end=s.index("\nout:",start)
block=s[start:end]
stub=r'''
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint64_t u64;
#define NL80211_IFTYPE_AP 1
#define NL80211_IFTYPE_ADHOC 2
#define NL80211_IFTYPE_MESH_POINT 3
#define RF_IRIS_WCN3620 4
#define WCN36XX_HAL_BSS_INVALID_IDX 255
#define WCN36XX_HAL_LINK_IBSS_STATE 1
#define WCN36XX_HAL_LINK_AP_STATE 2
#define WCN36XX_HAL_LINK_IDLE_STATE 3
#define BSS_CHANGED_BEACON_ENABLED (1ULL<<9)
#define BSS_CHANGED_BEACON (1ULL<<8)
#define BSS_CHANGED_AP_PROBE_RESP (1ULL<<16)
#define BSS_CHANGED_BEACON_INT (1ULL<<6)
#define WCN36XX_DBG_MAC 0
#define WCN36XX_DBG_HAL 0
#define wcn36xx_dbg(...) ((void)0)
#define wcn36xx_err(...) ((void)0)
#define dev_info_ratelimited(...) (++templates)
struct sk_buff { int unused; };
struct ieee80211_bss_conf { bool enable_beacon; int dtim_period; };
struct vif_priv { u8 bss_index; int dtim_period; bool ap_link_ready; };
struct ieee80211_vif { int type; u8 addr[6]; struct vif_priv data; };
struct wcn36xx { int rf_id; void *dev; };
static bool ufi=true;
static int adds,updates,sent,links,templates,deletes,frees;
static int add_error,update_error,beacon_error,link_error,alloc_error,next_idx;
static struct sk_buff frame;
static bool of_machine_is_compatible(const char *name){(void)name;return ufi;}
static int wcn36xx_smd_config_bss(struct wcn36xx *w,struct ieee80211_vif *v,void *sta,const u8 *addr,bool update){
    (void)w;(void)sta;(void)addr;
    if(update){++updates;return update_error;}
    ++adds;
    if(add_error)return add_error;
    v->data.bss_index=next_idx++;return 0;
}
static struct sk_buff *ieee80211_beacon_get_tim(void *hw,struct ieee80211_vif *v,u16 *off,u16 *len,int z){
    (void)hw;(void)v;(void)off;(void)len;(void)z;
    return alloc_error?NULL:&frame;
}
static int wcn36xx_smd_send_beacon(struct wcn36xx*w,struct ieee80211_vif*v,struct sk_buff*s,u16 off,int z){
    (void)w;(void)v;(void)s;(void)off;(void)z;++sent;return beacon_error;
}
static void dev_kfree_skb(struct sk_buff *s){(void)s;++frees;}
static int wcn36xx_smd_set_link_st(struct wcn36xx*w,const u8*a,const u8*b,int state){
    (void)w;(void)a;(void)b;(void)state;++links;return link_error;
}
static int wcn36xx_smd_delete_bss(struct wcn36xx*w,struct ieee80211_vif*v){
    (void)w;++deletes;v->data.bss_index=255;return 0;
}
static void notify(struct wcn36xx*wcn,struct ieee80211_vif*vif,struct ieee80211_bss_conf*bss_conf,u64 changed){
    struct vif_priv *vif_priv=&vif->data;
    struct sk_buff *skb=NULL;
    u16 tim_off=0,tim_len=0;
    int link_state;
    void *hw=NULL;
'''
tests=r'''
out:return;
}
int main(void){
    struct wcn36xx w={.rf_id=RF_IRIS_WCN3620};
    struct ieee80211_bss_conf b={.enable_beacon=true,.dtim_period=2};
    struct ieee80211_vif a={.type=NL80211_IFTYPE_AP,.data={.bss_index=255}}, c=a;
    notify(&w,&a,&b,BSS_CHANGED_BEACON_ENABLED|BSS_CHANGED_BEACON);
    notify(&w,&c,&b,BSS_CHANGED_BEACON_ENABLED|BSS_CHANGED_BEACON);
    assert(adds==2&&links==2&&sent==2&&a.data.ap_link_ready&&c.data.ap_link_ready);
    u8 ai=a.data.bss_index,ci=c.data.bss_index;
    for(int i=0;i<5;i++){notify(&w,&a,&b,BSS_CHANGED_BEACON);notify(&w,&c,&b,BSS_CHANGED_BEACON);}
    assert(updates==0&&adds==2&&links==2&&sent==12&&templates==10);
    assert(a.data.bss_index==ai&&c.data.bss_index==ci);
    notify(&w,&a,&b,BSS_CHANGED_BEACON|BSS_CHANGED_AP_PROBE_RESP);
    assert(templates==11&&updates==0&&links==2);
    notify(&w,&a,&b,BSS_CHANGED_BEACON|BSS_CHANGED_BEACON_INT);
    assert(updates==1&&links==3&&a.data.ap_link_ready);
    b.dtim_period=3;notify(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(updates==2&&links==4&&a.data.dtim_period==3);
    beacon_error=-5;notify(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(!a.data.ap_link_ready&&updates==2&&links==4);
    beacon_error=0;notify(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(a.data.ap_link_ready&&updates==3&&links==5);
    link_error=-5;notify(&w,&a,&b,BSS_CHANGED_BEACON|BSS_CHANGED_BEACON_INT);
    assert(!a.data.ap_link_ready&&updates==4&&links==6);
    link_error=0;notify(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(a.data.ap_link_ready&&updates==5&&links==7);
    alloc_error=1;notify(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(!a.data.ap_link_ready&&links==7);
    alloc_error=0;notify(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(a.data.ap_link_ready&&updates==6&&links==8);
    b.enable_beacon=false;notify(&w,&a,&b,BSS_CHANGED_BEACON_ENABLED);
    assert(!a.data.ap_link_ready&&deletes==1&&a.data.bss_index==255);
    b.enable_beacon=true;add_error=-5;notify(&w,&a,&b,BSS_CHANGED_BEACON_ENABLED);
    assert(!a.data.ap_link_ready&&a.data.bss_index==255);
    add_error=0;notify(&w,&a,&b,BSS_CHANGED_BEACON_ENABLED);
    assert(a.data.ap_link_ready&&a.data.bss_index!=255);
    ufi=false;int old_adds=adds,old_templates=templates;
    notify(&w,&a,&b,BSS_CHANGED_BEACON);
    assert(adds==old_adds+1&&templates==old_templates);
    assert(sent==frees);
    puts("PASS: 14 AP template/lifecycle contract cases");
    return 0;
}
'''
with tempfile.TemporaryDirectory() as td:
    p=Path(td);c=p/"test.c";exe=p/"test"
    c.write_text(stub+block+tests)
    subprocess.run(["cc","-std=gnu11","-Wall","-Wextra","-Werror",str(c),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
