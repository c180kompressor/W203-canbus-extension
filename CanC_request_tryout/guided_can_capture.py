#!/usr/bin/env python3
"""Run a labeled, receive-only W203 CAN B steering-wheel/IC-page capture."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

try:
    import serial  # type: ignore
except ImportError:
    serial = None


COMPACT_FRAME_RE = re.compile(
    r"^F,(?P<micro>\d+),(?P<can_id>[0-9A-Fa-f]+),(?P<dlc>\d+),"
    r"(?P<data>[0-9A-Fa-f]*)$"
)
LEGACY_FRAME_RE = re.compile(
    r"^t=(?P<micro>\d+)us\s+\|\s+ID 0x(?P<can_id>[0-9A-Fa-f]+)\s+"
    r"\|\s+DLC (?P<dlc>\d+)\s+\|\s+DATA\s*(?P<data>[0-9A-Fa-f ]*)$"
)

BUTTONS = (
    ("scroll_up", "scroll UP"),
    ("scroll_down", "scroll DOWN"),
    ("page_forward", "page FORWARD"),
    ("page_backward", "page BACKWARD"),
    ("volume_up", "volume +"),
    ("volume_down", "volume -"),
    ("phone_answer", "telephone answer"),
    ("phone_end", "telephone end / decline"),
)


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="milliseconds")


def slug(value: str) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "_", value.strip().lower()).strip("_")
    return cleaned or "unnamed"


def canonical_frame(raw: str) -> Optional[str]:
    """Convert compact or prior monitor output to the repository's legacy format."""
    match = COMPACT_FRAME_RE.fullmatch(raw.strip())
    compact = match is not None
    if match is None:
        match = LEGACY_FRAME_RE.fullmatch(raw.strip())
    if match is None:
        return None

    dlc = int(match.group("dlc"))
    raw_data = match.group("data").replace(" ", "")
    if len(raw_data) != dlc * 2:
        return None
    data = " ".join(raw_data[index : index + 2].upper() for index in range(0, len(raw_data), 2))
    can_id = int(match.group("can_id"), 16)
    micro = int(match.group("micro"))
    if not compact:
        data = " ".join(match.group("data").upper().split())
    return f"t={micro}us | ID 0x{can_id:X} | DLC {dlc} | DATA {data}"


@dataclass
class Event:
    event_id: int
    kind: str
    label: str
    page: str
    trial: int
    instruction: str
    started_at: str = ""
    ended_at: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)


class SerialCapture:
    def __init__(self, ser: Any, log_path: Path) -> None:
        self.ser = ser
        self.log_path = log_path
        self.frame_count = 0
        self.malformed_count = 0
        self.monitor_banner = ""
        self.startup_error = ""
        self.serial_error = ""
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._read_loop, daemon=True)
        self._log = log_path.open("w", encoding="utf-8", newline="\n")
        self._log.write("# W203_GUIDED_CAPTURE_V1\n")
        self._log.flush()

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=3.0)
        with self._lock:
            self._log.flush()
            self._log.close()

    def marker(self, marker_type: str, event: Event) -> None:
        payload = {
            "event_id": event.event_id,
            "kind": event.kind,
            "label": event.label,
            "page": event.page,
            "trial": event.trial,
            "timestamp": event.started_at if marker_type == "START" else event.ended_at,
        }
        with self._lock:
            self._log.write(f"# EVENT_{marker_type} {json.dumps(payload, sort_keys=True)}\n")
            self._log.flush()

    def _read_loop(self) -> None:
        while not self._stop.is_set():
            try:
                raw_bytes = self.ser.readline()
            except Exception as exc:
                self.serial_error = str(exc)
                with self._lock:
                    self._log.write(f"# SERIAL_ERROR {now_iso()} {exc}\n")
                    self._log.flush()
                self._stop.set()
                return
            if not raw_bytes:
                continue

            received_at = now_iso()
            raw = raw_bytes.decode("ascii", errors="replace").strip()
            if not raw:
                continue
            canonical = canonical_frame(raw)
            with self._lock:
                if canonical:
                    self._log.write(f"{received_at} {canonical}\n")
                    self.frame_count += 1
                else:
                    self._log.write(f"# SERIAL {received_at} {raw}\n")
                    self.malformed_count += 1
                    if raw.startswith("MONITOR,"):
                        self.monitor_banner = raw
                    elif raw.startswith("ERROR"):
                        self.startup_error = raw
                self._log.flush()


