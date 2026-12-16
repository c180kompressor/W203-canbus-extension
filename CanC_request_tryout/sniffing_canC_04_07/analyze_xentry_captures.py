#!/usr/bin/env python3
from __future__ import annotations

import collections
import csv
import re
from dataclasses import dataclass
from pathlib import Path


ROOT = Path(__file__).resolve().parent

BASELINE_FILES = [
    "canC_test.txt",
    "canC_log_no_xentry.txt",
]

TARGET_FILES = [
    "canC_ecu_control_init_comm_xentry.txt",
    "canC_ecu_fault_codes_xentry.txt",
    "canC_ecu_live_data_xentry.txt",
    "canC_ecu_control_unit_adaptations_xentry.txt",
    "canC_ecu_initi_xentry.txt",
    "canC_clutch_check.txt",
]

FRAME_RE = re.compile(
    r"^(?P<host_ts>\S+)\s+t=(?P<micro>\d+)us\s+\|\s+ID 0x(?P<can_id>[0-9A-Fa-f]+)\s+\|"
    r"\s+DLC\s+(?P<dlc>\d+)\s+\|\s+DATA\s+(?P<data>[0-9A-Fa-f ]*)$"
)


@dataclass(frozen=True)
class Frame:
    host_ts: str
    micro: int
    rel_s: float
    can_id: int
    dlc: int
    data: tuple[int, ...]


def parse_log(path: Path) -> list[Frame]:
    raw = []
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        match = FRAME_RE.match(line.strip())
        if not match:
            continue
        data = tuple(int(x, 16) for x in match.group("data").split())
        raw.append(
            (
                match.group("host_ts"),
                int(match.group("micro")),
                int(match.group("can_id"), 16),
                int(match.group("dlc")),
                data,
            )
        )
    if not raw:
        return []

    # The Arduino micros counter can reset when the logger restarts. Segment-aware
    # monotonic time keeps later burst analysis meaningful.
    frames: list[Frame] = []
    offset = 0
    first = raw[0][1]
    prev = raw[0][1]
    for host_ts, micro, can_id, dlc, data in raw:
        if micro + 1_000_000 < prev:
            offset += prev - first + 1_000_000
            first = micro
        rel_s = (offset + micro - first) / 1_000_000.0
        frames.append(Frame(host_ts, micro, rel_s, can_id, dlc, data))
        prev = micro
    return frames


def diagnostic_score(data: tuple[int, ...]) -> list[str]:
    tags: list[str] = []
    if len(data) >= 2:
        if data[0] in range(1, 8) and data[1] in {
            0x01,
            0x02,
            0x03,
            0x04,
            0x05,
            0x06,
            0x07,
            0x08,
            0x09,
            0x10,
            0x11,
            0x14,
            0x18,
            0x19,
            0x1A,
            0x21,
            0x22,
            0x27,
            0x2E,
            0x31,
            0x3E,
            0x81,
            0x82,
            0x85,
        }:
            tags.append(f"single_frame_service_{data[1]:02X}")
        if data[0] in range(1, 8) and data[1] in {0x41, 0x49, 0x61, 0x62, 0x67, 0x68, 0x7F}:
            tags.append(f"single_frame_response_{data[1]:02X}")
        if data[0] & 0xF0 == 0x10:
            tags.append("first_frame")
        if data[0] & 0xF0 == 0x20:
            tags.append("consecutive_frame")
        if data[0] & 0xF0 == 0x30:
            tags.append("flow_control")
    return tags


def second_bursts(frames: list[Frame]) -> list[tuple[int, int, int]]:
    counts: dict[tuple[int, int], int] = collections.Counter()
    for frame in frames:
        counts[(int(frame.rel_s), frame.can_id)] += 1
    return sorted(((sec, can_id, count) for (sec, can_id), count in counts.items()), key=lambda x: (-x[2], x[0], x[1]))[:20]


