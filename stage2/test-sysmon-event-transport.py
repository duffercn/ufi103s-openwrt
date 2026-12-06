#!/usr/bin/env python3
"""Test the extracted readiness wait; no actual RPMSG traffic."""
import subprocess
import sys
import tempfile
from pathlib import Path
src = Path(sys.argv[1]).read_text()
a = src.index("static void sysmon_wait_event_transport(")
b = src.index("\n/**", a)
stub = r"""
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
struct qcom_sysmon {
    const char *name;
    int ssctl_version;
    void *ept, *dev;
    int event_transport_ready;
};
static int board, waits, ready_logs, timeout_logs;
static int wait_result;
#define READ_ONCE(x) (x)
static int of_machine_is_compatible(const char *s) {
    assert(!strcmp(s,"qhyl,ufi103s"));
    return board;
}
#define msecs_to_jiffies(x) (x)
static int wait_for_completion_timeout(int *p, int timeout) {
    (void)p; assert(timeout==400); ++waits; return wait_result;
}
#define dev_info(d,msg) do { (void)(d); if(strstr(msg,"still unavailable")) ++timeout_logs; else ++ready_logs; } while(0)
"""
tests = r"""
int main(void) {
    struct qcom_sysmon s={.name="modem"};
    sysmon_wait_event_transport(&s); assert(waits==0);
    board=1; s.name="wcnss"; sysmon_wait_event_transport(&s); assert(waits==0);
    s.name="modem"; s.ept=&s; sysmon_wait_event_transport(&s); assert(waits==0);
    s.ept=NULL; s.ssctl_version=2; sysmon_wait_event_transport(&s); assert(waits==0);
    s.ssctl_version=1; wait_result=1; sysmon_wait_event_transport(&s);
    assert(waits==1 && ready_logs==1 && timeout_logs==0);
    s.ssctl_version=0; wait_result=0; sysmon_wait_event_transport(&s);
    assert(waits==2 && ready_logs==1 && timeout_logs==1);
    puts("PASS: 6 transport readiness gate/timeout checks");
}
"""
with tempfile.TemporaryDirectory() as t:
    c=Path(t)/"test.c"; exe=Path(t)/"test"
    c.write_text(stub+src[a:b]+tests)
    subprocess.run(["cc","-std=gnu11","-Wall","-Wextra","-Werror",str(c),"-o",str(exe)],check=True)
    subprocess.run([str(exe)],check=True)
# Lifecycle and single replay invariants in actual source.
prepare=src[src.index("static int sysmon_prepare("):a]
start=src[src.index("static int sysmon_start("):src.index("static void sysmon_stop(")]
probe=src[src.index("static int sysmon_probe("):src.index("static void sysmon_remove(")]
assert "reinit_completion(&sysmon->event_transport_ready)" in prepare
assert start.index("mutex_unlock(&sysmon->state_lock)") < start.index("sysmon_wait_event_transport(sysmon)") < start.index("mutex_lock(&sysmon_lock)")
assert start.count("sysmon_send_event(sysmon, &event)")==1
assert probe.index("sysmon->ept = rpdev->ept") < probe.index("complete_all(&sysmon->event_transport_ready)")
assert "init_completion(&sysmon->event_transport_ready)" in src[src.index("struct qcom_sysmon *qcom_add_sysmon_subdev("):]
print("PASS: 5 lifecycle and single-replay source invariants")
