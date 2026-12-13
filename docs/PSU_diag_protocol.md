# TAPAS PSU diagnostic protocol (firmware `tapas_psu 0.1.0`)

## Link

- SCI-A at **115200 8N1**, no flow control, 3.3 V logic.
- SV3 wiring: adapter TX → **pin 4** (GPIO28, SCIRXDA), adapter RX → **pin 2** (GPIO29, SCITXDA), GND → **pin 1**. Never connect the adapter's 3.3 V/5 V to pin 6.
- The XDS100v2 aux COM ports (VID 0403:A6D0) are not this link.

## Framing

- Host → target: one ASCII command per line, terminated by `\n` or `\r`. Maximum 95 characters. Words are separated by spaces.
- Target → host: lines terminated by `\r\n`. Action commands answer `OK` or `ERR <reason>`. Query commands answer with data lines.
- **Every received line counts as a keepalive.** `ka` is a silent no-op used for exactly that.
- `echo 1` turns on character echo, for typing in PuTTY.

## Keepalive (bring-up safety)

While a leg is enabled (`ARMED`, `OPEN_LOOP`, `RUN`), the firmware trips everything (fault `KEEPALIVE`) if no line arrives within `ka` ms (default 1000). The host tool sends `ka` every 300 ms. `set ka 0` disables the keepalive, and only in IDLE. Do not disable it during bring-up.

## States

| State | Power stage |
|---|---|
| `OFFSET_CAL` | all tripped; averaging 1024 current-sensor samples (at boot and after `cal`) |
| `IDLE` | all six gate inputs LOW |
| `ARMED` | P2 low side ON (return path), P3 tripped |
| `OPEN_LOOP` | P3 switching at the operator duty (ramped at 1 %/ms), P2 low side ON |
| `RUN` | P3 closed loop CV/CC/CP, P2 low side ON |
| `FAULT` | all tripped, latched; `clr` returns to IDLE |

Transitions: `IDLE -arm-> ARMED -ol <d>-> OPEN_LOOP`, `ARMED -en-> RUN`. `dis` returns to IDLE from any non-fault state. `trip` latches a FAULT from any state.

## Commands

| Command | Allowed in | Effect |
|---|---|---|
| `help`, `ver` | any | text |
| `get` | any | status line: state, mode, faults, first faults, filtered vin/vout/iout/ip2/iin/temp/duty, ramped vref, ISR cycles (last/max), uptime |
| `raw` | any | raw ADC counts, current offsets, TZ flags of ePWM6/5, comparator outputs and DAC codes, TBPRD, CMPA |
| `params` | any | all settings |
| `set vref <V>` | any | 0..vrefmax |
| `set ilim <A>` | any | 0..3 A (hard) |
| `set plim <W>` | any | 0..80 W (hard) |
| `set vrefmax <V>` | IDLE/FAULT | ≤ 40 V (hard); SW OV trips at vrefmax + 2 V |
| `set olmax <%>` | IDLE/FAULT | open-loop duty cap, ≤ 90 |
| `set hwoc <A>` | IDLE/FAULT | COMP1 threshold (P3 output current), ≤ 5 A |
| `set hwov <V>` | IDLE/FAULT | COMP3 threshold (P3 node voltage), ≤ 45 V |
| `set slew <V/s>` | any | vref ramp rate (soft start, and limits bus pumping on a step-down) |
| `set kpv/kiv/kpi/kii <x>` | any | loop gains (≥ 0) |
| `set fpwm <Hz>` | IDLE/FAULT | 150 000..500 000 |
| `set db <counts>` | IDLE/FAULT | dead band, 1..20 counts × 11.1 ns |
| `set ka <ms>` | IDLE/FAULT | keepalive timeout, 0 = off |
| `set gainv/gaini <x>` | IDLE/FAULT | calibration gain 0.8..1.2 |
| `set voff <V>` | IDLE/FAULT | Vout offset −1..1 V |
| `arm` | IDLE | checks: offsets valid, 10 V < Vin < 45 V, temp < 70 °C, comparator outputs low. Loads the HW thresholds, clears the TZ flags, then turns the P2 low side ON |
| `ol <duty%>` | ARMED/OPEN_LOOP | open-loop duty target ≤ olmax |
| `en` | ARMED | closed loop; the reference starts at the present Vout and ramps to vref |
| `dis` | not FAULT | everything tripped → IDLE |
| `trip` | any | FAULT (`CMD_TRIP`) |
| `clr` | FAULT | → IDLE (only if both comparators are low) |
| `cal` | IDLE | re-run the current offset calibration |
| `stream <Hz>` | any | 0..100 telemetry lines per second (0 = off) |
| `cap <decim>` | any | arm the capture ring buffer (4 ch × 512, one sample per `decim` ISRs, 64 pre-trigger) |
| `step vref <V>` / `step ol <%>` / `step ilim <A>` / `step trig` | capture armed | apply the setpoint change in the ISR at the trigger instant |
| `dump` | capture done | capture data (see below) |

## Telemetry stream line

```
T,<ms>,<state>,0x<faults>,<mode>,<vin>,<vout>,<iout>,<ip2>,<iin>,<temp>,<duty%>,<isr_cycles_max>
```
The values are filtered (τ ≈ 10 ms). `mode` is `CV`, `CC`, `CP`, `DMAX` (duty saturated) or `-`.

## Capture dump

```
CAP,<n>,<sample period us>,<pretrigger>,vout,iout,duty,vin
C,<i>,<vout>,<iout>,<duty%>,<vin>      (n lines, i = 0..n-1, trigger at i = pretrigger)
END
```
A fault also triggers an armed capture (post-mortem).

## Fault bits

| Bit | Name | Source |
|---|---|---|
| 0 | HW_OC | COMP1 (ADCINA2, P3 current) → DCAEVT1 → ePWM6 one-shot, in hardware |
| 1 | HW_OV | COMP3 (ADCINA6, P3 voltage) → DCBEVT1 → ePWM6 one-shot, in hardware |
| 2 | SW_OC | \|iout\| > 1.3 × ilim + 0.2 A (ISR) |
| 3 | SW_OV | vout > vrefmax + 2 V (ISR) |
| 4 | VIN_OV | vin > 45 V (ISR, while active) |
| 5 | VIN_UV | vin < 10 V (ISR, while active) |
| 6 | OVERTEMP | LM61 > 70 °C (1 ms background, while active) |
| 7 | KEEPALIVE | no line within `ka` ms while active |
| 8 | ISR_OVR | ISR longer than its period 3 times in a row |
| 9 | CMD_TRIP | `trip` command |
| 10 | EMU_HALT | TZ6 cycle-by-cycle trip seen (debugger halt or breakpoint) while active |
| 11 | OFFSET | current-sensor zero outside 2133 ± 200 counts (5 V rail or sensor problem) |
| 12 | UNEXP_TRIP | a PWM was found tripped without a known cause |

## Host tool

`tools/tapas_psu_diag/tapas_psu_diag.py`:
- `ports`: list serial ports.
- `term --port COMx [--csv f]`: interactive, with keepalive. Ctrl+C sends `dis`.
- `monitor --port COMx --hz 10`: stream to screen and CSV (`bringup_logs/`).
- `capture --port COMx --decim 1 --step vref 6 --plot`: capture, then save a CSV and plot it.
- `plot <csv>`: plot a monitor or capture CSV.

`tools/tapas_psu_diag/loop_sim.py`: an offline Python copy of the control loop against an averaged LC buck model. Use it to check gains before trying them on the bench.
