from unittest import TestCase
from xml.etree import ElementTree

from stampair.plot import render_svg


_SVG = "{http://www.w3.org/2000/svg}"


def _group(root, name):
    return root.find(f".//{_SVG}g[@id='{name}']")


def _titles(group):
    return [title.text for title in group.iter(f"{_SVG}title")]


class PlotTests(TestCase):
    def test_duplicate_timestamps_are_classified_by_index(self):
        root = ElementTree.fromstring(render_svg([4, 4, 4], [4, 5, 5], [(1, 0)], 1))
        self.assertEqual(root.tag, f"{_SVG}svg")
        self.assertEqual(_titles(_group(root, "left-matched")), ["t = 0 ns: 1 left matched"])
        self.assertEqual(_titles(_group(root, "left-unmatched")), ["t = 0 ns: 2 left unmatched"])
        self.assertEqual(_titles(_group(root, "right-matched")), ["t = 0 ns: 1 right matched"])
        self.assertEqual(_titles(_group(root, "right-unmatched")), ["t = 1 ns: 2 right unmatched"])

    def test_signed_residuals_at_left_time_and_tolerance_guides(self):
        root = ElementTree.fromstring(render_svg([10, 20, 30], [8, 20, 32], [(0, 0), (1, 1), (2, 2)], 1))
        residuals = list(_group(root, "residuals"))
        self.assertEqual(_titles(_group(root, "residuals")), [
            "t = 2 ns: -2 ns", "t = 12 ns: +0 ns", "t = 22 ns: +2 ns",
        ])
        self.assertEqual([int(mark.get("cy")) for mark in residuals], [385, 310, 235])
        left_marks = list(_group(root, "left-matched"))
        self.assertEqual([mark.get("cx") for mark in residuals], [
            mark.get("d").split()[0][1:] for mark in left_marks
        ])
        for guide in ("zero", "tolerance-positive", "tolerance-negative"):
            self.assertIsNotNone(root.find(f".//{_SVG}path[@id='{guide}']"))

    def test_zero_tolerance_and_single_timestamp(self):
        svg = render_svg([10**80], [10**80], [(0, 0)], 0)
        root = ElementTree.fromstring(svg)
        self.assertIn("Tolerance: 0 ns (zero line)", svg)
        self.assertNotIn('id="tolerance-positive"', svg)
        point = _group(root, "residuals")[0]
        self.assertEqual((point.get("cx"), point.get("cy")), ("510", "310"))

    def test_no_pairs_with_and_without_samples(self):
        for left, right in (([3], [3]), ([], [3]), ([], [])):
            with self.subTest(left=left, right=right):
                svg = render_svg(left, right, [], 2)
                root = ElementTree.fromstring(svg)
                self.assertIn("No matched pairs", svg)
                self.assertEqual(len(_group(root, "residuals")), 0)
                self.assertEqual(len(_group(root, "left-unmatched")), len(left))
                self.assertEqual(len(_group(root, "right-unmatched")), len(right))

    def test_large_epoch_is_translation_invariant(self):
        left, right = [0, 1, 2], [0, 2, 3]
        pairs = [(0, 0), (1, 1), (2, 2)]
        baseline = render_svg(left, right, pairs, 1)
        for epoch in (10**90, -(10**90)):
            shifted = render_svg([epoch + stamp for stamp in left],
                                 [epoch + stamp for stamp in right], pairs[::-1], 1)
            self.assertEqual(shifted, baseline)
        root = ElementTree.fromstring(baseline)
        self.assertEqual(len({mark.get("cx") for mark in _group(root, "residuals")}), 3)

    def test_dense_bins_keep_counts_and_residual_extrema(self):
        left = [5] * 1000
        right = [2] + [5] * 998 + [9]
        pairs = [(0, 0), (1, 1), (2, 999)]
        root = ElementTree.fromstring(render_svg(left, right, pairs, 3))
        self.assertEqual(_titles(_group(root, "left-matched")), ["t = 3…3 ns: 3 left matched"])
        self.assertEqual(_titles(_group(root, "left-unmatched")), ["t = 3…3 ns: 997 left unmatched"])
        self.assertEqual(_titles(_group(root, "right-unmatched")), ["t = 3…3 ns: 997 right unmatched"])
        residuals = _group(root, "residuals")
        self.assertEqual(_titles(residuals), ["t = 3…3 ns: -3 ns to +4 ns (3 pairs)"])
        self.assertEqual(residuals[0].get("d"), "M458 235v131")

    def test_output_is_bounded_for_long_dense_streams(self):
        stamps = range(100_000)
        pairs = [(index, index + 1) for index in range(0, len(stamps), 2)]
        svg = render_svg(stamps, stamps, pairs, 1)
        root = ElementTree.fromstring(svg)
        self.assertIn("Binned", svg)
        for name in ("left-matched", "left-unmatched", "right-matched", "right-unmatched", "residuals"):
            self.assertEqual(len(_group(root, name)), 240)
        self.assertLess(len(svg.encode("utf-8")), 160_000)
