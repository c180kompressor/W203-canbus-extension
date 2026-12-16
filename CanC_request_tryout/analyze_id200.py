#!/usr/bin/env python3

import collections
import re

LOG_PATH = "log_1.txt"
TARGET_ID = 0x200

FRAME_RE = re.compile(
    r"^(?P<host_ts>\S+)\s+t=(?P<micro>\d+)us\s+\|\s+ID 0x(?P<can_id>[0-9A-Fa-f]+)\s+\|\s+DLC\s+(?P<dlc>\d+)\s+\|\s+DATA\s+(?P<data>.*)$"
)


def main() -> None:
    samples = []
    with open(LOG_PATH, "r", encoding="utf-8", errors="ignore") as handle:
        for raw in handle:
            line = raw.strip()
            match = FRAME_RE.match(line)
            if not match:
                continue
            can_id = int(match.group("can_id"), 16)
            if can_id != TARGET_ID:
                continue
            data_bytes = tuple(int(b, 16) for b in match.group("data").split())
            samples.append(
                (match.group("host_ts"), int(match.group("micro")), data_bytes)
            )

    print(f"Found {len(samples)} frames for ID 0x{TARGET_ID:03X}")
    if not samples:
        return

    first_ts = samples[0][0]
    last_ts = samples[-1][0]
    last_offset_ms = (samples[-1][1] - samples[0][1]) / 1000.0
    print(f"First host timestamp: {first_ts}")
    print(f"Last host timestamp: {last_ts} (+{last_offset_ms:.3f} ms)")

    if len(samples) > 1:
        intervals_us = [
            samples[i][1] - samples[i - 1][1] for i in range(1, len(samples))
        ]
        valid_intervals = [iv for iv in intervals_us if iv >= 0]
        if valid_intervals:
            avg_ms = sum(valid_intervals) / (len(valid_intervals) * 1000.0)
            min_ms = min(valid_intervals) / 1000.0
            max_ms = max(valid_intervals) / 1000.0
            print(
                f"Inter-arrival (ms): avg {avg_ms:.3f}, min {min_ms:.3f}, max {max_ms:.3f}"
            )

    payload_counts = collections.Counter(sample[2] for sample in samples)
    print("Top payloads:")
    for payload, count in payload_counts.most_common(20):
        data_str = " ".join(f"{b:02X}" for b in payload)
        print(f"  {count:3d}x {data_str}")


if __name__ == "__main__":
    main()
