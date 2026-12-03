"""Read ordered nanosecond timestamps from CSV files."""

import csv
import re
from os import PathLike
from typing import Optional, Union


_INTEGER = re.compile(r"[+-]?[0-9]+")


def read_stamps(
    path: Union[str, PathLike], column: Optional[str] = None
) -> list[int]:
    """Read signed integer nanoseconds, allowing equal consecutive stamps.

    The CSV must start with a header and contain at least one data row.
    The first column is selected by default; an explicit name matches the
    header exactly, including any EuRoC ``#`` prefix. Invalid contents raise
    ValueError with the file and, where available, the physical line number.
    """
    with open(path, encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source, strict=True)
        line = 1
        try:
            header = next(reader, None)
            if not header or _INTEGER.fullmatch(header[0].strip()):
                raise ValueError(f"{path}: line 1: missing CSV header")

            seen = set()
            for index, name in enumerate(header, start=1):
                if not name.strip():
                    raise ValueError(f"{path}: line 1: empty header at column {index}")
                if name in seen:
                    raise ValueError(f"{path}: line 1: duplicate header {name!r}")
                seen.add(name)

            if column is None:
                index = 0
            elif column in seen:
                index = header.index(column)
            else:
                raise ValueError(f"{path}: line 1: missing timestamp column {column!r}")

            stamps: list[int] = []
            line = reader.line_num + 1
            for row in reader:
                location = f"{path}: line {line}"
                if len(row) != len(header):
                    raise ValueError(
                        f"{location}: malformed CSV row: expected {len(header)} "
                        f"fields, found {len(row)}"
                    )
                value = row[index].strip()
                name = header[index]
                if not value:
                    raise ValueError(f"{location}: empty timestamp in column {name!r}")
                if not _INTEGER.fullmatch(value):
                    raise ValueError(
                        f"{location}: invalid timestamp in column {name!r}: "
                        f"expected integer nanoseconds, got {row[index]!r}"
                    )
                try:
                    stamp = int(value)
                except ValueError as exc:
                    raise ValueError(
                        f"{location}: timestamp in column {name!r} is too large to parse"
                    ) from exc
                if stamps and stamp < stamps[-1]:
                    raise ValueError(
                        f"{location}: out-of-order timestamp in column {name!r}: "
                        f"{stamp} is less than {stamps[-1]}"
                    )
                stamps.append(stamp)
                line = reader.line_num + 1
        except csv.Error as exc:
            raise ValueError(f"{path}: line {line}: malformed CSV: {exc}") from exc
        except UnicodeDecodeError as exc:
            raise ValueError(f"{path}: malformed CSV: invalid UTF-8: {exc}") from exc

        if not stamps:
            raise ValueError(f"{path}: line {line}: no timestamp rows after header")
        return stamps
