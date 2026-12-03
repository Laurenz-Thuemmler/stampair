#!/usr/bin/env python3
"""Fetch and verify two KITTI Raw camera timestamp files, then write CSVs."""

import argparse
import csv
import hashlib
from decimal import Decimal
from pathlib import Path
import re
from urllib.request import Request, urlopen


ARCHIVE_URL = (
    "https://s3.eu-central-1.amazonaws.com/avg-kitti/raw_data/"
    "2011_09_26_drive_0001/2011_09_26_drive_0001_extract.zip"
)
ARCHIVE_SIZE = 696_833_348
STREAMS = (
    ("left.csv", 686_093, 689_512,
     "cec98a33c4f8c6e407357a97d8ae985a334e25e0e0c70724c6060291c12d3e7f"),
    ("right.csv", 49_498_561, 49_501_980,
     "4e59b997449bbfd538f3b583fc537f2bbe2f92fd4ffdf1c1321d9263280ddc3d"),
)
TIMESTAMP = re.compile(r"2011-09-26 ([0-9]{2}):([0-9]{2}):([0-9]{2}\.[0-9]{9})")


def fetch(start, end, expected_sha256):
    size = end - start + 1
    request = Request(ARCHIVE_URL, headers={"Range": f"bytes={start}-{end}"})
    with urlopen(request, timeout=30) as response:
        expected_range = f"bytes {start}-{end}/{ARCHIVE_SIZE}"
        if response.status != 206 or response.headers.get("Content-Range") != expected_range:
            raise ValueError(f"server did not return the pinned range {expected_range}")
        data = response.read(size + 1)
    if len(data) != size or hashlib.sha256(data).hexdigest() != expected_sha256:
        raise ValueError(f"length or SHA-256 mismatch for bytes {start}-{end}")
    return data


def timestamps_ns(data):
    result = []
    for line in data.decode("ascii").splitlines():
        match = TIMESTAMP.fullmatch(line)
        if match is None:
            raise ValueError("unexpected KITTI timestamp format or date")
        hours, minutes, seconds = map(Decimal, match.groups())
        if hours >= 24 or minutes >= 60 or seconds >= 60:
            raise ValueError("invalid clock time")
        result.append(int((hours * 3600 + minutes * 60 + seconds) * 10**9))
    if not result or any(first > second for first, second in zip(result, result[1:])):
        raise ValueError("expected a nonempty, sorted timestamp stream")
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_dir", type=Path, help="directory for left.csv and right.csv")
    args = parser.parse_args()
    try:
        verified = [(name, timestamps_ns(fetch(start, end, digest)))
                    for name, start, end, digest in STREAMS]
        args.output_dir.mkdir(parents=True, exist_ok=True)
        for name, _ in verified:
            if (args.output_dir / name).exists():
                raise FileExistsError(f"refusing to overwrite {args.output_dir / name}")
        for name, values in verified:
            path = args.output_dir / name
            with path.open("x", encoding="ascii", newline="") as output:
                writer = csv.writer(output, lineterminator="\n")
                writer.writerow(["timestamp_ns"])
                writer.writerows((value,) for value in values)
            print(f"{path}: {len(values)} timestamps")
    except (OSError, ValueError) as error:
        parser.exit(1, f"error: {error}\n")


if __name__ == "__main__":
    main()
