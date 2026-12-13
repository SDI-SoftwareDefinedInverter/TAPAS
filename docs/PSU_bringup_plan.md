# TAPAS V1.0 → programmable DC bench supply (CV/CC): safe bring-up plan

## Context

The TAPAS board (TMS320F28069M, 3× LM5113 + EPC2021 GaN half-bridges, LC output filter) ships as a motor inverter. The goal is to use it as a **fast, programmable DC supply**: constant voltage with a current limit (CV/CC), handling dynamic load changes, and with a diagnostic channel to set parameters and watch telemetry.

There is **no hardware overcurrent protection, no reverse-polarity protection, and the LM5113 has no shoot-through interlock** (see `TAPAS_board_topology.md`). So bring-up goes step by step, with an oscilloscope check and a current-limited lab supply at every stage, before running at full power.

Decisions confirmed with the user:
- TAPAS acts as a single-output DC PSU (synchronous buck). Bipolar/H-bridge output may come later.
- Diagnostic link: **3.3 V USB-UART adapter on SV3 (SCI-A)**. JTAG/CCS watch is the fallback.
- Lab supply: **~42 V / 2 A max**. Load: 10 W power resistor, about 10 Ω (**ask the user for the exact value before Phase 3**).
- Install Python 3 and pyserial for the host tool.

Status: plan approved 2026-12-13. Progress is recorded in [PSU_bringup_log.md](PSU_bringup_log.md).

---

## 1. Tool and environment check (done, read-only)

| Item | Status |
|---|---|
| CCS 8 at `C:\ti\ccsv8` (8.1.0 / 8.3.1 shortcuts), Eclipse `eclipsec.exe` for headless build | ✅ |
| C2000 compilers `ti-cgt-c2000_18.1.2/6/8.LTS`, `utils/bin/gmake.exe` | ✅ |
| DSS scripting `ccs_base/scripting/bin/dss.bat`, bundled JRE, `DSLite.exe`, `dbgjtag.exe` | ✅ (used for headless load/flash/JTAG test) |
| XDS100v2 probe enumerated (USB 0403:A6D0, debug + aux port, COM7/COM8) | ✅ (board connection not yet tested: the board must be powered) |
| Target config `sw/ide/ccs/ccs5/targetConfigs/TMS320F28069_xds100v2.ccxml` (`.rej` is only a cosmetic probe rename) | ✅ |
| CCS workspace `C:\Users\cooler1989\TI_CCS_workspace_v8` with `TAPAS_quick_start` imported; Debug `.out` built | ✅ |
| motorware drivers present: `sw/drivers/{pwm,adc,comp,sci,gpio,clk,pll,flash,timer}` (comp has a DAC API; pwm has HRPWM registers) | ✅ |
| Python | ❌ only the Microsoft Store stub. Install Python 3.12 with winget, then `pip install pyserial matplotlib` |
| PuTTY (fallback terminal for the ASCII protocol) | ✅ |
| Repos: TAPAS (`Cooler1989/TAPAS`, docs) and motorware (`Cooler1989/motorware_tapas_sdi`, firmware) | ✅ both clean on `master`; no CLAUDE.md or .claude/ yet |

---

## 2. Power-stage topology chosen (from schematic sheets 2 and 6)

The filter caps are **delta-connected between phases, with no cap to GND** (C119–C122: P2–P3, C111–C114: P1–P2, C115–C118: P1–P3, each 4×3.3 µF). So the load must sit **between two phase terminals**.

```
 X1 12..42V ─ P48V ─[IC3 Idc]─ P48V_LINK
                                 │
   P3 leg (ePWM6, GPIO10/11) = BUCK switch ─ L8 1.3µH ─ P3_FILT ─[IC2 I_P3]─ X3:P3_OUT ──┐
                                                         │ 13.2µF (C119-122)               R_load (~10Ω/10W)
   P2 leg (ePWM5, GPIO8/9)  = RETURN, low-side ON ─ L7 ─ P2_FILT ─[IC1 I_P2]─ X3:P2_OUT ──┘
   P1 leg (ePWM4)           = OFF (tripped); its caps add ~6.6 µF in series across the output
```

**Why P3 is the buck leg:** on F2806x, analog comparator inputs are COMP1A = ADCINA2 and COMP3A = ADCINA6 (**verify in the SPRS698 datasheet**). ADCINA2 is the **P3 output current** (IC2) and ADCINA6 is the **P3 output voltage**. So P3 gets **hardware cycle-by-cycle/one-shot overcurrent and overvoltage trips** (COMPx → ePWM Digital Compare → TZ on ePWM6), and does not depend on the CPU. That closes the board's biggest safety gap.

