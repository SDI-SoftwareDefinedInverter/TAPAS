---
name: tapas-bringup-step
description: Run one bench step of the TAPAS PSU bring-up (docs/PSU_bringup_plan.md) safely. Use whenever the user wants to do, continue, or repeat a bring-up step or phase, power the board, enable switching, change Vin / current limit / load, or test protections on the TAPAS board.
---

# Running a TAPAS bring-up step

The TAPAS power stage can be destroyed in microseconds and has no hardware overcurrent protection. Each step is a short, explicit loop: **prepare → confirm → act → observe → record**. Never batch several steps that change the electrical state.

## 1. Identify the step

- Read `docs/PSU_bringup_plan.md` (section 4) and the latest entries of `docs/PSU_bringup_log.md`.
- Determine the requested step id (e.g. `2.3`). Check that every earlier step it depends on has a **PASS** entry in the log. If one doesn't, say which and stop.
- Phase 3 or later: confirm that the load resistor's value and rating are recorded in the log's bench table. If they are missing, ask the user.

## 2. State the preconditions (to the user, before doing anything)

Give a compact checklist taken from the plan for this step:
- Lab supply: voltage and **current limit** for this phase (150 mA → 300 mA → 0.5 A → 1 A → 2 A max).
- What is connected to X1/X4 (fuse, bulk cap) and to X3 (nothing, or the resistor across P3_OUT–P2_OUT).
- Firmware build/mode expected on the target, and the state it must currently be in (normally `IDLE`, PWMs tripped).
- Scope: channels, probe points, ground (board GND only, never P2_OUT), timebase and trigger.
- **Expected result** with numbers (e.g. non-overlap ≥ 44 ns, Vout ≈ D·Vin, idle current < X mA).
- **Abort criteria**: what to do if they are hit (lab output off, or the `trip` command).

Then ask the user to confirm that the bench matches. **Do not continue without an explicit confirmation.** One confirmation covers this step only.

## 3. Act

- Make only the change this step describes: one command, one duty/limit change, one supply change for the user to perform.
- Prefer commands that keep or return to a safe state (`dis`, `trip`). Every `en`/`arm`/limit increase must already be in the confirmed checklist.
- If the firmware reports a fault, or anything is unexpected, stop: issue `trip`, ask the user to turn the lab output off, and investigate before retrying.

## 4. Observe

- Ask the user for the scope readings and the lab supply V/I. Read the telemetry yourself if the diagnostic tool is connected.
- Compare them with the expected values. Explain any deviation and how it could be resolved, and resolve all doubts before moving on.

## 5. Record

Append an entry to `docs/PSU_bringup_log.md` using its template (date, Vin/CL, firmware commit/mode, scope setup, expected, measured, PASS/FAIL/ABORTED, notes). Do not edit earlier entries. Suggest the next step, but do not start it.
