#!/usr/bin/env python3
"""Correlate a guided W203 CAN B capture with its page/button labels."""

from __future__ import annotations

import argparse
import bisect
import csv
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional


FRAME_RE = re.compile(
    r"^(?P<host_ts>\S+)\s+t=(?P<micro>\d+)us\s+\|\s+"
    r"ID 0x(?P<can_id>[0-9A-Fa-f]+)\s+\|\s+DLC (?P<dlc>\d+)\s+\|\s+"
    r"DATA\s*(?P<data>[0-9A-Fa-f ]*)$"
)

EXPECTED_BUTTON_VALUES = {
    "scroll_up": 0x01,
    "scroll_down": 0x02,
    "page_forward": 0x04,
    "page_backward": 0x08,
    "volume_up": 0x10,
    "volume_down": 0x20,
    "phone_answer": 0x40,
    "phone_end": 0x80,
}

BUTTON_LABEL_ALIASES = {
    "page_next": "page_forward",
    "page_previous": "page_backward",
}

KNOWN_PAGE_MESSAGES = {
    (0x03, 0xC4): "audio_enter",
    (0x03, 0xC3): "audio_leave",
    (0x05, 0xC2): "telephone_enter",
    (0x05, 0xC1): "telephone_leave",
}


@dataclass(frozen=True)
class Frame:
    timestamp: datetime
    micros: int
    can_id: int
    data: tuple[int, ...]


@dataclass
class Event:
    event_id: int
    kind: str
    label: str
    page: str
    trial: int
    started_at: datetime
    ended_at: datetime
    instruction: str
    metadata: dict[str, Any]


class FrameIndex:
    def __init__(self, frames: list[Frame]) -> None:
        self.frames = sorted(frames, key=lambda frame: frame.timestamp)
        self.timestamps = [frame.timestamp for frame in self.frames]

    def during(self, event: Event) -> list[Frame]:
        start = bisect.bisect_left(self.timestamps, event.started_at)
        end = bisect.bisect_right(self.timestamps, event.ended_at)
        return self.frames[start:end]


def parse_timestamp(value: str) -> datetime:
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    return datetime.fromisoformat(value)


def load_frames(path: Path) -> list[Frame]:
    frames: list[Frame] = []
    with path.open("r", encoding="utf-8", errors="replace") as handle:
        for raw_line in handle:
            match = FRAME_RE.fullmatch(raw_line.strip())
            if not match:
                continue
            dlc = int(match.group("dlc"))
            data = tuple(int(value, 16) for value in match.group("data").split())
            if len(data) != dlc:
                continue
            frames.append(
                Frame(
                    timestamp=parse_timestamp(match.group("host_ts")),
                    micros=int(match.group("micro")),
                    can_id=int(match.group("can_id"), 16),
                    data=data,
                )
            )
    return frames