class GuidedSession:
    def __init__(self, capture: SerialCapture, args: argparse.Namespace) -> None:
        self.capture = capture
        self.args = args
        self.events: list[Event] = []
        self.next_event_id = 1

    def event(
        self,
        kind: str,
        label: str,
        page: str,
        trial: int,
        instruction: str,
        duration: float,
        countdown: bool = True,
    ) -> Event:
        if self.capture.serial_error:
            raise RuntimeError(f"Serial capture stopped: {self.capture.serial_error}")
        print(f"\n{instruction}")
        response = input("Press Enter when ready (or type q to end the session): ").strip().lower()
        if response == "q":
            raise KeyboardInterrupt
        if countdown:
            for remaining in range(self.args.countdown, 0, -1):
                print(f"  {remaining}...", flush=True)
                time.sleep(1)

        record = Event(
            event_id=self.next_event_id,
            kind=kind,
            label=label,
            page=page,
            trial=trial,
            instruction=instruction,
        )
        self.next_event_id += 1
        record.started_at = now_iso()
        self.capture.marker("START", record)
        print("\a  NOW", flush=True)
        time.sleep(duration)
        if self.capture.serial_error:
            raise RuntimeError(f"Serial capture stopped: {self.capture.serial_error}")
        record.ended_at = now_iso()
        self.capture.marker("END", record)
        self.events.append(record)
        print(f"  Recorded {duration:.1f} s ({self.capture.frame_count} total frames).")
        return record

    def page_baseline(self, page: str, trial: int) -> Event:
        return self.event(
            kind="page_baseline",
            label=page,
            page=page,
            trial=trial,
            instruction=f"Leave the IC on the {page!r} page. Do not touch any controls.",
            duration=self.args.dwell,
        )

    def survey_pages(self) -> list[str]:
        print("\n=== Phase 1: learn the instrument-cluster page order ===")
        print("Use the steering-wheel page buttons only. Start on the AUDIO page.")
        input("Navigate to AUDIO, then press Enter: ")
        pages = ["audio"]
        self.page_baseline("audio", 1)
        current = "audio"

        for step in range(1, self.args.max_pages + 1):
            transition = self.event(
                kind="page_transition",
                label="page_forward",
                page=current,
                trial=1,
                instruction=(
                    f"Starting on {current!r}: at NOW, press and release the "
                    "page FORWARD button exactly once."
                ),
                duration=self.args.action_window,
            )
            observed = slug(input("Type the name of the page now visible in the IC: "))
            transition.metadata.update(from_page=current, to_page=observed)
            if observed == "audio":
                print("Returned to AUDIO; the first page cycle is complete.")
                break
            if observed in pages:
                print(f"Page {observed!r} was already seen; keep labels distinct where possible.")
            pages.append(observed)
            current = observed
            self.page_baseline(current, 1)
        else:
            raise RuntimeError(
                f"Did not return to AUDIO within {self.args.max_pages} page transitions."
            )

        print("\n=== Phase 2: repeat the learned page cycle ===")
        print("The expected order is: " + " -> ".join(pages + ["audio"]))
        current = "audio"
        for destination in pages[1:] + ["audio"]:
            transition = self.event(
                kind="page_transition",
                label="page_forward",
                page=current,
                trial=2,
                instruction=(
                    f"Starting on {current!r}: at NOW, press and release page FORWARD "
                    f"once. Expected destination: {destination!r}."
                ),
                duration=self.args.action_window,
            )
            transition.metadata.update(from_page=current, to_page=destination)
            current = destination
            self.page_baseline(current, 2)
        return pages

    def capture_buttons(self) -> None:
        print("\n=== Phase 3: steering-wheel button signals ===")
        print("Navigate to AUDIO before continuing. Do not hold a button unless instructed.")
        input("When AUDIO is visible, press Enter: ")
        self.page_baseline("audio", 3)

        for label, display_name in BUTTONS:
            print(f"\n--- {display_name} ---")
            for trial in range(1, self.args.trials + 1):
                self.event(
                    kind="button_press",
                    label=label,
                    page="audio",
                    trial=trial,
                    instruction=(
                        f"Trial {trial}/{self.args.trials}: at NOW, press and release "
                        f"{display_name} exactly once."
                    ),
                    duration=self.args.action_window,
                )
                if label in {"page_forward", "page_backward", "phone_answer", "phone_end"}:
                    input("Return the IC to AUDIO without pressing the test button, then press Enter: ")

        if self.args.include_long_press:
            print("\n=== Optional phase: held-button behavior ===")
            for label, display_name in BUTTONS:
                self.event(
                    kind="button_hold",
                    label=label,
                    page="audio",
                    trial=1,
                    instruction=(
                        f"At NOW, hold {display_name} for 2 seconds, then release it."
                    ),
                    duration=max(self.args.action_window, 3.0),
                )
                input("Return the IC to AUDIO if it changed, then press Enter: ")

    def capture_scroll_buttons(self) -> None:
        print("\n=== Focused follow-up: scroll UP/DOWN by IC page ===")
        print("This skips the page survey and all already captured buttons.")
        for page, display_page in (("audio", "AUDIO"), ("phone", "TELEPHONE")):
            input(f"\nNavigate to the {display_page} page, then press Enter: ")
            self.page_baseline(page, 1)
            for label, display_name in (
                ("scroll_up", "scroll UP"),
                ("scroll_down", "scroll DOWN"),
            ):
                for trial in range(1, self.args.trials + 1):
                    self.event(
                        kind="button_press",
                        label=label,
                        page=page,
                        trial=trial,
                        instruction=(
                            f"{display_page}, trial {trial}/{self.args.trials}: at NOW, "
                            f"press and release {display_name} exactly once."
                        ),
                        duration=self.args.action_window,
                    )

    def capture_focused_audio_phone(self) -> None:
        print("\n=== Focused follow-up: Audio/Telephone page signals and scrolling ===")
        print("This test does not traverse or depend on Hidden Menu.")
        for page, display_page in (("audio", "AUDIO"), ("phone", "TELEPHONE")):
            input(f"\nNavigate to the {display_page} page, then press Enter: ")
            self.page_baseline(page, 1)

            for label, display_name in (
                ("scroll_up", "scroll UP"),
                ("scroll_down", "scroll DOWN"),
            ):
                for trial in range(1, self.args.trials + 1):
                    self.event(
                        kind="button_press",
                        label=label,
                        page=page,
                        trial=trial,
                        instruction=(
                            f"{display_page}, trial {trial}/{self.args.trials}: at NOW, "
                            f"press and release {display_name} exactly once."
                        ),
                        duration=self.args.action_window,
                    )

            next_page = f"page_after_{page}"
            for trial in range(1, self.args.trials + 1):
                leave = self.event(
                    kind="page_transition",
                    label="page_forward",
                    page=page,
                    trial=trial,
                    instruction=(
                        f"{display_page}, transition {trial}/{self.args.trials}: at NOW, "
                        "press page FORWARD once to leave this page."
                    ),
                    duration=self.args.action_window,
                )
                leave.metadata.update(from_page=page, to_page=next_page)
                input(f"Confirm {display_page} is no longer visible, then press Enter: ")

                enter = self.event(
                    kind="page_transition",
                    label="page_backward",
                    page=next_page,
                    trial=trial,
                    instruction=(
                        f"At NOW, press page BACKWARD once to return to {display_page}."
                    ),
                    duration=self.args.action_window,
                )
                enter.metadata.update(from_page=next_page, to_page=page)
                input(f"Confirm {display_page} is visible again, then press Enter: ")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", default="COM10", help="Arduino serial port (default: %(default)s)")
    parser.add_argument("--baud", type=int, default=500000, help="Serial baud (default: %(default)s)")
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("captures"),
        help="Parent directory for timestamped session folders",
    )
    parser.add_argument("--dwell", type=float, default=5.0, help="Seconds per stable page baseline")
    parser.add_argument(
        "--action-window", type=float, default=3.0, help="Seconds recorded around each action"
    )
    parser.add_argument("--trials", type=int, default=3, help="Trials per steering button")
    parser.add_argument("--countdown", type=int, default=3, help="Ready countdown in seconds")
    parser.add_argument("--max-pages", type=int, default=12, help="Maximum pages before aborting survey")
    parser.add_argument(
        "--include-long-press",
        action="store_true",
        help="Also capture one two-second hold of every button",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--scroll-only",
        action="store_true",
        help="Skip page survey; capture only scroll UP/DOWN on Audio and Telephone",
    )
    mode.add_argument(
        "--focused-audio-phone",
        action="store_true",
        help="Test scroll controls and repeated enter/leave signals for Audio/Telephone",
    )
    return parser.parse_args()


