#!/usr/bin/env python3
"""
Summarise CAN monitor logs captured by log_can_serial.py.

Reads a log file where each line starts with an ISO-8601 timestamp
followed by the Arduino output (`t=<micros>us | ID 0x....`), groups by
CAN identifier, and produces per-ID timing statistics. Optionally
routes IDs to their ECU names using the decoded DAT translator file.
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, Optional


FRAME_RE = re.compile(
    r"^(?P<host_ts>\S+)\s+t=(?P<micro>\d+)us\s+\|\s+ID 0x(?P<can_id>[0-9A-Fa-f]+)\s+\|"
)
TRANSLATOR_RE = re.compile(r"^ECU NAME:\s*(.+?),\s*ID:\s*0x([0-9A-Fa-f]+)")


@dataclass
class IdStats:
    can_id: int
    first_micro: Optional[int] = None
    last_micro: Optional[int] = None
    first_host: Optional[dt.datetime] = None
    last_host: Optional[dt.datetime] = None
    count: int = 0
    sum_period_us: int = 0
    min_period_us: Optional[int] = None
    max_period_us: Optional[int] = None
    _prev_micro: Optional[int] = field(default=None, repr=False)

    def add_sample(self, host_ts: dt.datetime, micro: int) -> None:
        if self.count == 0:
            self.first_micro = micro
            self.first_host = host_ts
        else:
            if self._prev_micro is not None:
                interval = micro - self._prev_micro
                if interval < 0:
                    # micros() rolled over; treat as unknown interval
                    interval = None
                if interval is not None:
                    self.sum_period_us += interval
                    if self.min_period_us is None or interval < self.min_period_us:
                        self.min_period_us = interval
                    if self.max_period_us is None or interval > self.max_period_us:
                        self.max_period_us = interval
        self._prev_micro = micro
        self.count += 1
        self.last_micro = micro
        self.last_host = host_ts

    def avg_period_ms(self) -> Optional[float]:
        if self.count <= 1 or self.sum_period_us == 0:
            return None
        denominator = self.count - 1
        if denominator <= 0:
            return None
        return (self.sum_period_us / denominator) / 1000.0

    def avg_freq_hz(self) -> Optional[float]:
        period_ms = self.avg_period_ms()
        if period_ms and period_ms > 0:
            return 1000.0 / period_ms
        return None

    def min_period_ms(self) -> Optional[float]:
        return None if self.min_period_us is None else self.min_period_us / 1000.0

    def max_period_ms(self) -> Optional[float]:
        return None if self.max_period_us is None else self.max_period_us / 1000.0

    def active_duration_s(self) -> Optional[float]:
        if self.first_micro is None or self.last_micro is None:
            return None
        delta = self.last_micro - self.first_micro
        if delta < 0:
            return None
        return delta / 1_000_000.0


def parse_args() -> argparse.Namespace:
    default_translator = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "DAT_TRANSLATOR",
        "DECODED",
        "w203_w209 CAN C ENGLISH.txt",
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "log_path", help="Path to the CAN monitor log (e.g. log_1.txt)."
    )
    parser.add_argument(
        "--translator",
        default=default_translator,
        help="Optional ECU mapping file (default: %(default)s).",
    )
    parser.add_argument(
        "--output",
        help="Summary output file (default: <log_path>_summary.txt).",
    )
    return parser.parse_args()


def load_translator(path: str) -> Dict[int, str]:
    mapping: Dict[int, str] = {}
    if not os.path.isfile(path):
        return mapping
    with open(path, "r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            match = TRANSLATOR_RE.match(line.strip())
            if match:
                name, id_hex = match.groups()
                mapping[int(id_hex, 16)] = name.strip()
    return mapping


def parse_log(path: str) -> Dict[int, IdStats]:
    stats: Dict[int, IdStats] = {}
    with open(path, "r", encoding="utf-8", errors="ignore") as handle:
        for raw_line in handle:
            line = raw_line.strip()
            if not line:
                continue
            match = FRAME_RE.match(line)
            if not match:
                continue
            host_ts = dt.datetime.fromisoformat(match.group("host_ts"))
            micro = int(match.group("micro"))
            can_id = int(match.group("can_id"), 16)
            entry = stats.setdefault(can_id, IdStats(can_id=can_id))
            entry.add_sample(host_ts, micro)
    return stats


def write_summary(
    stats: Dict[int, IdStats],
    translator: Dict[int, str],
    log_path: str,
    output_path: str,
) -> None:
    if not stats:
        raise SystemExit("No CAN frames found in the log.")
    first_entry = min(
        (entry for entry in stats.values() if entry.first_host),
        key=lambda e: e.first_host,
    )
    log_start = first_entry.first_host
    log_start_micro = first_entry.first_micro or 0
    total_frames = sum(entry.count for entry in stats.values())

    with open(output_path, "w", encoding="utf-8") as out:

        out.write(f"Log summary for {log_path}\n")
        out.write(f"Total frames: {total_frames}\n")
        out.write(f"Unique CAN IDs: {len(stats)}\n")
        out.write(f"Log start: {log_start.isoformat()}\n")
        out.write("\nPer-ID statistics (ordered by first appearance):\n")

        for entry in sorted(
            stats.values(), key=lambda e: (e.first_micro or 0, e.can_id)
        ):
            ecu_name = translator.get(entry.can_id, "UNKNOWN ECU")
            avg_period = entry.avg_period_ms()
            avg_freq = entry.avg_freq_hz()
            min_period = entry.min_period_ms()
            max_period = entry.max_period_ms()
            offset_s = (
                (entry.first_micro or 0) - log_start_micro
            ) / 1_000_000.0
            out.write(
                f"\nID 0x{entry.can_id:03X} | ECU: {ecu_name} | Frames: {entry.count}\n"
            )
            out.write(
                f"  First seen: {entry.first_host.isoformat()} "
                f"(+{offset_s:.3f}s from log start)\n"
            )
            if entry.last_host and entry.first_host:
                duration = entry.active_duration_s()
                out.write(
                    f"  Active duration: "
                    f"{duration:.3f}s\n" if duration is not None else ""
                )
            if avg_period is None:
                out.write("  Period/frequency: insufficient samples\n")
            else:
                out.write(
                    "  Period (ms): avg "
                    f"{avg_period:.3f}, min {min_period:.3f}, max {max_period:.3f}\n"
                )
                out.write(f"  Avg frequency: {avg_freq:.2f} Hz\n")


def main() -> None:
    args = parse_args()
    summary_path = args.output or f"{args.log_path}_summary.txt"
    translator = load_translator(args.translator)
    stats = parse_log(args.log_path)
    write_summary(stats, translator, args.log_path, summary_path)
    print(f"Wrote summary to {summary_path}")


if __name__ == "__main__":
    main()
