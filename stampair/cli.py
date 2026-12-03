"""Command-line reporting for two ordered timestamp streams."""

import argparse
import csv
import json
import sys
from fractions import Fraction
from pathlib import Path

from . import __version__
from .ambiguity import DEFAULT_MAX_CANDIDATE_EDGES, audit_ambiguity
from .core import match_pairs, minimum_tolerance
from .reader import read_stamps


def coverage_arg(value):
    try:
        number = Fraction(value)
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError('expected a percentage such as 95 or 99.5') from None
    if not 0 < number <= 100:
        raise argparse.ArgumentTypeError('coverage must be in (0, 100]')
    return number


def stream_stats(stamps, indices):
    previous = -1
    longest = 0
    matched = 0
    for current in indices:
        longest = max(longest, current - previous - 1)
        previous = current
        matched += 1
    return {'samples': len(stamps), 'unmatched': len(stamps) - matched,
            'longest_unmatched_run_samples': max(longest, len(stamps) - previous - 1)}


def main(argv=None):
    parser = argparse.ArgumentParser(prog='stampair', description=__doc__)
    parser.add_argument('--version', action='version', version=f'%(prog)s {__version__}')
    for side in ('left', 'right'):
        parser.add_argument(side, type=Path)
        parser.add_argument(f'--{side}-column', help='exact CSV header (default: first column)')
    parser.add_argument('--tolerance-ns', type=int, required=True, help='inclusive pair distance in ns')
    parser.add_argument('--coverage', type=coverage_arg, default=Fraction(95), help='target percentage (default 95)')
    parser.add_argument('--basis', choices=('shorter', 'left', 'right'), default='shorter', help='coverage denominator')
    parser.add_argument('--check', action='store_true', help='exit 1 when the target is missed')
    parser.add_argument('--json', action='store_true', help='emit a machine-readable report to stdout')
    parser.add_argument('--pairs', type=Path, help='write witness CSV to a NEW file')
    parser.add_argument('--svg', type=Path, help='write a timing plot to a NEW file')
    parser.add_argument('--audit-ambiguity', action='store_true', help='classify pairs across all maximum-cardinality alignments')
    parser.add_argument('--max-candidate-edges', type=int, help=f'audit edge budget (default {DEFAULT_MAX_CANDIDATE_EDGES})')
    args = parser.parse_args(argv)
    if args.tolerance_ns < 0:
        parser.error('--tolerance-ns must be nonnegative')
    if args.max_candidate_edges is not None:
        if not args.audit_ambiguity:
            parser.error('--max-candidate-edges requires --audit-ambiguity')
        if args.max_candidate_edges < 0:
            parser.error('--max-candidate-edges must be nonnegative')
    try:
        outputs = [path for path in (args.pairs, args.svg) if path is not None]
        if len({path.resolve() for path in outputs}) != len(outputs):
            raise ValueError('each output needs its own path')
        for path in outputs:
            if path.exists() or path.is_symlink():
                raise ValueError(f'refusing to overwrite {path}')
        left = read_stamps(args.left, args.left_column)
        right = read_stamps(args.right, args.right_column)
        shorter = min(len(left), len(right))
        denominator = {'shorter': shorter, 'left': len(left), 'right': len(right)}[args.basis]
        required = -(-denominator * args.coverage // 100)
        if args.audit_ambiguity:
            budget = (DEFAULT_MAX_CANDIDATE_EDGES if args.max_candidate_edges is None
                      else args.max_candidate_edges)
            audit = audit_ambiguity(left, right, args.tolerance_ns, max_candidate_edges=budget)
        pairs = list(match_pairs(left, right, args.tolerance_ns))
        minimum = minimum_tolerance(left, right, required) if required <= shorter else None
        target_met = len(pairs) >= required
        report = {'schema_version': 1, 'tolerance_ns': args.tolerance_ns, 'matched_pairs': len(pairs),
                  'left': stream_stats(left, (li for li, _ in pairs)),
                  'right': stream_stats(right, (ri for _, ri in pairs)),
                  'target': {'basis': args.basis, 'basis_samples': denominator, 'required_pairs': required,
                             'met': target_met, 'minimum_tolerance_ns': minimum}}
        if args.audit_ambiguity:
            report['ambiguity'] = {
                'candidate_edges': audit.candidate_edges, 'max_candidate_edges': budget,
                'unique': audit.unique, 'forced_pairs': audit.forced_pairs,
                'optional_pairs': audit.optional_pairs,
            }
        if args.svg:
            from .plot import render_svg
            drawing = render_svg(left, right, pairs, args.tolerance_ns)
            with args.svg.open('x', encoding='utf-8') as output:
                output.write(drawing)
        if args.pairs:
            with args.pairs.open('x', encoding='utf-8', newline='') as output:
                writer = csv.writer(output)
                writer.writerow(('left_index', 'right_index', 'left_ns', 'right_ns', 'right_minus_left_ns'))
                writer.writerows((li, ri, left[li], right[ri], right[ri]-left[li]) for li, ri in pairs)
    except (OSError, ValueError, csv.Error) as error:
        parser.exit(2, f'stampair: {error}\n')
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f'{len(pairs)} pairs at ±{args.tolerance_ns} ns')
        for side in ('left', 'right'):
            stats = report[side]
            print(f"  {side}: {len(pairs)}/{stats['samples']} matched; longest unmatched run: "
                  f"{stats['longest_unmatched_run_samples']} samples")
        threshold = f'{minimum} ns' if minimum is not None else 'unreachable at any tolerance'
        print(f"Target {'met' if target_met else 'missed'} ({required}/{denominator} required, "
              f"basis: {args.basis}); minimum tolerance: {threshold}")
        if args.audit_ambiguity:
            label = 'unique optimum' if audit.unique else 'multiple optima'
            print(f'Ambiguity: {label}; {len(audit.forced_pairs)} forced, '
                  f'{len(audit.optional_pairs)} optional (across all optima), '
                  f'{audit.candidate_edges}/{budget} candidate edges (count/budget)')
    return int(args.check and not target_met)
