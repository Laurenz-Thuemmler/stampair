"""Exact, budgeted audit of all maximum-cardinality alignments."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .core import _nonnegative_int, _validated_stamps

__all__ = ["DEFAULT_MAX_CANDIDATE_EDGES", "AmbiguityAudit", "CandidateBudgetExceeded", "audit_ambiguity"]

DEFAULT_MAX_CANDIDATE_EDGES = 100_000


class CandidateBudgetExceeded(ValueError):
    """The exact candidate count exceeds the requested audit budget."""

    def __init__(self, candidate_edges: int, budget: int):
        self.candidate_edges = candidate_edges
        self.budget = budget
        super().__init__(
            f"ambiguity audit refused: {candidate_edges} candidate edges exceed budget {budget}; "
            "lower the tolerance, omit --audit-ambiguity, or raise --max-candidate-edges "
            "if resources permit"
        )


@dataclass(frozen=True)
class AmbiguityAudit:
    """Index pairs in all optima (forced) or some but not all (optional)."""

    candidate_edges: int
    maximum_pairs: int
    forced_pairs: tuple[tuple[int, int], ...]
    optional_pairs: tuple[tuple[int, int], ...]

    @property
    def unique(self) -> bool:
        return not self.optional_pairs


class _PrefixMax:
    """Fenwick tree for monotone point updates and prefix maxima."""

    def __init__(self, size: int):
        self.values = [0] * (size + 1)

    def before(self, index: int) -> int:
        best = 0
        while index:
            best = max(best, self.values[index])
            index -= index & -index
        return best

    def update(self, index: int, value: int) -> None:
        index += 1
        while index < len(self.values) and self.values[index] < value:
            self.values[index] = value
            index += index & -index


def audit_ambiguity(
    left: Sequence[int],
    right: Sequence[int],
    tolerance_ns: int,
    *,
    max_candidate_edges: int = DEFAULT_MAX_CANDIDATE_EDGES,
) -> AmbiguityAudit:
    """Classify zero-based index pairs across all maximum-cardinality alignments.

    Each side is a nondecreasing integer sequence, possibly empty. The tolerance
    is inclusive. Feasible pairs in no optimum are counted as candidates but
    not listed. Pair tuples are in lexicographic order. A budget equal to the
    candidate count is accepted; larger candidate sets raise before edge work.
    """
    tolerance_ns = _nonnegative_int(tolerance_ns, "tolerance_ns")
    budget = _nonnegative_int(max_candidate_edges, "max_candidate_edges")
    left_stamps = _validated_stamps(left, "left", allow_empty=True)
    right_stamps = _validated_stamps(right, "right", allow_empty=True)
    right_size = len(right_stamps)
    windows = []
    lower = upper = edge_count = 0
    for stamp in left_stamps:
        while lower < right_size and right_stamps[lower] < stamp - tolerance_ns:
            lower += 1
        upper = max(upper, lower)
        while upper < right_size and right_stamps[upper] <= stamp + tolerance_ns:
            upper += 1
        windows.append((lower, upper))
        edge_count += upper - lower
    if edge_count > budget:
        raise CandidateBudgetExceeded(edge_count, budget)
    if not edge_count:
        return AmbiguityAudit(0, 0, (), ())

    tree = _PrefixMax(right_size)
    forward = []
    maximum = 0
    for lower, upper in windows:
        for right_index in range(lower, upper):
            length = tree.before(right_index) + 1
            forward.append(length)
            maximum = max(maximum, length)
        offset = len(forward) - (upper - lower)
        for right_index in range(lower, upper):
            tree.update(right_index, forward[offset + right_index - lower])

    tree = _PrefixMax(right_size)
    layer_sizes = [0] * (maximum + 1)
    optimal = []
    cursor = edge_count
    for left_index in range(len(windows) - 1, -1, -1):
        lower, upper = windows[left_index]
        pending = []
        for right_index in range(upper - 1, lower - 1, -1):
            cursor -= 1
            reversed_index = right_size - 1 - right_index
            backward = tree.before(reversed_index) + 1
            pending.append((reversed_index, backward))
            layer = forward[cursor]
            if layer + backward - 1 == maximum:
                layer_sizes[layer] += 1
                optimal.append((left_index, right_index, layer))
        for reversed_index, backward in pending:
            tree.update(reversed_index, backward)

    forced = []
    optional = []
    for left_index, right_index, layer in reversed(optimal):
        (forced if layer_sizes[layer] == 1 else optional).append((left_index, right_index))
    return AmbiguityAudit(edge_count, maximum, tuple(forced), tuple(optional))
