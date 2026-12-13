#!/usr/bin/env python3
"""Host tool for the TAPAS PSU firmware diagnostic channel (SCI-A on SV3, 115200 8N1).

Protocol: docs/PSU_diag_protocol.md

Usage examples:
    python tapas_psu_diag.py ports
    python tapas_psu_diag.py term    --port COM9            # interactive, keepalive running
    python tapas_psu_diag.py monitor --port COM9 --hz 10 --csv bringup_logs/run1.csv
    python tapas_psu_diag.py capture --port COM9 --decim 1 --step vref 6.0 --plot
    python tapas_psu_diag.py plot bringup_logs/cap_xxx.csv

Safety: this tool only sends what you type (term) or what the subcommand states.
`capture --step` changes a setpoint at the trigger instant: decide it deliberately.
"""

import argparse
import csv
import datetime as _dt
import os
import sys
import threading
import time

try:
    import serial
    import serial.tools.list_ports
except ImportError:  # pragma: no cover
    sys.exit("pyserial missing: python -m pip install pyserial")

BAUD = 115200
KEEPALIVE_S = 0.3
STREAM_FIELDS = ["ms", "state", "faults", "mode", "vin", "vout", "iout", "ip2", "iin",
                 "temp", "duty_pct", "isr_cycles_max"]
LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "bringup_logs")


def _stamp():
    return _dt.datetime.now().strftime("%Y%m%d_%H%M%S")


class Link:
    """Line-oriented serial link with an optional keepalive thread."""

    def __init__(self, port, baud=BAUD, keepalive=True):
        self.ser = serial.Serial(port, baud, timeout=0.05)
        self._lock = threading.Lock()
        self._rxbuf = b""
        self._stop = threading.Event()
        self._ka = None
        if keepalive:
            self._ka = threading.Thread(target=self._keepalive, daemon=True)
            self._ka.start()

    def _keepalive(self):
        while not self._stop.is_set():
            self.send("ka")
            time.sleep(KEEPALIVE_S)

    def send(self, line):
        with self._lock:
            self.ser.write((line.strip() + "\n").encode("ascii"))

    def readline(self, timeout=0.5):
        end = time.time() + timeout
        while True:
            nl = self._rxbuf.find(b"\n")
            if nl >= 0:
                line, self._rxbuf = self._rxbuf[:nl], self._rxbuf[nl + 1:]
                return line.decode("ascii", "replace").strip("\r")
            if time.time() > end:
                return None
            self._rxbuf += self.ser.read(256)

    def command(self, line, timeout=1.0):
        """Send a command, return the reply lines up to OK/ERR (skips T, stream lines)."""
        self.send(line)
        replies = []
        end = time.time() + timeout
        while time.time() < end:
            r = self.readline(0.1)
            if r is None or r.startswith("T,"):
                continue
            replies.append(r)
            if r == "OK" or r.startswith("ERR"):
                break
            if not line.startswith(("set", "arm", "dis", "en", "ol", "trip", "clr", "cal",
                                    "stream", "cap", "step", "echo")):
                break  # get/raw/params/ver/help answer with data lines only
        return replies

    def close(self):
        self._stop.set()
        time.sleep(0.05)
        self.ser.close()


# ---------------------------------------------------------------------------

def cmd_ports(_args):
    for p in serial.tools.list_ports.comports():
        print(f"{p.device:8s} {p.description}  [{p.hwid}]")
    print("note: the XDS100v2 aux ports (VID 0403:A6D0) are NOT the diagnostic UART")


