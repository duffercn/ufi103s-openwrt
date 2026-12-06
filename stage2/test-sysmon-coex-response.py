#!/usr/bin/env python3
"""Test actual sysmon callback: log mismatch classification, retain ACK semantics."""
from pathlib import Path
import sys,subprocess,tempfile
src=Path(sys.argv[1]).read_text()
a=src.index("static int sysmon_callback(")
b=src.index("#define SSCTL_SHUTDOWN_REQ",a)
stub=r'''
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#include <assert.h>
#include <stdio.h>
typedef uint8_t u8;
typedef uint32_t u32;
#define EINVAL 22
struct rpmsg_device {int unused;};
struct qcom_sysmon { bool ssr_ack; void *dev; int comp; };
static int warnings, last_len, last_prefix, last_nul;
#define dev_warn_ratelimited(dev,fmt,len,prefix,nul) do{(void)(dev);(void)(fmt);++warnings;last_len=(len);last_prefix=(prefix);last_nul=(nul);}while(0)
#define complete(p) (++*(p))
'''
test=r'''
int main(void){
 struct qcom_sysmon s={0};
 char correct[]="ssr:ack";
 assert(sysmon_callback(NULL,correct,8,&s,0)==0&&s.ssr_ack&&s.comp==1&&warnings==0);
 s=(struct qcom_sysmon){0};
 assert(sysmon_callback(NULL,correct,7,&s,0)==0&&!s.ssr_ack&&last_len==7&&last_prefix&&!last_nul&&s.comp==1);
 s=(struct qcom_sysmon){0};
 char wrong[]="ssr:nak";
 assert(sysmon_callback(NULL,wrong,8,&s,0)==0&&!s.ssr_ack&&!last_prefix&&last_nul&&s.comp==1);
 s=(struct qcom_sysmon){0};
 char nonnul[]="ssr:ackx";
 assert(sysmon_callback(NULL,nonnul,8,&s,0)==0&&!s.ssr_ack&&last_prefix&&!last_nul);
 s=(struct qcom_sysmon){0};
 assert(sysmon_callback(NULL,correct,0,&s,0)==0&&!s.ssr_ack&&!last_prefix&&!last_nul);
 assert(sysmon_callback(NULL,correct,8,NULL,0)==-EINVAL);
 puts("PASS: 6 response classification checks; original ACK acceptance unchanged");
}
'''
with tempfile.TemporaryDirectory() as td:
 p=Path(td); c=p/"test.c"; exe=p/"test"
 c.write_text(stub+src[a:b]+test)
 subprocess.run(["cc","-std=gnu11","-Wall","-Wextra","-Werror","-Wno-unused-parameter",str(c),"-o",str(exe)],check=True)
 subprocess.run([str(exe)],check=True)
