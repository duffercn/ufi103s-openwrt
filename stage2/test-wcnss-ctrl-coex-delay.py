#!/usr/bin/env python3
"""Check extracted board-gated delay and delayed-work lifetime."""
import subprocess,sys,tempfile
from pathlib import Path
s=Path(sys.argv[1]).read_text()
a=s.index("static unsigned int wcnss_coex_diagnostic_delay(")
b=s.index("static int wcnss_ctrl_probe(",a)
stub=r"""
#include <assert.h>
#include <string.h>
#include <stdio.h>
static unsigned int coex_probe_delay_ms;
static int board;
#define READ_ONCE(x) (x)
#define min(a,b) ((a)<(b)?(a):(b))
static int of_machine_is_compatible(const char *name) { assert(!strcmp(name,"qhyl,ufi103s")); return board; }
"""
test=r"""
int main(void) {
 assert(wcnss_coex_diagnostic_delay()==0);
 coex_probe_delay_ms=10000; assert(wcnss_coex_diagnostic_delay()==0);
 board=1; assert(wcnss_coex_diagnostic_delay()==10000);
 coex_probe_delay_ms=0; assert(wcnss_coex_diagnostic_delay()==0);
 coex_probe_delay_ms=0xffffffff; assert(wcnss_coex_diagnostic_delay()==15000);
 puts("PASS: 5 board/zero/bounded-delay cases");
}
"""
with tempfile.TemporaryDirectory() as t:
 c=Path(t)/"t.c";e=Path(t)/"t";c.write_text(stub+s[a:b]+test)
 subprocess.run(["cc","-Wall","-Wextra","-Werror",str(c),"-o",str(e)],check=True)
 subprocess.run([str(e)],check=True)
probe=s[b:s.index("static void wcnss_ctrl_remove(",b)]
rem=s[s.index("static void wcnss_ctrl_remove(",b):s.index("static const struct of_device_id",b)]
assert "struct delayed_work probe_work;" in s
assert "INIT_DELAYED_WORK(&wcnss->probe_work" in probe and "schedule_delayed_work(&wcnss->probe_work" in probe
assert rem.index("cancel_delayed_work_sync(&wcnss->probe_work)")<rem.index("of_platform_depopulate")
assert "static unsigned int coex_probe_delay_ms;" in s
print("PASS: delayed-work lifecycle and disabled default")
