#!/usr/bin/env python3

import argparse
from datetime import datetime
import sys

try:
    import serial  # pyserial
except ImportError:
    serial = None


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Capture CAN monitor serial output to a log file."
    )
    parser.add_argument(
        "--port",
        default="COM10",
        help="Serial port to listen on (default: %(default)s)",
    )
    parser.add_argument(
        "--baud",
        type=int,
        default=115200,
        help="Baud rate to use (default: %(default)d)",
    )
    parser.add_argument(
        "--output",
        default="canC_log_no_xentry.txt",
        help="File path to append captured frames (default: %(default)s)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=10.0,
        help="Serial read timeout in seconds (default: %(default)s)",
    )
    return parser.parse_args()


def open_serial(port: str, baud: int, timeout: float) -> "serial.Serial":
    if serial is None:
        sys.stderr.write("pyserial is not installed. Install with 'pip install pyserial'.\n")
        sys.exit(1)
    try:
        return serial.Serial(port, baudrate=baud, timeout=timeout)
    except serial.SerialException as exc:
        sys.stderr.write(f"Failed to open {port}: {exc}\n")
        sys.exit(1)


def main() -> None:
    args = parse_args()
    ser = open_serial(args.port, args.baud, args.timeout)
    print(f"Listening on {args.port} @ {args.baud} baud. Writing to {args.output}.")
    print("Press Ctrl+C to stop.")

    try:
        with open(args.output, "a", encoding="utf-8") as log:
            while True:
                raw = ser.readline()
                if not raw:
                    continue
                decoded = raw.decode("utf-8", errors="replace").rstrip("\r\n")
                timestamp = datetime.now().isoformat()
                entry = f"{timestamp} {decoded}"
                print(entry)
                log.write(entry + "\n")
                log.flush()
    except KeyboardInterrupt:
        print("\nStopped capture.")
    finally:
        ser.close()


if __name__ == "__main__":
    main()