def load_events(path: Path) -> list[Event]:
    events: list[Event] = []
    with path.open("r", encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            if not row.get("started_at") or not row.get("ended_at"):
                continue
            events.append(
                Event(
                    event_id=int(row["event_id"]),
                    kind=row["kind"],
                    label=row["label"],
                    page=row["page"],
                    trial=int(row["trial"]),
                    started_at=parse_timestamp(row["started_at"]),
                    ended_at=parse_timestamp(row["ended_at"]),
                    instruction=row["instruction"],
                    metadata=json.loads(row.get("metadata") or "{}"),
                )
            )
    return events


def frame_features(frames: Iterable[Frame]) -> set[tuple[int, int, int]]:
    return {
        (frame.can_id, byte_index, value)
        for frame in frames
        for byte_index, value in enumerate(frame.data)
    }


def rank_features(
    grouped_events: dict[str, list[Event]],
    index: FrameIndex,
    control_events: list[Event],
    limit_per_label: int = 8,
) -> dict[str, list[dict[str, Any]]]:
    event_features = {
        event.event_id: frame_features(index.during(event))
        for events in grouped_events.values()
        for event in events
    }
    control_features = [frame_features(index.during(event)) for event in control_events]
    ranked: dict[str, list[dict[str, Any]]] = {}

    for label, label_events in grouped_events.items():
        label_coverage: Counter[tuple[int, int, int]] = Counter()
        other_coverage: Counter[tuple[int, int, int]] = Counter()
        for event in label_events:
            label_coverage.update(event_features[event.event_id])
        other_events = [
            event
            for other_label, events in grouped_events.items()
            if other_label != label
            for event in events
        ]
        for event in other_events:
            other_coverage.update(event_features[event.event_id])

        candidates: list[dict[str, Any]] = []
        for (can_id, byte_index, value), count in label_coverage.items():
            coverage = count / len(label_events)
            if coverage < 0.66:
                continue
            other_rate = (
                other_coverage[(can_id, byte_index, value)] / len(other_events)
                if other_events
                else 0.0
            )
            control_rate = (
                sum(
                    (can_id, byte_index, value) in features
                    for features in control_features
                )
                / len(control_features)
                if control_features
                else 0.0
            )
            score = (4.0 * coverage) - (2.0 * other_rate) - (1.5 * control_rate)
            candidates.append(
                {
                    "can_id": can_id,
                    "byte_index": byte_index,
                    "value": value,
                    "trial_coverage": count,
                    "trial_count": len(label_events),
                    "other_event_rate": round(other_rate, 3),
                    "control_rate": round(control_rate, 3),
                    "score": round(score, 3),
                }
            )
        candidates.sort(
            key=lambda item: (
                -item["score"],
                -item["trial_coverage"],
                item["can_id"],
                item["byte_index"],
                item["value"],
            )
        )
        ranked[label] = candidates[:limit_per_label]
    return ranked


def canonical_button_label(label: str) -> str:
    return BUTTON_LABEL_ALIASES.get(label, label)


def button_hypothesis(
    events: list[Event], index: FrameIndex, page: Optional[str] = None
) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for label, expected in EXPECTED_BUTTON_VALUES.items():
        trials = [
            event
            for event in events
            if event.kind == "button_press"
            and canonical_button_label(event.label) == label
            and (page is None or event.page == page)
        ]
        observed_trials = 0
        observed_values: Counter[int] = Counter()
        release_trials = 0
        for event in trials:
            values = [
                frame.data[0]
                for frame in index.during(event)
                if frame.can_id == 0x1A8 and frame.data
            ]
            observed_values.update(value for value in values if value != 0)
            observed_trials += expected in values
            release_trials += 0 in values
        result[label] = {
            "expected_value": expected,
            "matching_trials": observed_trials,
            "trial_count": len(trials),
            "release_seen_trials": release_trials,
            "observed_nonzero_values": {
                f"0x{value:02X}": count for value, count in observed_values.most_common()
            },
            "verified": bool(trials) and observed_trials == len(trials),
        }
    return result


def scroll_hypothesis_by_page(
    events: list[Event], index: FrameIndex
) -> dict[str, dict[str, Any]]:
    pages = sorted(
        {
            event.page
            for event in events
            if event.kind == "button_press"
            and canonical_button_label(event.label) in {"scroll_up", "scroll_down"}
        }
    )
    result: dict[str, dict[str, Any]] = {}
    for page in pages:
        findings = button_hypothesis(events, index, page=page)
        result[page] = {
            label: findings[label] for label in ("scroll_up", "scroll_down")
        }
    return result


def stable_page_candidates(
    events: list[Event],
    index: FrameIndex,
    dominance: float = 0.9,
    max_other_rate: float = 0.2,
) -> dict[str, list[dict[str, Any]]]:
    page_events = [event for event in events if event.kind == "page_baseline"]
    dominant: dict[int, dict[tuple[int, int, int], float]] = {}
    for event in page_events:
        counters: dict[tuple[int, int], Counter[int]] = defaultdict(Counter)
        for frame in index.during(event):
            for byte_index, value in enumerate(frame.data):
                counters[(frame.can_id, byte_index)][value] += 1
        event_values: dict[tuple[int, int, int], float] = {}
        for (can_id, byte_index), values in counters.items():
            total = sum(values.values())
            value, count = values.most_common(1)[0]
            fraction = count / total
            if total >= 3 and fraction >= dominance:
                event_values[(can_id, byte_index, value)] = fraction
        dominant[event.event_id] = event_values

    grouped = group_events(page_events, "page_baseline")
    result: dict[str, list[dict[str, Any]]] = {}
    for page, trials in grouped.items():
        if len(trials) < 2:
            result[page] = []
            continue
        common = set(dominant[trials[0].event_id])
        for event in trials[1:]:
            common.intersection_update(dominant[event.event_id])
        other_events = [event for event in page_events if event.label != page]
        candidates: list[dict[str, Any]] = []
        for can_id, byte_index, value in common:
            other_matches = sum(
                (can_id, byte_index, value) in dominant[event.event_id]
                for event in other_events
            )
            other_rate = other_matches / len(other_events) if other_events else 0.0
            if other_rate > max_other_rate:
                continue
            candidates.append(
                {
                    "can_id": can_id,
                    "byte_index": byte_index,
                    "value": value,
                    "trial_count": len(trials),
                    "minimum_dominance": round(
                        min(
                            dominant[event.event_id][(can_id, byte_index, value)]
                            for event in trials
                        ),
                        3,
                    ),
                    "other_page_rate": round(other_rate, 3),
                }
            )
        candidates.sort(
            key=lambda item: (
                item["other_page_rate"],
                -item["minimum_dominance"],
                item["can_id"],
                item["byte_index"],
            )
        )
        result[page] = candidates[:8]
    return result


def page_detection_summary(
    findings: list[dict[str, Any]], events: list[Event]
) -> dict[str, Any]:
    first_cycle = [
        event
        for event in events
        if event.kind == "page_transition" and event.trial == 1
    ]
    page_cycle = [
        str(event.metadata.get("from_page"))
        for event in first_cycle
        if event.metadata.get("from_page")
    ]
    if first_cycle and first_cycle[-1].metadata.get("to_page"):
        page_cycle.append(str(first_cycle[-1].metadata["to_page"]))

    def correlated(message: str, destinations: set[str]) -> int:
        return sum(
            finding["message"] == message
            and finding.get("to_page") in destinations
            for finding in findings
        )

    def correlated_leave(message: str, sources: set[str]) -> int:
        return sum(
            finding["message"] == message
            and finding.get("from_page") in sources
            for finding in findings
        )

    audio_enters = correlated("audio_enter", {"audio"})
    audio_leaves = correlated_leave("audio_leave", {"audio"})
    phone_enters = correlated("telephone_enter", {"phone", "telephone"})
    phone_leaves = correlated_leave("telephone_leave", {"phone", "telephone"})
    return {
        "exact_page_verified": False,
        "audio_page_verified": audio_enters >= 2 and audio_leaves >= 2,
        "telephone_page_verified": phone_enters >= 2 and phone_leaves >= 2,
        "audio_enter_observations": audio_enters,
        "audio_leave_observations": audio_leaves,
        "telephone_enter_observations": phone_enters,
        "telephone_leave_observations": phone_leaves,
        "known_packet_0x27_observations": len(findings),
        "observed_forward_page_cycle": page_cycle,
        "relative_button_tracking_possible": bool(page_cycle),
        "conclusion": (
            "No verified absolute page signal was observed. Page-forward/backward "
            "events can update a relative state machine only after software is given "
            "a known starting page."
        ),
    }


def decode_page_frame(frame: Frame) -> Optional[str]:
    if (
        frame.can_id == 0x1D0
        and len(frame.data) >= 7
        and frame.data[0] == 0x06
        and frame.data[2] == 0x27
    ):
        return KNOWN_PAGE_MESSAGES.get((frame.data[1], frame.data[6]))
    return None


def containing_transition(frame: Frame, transitions: list[Event]) -> Optional[Event]:
    return next(
        (
            event
            for event in transitions
            if event.started_at <= frame.timestamp <= event.ended_at
        ),
        None,
    )


def page_message_findings(
    frames: list[Frame], events: list[Event]
) -> list[dict[str, Any]]:
    transitions = [event for event in events if event.kind == "page_transition"]
    findings: list[dict[str, Any]] = []
    for frame in frames:
        decoded = decode_page_frame(frame)
        if decoded is None:
            continue
        event = containing_transition(frame, transitions)
        findings.append(
            {
                "timestamp": frame.timestamp.isoformat(),
                "message": decoded,
                "data": " ".join(f"{value:02X}" for value in frame.data),
                "event_id": event.event_id if event else None,
                "from_page": event.metadata.get("from_page") if event else None,
                "to_page": event.metadata.get("to_page") if event else None,
            }
        )
    return findings


def group_events(
    events: Iterable[Event], kind: str, label_from_metadata: Optional[str] = None
) -> dict[str, list[Event]]:
    grouped: dict[str, list[Event]] = defaultdict(list)
    for event in events:
        if event.kind != kind:
            continue
        label = (
            str(event.metadata.get(label_from_metadata, "unknown"))
            if label_from_metadata
            else event.label
        )
        grouped[label].append(event)
    return dict(grouped)


def analyze(session_dir: Path) -> dict[str, Any]:
    log_path = session_dir / "capture.log"
    events_path = session_dir / "events.csv"
    if not log_path.is_file() or not events_path.is_file():
        raise SystemExit(f"{session_dir} must contain capture.log and events.csv")

    frames = load_frames(log_path)
    events = load_events(events_path)
    if not frames:
        raise SystemExit(f"No valid CAN frames found in {log_path}")
    if not events:
        raise SystemExit(f"No completed labeled events found in {events_path}")

    index = FrameIndex(frames)
    button_groups: dict[str, list[Event]] = defaultdict(list)
    for event in events:
        if event.kind == "button_press":
            button_groups[canonical_button_label(event.label)].append(event)
    page_transition_groups = group_events(events, "page_transition", "to_page")
    baselines = [event for event in events if event.kind == "page_baseline"]
    page_findings = page_message_findings(frames, events)

    report = {
        "session_directory": str(session_dir),
        "frame_count": len(frames),
        "unique_can_ids": len({frame.can_id for frame in frames}),
        "event_count": len(events),
        "capture_start": frames[0].timestamp.isoformat(),
        "capture_end": frames[-1].timestamp.isoformat(),
        "button_mapping_0x1a8_byte_0": button_hypothesis(events, index),
        "scroll_mapping_by_page": scroll_hypothesis_by_page(events, index),
        "button_candidates": rank_features(dict(button_groups), index, baselines),
        "known_0x1d0_page_messages": page_findings,
        "page_detection": page_detection_summary(page_findings, events),
        "experimental_page_transition_candidates": rank_features(
            page_transition_groups, index, baselines, limit_per_label=6
        ),
        "stable_page_state_candidates": stable_page_candidates(events, index),
    }
    return report


def candidate_text(candidate: dict[str, Any]) -> str:
    return (
        f"`0x{candidate['can_id']:03X}` | {candidate['byte_index']} | "
        f"`0x{candidate['value']:02X}` | "
        f"{candidate['trial_coverage']}/{candidate['trial_count']} | "
        f"{candidate['score']:.3f}"
    )


def write_markdown(report: dict[str, Any], path: Path) -> None:
    lines = [
        "# W203 Guided CAN B Analysis",
        "",
        "## Capture",
        "",
        f"- Frames: {report['frame_count']}",
        f"- Unique CAN IDs: {report['unique_can_ids']}",
        f"- Labeled events: {report['event_count']}",
        f"- Start: {report['capture_start']}",
        f"- End: {report['capture_end']}",
        "",
        "## Steering-wheel buttons",
        "",
        "Primary mapping: MRM_A2, CAN ID `0x1A8`, zero-based byte index `0`; "
        "`0x00` is release.",
        "",
        "| Button | Expected | Matching trials | Release seen | Result |",
        "|---|---:|---:|---:|---|",
    ]
    for label, finding in report["button_mapping_0x1a8_byte_0"].items():
        result = "verified" if finding["verified"] else "not fully verified"
        lines.append(
            f"| {label} | `0x{finding['expected_value']:02X}` | "
            f"{finding['matching_trials']}/{finding['trial_count']} | "
            f"{finding['release_seen_trials']}/{finding['trial_count']} | {result} |"
        )

    if report["scroll_mapping_by_page"]:
        lines.extend(
            [
                "",
                "### Scroll controls by page",
                "",
                "| IC page | Button | Expected | Matching trials | Result |",
                "|---|---|---:|---:|---|",
            ]
        )
        for page, page_findings in report["scroll_mapping_by_page"].items():
            for label, finding in page_findings.items():
                result = "verified" if finding["verified"] else "not fully verified"
                lines.append(
                    f"| {page} | {label} | `0x{finding['expected_value']:02X}` | "
                    f"{finding['matching_trials']}/{finding['trial_count']} | {result} |"
                )

    lines.extend(
        [
            "",
            "### Data-driven button candidates",
            "",
            "| Label | CAN ID | Byte | Value | Trial coverage | Score |",
            "|---|---:|---:|---:|---:|---:|",
        ]
    )
    for label, candidates in report["button_candidates"].items():
        for candidate in candidates[:3]:
            lines.append(f"| {label} | {candidate_text(candidate)} |")
    if not report["button_candidates"]:
        lines.append("| No completed button events | | | | | |")

    lines.extend(
        [
            "",
            "## Instrument-cluster pages",
            "",
            f"**Conclusion:** {report['page_detection']['conclusion']}",
            "",
            "| Requirement | Verified | Evidence |",
            "|---|---|---|",
            f"| Exact current page | "
            f"{'yes' if report['page_detection']['exact_page_verified'] else 'no'} | "
            "No absolute page field has been established |",
            f"| Audio page | "
            f"{'yes' if report['page_detection']['audio_page_verified'] else 'no'} | "
            f"{report['page_detection']['audio_enter_observations']} enter / "
            f"{report['page_detection']['audio_leave_observations']} leave events |",
            f"| Telephone page | "
            f"{'yes' if report['page_detection']['telephone_page_verified'] else 'no'} | "
            f"{report['page_detection']['telephone_enter_observations']} enter / "
            f"{report['page_detection']['telephone_leave_observations']} leave events |",
            "",
            "Observed page-forward cycle: `"
            + " -> ".join(report["page_detection"]["observed_forward_page_cycle"])
            + "`",
            "",
            "### Known `0x1D0` page events",
            "",
            "| Timestamp | Decoded event | Labeled transition | CAN data |",
            "|---|---|---|---|",
        ]
    )
    for finding in report["known_0x1d0_page_messages"]:
        transition = (
            f"{finding['from_page']} -> {finding['to_page']}"
            if finding["event_id"] is not None
            else "outside labeled transition"
        )
        lines.append(
            f"| {finding['timestamp']} | {finding['message']} | {transition} | "
            f"`{finding['data']}` |"
        )
    if not report["known_0x1d0_page_messages"]:
        lines.append("| - | No known packet-`0x27` patterns observed | - | - |")

    lines.extend(
        [
            "",
            "### Conservative stable-state candidates",
            "",
            "A row requires the same value to dominate at least 90% of frames on every",
            "visit to that page and rarely dominate other pages. Rows remain provisional;",
            "an empty page means no reproducible candidate passed this filter.",
            "",
            "| Page | CAN ID | Byte | Value | Visits | Minimum dominance | Other-page rate |",
            "|---|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for label, candidates in report["stable_page_state_candidates"].items():
        if not candidates:
            lines.append(f"| {label} | - | - | - | - | - | none |")
        for candidate in candidates[:3]:
            lines.append(
                f"| {label} | `0x{candidate['can_id']:03X}` | "
                f"{candidate['byte_index']} | `0x{candidate['value']:02X}` | "
                f"{candidate['trial_count']} | {candidate['minimum_dominance']:.3f} | "
                f"{candidate['other_page_rate']:.3f} |"
            )
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("session_dir", type=Path, help="Directory created by guided_can_capture.py")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    report = analyze(args.session_dir)
    json_path = args.session_dir / "analysis.json"
    markdown_path = args.session_dir / "analysis.md"
    json_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    write_markdown(report, markdown_path)
    print(f"Wrote {markdown_path}")
    print(f"Wrote {json_path}")


if __name__ == "__main__":
    main()
