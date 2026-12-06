#!/usr/bin/env python3
"""Check default direct calls, diagnostic delay bounds, and cancellation ordering."""
import subprocess,sys,tempfile
from pathlib import Path
s=Path(sys.argv[1]).read_text()
a=s.index("static unsigned int wcnss_coex_diagnostic_delay(")
b=s.index("static void wcnss_do_populate(",a)
stub=r"""
#include <assert.h>
#include <string.h>
#include <stdio.h>
static int board;
#define min(a,b) ((a)<(b)?(a):(b))
static int of_machine_is_compatible(const char *name) { assert(!strcmp(name,"qhyl,ufi103s")); return board; }
"""
test=r"""
int main(void) {
 assert(wcnss_coex_diagnostic_delay(10000)==0);
 board=1; assert(wcnss_coex_diagnostic_delay(10000)==10000);
 assert(wcnss_coex_diagnostic_delay(0)==0);
 assert(wcnss_coex_diagnostic_delay(0xffffffff)==15000);
 puts("PASS: board-gated delay bounds");
}
"""
with tempfile.TemporaryDirectory() as t:
 c=Path(t)/"t.c";e=Path(t)/"t";c.write_text(stub+s[a:b]+test)
 subprocess.run(["cc","-Wall","-Wextra","-Werror",str(c),"-o",str(e)],check=True)
 subprocess.run([str(e)],check=True)
for p in ("probe","nv","populate"):
 assert f"static unsigned int coex_{p}_delay_ms;" in s
 assert f"INIT_DELAYED_WORK(&wcnss->{p}_work," in s
rem=s[s.index("static void wcnss_ctrl_remove("):s.index("static const struct of_device_id")]
assert rem.index("cancel_delayed_work_sync(&wcnss->probe_work)")<rem.index("cancel_delayed_work_sync(&wcnss->nv_work)")<rem.index("cancel_delayed_work_sync(&wcnss->populate_work)")<rem.index("of_platform_depopulate")
assert "else\n\t\twcnss_do_nv(wcnss);" in s and "else\n\t\twcnss_do_populate(wcnss);" in s
print("PASS: default direct path and ordered producer cancellation")