Measurements available for this topology:

| Quantity | ADC | Scale |
|---|---|---|
| Vout ≈ V(P3) − V(P2) | A6, A5 | 67.925 V FS, 16.6 mV/LSB |
| Iout (load current, after filter caps) | A2 (P3); A1 (P2) gives −Iout as a cross-check | ACS724-30AB → 45.4 mV/A at ADC, offset ≈1.719 V, ≈17.8 mA/LSB |
| Vin (DC link) | A7 | 67.925 V FS |
| Iin (DC link, ~100 Hz filtered) | A3 | as Iout, slow; used for efficiency/power telemetry only |
| Board temperature LM61 | B6 | 600 mV + 10 mV/°C |

Key numbers that drive the design:
- **Ripple current** (loop inductance L8 + L7 = 2.6 µH): ΔI_pp = Vin·D(1−D)/(2.6 µH·f). At 42 V and 200 kHz this is up to 20 A pp, **too much**. At 12 V/200 kHz it is ≤5.8 A pp; at 42 V/400 kHz it is ≤10 A pp (2.9 A rms, recirculating in the caps). → **Start at 200 kHz with 12 V in, move toward 300–400 kHz** as Vin rises, and watch the LM61 temperature.
- **LC resonance:** about 2.6 µH with ~15–20 µF (ceramic DC-bias derating) gives ~22–25 kHz, with **Q ≈ 20–30 at a 10 Ω load (very underdamped)**. Voltage-mode control needs a Type-III (3p3z) compensator or active damping. Optional passive damper: a 47–100 µF/63 V electrolytic with ESR around 0.3 Ω across X3 P3–P2.
- **Duty resolution:** up-down count at 90 MHz and 300 kHz gives TBPRD=150, so 1 count ≈ 0.28 V at 42 V. Use shadow loads at zero and period (half-count) plus sigma-delta duty dithering in the ISR. Evaluate HRPWM later.
- **Bootstrap:** limit duty to ≤90 % at first (the 100 nF bootstrap needs low-side on-time every cycle).
- **Dead time:** keep the stock DB module mode (A rising/B falling, B inverted). For bring-up, **raise DBRED/DBFED from 1 to 4 counts (44 ns)**: this is safe and easy to see on the scope. Tune it down after measuring.
- **Return leg P2:** force **ePWM5A low via AQCSFRC** (before the dead-band). The DB inverter then holds 5B (low side) on. B is never driven independently.

---

## 3. Bench setup and hard safety rules (apply to every phase)

