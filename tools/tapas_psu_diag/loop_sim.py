#!/usr/bin/env python3
"""Offline check of the TAPAS PSU control loop (Python port of psu_runLoop in psu_ctrl.c)
against an averaged model of the buck + LC output filter.

Plant (load between P3_OUT and P2_OUT, P2 low side on):
    L  = L8 + L7 = 2.6 uH (loop inductance), rL = series resistance (FETs + inductors)
    C  = C119..C122 (13.2 uF) + series(P1-P2, P1-P3 groups) 6.6 uF, derated -> ~15 uF
    vsw = duty * vin (averaged), one ISR of computation delay, ZOH at the ISR rate.

This is a sanity check of gains, the CV/CC handover and anti-windup, NOT a substitute for
the bench plant identification (plan step 3.5). Usage:
    python loop_sim.py                 # default scenarios, plots
    python loop_sim.py --noplot
"""

import argparse
import math


class Ctrl:
    def __init__(s, ts, kpv=0.0, kiv=628.0, kpi=0.0, kii=3000.0, slew=200.0, dmax=0.9):
        s.ts, s.kpv, s.kiv, s.kpi, s.kii, s.slew, s.dmax = ts, kpv, kiv, kpi, kii, slew, dmax
        s.vrefR = s.intV = s.intI = 0.0
        s.mode = "-"

    def enable(s, vout):
        s.vrefR = max(vout, 0.0)
        s.intV = 0.0
        s.intI = s.vrefR + 1.0

    def step(s, vref, ilim, plim, vin, vout, iout):
        vin = max(vin, 5.0)
        umax = s.dmax * vin
        step = s.slew * s.ts
        if s.vrefR < vref:
            s.vrefR = min(s.vrefR + step, vref)
        elif s.vrefR > vref:
            s.vrefR = max(s.vrefR - step, vref)
        ilim_eff, cp = ilim, False
        ip = plim / max(vout, 1.0)
        if ip < ilim_eff:
            ilim_eff, cp = ip, True
        eV = s.vrefR - vout
        eI = ilim_eff - iout
        s.intV += s.kiv * s.ts * eV
        s.intI += s.kii * s.ts * eI
        uV = s.vrefR + s.kpv * eV + s.intV
        uI = s.kpi * eI + s.intI
        selV = uV <= uI
        u = uV if selV else uI
        sat = False
        if u > umax:
            u, sat = umax, True
        elif u < 0.0:
            u, sat = 0.0, True
        if (not selV) or sat:
            s.intV = u - s.vrefR - s.kpv * eV
        if selV or sat:
            s.intI = u - s.kpi * eI
        s.mode = "DMAX" if (sat and u > 0) else ("CV" if selV else ("CP" if cp else "CC"))
        return u / vin


def simulate(vin=24.0, r_load=10.0, L=2.6e-6, C=15e-6, rL=0.05, fisr=100e3,
             events=None, t_end=0.12, ctrl_kw=None):
    ts = 1.0 / fisr
    sub = 50
    dt = ts / sub
    ctrl = Ctrl(ts, **(ctrl_kw or {}))
    sp = {"vref": 0.0, "ilim": 0.5, "plim": 10.0, "r": r_load}
    events = sorted(events or [], key=lambda e: e[0])
    iL = vc = 0.0
    duty_applied = duty_next = 0.0
    ctrl.enable(vc)
    out = {k: [] for k in ("t", "vout", "iout", "iL", "duty", "mode", "vrefR")}
    t = 0.0
    n = int(t_end / ts)
    ev = 0
    for k in range(n):
        while ev < len(events) and events[ev][0] <= t:
            sp[events[ev][1]] = events[ev][2]
            ev += 1
        # sample (start of ISR), output of the previous computation becomes active
        iout = vc / sp["r"]
        duty_applied = duty_next
        duty_next = ctrl.step(sp["vref"], sp["ilim"], sp["plim"], vin, vc, iout)
        for _ in range(sub):
            vsw = duty_applied * vin
            diL = (vsw - vc - rL * iL) / L
            dvc = (iL - vc / sp["r"]) / C
            iL += diL * dt
            vc += dvc * dt
            t += dt
        out["t"].append(t)
        out["vout"].append(vc)
        out["iout"].append(vc / sp["r"])
        out["iL"].append(iL)
        out["duty"].append(duty_applied)
        out["mode"].append(ctrl.mode)
        out["vrefR"].append(ctrl.vrefR)
    return out


def summary(name, o, t0, t1):
    idx = [i for i, t in enumerate(o["t"]) if t0 <= t <= t1]
    v = [o["vout"][i] for i in idx]
    m = {}
    for i in idx:
        m[o["mode"][i]] = m.get(o["mode"][i], 0) + 1
    print(f"{name:40s} vout[{t0*1e3:.0f}..{t1*1e3:.0f} ms]: min {min(v):6.3f} max {max(v):6.3f} "
          f"end {v[-1]:6.3f}  modes {m}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--noplot", action="store_true")
    ap.add_argument("--r", type=float, default=10.0)
    ap.add_argument("--vin", type=float, default=24.0)
    a = ap.parse_args()

    scen = {
        "CV soft start 8 V, ilim 2 A": [(0.0, "ilim", 2.0), (0.0, "vref", 8.0)],
        "CV 8 V then ilim 0.4 A (CC), back to 2 A": [(0.0, "ilim", 2.0), (0.0, "vref", 8.0),
                                                       (0.06, "ilim", 0.4), (0.10, "ilim", 2.0)],
        "CV 8 V, load step 10 -> 5 ohm -> 10": [(0.0, "ilim", 2.0), (0.0, "vref", 8.0),
                                              (0.06, "r", a.r / 2), (0.09, "r", a.r)],
        "CP: vref 12 V, plim 10 W": [(0.0, "ilim", 2.0), (0.0, "plim", 10.0), (0.0, "vref", 12.0)],
    }
    results = {}
    for name, ev in scen.items():
        o = simulate(vin=a.vin, r_load=a.r, events=ev, t_end=0.13)
        results[name] = o
        summary(name, o, 0.05, 0.13)

    if not a.noplot:
        import matplotlib.pyplot as plt
        fig, axs = plt.subplots(len(results), 1, sharex=True, figsize=(10, 2.6 * len(results)))
        for ax, (name, o) in zip(axs, results.items()):
            t = [x * 1e3 for x in o["t"]]
            ax.plot(t, o["vout"], label="vout [V]")
            ax.plot(t, o["vrefR"], "--", label="vrefR [V]")
            ax.plot(t, [10 * i for i in o["iout"]], label="10*iout [A]")
            ax.set_title(name, fontsize=9)
            ax.grid(True, alpha=0.3)
            ax.legend(fontsize=7, loc="right")
        axs[-1].set_xlabel("t [ms]")
        fig.tight_layout()
        plt.show()


if __name__ == "__main__":
    main()
