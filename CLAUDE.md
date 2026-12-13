# TAPAS documentation repo

This repo holds the hardware documentation, bring-up docs and host-side Python tools for the **TAPAS V1.0** board (TMS320F28069M, 3× LM5113 + EPC2021 GaN half-bridges, LC output filter).

The firmware lives in a **separate repo**: `C:\ti\motorware` (git root; remote `Cooler1989/motorware_tapas_sdi`). TI MotorWare 1.01.00.16 is under `motorware_1_01_00_16/` there. Edit firmware there and documentation here.

## Key documents

- `TAPAS_board_topology.md`: pin map, ADC channels and scaling, hardware limits, the **risk list** and software quirks. Read it before touching anything that drives the power stage.
- `docs/PSU_bringup_plan.md`: the current project, using TAPAS as a CV/CC DC supply (P3 = buck leg, P2 = return leg, load across X3 P3_OUT–P2_OUT).
- `docs/PSU_bringup_log.md`: results of each bring-up step. Append to it and never rewrite past entries.
- `TAPAS V1.0 - Schematic.pdf` (6 sheets: sheet 2 = power stage/DOUT, sheet 6 = current sensing/filter/X3) and `TAPAS V1.0 - Pinout.pdf` (1 page, all headers). These PDFs are large: read them with `pages`, one sheet at a time.
- `TAPAS-*.pdf` are duplicates of the `TAPAS V1.0 - *.pdf` files. The `*.zip` and `*.patch` files are upstream artifacts: leave them alone.

## Hardware safety rules (non-negotiable)

The board has **no hardware overcurrent protection, no reverse-polarity protection, and no shoot-through interlock**. So:

1. **Never send a command that enables switching, raises a limit (Vref, Ilim, Plim, OC/OV thresholds), or load/flash firmware that can enable the PWM, without the user first confirming the bench state for that step**: lab supply voltage and current limit, what is connected to X3, scope probes. Use the `tapas-bringup-step` skill for bench steps.
2. Do not skip a phase in the bring-up plan, and do not raise Vin or the lab current limit beyond what the current phase allows.
3. Scope ground goes to board GND only (X3 pin 4 / X4), never to P2_OUT.
4. Input ≤ 42 V on this bench (board absolute limit 48 V, LMZ36002 60 V, GaN 80 V). Correct polarity, fuse in line, bulk cap across X1/X4, no hot-plugging.
5. The 10 W load resistor bounds the output power. The firmware power limit must be set to the resistor rating.

## Host tools

- Python 3.12 at `C:/Users/cooler1989/AppData/Local/Programs/Python/Python312/python.exe` (the `python` on PATH may still be the Microsoft Store stub) with `pyserial` and `matplotlib`.
- `TAPASCommV1_0.py` / `TAPASstartV1_0.py`: original Raspberry Pi SPI demo (CRC16-CCITT, poly 0x1021, init 0xFFFF).
- `TapasFlashTool/`: SCI boot-loader flasher (needs hex2000 output).
- `tools/tapas_psu_diag/tapas_psu_diag.py`: host tool for the PSU diagnostic channel on SCI-A (SV3: pin 2 = TXDA/GPIO29, pin 4 = RXDA/GPIO28, pin 1 = GND; never connect pin 6 3.3 V from the adapter). The protocol is in `docs/PSU_diag_protocol.md`. Logs go to `bringup_logs/`.
- `tools/tapas_psu_diag/loop_sim.py`: offline copy of the firmware control loop against an LC buck model. Keep it in sync with `psu_runLoop` in `psu_ctrl.c`, and run it before changing gains on the bench.
- The XDS100v2 probe enumerates as USB 0403:A6D0 with two auxiliary COM ports (currently COM7/COM8). Those are **not** the diagnostic UART.

## Conventions

- Windows host; use forward slashes in Bash and drive paths (`C:/...`) inside scripts.
- Commit only when asked, on a feature branch.
