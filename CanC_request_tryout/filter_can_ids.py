#!/usr/bin/env python3
"""
Filter CAN log files to keep only selected identifiers.

Example:
    python filter_can_ids.py \
        --input log6_canB_no_elm.txt \
        --output log6_canB_no_elm_filtered.txt \
        --id 0x1A4 --id 0x1D0
"""

import argparse
import pathlib
import re
from typing import List, Set

FRAME_RE = re.compile(
    r"^(?P<prefix>\S+\s+t=\d+us\s+\|\s+ID 0x)(?P<can_id>[0-9A-Fa-f]+)(?P<suffix>.*)$"
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        default="log6_canB_no_elm.txt",
        help="Input CAN log file (default: %(default)s)",
    )
    parser.add_argument(
        "--output",
        default="log6_canB_no_elm_filtered.txt",
        help="Output file for filtered frames (default: %(default)s)",
    )
    parser.add_argument(
        "--id",
        dest="ids",
        action="append",
        default=["0x1A4", "0x1D0", "0x1CA"],
        help="CAN ID to keep (hex). Repeat for multiple IDs.",
    )
    return parser.parse_args()


def normalize_ids(raw_ids: List[str]) -> Set[int]:
    normalized: Set[int] = set()
    for value in raw_ids:
        value = value.strip()
        if value.lower().startswith("0x"):
            value = value[2:]
        normalized.add(int(value, 16))
    return normalized


def filter_log(input_path: pathlib.Path, output_path: pathlib.Path, keep_ids: Set[int]) -> None:
    written = 0
    with input_path.open("r", encoding="utf-8", errors="ignore") as infile, \
            output_path.open("w", encoding="utf-8") as outfile:
        for line in infile:
            match = FRAME_RE.match(line.strip())
            if not match:
                continue
            can_id = int(match.group("can_id"), 16)
            if can_id in keep_ids:
                outfile.write(line)
                written += 1
    print(f"Wrote {written} frames to {output_path}")


def main() -> None:
    args = parse_args()
    input_path = pathlib.Path(args.input)
    output_path = pathlib.Path(args.output)
    keep_ids = normalize_ids(args.ids)
    filter_log(input_path, output_path, keep_ids)


if __name__ == "__main__":
    main()
