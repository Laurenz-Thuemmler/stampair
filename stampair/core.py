"""Exact monotone matching of integer nanosecond timestamps."""

from __future__ import annotations

from collections.abc import Iterator, Sequence

__all__ = ["match_pairs", "minimum_tolerance"]


def _nonnegative_int(value: int, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer")
    if value < 0:
        raise ValueError(f"{name} must be nonnegative")
    return value


def _validated_stamps(
    stamps: Sequence[int], name: str, *, allow_empty: bool = False
) -> tuple[int, ...]:
    if not isinstance(stamps, Sequence) or isinstance(stamps, (str, bytes, bytearray)):
        raise TypeError(f"{name} must be a sequence of integer timestamps")
    snapshot = tuple(stamps)
    if not snapshot and not allow_empty:
        raise ValueError(f"{name} must not be empty")

    previous = None
    for index, stamp in enumerate(snapshot):
        if isinstance(stamp, bool) or not isinstance(stamp, int):
            raise TypeError(f"{name}[{index}] must be an integer timestamp")
        if previous is not None and stamp < previous:
            raise ValueError(f"{name} must be sorted in nondecreasing order")
        previous = stamp
    return snapshot


def _match_sorted(
    left: tuple[int, ...], right: tuple[int, ...], tolerance_ns: int
) -> Iterator[tuple[int, int]]:
    """Scan earliest remaining indices; an optimum can always follow this scan.

    If the heads are too far apart, the smaller head cannot match even the
    earliest remaining timestamp on the opposite side, so it can be discarded.
    If the heads are compatible, take an optimal matching. If it uses either
    head, that pair must be its first (the two heads cannot be used separately
    without crossing); replace that pair with the two heads. If neither head
    is used, prepending them increases cardinality, contradicting optimality.
    Applying this argument to the remaining suffixes proves optimality.
    """
    left_index = right_index = 0
    while left_index < len(left) and right_index < len(right):
        difference = left[left_index] - right[right_index]
        if difference < -tolerance_ns:
            left_index += 1
        elif difference > tolerance_ns:
            right_index += 1
        else:
            yield left_index, right_index
            left_index += 1
            right_index += 1


def match_pairs(
    left: Sequence[int], right: Sequence[int], tolerance_ns: int
) -> Iterator[tuple[int, int]]:
    """Return a maximum-cardinality iterator of strictly increasing index pairs.

    A pair is eligible when its absolute timestamp difference is at most
    ``tolerance_ns``. Duplicates are allowed and matched by index. Each input
    must be a nonempty, nondecreasing sequence of integers, excluding booleans.
    Inputs are snapshotted and validated before the iterator is returned.
    """
    tolerance_ns = _nonnegative_int(tolerance_ns, "tolerance_ns")
    return _match_sorted(
        _validated_stamps(left, "left"), _validated_stamps(right, "right"), tolerance_ns
    )


def minimum_tolerance(
    left: Sequence[int], right: Sequence[int], required_pairs: int
) -> int:
    """Return the smallest nonnegative tolerance allowing at least the given count.

    The same input rules as for ``match_pairs`` apply, even for a count of zero.
    A count above the length of either input raises ``ValueError``.
    """
    required_pairs = _nonnegative_int(required_pairs, "required_pairs")
    left_stamps = _validated_stamps(left, "left")
    right_stamps = _validated_stamps(right, "right")
    if required_pairs > min(len(left_stamps), len(right_stamps)):
        raise ValueError("required_pairs cannot exceed the length of either input")
    if required_pairs == 0:
        return 0

    lower = 0
    upper = max(
        abs(left_stamps[index] - right_stamps[index])
        for index in range(required_pairs)
    )
    while lower < upper:
        midpoint = (lower + upper) // 2
        matches = _match_sorted(left_stamps, right_stamps, midpoint)
        if all(next(matches, None) is not None for _ in range(required_pairs)):
            upper = midpoint
        else:
            lower = midpoint + 1
    return lower
