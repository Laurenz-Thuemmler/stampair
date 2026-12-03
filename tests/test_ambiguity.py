from itertools import combinations, combinations_with_replacement, product
import unittest

from stampair.ambiguity import CandidateBudgetExceeded, audit_ambiguity
from stampair.core import match_pairs


def enumerate_optima(left, right, tolerance):
    for size in range(min(len(left), len(right)), -1, -1):
        optima = []
        for left_indices in combinations(range(len(left)), size):
            for right_indices in combinations(range(len(right)), size):
                pairs = set(zip(left_indices, right_indices))
                if all(abs(left[li] - right[ri]) <= tolerance for li, ri in pairs):
                    optima.append(pairs)
        if optima:
            return size, optima


class AmbiguityTests(unittest.TestCase):
    def test_exhaustive_index_subset_oracle(self):
        streams = [stamps for size in range(5)
                   for stamps in combinations_with_replacement((-1, 0, 1), size)]
        for left, right, tolerance in product(streams, streams, range(3)):
            with self.subTest(left=left, right=right, tolerance=tolerance):
                maximum, optima = enumerate_optima(left, right, tolerance)
                forced = set.intersection(*optima)
                optional = set.union(*optima) - forced
                edges = sum(abs(first - second) <= tolerance for first in left for second in right)
                audit = audit_ambiguity(left, right, tolerance)
                self.assertEqual(audit.candidate_edges, edges)
                self.assertEqual(audit.maximum_pairs, maximum)
                self.assertEqual(audit.forced_pairs, tuple(sorted(forced)))
                self.assertEqual(audit.optional_pairs, tuple(sorted(optional)))
                self.assertEqual(audit.unique, len(optima) == 1)
                if left and right:
                    self.assertIn(set(match_pairs(left, right, tolerance)), optima)

    def test_inclusive_boundary_at_large_signed_epochs(self):
        for epoch in (-10**20, 10**20):
            audit = audit_ambiguity([epoch], [epoch - 2, epoch + 2, epoch + 3], 2)
            self.assertEqual(audit.optional_pairs, ((0, 0), (0, 1)))
            self.assertEqual(audit.candidate_edges, 2)

    def test_budget_counts_even_candidates_in_no_optimum(self):
        audit = audit_ambiguity([0, 0], [0, 0], 0, max_candidate_edges=4)
        self.assertTrue(audit.unique)
        self.assertEqual(audit.forced_pairs, ((0, 0), (1, 1)))
        with self.assertRaises(CandidateBudgetExceeded) as raised:
            audit_ambiguity([0] * 10_000, [0] * 10_000, 0)
        self.assertEqual(raised.exception.candidate_edges, 100_000_000)
        self.assertEqual(raised.exception.budget, 100_000)
        self.assertTrue(audit_ambiguity([], [0], 0, max_candidate_edges=0).unique)

    def test_invalid_inputs(self):
        with self.assertRaises(ValueError):
            audit_ambiguity([], [2, 1], 0)
        with self.assertRaises(TypeError):
            audit_ambiguity([False], [], 0)
        with self.assertRaises(ValueError):
            audit_ambiguity([], [], -1)
        with self.assertRaises(ValueError):
            audit_ambiguity([], [], 0, max_candidate_edges=-1)
        with self.assertRaises(TypeError):
            audit_ambiguity([], [], 0, max_candidate_edges=True)
