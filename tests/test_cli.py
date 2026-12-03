import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.left = self.folder / 'left.csv'
        self.right = self.folder / 'right.csv'
        self.left.write_text('stamp\n0\n2\n4\n')
        self.right.write_text('stamp\n1\n4\n')

    def run_cli(self, *args):
        return subprocess.run([sys.executable, '-m', 'stampair', self.left, self.right, *args],
                              capture_output=True, text=True, cwd=ROOT)

    def test_check_and_inverse(self):
        result = self.run_cli('--check', '--json', '--tolerance-ns', '0')
        self.assertEqual(result.returncode, 1, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report['matched_pairs'], 1)
        self.assertEqual(report['left']['longest_unmatched_run_samples'], 2)
        self.assertEqual(report['target']['minimum_tolerance_ns'], 1)
        self.assertEqual(self.run_cli('--tolerance-ns', '0').returncode, 0)

    def test_impossible_fractional_quota(self):
        result = self.run_cli('--json', '--check', '--coverage', '66.67', '--basis', 'left', '--tolerance-ns', '999')
        self.assertEqual(result.returncode, 1, result.stderr)
        target = json.loads(result.stdout)['target']
        self.assertEqual(target['required_pairs'], 3)
        self.assertIsNone(target['minimum_tolerance_ns'])

    def test_witness_and_no_clobber(self):
        output = self.folder / 'pairs.csv'
        args = ('--check', '--pairs', output, '--tolerance-ns', '1')
        result = self.run_cli(*args)
        self.assertEqual(result.returncode, 0, result.stderr)
        with output.open() as stream:
            rows = list(csv.DictReader(stream))
        self.assertEqual([row['right_minus_left_ns'] for row in rows], ['1', '0'])
        self.assertEqual(self.run_cli(*args).returncode, 2)
        self.assertEqual(self.run_cli('--pairs', self.left, '--tolerance-ns', '0').returncode, 2)

    def test_invalid_settings(self):
        for args in [('--coverage', '0'), ('--coverage', '101'), ('--coverage', 'nan'), ('--left-column', 'missing')]:
            result = self.run_cli('--tolerance-ns', '1', *args)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertNotIn('Traceback', result.stderr)

    def test_opt_in_ambiguity_report(self):
        base = ('--tolerance-ns', '1')
        original = json.loads(self.run_cli(*base, '--json').stdout)
        self.assertNotIn('ambiguity', original)
        result = self.run_cli(*base, '--json', '--audit-ambiguity', '--max-candidate-edges', '3')
        self.assertEqual(result.returncode, 0, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(report.pop('ambiguity'), {
            'candidate_edges': 3, 'max_candidate_edges': 3, 'unique': False,
            'forced_pairs': [[2, 1]], 'optional_pairs': [[0, 0], [1, 0]],
        })
        self.assertEqual(report, original)
        self.assertIn('multiple optima; 1 forced, 2 optional',
                      self.run_cli(*base, '--audit-ambiguity').stdout)

    def test_refusal_has_no_partial_report_or_files(self):
        pairs, svg = self.folder / 'pairs.csv', self.folder / 'timing.svg'
        result = self.run_cli('--tolerance-ns', '1', '--json', '--audit-ambiguity',
                              '--max-candidate-edges', '2', '--pairs', pairs, '--svg', svg)
        self.assertEqual(result.returncode, 2)
        self.assertIn('3 candidate edges exceed budget 2', result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertFalse(pairs.exists())
        self.assertFalse(svg.exists())
        self.assertEqual(self.run_cli('--tolerance-ns', '1', '--max-candidate-edges', '2').returncode, 2)