def _open_csv(path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    f = open(path, "w", newline="")
    w = csv.writer(f)
    w.writerow(["host_time"] + STREAM_FIELDS)
    return f, w


def cmd_term(args):
    link = Link(args.port, keepalive=not args.no_keepalive)
    csvf = csvw = None
    if args.csv:
        csvf, csvw = _open_csv(args.csv)
    print(f"connected to {args.port}; keepalive {'off' if args.no_keepalive else 'on'}; "
          "type 'help', Ctrl+C to quit (sends 'dis' first)")
    stop = threading.Event()

    def reader():
        while not stop.is_set():
            r = link.readline(0.1)
            if r is None:
                continue
            if r.startswith("T,"):
                if csvw:
                    csvw.writerow([time.time()] + r.split(",")[1:])
                if args.quiet_stream:
                    continue
            print(r)

    t = threading.Thread(target=reader, daemon=True)
    t.start()
    try:
        while True:
            line = input()
            if line.strip():
                link.send(line)
    except (KeyboardInterrupt, EOFError):
        pass
    finally:
        link.send("dis")
        time.sleep(0.2)
        stop.set()
        link.close()
        if csvf:
            csvf.close()


def cmd_monitor(args):
    link = Link(args.port, keepalive=True)
    path = args.csv or os.path.join(LOG_DIR, f"monitor_{_stamp()}.csv")
    csvf, csvw = _open_csv(path)
    link.command(f"stream {args.hz}")
    print("  ".join(f"{h:>9s}" for h in STREAM_FIELDS))
    t_end = time.time() + args.seconds if args.seconds else None
    try:
        while t_end is None or time.time() < t_end:
            r = link.readline(0.5)
            if r and r.startswith("T,"):
                fields = r.split(",")[1:]
                csvw.writerow([time.time()] + fields)
                print("  ".join(f"{x:>9s}" for x in fields), end="\r")
    except KeyboardInterrupt:
        pass
    finally:
        link.command("stream 0")
        link.close()
        csvf.close()
        print(f"\nlog: {path}")


def _read_dump(link, timeout=30.0):
    link.send("dump")
    header = None
    rows = []
    end = time.time() + timeout
    while time.time() < end:
        r = link.readline(0.5)
        if r is None:
            continue
        if r.startswith("ERR"):
            raise RuntimeError(r)
        if r.startswith("CAP,"):
            header = r.split(",")
        elif r.startswith("C,"):
            rows.append([float(x) for x in r.split(",")[1:]])
        elif r == "END":
            return header, rows
    raise TimeoutError("dump did not finish")


def cmd_capture(args):
    link = Link(args.port, keepalive=True)
    try:
        print(link.command(f"cap {args.decim}"))
        if args.step:
            what, *val = args.step
            print(link.command("step " + " ".join([what] + val)))
        else:
            print(link.command("step trig"))
        # wait for the post-trigger samples
        for _ in range(100):
            time.sleep(0.05)
            header, rows = None, None
            try:
                header, rows = _read_dump(link, timeout=10.0)
                break
            except RuntimeError:
                continue
        if not rows:
            sys.exit("capture did not complete")
        n, dt_us, pre = int(header[1]), float(header[2]), int(header[3])
        path = args.out or os.path.join(LOG_DIR, f"cap_{_stamp()}.csv")
        os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
        with open(path, "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["t_us", "vout", "iout", "duty_pct", "vin"])
            for r in rows:
                idx = int(r[0])
                w.writerow([(idx - pre) * dt_us] + r[1:])
        print(f"{n} samples, {dt_us:.2f} us/sample -> {path}")
        if args.plot:
            plot_csv(path)
    finally:
        link.close()


def plot_csv(path):
    import matplotlib.pyplot as plt
    with open(path) as f:
        rd = csv.DictReader(f)
        data = {k: [] for k in rd.fieldnames}
        for row in rd:
            for k in rd.fieldnames:
                try:
                    data[k].append(float(row[k]))
                except ValueError:
                    data[k].append(float("nan"))
    if "t_us" in data:
        x, xl, chans = data["t_us"], "t [us]", ["vout", "iout", "duty_pct", "vin"]
    else:
        t0 = data["host_time"][0]
        x, xl, chans = [t - t0 for t in data["host_time"]], "t [s]", ["vout", "iout", "vin", "duty_pct", "temp"]
    fig, axs = plt.subplots(len(chans), 1, sharex=True, figsize=(10, 2.2 * len(chans)))
    for ax, ch in zip(axs, chans):
        ax.plot(x, data[ch], lw=1)
        ax.set_ylabel(ch)
        ax.grid(True, alpha=0.3)
    axs[-1].set_xlabel(xl)
    fig.suptitle(os.path.basename(path))
    fig.tight_layout()
    plt.show()


def cmd_plot(args):
    plot_csv(args.file)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    sub.add_parser("ports", help="list serial ports").set_defaults(fn=cmd_ports)

    p = sub.add_parser("term", help="interactive terminal with keepalive")
    p.add_argument("--port", required=True)
    p.add_argument("--csv", help="log stream lines (T,...) to this CSV")
    p.add_argument("--quiet-stream", action="store_true", help="do not print stream lines")
    p.add_argument("--no-keepalive", action="store_true")
    p.set_defaults(fn=cmd_term)

    p = sub.add_parser("monitor", help="stream telemetry to screen and CSV")
    p.add_argument("--port", required=True)
    p.add_argument("--hz", type=int, default=10)
    p.add_argument("--seconds", type=float, default=0)
    p.add_argument("--csv")
    p.set_defaults(fn=cmd_monitor)

    p = sub.add_parser("capture", help="arm the firmware capture buffer, trigger/step, dump")
    p.add_argument("--port", required=True)
    p.add_argument("--decim", type=int, default=1)
    p.add_argument("--step", nargs="+", metavar=("WHAT", "VALUE"),
                   help="vref <V> | ol <duty%%> | ilim <A>; omit for an immediate trigger")
    p.add_argument("--out")
    p.add_argument("--plot", action="store_true")
    p.set_defaults(fn=cmd_capture)

    p = sub.add_parser("plot", help="plot a monitor or capture CSV")
    p.add_argument("file")
    p.set_defaults(fn=cmd_plot)

    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
