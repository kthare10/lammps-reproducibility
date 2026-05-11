#!/usr/bin/env python3
"""Collect LAMMPS benchmark results into consolidated CSV files.

Walks the results directory tree, parses all log.lammps files,
and produces consolidated CSVs for strong and weak scaling experiments.

Directory structure expected:
  results/
    strong-scaling/
      lj/np1/rep1/log.lammps
      lj/np1/rep2/log.lammps
      ...
    weak-scaling/
      lj/np1/rep1/log.lammps
      ...
"""

import csv
import re
import sys
from pathlib import Path

# Import the parser from the same directory
sys.path.insert(0, str(Path(__file__).parent))
from parse_lammps_log import parse_lammps_log


def collect_experiment(results_dir, experiment_type):
    """Walk an experiment directory and collect all metrics.

    Args:
        results_dir: Path to the results directory
        experiment_type: 'strong-scaling' or 'weak-scaling'

    Returns:
        List of dicts with metrics plus experiment metadata
    """
    exp_dir = Path(results_dir) / experiment_type
    if not exp_dir.exists():
        print(f'WARNING: {exp_dir} does not exist', file=sys.stderr)
        return []

    all_rows = []

    for log_file in sorted(exp_dir.rglob('log.lammps')):
        # Extract metadata from path:
        # .../experiment_type/benchmark/npN/repM/log.lammps
        parts = log_file.relative_to(exp_dir).parts
        if len(parts) < 4:
            print(f'WARNING: Unexpected path structure: {log_file}', file=sys.stderr)
            continue

        benchmark = parts[0]  # lj, eam, rhodo, spce
        np_str = parts[1]     # np1, np4, np32, etc.
        rep_str = parts[2]    # rep1, rep2, rep3

        np_match = re.match(r'np(\d+)', np_str)
        rep_match = re.match(r'rep(\d+)', rep_str)

        if not np_match or not rep_match:
            print(f'WARNING: Could not parse {np_str}/{rep_str}', file=sys.stderr)
            continue

        nprocs_expected = int(np_match.group(1))
        repeat = int(rep_match.group(1))

        # Parse the log file
        metrics = parse_lammps_log(log_file)
        if metrics is None:
            print(f'WARNING: Could not parse {log_file}', file=sys.stderr)
            continue

        # Add experiment metadata
        metrics['experiment'] = experiment_type
        metrics['benchmark'] = benchmark
        metrics['nprocs_requested'] = nprocs_expected
        metrics['repeat'] = repeat

        all_rows.append(metrics)

    return all_rows


def main():
    import argparse

    parser = argparse.ArgumentParser(description='Collect LAMMPS benchmark results')
    parser.add_argument(
        '--results-dir',
        default=str(Path(__file__).parent.parent / 'results'),
        help='Path to results directory',
    )
    parser.add_argument(
        '--output-dir',
        default=None,
        help='Output directory for CSVs (default: results-dir)',
    )
    args = parser.parse_args()

    results_dir = Path(args.results_dir)
    output_dir = Path(args.output_dir) if args.output_dir else results_dir

    for experiment_type in ['strong-scaling', 'weak-scaling']:
        rows = collect_experiment(results_dir, experiment_type)
        if not rows:
            print(f'No data for {experiment_type}')
            continue

        # Collect all field names
        fieldnames = []
        for row in rows:
            for k in row.keys():
                if k not in fieldnames:
                    fieldnames.append(k)

        # Sort: experiment metadata first, then metrics
        priority = [
            'experiment', 'benchmark', 'nprocs_requested', 'repeat',
            'natoms', 'nprocs', 'nsteps', 'loop_time_s',
            'timesteps_per_s', 'matom_step_per_s', 'ns_per_day',
        ]
        sorted_fields = [f for f in priority if f in fieldnames]
        sorted_fields += [f for f in fieldnames if f not in sorted_fields]

        csv_path = output_dir / f'{experiment_type}.csv'
        with open(csv_path, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=sorted_fields)
            writer.writeheader()
            for row in rows:
                writer.writerow(row)

        print(f'Wrote {len(rows)} rows to {csv_path}')

    # Also produce a summary
    print('\n=== Summary ===')
    for experiment_type in ['strong-scaling', 'weak-scaling']:
        csv_path = output_dir / f'{experiment_type}.csv'
        if csv_path.exists():
            with open(csv_path) as f:
                reader = csv.DictReader(f)
                rows = list(reader)
            benchmarks = set(r['benchmark'] for r in rows)
            for bench in sorted(benchmarks):
                bench_rows = [r for r in rows if r['benchmark'] == bench]
                nprocs_vals = sorted(set(int(r['nprocs_requested']) for r in bench_rows))
                print(
                    f'  {experiment_type}/{bench}: '
                    f'{len(bench_rows)} runs, '
                    f'cores={nprocs_vals}'
                )


if __name__ == '__main__':
    main()