def open_serial(args: argparse.Namespace) -> Any:
    if serial is None:
        raise SystemExit("pyserial is missing. Install dependencies with: pip install -r requirements.txt")
    try:
        return serial.Serial(args.port, baudrate=args.baud, timeout=0.2)
    except serial.SerialException as exc:
        raise SystemExit(f"Could not open {args.port}: {exc}") from exc


def write_events(path: Path, events: list[Event]) -> None:
    fields = (
        "event_id",
        "kind",
        "label",
        "page",
        "trial",
        "started_at",
        "ended_at",
        "instruction",
        "metadata",
    )
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for event in events:
            row = asdict(event)
            row["metadata"] = json.dumps(row["metadata"], sort_keys=True)
            writer.writerow(row)


def main() -> None:
    args = parse_args()
    if min(args.dwell, args.action_window) <= 0 or args.trials <= 0 or args.countdown < 0:
        raise SystemExit("Durations and trial count must be positive; countdown cannot be negative.")

    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    session_dir = args.output_dir / f"w203_canb_{stamp}"
    session_dir.mkdir(parents=True, exist_ok=False)
    log_path = session_dir / "capture.log"
    events_path = session_dir / "events.csv"
    session_path = session_dir / "session.json"

    print("W203 guided CAN B capture")
    print("Keep the vehicle parked. Ignition may be on; engine off is preferred.")
    print("Disconnect diagnostic applications.")
    if args.focused_audio_phone:
        print(
            "Focused mode expects the usual sending firmware with GUIDED_CANB_TRACE. "
            "The host tool sends nothing, but the Arduino runs its normal application traffic."
        )
    else:
        print("The passive monitor records only and does not transmit.")
    print(f"Session directory: {session_dir}")

    ser = open_serial(args)
    capture = SerialCapture(ser, log_path)
    guided = GuidedSession(capture, args)
    status = "complete"
    pages: list[str] = []
    capture.start()
    try:
        start_frames = capture.frame_count
        print("Waiting for Arduino serial output after reset...")
        deadline = time.monotonic() + 8.0
        while (
            time.monotonic() < deadline
            and capture.frame_count == start_frames
            and (
                not args.focused_audio_phone
                or capture.malformed_count == 0
            )
        ):
            time.sleep(0.1)
        if capture.frame_count == start_frames and not (
            args.focused_audio_phone
            and capture.malformed_count > 0
        ):
            firmware_hint = (
                "usual firmware with GUIDED_CANB_TRACE"
                if args.focused_audio_phone
                else "flashed passive monitor sketch"
            )
            raise RuntimeError(
                f"No traced CAN frames arrived. Check COM port, serial baud, ignition, "
                f"CAN B wiring, MCP2515 clock, and {firmware_hint}."
            )
        if capture.startup_error:
            raise RuntimeError(f"Arduino initialization failed: {capture.startup_error}")
        if capture.monitor_banner and "bus=B" not in capture.monitor_banner:
            raise RuntimeError(f"Arduino is not configured for CAN B: {capture.monitor_banner}")
        print(
            f"Serial connected ({capture.frame_count} traced frames captured during startup)."
        )
        if args.focused_audio_phone:
            guided.capture_focused_audio_phone()
        elif args.scroll_only:
            guided.capture_scroll_buttons()
        else:
            pages = guided.survey_pages()
            guided.capture_buttons()
    except KeyboardInterrupt:
        status = "cancelled"
        print("\nCapture stopped by user; completed labels will still be saved.")
    except Exception as exc:
        status = "failed"
        print(f"\nCapture failed: {exc}", file=sys.stderr)
    finally:
        capture.stop()
        ser.close()
        write_events(events_path, guided.events)
        session_data = {
            "format": "W203_GUIDED_CAPTURE_V1",
            "status": status,
            "created_at": now_iso(),
            "port": args.port,
            "baud": args.baud,
            "monitor_banner": capture.monitor_banner,
            "startup_error": capture.startup_error,
            "serial_error": capture.serial_error,
            "frame_count": capture.frame_count,
            "non_frame_serial_lines": capture.malformed_count,
            "pages": pages,
            "capture_mode": (
                "focused_audio_phone"
                if args.focused_audio_phone
                else "scroll_only"
                if args.scroll_only
                else "full"
            ),
            "capture_log": log_path.name,
            "events_file": events_path.name,
        }
        session_path.write_text(json.dumps(session_data, indent=2) + "\n", encoding="utf-8")

    print(f"\nSaved {capture.frame_count} frames and {len(guided.events)} labeled events.")
    print(f"Capture: {log_path}")
    print(f"Labels:  {events_path}")
    if status != "complete":
        raise SystemExit(1)
    print(f"Analyze with: python analyze_guided_capture.py \"{session_dir}\"")


if __name__ == "__main__":
    main()
