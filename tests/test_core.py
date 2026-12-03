from collections.abc import Iterator
from itertools import combinations_with_replacement, product
from unittest import TestCase

from stampair.core import match_pairs, minimum_tolerance


def _oracle_count(left, right, tolerance):
    """Prefix DP: skip either final index, or pair the two final indices."""
    table = [[0] * (len(right) + 1) for _ in range(len(left) + 1)]
    for row, left_stamp in enumerate(left, start=1):
        for column, right_stamp in enumerate(right, start=1):
            best = max(table[row - 1][column], table[row][column - 1])
            if abs(left_stamp - right_stamp) <= tolerance:
                best = max(best, 1 + table[row - 1][column - 1])
            table[row][column] = best
    return table[-1][-1]


class MatchingTests(TestCase):
    def test_exhaustive_against_independent_dp(self):
        sequences = [
            stamps
            for length in range(1, 5)
            for stamps in combinations_with_replacement(range(-2, 3), length)
        ]
        for left, right in product(sequences, repeat=2):
            counts = []
            for tolerance in range(6):
                expected_count = _oracle_count(left, right, tolerance)
                counts.append(expected_count)
                pairs = list(match_pairs(left, right, tolerance))
                case = (left, right, tolerance, pairs)
                self.assertEqual(len(pairs), expected_count, case)
                previous_left = previous_right = -1
                for left_index, right_index in pairs:
                    self.assertTrue(previous_left < left_index < len(left), case)
                    self.assertTrue(previous_right < right_index < len(right), case)
                    self.assertLessEqual(
                        abs(left[left_index] - right[right_index]), tolerance, case
                    )
                    previous_left, previous_right = left_index, right_index

            for required_pairs in range(min(len(left), len(right)) + 1):
                expected = next(
                    tolerance
                    for tolerance, count in enumerate(counts)
                    if count >= required_pairs
                )
                self.assertEqual(
                    minimum_tolerance(left, right, required_pairs),
                    expected,
                    (left, right, required_pairs),
                )

    def test_iterator_snapshots_inputs_and_preserves_duplicate_indices(self):
        left, right = [0, 0, 3], [0, 0, 4]
        pairs = match_pairs(left, right, 1)
        self.assertIsInstance(pairs, Iterator)
        left[:] = [99]
        right.clear()
        self.assertEqual(list(pairs), [(0, 0), (1, 1), (2, 2)])
        self.assertEqual(list(pairs), [])

    def test_arbitrary_precision_and_inclusive_boundary(self):
        magnitude = 10**50
        left, right = [-magnitude, magnitude], [magnitude, 3 * magnitude + 1]
        threshold = 2 * magnitude + 1
        self.assertEqual(len(list(match_pairs(left, right, threshold - 1))), 1)
        self.assertEqual(list(match_pairs(left, right, threshold)), [(0, 0), (1, 1)])
        self.assertEqual(minimum_tolerance(left, right, 1), 0)
        self.assertEqual(minimum_tolerance(left, right, 2), threshold)

    def test_rejects_invalid_sequences_on_either_side_at_call_time(self):
        invalid = [
            ([], ValueError),
            ([0, -1], ValueError),
            ([0, 1.0], TypeError),
            ([0, True], TypeError),
            ([0, "1"], TypeError),
            ("123", TypeError),
            (b"123", TypeError),
            ({0: 0}, TypeError),
            (iter([0]), TypeError),
            (None, TypeError),
        ]
        for invalid_input, error in invalid:
            for left, right in ((invalid_input, [0]), ([0], invalid_input)):
                for operation in (match_pairs, minimum_tolerance):
                    with self.subTest(left=left, right=right, operation=operation):
                        with self.assertRaises(error):
                            operation(left, right, 0)

    def test_rejects_invalid_scalar_arguments(self):
        for operation in (match_pairs, minimum_tolerance):
            for value in (True, False, 1.0, "1", None):
                with self.subTest(operation=operation, value=value):
                    with self.assertRaises(TypeError):
                        operation([0], [0], value)
            with self.assertRaises(ValueError):
                operation([0], [0], -1)

        for left, right in (([0], [0, 1]), ([0, 1], [0])):
            with self.assertRaises(ValueError):
                minimum_tolerance(left, right, 2)