1. **Polarity:** mark the X1/X4 leads; there is no reverse protection. Put a **fast fuse (2 A, then 3 A)** in series with +V.
2. **Input bulk cap:** add an external **220–470 µF / 63 V low-ESR electrolytic across X1/X4**. With ceramic-only input caps, hot-plugging long leads can ring to about 2× Vin, which at 42 V exceeds the 80 V GaN and 60 V LMZ36002 ratings. Never hot-plug: connect first, then turn the lab output on and ramp it.
3. **Lab supply current limit by phase:** 150 mA (logic only), then 300 mA (switching, no load), then 0.5 A, then 1 A, then 2 A (the user's "no input limit" stage = lab max).
4. **Scope grounding:** the lab supply output must float. The board GND is tied to earth through the USB JTAG/UART connection to the PC. **Clip the scope ground ONLY to board GND (X3 pin 4/X4).** Never clip it to P2_OUT: that node floats whenever P2 is tripped. Measure Vout as CH_A − CH_B math, or single-ended only while P2's low side is confirmed on. Use a short ground spring on the probe for the GaN switch node.
5. **Firmware rule:** every PWM-enabling build boots **tripped** and needs an explicit `ARM` then `EN` from the operator. There is a **comm keepalive (1 s)** during bring-up, and TZ6 (emulation halt) trips the PWM on breakpoints. Claude never sends `EN`, raises a limit, or flashes PWM-active firmware without the user confirming the bench state for that step.
6. **Thermal and power:** the 10 W resistor limits the output to √(10 W·R): for 10 Ω that is 10 V / 1 A continuous. The firmware enforces a **power limit (CP mode)** set to the resistor rating.

---

## 4. Phased bring-up (each step: setup → expected → abort criteria → record)

### Phase 0: Prep, no power
- A0.1 Install Python 3.12 (`winget install Python.Python.3.12`) and `pip install pyserial matplotlib`.
- A0.2 Baseline headless build of the unchanged `TAPAS_quick_start` (`eclipsec -noSplash -data C:\Users\cooler1989\TI_CCS_workspace_v8 -application com.ti.ccstudio.apps.projectBuild -ccs.projects TAPAS_quick_start -ccs.configuration Debug`) to prove the toolchain works. Note which compiler version `.ccsproject` uses.
- A0.3 Board inspection with a DMM, unpowered: X1–X4 resistance (not a short), X3 P1/P2/P3 to GND (not shorts), boot switch S1 position (flash boot), CS DIP switch.
- A0.4 Wire the USB-UART to SV3: adapter TX → **pin 4 (GPIO28 SCIRXDA)**, adapter RX → **pin 2 (GPIO29 SCITXDA)**, GND → **pin 1**. **Do not connect 3.3 V (pin 6)**. Note: with the stock firmware, GPIO28/29 are TZ2/TZ3 inputs (harmless while PWM is unused).
- A0.5 Fit the input fuse and the bulk cap. Leave X3 open.

### Phase 1: Logic power-up, stock/idle firmware (12 V, CL 150 mA)
- 1.1 Power on: D1 (5 V) and D2 (3.3 V) light. Record idle current (expect tens of mA). Measure P5V and P3V3.
- 1.2 Check the ACS724 outputs at the ADC side (≈1.72 V) and LM61 (≈0.8 V at 20 °C).
- 1.3 JTAG: `dbgjtag -f C:\ti\testBoard.dat -rv` / CCS "Test Connection", then connect to the C28x. Read the device ID. **Do not run the existing flash firmware yet**: halt it first. Stock quick_start only enables PWM on an SPI command, so it is safe, but halt anyway.
- 1.4 Scope GPIO6–11 at the driver side of R36/R37/R40/R41/R76/R77: all LOW at reset and while halted.

### Phase 2: Gate-sequence test, nothing on X3 (12 V, CL 150→300 mA)
Firmware: `TAPAS_psu` in **gate-test mode** (RAM build). Each state is selected from the UART (or a CCS variable) and checked on the scope before the next.
- 2.1 State `TRIPPED`: all six gate inputs low. Supply current unchanged.
- 2.2 State `P2_LOW_ON`: GPIO9 high, GPIO8 low (scope). P2 switch node at 0 V. No current change.
- 2.3 State `P3_PWM` at 200 kHz, **duty 2 %**. CH1 = GPIO10 (HI), CH2 = GPIO11 (LI), trigger on CH1: check complementary signals, **non-overlap ≥ 44 ns on both edges**, and no glitches. Then CH1 = P3 switch node (L8 pad, ground spring): 0→12 V edges; record overshoot and ringing.
- 2.4 Duty sweep 2 → 10 → 25 → 50 %. Vout (X3 P3 to GND with P2 on) ≈ D·Vin, matching the ADC reading in telemetry. Input current stays low (only reactive ripple; expect <100 mA). LM61 is stable.
- 2.5 TZ checks: hit a breakpoint and confirm the outputs go low (TZ6). Send the `TRIP` command and confirm the outputs go low within one PWM period. Abort/return to state 2.1 if anything is unexpected.

### Phase 3: Measurements and protections with the resistor (12→24 V, CL 0.5 A)
**Ask the user for the resistor's exact value and rating first.** Then set the firmware limits: Vout_max, Iout_max and P_max from R.
- 3.1 Connect R across X3 P3_OUT–P2_OUT. Open-loop duty 5/10/20 %: compare ADC Vout, Iout and Vin with a DMM and the lab readout. Record the gain/offset calibration. Measure current-channel noise (σ over 1000 samples). Check that the P2 sensor reads ≈ −Iout.
- 3.2 Current-offset calibration at boot (PWM tripped, average of N≥256 *fresh* samples: fixes the stock single-sample bug).
- 3.3 **Hardware OC trip:** set the COMP1 DAC to 0.3 A, raise the duty, and check on the scope (trigger on the gate) that ePWM6 drops within µs. Latch: the fault flag is shown in telemetry and needs `CLR`. Repeat **OV trip** via COMP3 at 3 V. Then set the working thresholds (OC ≈ 1.5× Ilim_max, OV ≈ Vout_max + 2 V).
- 3.4 Software trips: Vin UV (<10 V)/OV (>45 V), temperature (>70 °C), keepalive loss, ISR overrun.
- 3.5 **Plant identification:** open-loop duty step 10→20 %. Capture with the scope and with the firmware capture buffer (ISR-rate RAM log). Extract f_res, damping and the DC gain at 12 V and 24 V.

### Phase 4: Closed loop (24 V, CL 0.5→1 A)
- 4.1 CV with a conservative integral-dominant loop (crossover ~200 Hz), Vref soft-start ramp, input-voltage feed-forward (duty = Vref/Vin + PI).
- 4.2 Replace it with a discrete 3p3z (Type-III) designed from the 3.5 data. Target crossover 2–3 kHz, phase margin ≥45°. Check the step response of Vref on the scope.
- 4.3 CC loop (PI on Iout) plus a P-limit, combined by **min-select of the duty commands with tracking anti-windup**. Test: Vref 8 V with Ilim 0.4 A on 10 Ω gives CC at 4 V. Ramp Ilim and check the CV↔CC handover without overshoot.
- 4.4 Load-step test ("dynamic power changes"): switch a second resistor in/out (switch/relay). Measure overshoot and recovery time on the scope. Output short-circuit test at Ilim = 0.5 A: CC holds and the HW OC trip is the backstop.

### Phase 5: Raise power (Vin 24 → 36 → 42 V, CL 1 → 2 A = lab max)
- Raise f_pwm to 300–400 kHz as needed for ripple. Re-check switch-node overshoot at each Vin (it must stay well below 80 V). Retune the loop gain (Vin feed-forward should keep it constant).
- Thermal soak: 10 min at the resistor's rated power. Log LM61, efficiency (Pout/Pin from Vin·Iin) and ripple.
- Bus pumping check: a fast Vref step-down moves energy back to the bus. Limit the Vref slew-down and check that Vin stays below 45 V.

### Phase 6: Standalone
- Flash build configuration, boot from flash, defaults safe (output disabled at boot). Commit, then update the docs.

---

## 5. Firmware design (motorware repo)

New standalone project; **no InstaSPIN/FAST, the stock hal.c is not modified**:
```
sw/solutions/tapas_psu/
  src/psu_main.c        state machine + background loop (diag parsing, slow protections)
  src/psu_hal.c/.h      clocks/PLL/flash/wdog/GPIO/ADC-cal copied from the TAPAS hal.c; PWM4/5/6, ADC SOCs on ePWM6, COMP1/COMP3 + DC trip, SCI-A
  src/psu_ctrl.c/.h     ISR: ADC read+scale, filters, CV 3p3z, CC PI, P-limit, min-select, dither, duty write
  src/psu_diag.c/.h     SCI-A driver (ring buffers), ASCII cmd parser, binary telemetry, capture buffer
  src/psu_cfg.h         ALL limits/frequencies/dead-time in one place, with static asserts (DB ≥ 1, duty_max ≤ 0.9, f_pwm ≥ 150 kHz)
  boards/TAPAS__V1_0/f28x/f2806xF/projects/ccs5/TAPAS_psu/   .project/.cproject/.ccsproject (cloned from TAPAS_quick_start, InstaSPIN libs removed; RAM = F28069F_ram_lnk.cmd, Flash = F28069F.cmd)
```
Reuse: `sw/drivers/{pwm,adc,comp,sci,gpio,clk,pll,flash,wdog,cpu,pie,timer}`; the init sequence and ADC calibration from `sw/modules/hal/boards/TAPAS_V1.0/f28x/f2806x/src/hal.c` (`HAL_init`, `HAL_setupAdcs`, `HAL_setupGpios` minus TZ2/TZ3 → SCI-A on GPIO28/29); the CRC16-CCITT (0x1021) used by `TAPASCommV1_0.py`, for the telemetry CRC.

Invariants copied verbatim from the HAL (never changed): dead-band mode/polarity, TZ6 cycle-by-cycle trip on every PWM, outputs forced low on trip, PWMs start in one-shot trip, no AQCTLB/chopper, GPIO6–11 never muxed as GPIO.

State machine: `INIT → OFFSET_CAL → IDLE(tripped) → ARMED(P2 low on) → SOFTSTART → RUN{CV|CC|CP} → FAULT(latched)`, plus `GATE_TEST` and `OPEN_LOOP` (bring-up only, compile-time enabled).

ISR: ADC SOC at TBCTR=0 (up-down; centre of low-side on-time, away from edges). Control at f_pwm/2 or f_pwm/3 (~100 kHz), budget ≤600 cycles. Measure it with a GPIO toggle (GPIO22 or GPIO13, both free) on the scope.

## 6. Diagnostic channel

- **Link:** SCI-A at 115200 baud for bring-up, 460800–921600 later (LSPCLK 22.5 MHz).
- **Commands (ASCII, line-based, so PuTTY works):** `help`, `get`, `set vref <V>`, `set ilim <A>`, `set plim <W>`, `set fpwm <kHz>` (IDLE only), `set db <cnt>` (IDLE only, min 1), `arm`, `en`, `dis`, `trip`, `clr`, `gate <state>` / `duty <pct>` (bring-up modes), `stream <Hz>`, `cap <trigger> <decim>`, `dump`, `cal`, `ka` (keepalive).
- **Telemetry:** binary frame `0xA5 0x5A | len | seq | t_ms | Vin Vout Iout Iin T duty state faults mode | CRC16`, with ASCII mode as an option. Stream at 10–1000 Hz.
- **Capture:** RAM ring buffer (e.g., 4 × 512 samples at ISR rate, decimation option), triggered by a Vref/load step or a fault. Dumped on request: an "internal scope" for loop tuning.
- **Host tool (TAPAS repo, `tools/tapas_psu_diag/`, Python):** a CLI/REPL that sends commands, keeps the keepalive running, shows live values, plots streams and captures (matplotlib), and logs CSV to `bringup_logs/`.
- **Fallback:** all state lives in one global `gPsu` struct, readable in the CCS Expressions window in real-time mode over JTAG.

## 7. Repo, documentation and Claude files (step A1, after approval)

TAPAS repo (docs):
- `docs/PSU_bringup_plan.md`: this plan.
- `docs/PSU_bringup_log.md`: per-step results (date, Vin/CL, scope captures, measured values, pass/fail).
- `docs/PSU_diag_protocol.md`: command and frame specification.
- `tools/tapas_psu_diag/`: host tool.
- `CLAUDE.md`: repo purpose, link to the motorware repo path and remote, pointers to `TAPAS_board_topology.md` and the plans, hardware safety rules (section 3), how to read the PDFs (page ranges), and Python tool conventions.
- `.claude/skills/tapas-bringup-step/SKILL.md`: procedure for running one bring-up step. It restates the bench preconditions, scope channels, expected results and abort criteria; asks the user to confirm; executes; and appends to the log.

motorware repo (firmware):
- `CLAUDE.md`: build (headless `eclipsec` command, configurations, compiler), load/flash (DSS/DSLite with the ccxml), project layout, **the do-not-change list** from topology doc section 4, the file encoding note (Windows-1252 sources: edit without re-encoding), and "Claude never runs PWM-enabling firmware without user confirmation".
- `.claude/skills/tapas-build-flash/SKILL.md`: build `TAPAS_psu` (RAM/Flash); load and run via a DSS script `sw/solutions/tapas_psu/scripts/load.js` (`dss.bat`); a pre-flight checklist; and a post-load check that the firmware reports `IDLE` with the PWMs tripped.

Commits: on a feature branch in each repo, one commit per phase milestone, committed only on the user's request.

## 8. Verification (end-to-end)

- Build: headless `eclipsec` build of `TAPAS_psu` (RAM/Flash) succeeds with no warnings in the new files. `psu_cfg.h` static asserts pass.
- Bench, per phase: every step in section 4 is recorded in `PSU_bringup_log.md` with a scope capture. Gates: Phase 2 needs non-overlap ≥ dead-time setting and TZ6/`TRIP` working. Phase 3 needs ADC within ±2 % of the DMM and HW OC/OV trips measured < 5 µs. Phase 4 needs CV regulation error < 1 %, CV↔CC handover without overshoot > 5 %, and load-step recovery < 1 ms. Phase 5 needs a 10 min thermal soak with LM61 < 70 °C and Vin bus excursion < 45 V.
- Diagnostic: the host tool connects on the adapter's COM port, streams at 100 Hz without CRC errors for 10 min, and the capture dump matches the scope.

## Open items to confirm during execution
- The exact resistance and power rating of the load resistor (before Phase 3).
- F2806x comparator pin mapping (COMP1A = ADCINA2, COMP3A = ADCINA6) against the datasheet, and HRPWM/dead-band interaction, if HRPWM is pursued.
- The USB-UART adapter's COM number once it is plugged in.
