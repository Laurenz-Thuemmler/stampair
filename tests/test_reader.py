import re
import tempfile
import unittest
from pathlib import Path

from stampair.reader import read_stamps


class ReadStampsTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "stamps.csv"

    def write_csv(self, contents):
        self.path.write_bytes(contents.encode("utf-8"))

    def assert_invalid(self, contents, diagnostic, column=None):
        self.write_csv(contents)
        with self.assertRaisesRegex(ValueError, re.escape(str(self.path)) + diagnostic):
            read_stamps(self.path, column=column)

    def test_default_preserves_order_equal_stamps_and_integer_precision(self):
        self.write_csv("timestamp,value\n-7,a\n-7,b\n+0,c\n9007199254740993,d")
        stamps = read_stamps(self.path)
        self.assertEqual(stamps, [-7, -7, 0, 9007199254740993])
        self.assertTrue(all(type(stamp) is int for stamp in stamps))

    def test_euroc_header_with_bom_and_crlf(self):
        for header in ("#timestamp", "#timestamp [ns]"):
            with self.subTest(header=header):
                self.write_csv(f"\ufeff{header},filename\r\n123,123.png\r\n124,124.png\r\n")
                self.assertEqual(read_stamps(self.path), [123, 124])
                self.assertEqual(read_stamps(self.path, column=header), [123, 124])

    def test_named_column_matches_header_exactly(self):
        self.write_csv('label," Time, ns "\n"a,b"," -3 "\nc,2\n')
        self.assertEqual(read_stamps(self.path, column=" Time, ns "), [-3, 2])
        self.assert_invalid("label,Time\nx,1\n", r": line 1: missing.*'time'", "time")

    def test_missing_header(self):
        for contents in ("", "\n", "-3,image.png\n4,image.png\n"):
            with self.subTest(contents=contents):
                self.assert_invalid(contents, r": line 1: missing CSV header")

    def test_empty_and_duplicate_headers(self):
        self.assert_invalid("stamp, \n1,x\n", r": line 1: empty header at column 2")
        self.assert_invalid("stamp,label,label\n1,x,y\n", r": line 1: duplicate header 'label'")

    def test_missing_data(self):
        self.assert_invalid("stamp\n", r": line 2: no timestamp rows")

    def test_malformed_csv(self):
        self.assert_invalid('stamp,label\n1,"unterminated\n', r": line 2: malformed CSV:")
        self.assert_invalid('"stamp,label\n', r": line 1: malformed CSV:")
        self.path.write_bytes(b"stamp,label\n1,\xff\n")
        with self.assertRaisesRegex(ValueError, r"malformed CSV: invalid UTF-8"):
            read_stamps(self.path)

    def test_wrong_field_count(self):
        for row, width in (("1", 1), ("1,x,y", 3), ("", 0)):
            with self.subTest(row=row):
                self.assert_invalid(
                    f"stamp,label\n{row}\n",
                    rf": line 2: malformed CSV row: expected 2 fields, found {width}",
                )

    def test_empty_timestamp(self):
        for value in ("", '""', "  "):
            with self.subTest(value=value):
                self.assert_invalid(f"label,stamp\nx,{value}\n", r": line 2: empty timestamp", "stamp")

    def test_rejects_non_integer_syntax(self):
        for value in ("1.0", "1e3", "1_000", "0x10", "NaN", "１２", "+", "hello"):
            with self.subTest(value=value):
                self.assert_invalid(f"stamp\n{value}\n", r": line 2: invalid timestamp.*integer")

    def test_rejects_out_of_order_without_sorting(self):
        self.assert_invalid(
            'stamp,label\n3,"line one\nline two"\n-2,x\n',
            r": line 4: out-of-order timestamp.*-2 is less than 3",
        )
