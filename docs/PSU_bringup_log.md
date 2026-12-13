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

_(none yet)_
