#!/usr/bin/env python3

import re

FRAME_RE = re.compile(
    r"^(?P<host_ts>\S+)\s+t=(?P<micro>\d+)us\s+\|\s+ID 0x(?P<can_id>[0-9A-Fa-f]+)\s+\|\s+DLC\s+(?P<dlc>\d+)\s+\|\s+DATA\s+(?P<data>.*)$"
)


def main() -> None:
    log_path = "log_1.txt"
    with open(log_path, "r", encoding="utf-8", errors="ignore") as handle:
        for line in handle:
            match = FRAME_RE.match(line.strip())
            if not match:
                continue
            if int(match.group("can_id"), 16) == 0x200:
                print(line.rstrip())


if __name__ == "__main__":
    main()
