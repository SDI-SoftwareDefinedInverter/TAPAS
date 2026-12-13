# TAPAS PSU bring-up log

The results of each step in [PSU_bringup_plan.md](PSU_bringup_plan.md). Add an entry for each step, including the ones that failed or were aborted. Save scope screenshots under `docs/bringup_captures/` and link them here.

## Bench configuration

| Item | Value |
|---|---|
| Lab supply | ~42 V / 2 A max (model: _tbd_) |
| Input fuse | _tbd_ |
| Input bulk capacitor across X1/X4 | _tbd_ |
| Load resistor | _tbd_ Ω / _tbd_ W (**confirm before Phase 3**) |
| USB-UART adapter / COM port | _tbd_ / _tbd_ |
| JTAG | Olimex/TI XDS100v2 (USB 0403:A6D0) |
| Oscilloscope | _tbd_ (bandwidth, probes) |
| Firmware commit (motorware repo) | _tbd_ |

## Entry template

```
### <step id>: <title>  (<YYYY-MM-DD>)
- Vin / lab CL: 
- Firmware / mode / f_pwm / dead time: 
- Scope setup: CH1 = ..., CH2 = ..., trigger ...
- Expected: 
- Measured: 
- Telemetry vs. DMM: 
- Result: PASS / FAIL / ABORTED
- Notes / follow-ups: 
```

## Entries

### A0.1: Host tools  (2026-12-13)
- Installed Python 3.12.10 (winget, user scope), pyserial 3.5 and matplotlib 3.11.2.
- Result: PASS

### A0.2: Baseline toolchain build  (2026-12-13)
- Headless CCS build of the unchanged `TAPAS_quick_start` (Debug) in the separate workspace `TI_CCS_ws_headless`: 0 errors, one linker warning (`DMARAML8` section without a SECTIONS spec, pre-existing). Compiler: ti-cgt-c2000 18.1.2.LTS.
- `tapas_psu` firmware 0.1.0 (gmake, RAM build): 0 warnings, 19.8 kW of 48 kW L0–L8 used.
- Offline loop check (`loop_sim.py`, 24 V/10 Ω and 42 V/4.7 Ω): CV soft start without overshoot; CV→CC handover at ilim·R; CP holds √(P·R); load-step recovery without oscillation (default gains: kiv=628/s, kii=3000 V/(A·s), kp=0).
- Result: PASS

### A0.3–A0.5: Board inspection, UART wiring, fuse and bulk cap  (pending: user)
- USB-UART adapter not yet connected: only COM1 and the XDS100v2 COM7/COM8 are present.
