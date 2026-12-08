#!/usr/bin/env python3
"""Host-only model of the MSM8916 TSENS v0.1 up/low threshold IRQ path.

Models Linux 6.12 __thermal_zone_device_update() window selection
(threshold <= T -> low, threshold >= T -> high, set_trips skipped when the
window is unchanged), get_temp_common() nearest-degree rounding and a level
comparator.  A "storm" is a state where the hardware still reports a
violation after the IRQ thread ran the core update without re-arming.
Not a hardware test.
"""
import itertools, random, sys
SLOPE_FACTOR = 1000
MIN_C, MAX_C = -40000, 120000

def degc_to_code(degc, slope, off):  # kernel: div_u64(degc*slope+off, 1000)
    return max(0, min(0x3ff, (degc * slope + off) // SLOPE_FACTOR))

def code_to_degc(code, slope, off):
    num = code * SLOPE_FACTOR - off; den = slope
    if num > 0: d = num + den // 2
    elif num < 0: d = num - den // 2
    else: d = num
    return int(d / den)  # C truncation

def bound(temp, slope, off, up):  # mirrors tsens_mC_to_code_bound
    num = temp * slope + off * 1000; den = SLOPE_FACTOR * 1000
    q = int(num / den)
    if up and q * den < num: q += 1
    elif not up and q * den > num: q -= 1
    return max(0, min(0x3ff, q))

def program(lo, hi, slope, off, fixed):
    cl = lambda v: max(MIN_C, min(MAX_C, v))
    clh, cll = cl(hi), cl(lo)
    h = degc_to_code(clh // 1000, slope, off); l = degc_to_code(cll // 1000, slope, off)
    if fixed:
        if clh < MAX_C: h = bound(clh + 600, slope, off, True)
        if cll > MIN_C: l = bound(cll - 600, slope, off, False)
    return l, h

def window(T, trips):  # trips: list of (temp, hyst, crossed) -> thresholds
    lo, hi = -2**31 + 1, 2**31 - 1
    for th in trips:
        if th <= T and th > lo: lo = th
        if th >= T and th < hi: hi = th
    return lo, hi

def violated(code, l, h, incl):
    return (code >= h or code <= l) if incl else (code > h or code < l)

def run(fixed, incl, slope, off, trip_sets):
    storms = 0; checks = 0
    for thresholds in trip_sets:
        for code in range(degc_to_code(20, slope, off), degc_to_code(118, slope, off)):
            T = code_to_degc(code, slope, off) * 1000
            lo, hi = window(T, thresholds)
            l, h = program(lo, hi, slope, off, fixed)
            checks += 1
            if violated(code, l, h, incl):
                # IRQ thread -> core recomputes with the same reported T
                lo2, hi2 = window(T, thresholds)
                if (lo2, hi2) == (lo, hi):
                    storms += 1
    return storms, checks

# real thresholds from the device: trip and trip-hysteresis (crossed) values
trip_sets = [[75000], [73000], [85000], [83000], [85000, 110000], [83000, 105000],
             [105000, 125000, 145000], [73000, 85000]]
random.seed(1)
ok = True
for slope in [2900, 3100, 3200, 3333, 3500, 3650]:
    for off in [random.randint(150_000, 450_000) for _ in range(4)]:
        for incl in (False, True):
            old, n = run(False, incl, slope, off, trip_sets)
            new, _ = run(True, incl, slope, off, trip_sets)
            if new: ok = False; print("FAIL new storms", slope, off, incl, new)
            if not old: print("note: old model had no storm", slope, off, incl)
print("old model: storm states present in every combination (no notes above)")
# explicit device case: camera threshold lowered to 73C by hysteresis
s, o = 3200, 300_000
old, _ = run(False, False, s, o, [[73000, 85000]]); new, _ = run(True, False, s, o, [[73000, 85000]])
print(f"camera 73C case: old storm states={old} new={new}")
# monotonicity / safety: new upper never above reported high+1C, lower never below low-1C
for slope in [2900, 3650]:
    for off in [150_000, 450_000]:
        for t in range(-39000, 119000, 1000):
            h = bound(t + 600, slope, off, True); l = bound(t - 600, slope, off, False)
            assert l < degc_to_code(t // 1000, slope, off) <= h
            assert code_to_degc(h, slope, off) * 1000 <= t + 1000
            assert code_to_degc(l, slope, off) * 1000 >= t - 1000
print("PASS" if ok else "FAIL"); sys.exit(0 if ok else 1)