def main() -> None:
    all_files = BASELINE_FILES + TARGET_FILES
    parsed = {name: parse_log(ROOT / name) for name in all_files if (ROOT / name).exists()}
    baseline_frames = [frame for name in BASELINE_FILES for frame in parsed.get(name, [])]
    baseline_ids = {frame.can_id for frame in baseline_frames}
    baseline_payloads: dict[int, set[tuple[int, ...]]] = collections.defaultdict(set)
    for frame in baseline_frames:
        baseline_payloads[frame.can_id].add(frame.data)

    with (ROOT / "xentry_can_capture_summary.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(
            [
                "file",
                "frames",
                "duration_s",
                "unique_ids",
                "new_ids_vs_baseline",
                "new_payload_frames_vs_baseline",
                "diagnostic_like_frames",
            ]
        )
        for name in all_files:
            frames = parsed.get(name, [])
            ids = {frame.can_id for frame in frames}
            new_payload_count = sum(1 for frame in frames if frame.data not in baseline_payloads[frame.can_id])
            diag_count = sum(1 for frame in frames if diagnostic_score(frame.data))
            writer.writerow(
                [
                    name,
                    len(frames),
                    f"{frames[-1].rel_s:.3f}" if frames else "0",
                    len(ids),
                    " ".join(f"0x{x:X}" for x in sorted(ids - baseline_ids)),
                    new_payload_count,
                    diag_count,
                ]
            )

    with (ROOT / "xentry_can_capture_findings.txt").open("w", encoding="utf-8") as out:
        out.write("Xentry CAN capture comparison\n")
        out.write("============================\n\n")
        out.write("Baselines: " + ", ".join(BASELINE_FILES) + "\n")
        out.write("Baseline IDs: " + " ".join(f"0x{x:X}" for x in sorted(baseline_ids)) + "\n\n")

        for name in all_files:
            frames = parsed.get(name, [])
            if not frames:
                continue
            ids = {frame.can_id for frame in frames}
            out.write(f"{name}\n")
            out.write("-" * len(name) + "\n")
            out.write(f"frames={len(frames)} duration_s={frames[-1].rel_s:.3f} unique_ids={len(ids)}\n")
            new_ids = sorted(ids - baseline_ids)
            out.write("new_ids_vs_baseline=" + (" ".join(f"0x{x:X}" for x in new_ids) or "none") + "\n")

            id_counts = collections.Counter(frame.can_id for frame in frames)
            out.write("top_ids=" + ", ".join(f"0x{k:X}:{v}" for k, v in id_counts.most_common(12)) + "\n")

            new_payload_by_id: dict[int, collections.Counter[tuple[int, ...]]] = collections.defaultdict(collections.Counter)
            diag_by_id: dict[int, collections.Counter[tuple[int, ...]]] = collections.defaultdict(collections.Counter)
            for frame in frames:
                if frame.data not in baseline_payloads[frame.can_id]:
                    new_payload_by_id[frame.can_id][frame.data] += 1
                if diagnostic_score(frame.data):
                    diag_by_id[frame.can_id][frame.data] += 1

            out.write("new_payloads_vs_baseline:\n")
            for can_id in sorted(new_payload_by_id):
                counter = new_payload_by_id[can_id]
                total = sum(counter.values())
                out.write(f"  0x{can_id:X}: {total} frames, {len(counter)} unique\n")
                for data, count in counter.most_common(5):
                    out.write(f"    {count}x {' '.join(f'{x:02X}' for x in data)}\n")
            if not new_payload_by_id:
                out.write("  none\n")

            out.write("diagnostic_like_payloads:\n")
            for can_id in sorted(diag_by_id):
                counter = diag_by_id[can_id]
                total = sum(counter.values())
                out.write(f"  0x{can_id:X}: {total} frames, {len(counter)} unique\n")
                for data, count in counter.most_common(8):
                    tags = ",".join(diagnostic_score(data))
                    out.write(f"    {count}x {' '.join(f'{x:02X}' for x in data)} [{tags}]\n")
            if not diag_by_id:
                out.write("  none\n")

            out.write("largest_one_second_id_bursts:\n")
            for sec, can_id, count in second_bursts(frames)[:10]:
                out.write(f"  t={sec}s id=0x{can_id:X} count={count}\n")
            out.write("\n")

    diagnostic_services = {
        0x01: "obd_current",
        0x02: "freeze_frame",
        0x03: "dtc",
        0x04: "clear_info",
        0x07: "pending_dtc",
        0x09: "vehicle_info",
        0x10: "session",
        0x11: "reset",
        0x14: "clear_dtcs_kwp",
        0x18: "dtc_kwp",
        0x19: "dtc_uds",
        0x1A: "read_id_kwp",
        0x21: "local_id",
        0x22: "read_data",
        0x27: "security",
        0x2E: "write_data",
        0x31: "routine",
        0x3E: "tester_present",
        0x81: "start_comm",
    }
    selected_pairs = {
        (0x01, 0x0B),
        (0x41, 0x0B),
        (0x01, 0x0C),
        (0x41, 0x0C),
        (0x01, 0x05),
        (0x41, 0x05),
        (0x01, 0x0D),
        (0x41, 0x0D),
        (0x22, 0xF1),
        (0x62, 0xF1),
        (0x2E, 0xF1),
        (0x6E, 0xF1),
    }

    with (ROOT / "xentry_strict_diagnostic_scan.txt").open("w", encoding="utf-8") as out:
        out.write("Strict diagnostic/new payload scan\n")
        out.write("==================================\n\n")
        for name in all_files:
            frames = parsed.get(name, [])
            ids = sorted({frame.can_id for frame in frames})
            ids_7xx = [can_id for can_id in ids if 0x700 <= can_id <= 0x7FF]
            ids_ge_600 = [can_id for can_id in ids if can_id >= 0x600]
            service_like = collections.Counter()
            new_service_like = collections.Counter()
            selected_pair_hits = collections.Counter()

            for frame in frames:
                data = frame.data
                if len(data) >= 2 and data[0] in range(1, 8) and data[1] in diagnostic_services:
                    service_like[(frame.can_id, data)] += 1
                    if data not in baseline_payloads[frame.can_id]:
                        new_service_like[(frame.can_id, data)] += 1
                for i in range(len(data) - 1):
                    if (data[i], data[i + 1]) in selected_pairs:
                        selected_pair_hits[(frame.can_id, data)] += 1
                        break

            out.write(f"{name}\n")
            out.write("-" * len(name) + "\n")
            out.write(
                f"frames={len(frames)} ids={len(ids)} "
                f"max_id=0x{max(ids):X} ids_0x700_0x7ff={len(ids_7xx)} ids_ge_0x600={len(ids_ge_600)}\n"
                if ids
                else "frames=0 ids=0\n"
            )
            if ids_7xx:
                out.write("ids_0x700_0x7ff=" + " ".join(f"0x{x:X}" for x in ids_7xx) + "\n")
            if ids_ge_600:
                out.write("ids_ge_0x600=" + " ".join(f"0x{x:X}" for x in ids_ge_600) + "\n")
            out.write(f"service_like_unique={len(service_like)} new_service_like_unique={len(new_service_like)}\n")
            for (can_id, data), count in new_service_like.most_common(20):
                service = diagnostic_services.get(data[1], "unknown")
                out.write(f"  NEW {count}x ID 0x{can_id:X} DATA {' '.join(f'{x:02X}' for x in data)} service={service}\n")
            out.write(f"selected_obd_uds_pair_hits={sum(selected_pair_hits.values())} unique={len(selected_pair_hits)}\n")
            for (can_id, data), count in selected_pair_hits.most_common(10):
                out.write(f"  HIT {count}x ID 0x{can_id:X} DATA {' '.join(f'{x:02X}' for x in data)}\n")
            out.write("\n")


if __name__ == "__main__":
    main()
