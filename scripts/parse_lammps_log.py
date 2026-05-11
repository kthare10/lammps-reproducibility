#!/usr/bin/env python3
"""Parse LAMMPS log files to extract performance metrics.

Extracts from each log.lammps:
- Loop time, timesteps/s, Matom-step/s
- Timing breakdown (Pair%, Neigh%, Comm%, Output%, Modify%, Other%)
- Atom count, process count
- Total wall time

Output: CSV rows suitable for pandas analysis.
"""

import re
import sys
import csv
import argparse
from pathlib import Path


def parse_lammps_log(log_path):
    """Parse a single LAMMPS log file and return a dict of metrics."""
    log_path = Path(log_path)
    if not log_path.exists():
        return None

    text = log_path.read_text()
    metrics = {'log_file': str(log_path)}

    # Loop time: "Loop time of 12.3456 on 4 procs for 10000 steps with 32000 atoms"
    m = re.search(
        r'Loop time of ([\d.]+) on (\d+) procs for (\d+) steps with (\d+) atoms',
        text,
    )
    if m:
        metrics['loop_time_s'] = float(m.group(1))
        metrics['nprocs'] = int(m.group(2))
        metrics['nsteps'] = int(m.group(3))
        metrics['natoms'] = int(m.group(4))
        metrics['timesteps_per_s'] = metrics['nsteps'] / metrics['loop_time_s']
        metrics['matom_step_per_s'] = (
            metrics['natoms'] * metrics['nsteps'] / metrics['loop_time_s'] / 1e6
        )
    else:
        return None  # Incomplete run

    # Performance line: "Performance: X ns/day, Y hours/ns, Z timesteps/s"
    m = re.search(r'Performance:\s+([\d.]+)\s+ns/day', text)
    if m:
        metrics['ns_per_day'] = float(m.group(1))

    # Timing breakdown table
    # Section |  min time  |  avg time  |  max time  |%varavg| %total
    # Pair    | 0.1234     | 0.1345     | 0.1456     |   1.2 |  45.67
    timing_categories = ['Pair', 'Bond', 'Kspace', 'Neigh', 'Comm', 'Output', 'Modify', 'Other']
    for cat in timing_categories:
        m = re.search(
            rf'{cat}\s+\|\s+([\d.]+)\s+\|\s+([\d.]+)\s+\|\s+([\d.]+)\s+\|\s+([\d.]+)\s+\|\s+([\d.]+)',
            text,
        )
        if m:
            metrics[f'{cat.lower()}_min_s'] = float(m.group(1))
            metrics[f'{cat.lower()}_avg_s'] = float(m.group(2))
            metrics[f'{cat.lower()}_max_s'] = float(m.group(3))
            metrics[f'{cat.lower()}_pct'] = float(m.group(5))

    # Total wall time: "Total wall time: 0:00:12"
    m = re.search(r'Total wall time:\s+(\d+):(\d+):(\d+)', text)
    if m:
        h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3))
        metrics['wall_time_s'] = h * 3600 + mi * 60 + s

    return metrics


def main():
    parser = argparse.ArgumentParser(description='Parse LAMMPS log files')
    parser.add_argument('log_files', nargs='+', help='Path(s) to LAMMPS log files')
    parser.add_argument(
        '-o', '--output', default='-', help='Output CSV file (default: stdout)',
    )
    args = parser.parse_args()

    all_metrics = []
    for log_file in args.log_files:
        m = parse_lammps_log(log_file)
        if m:
            all_metrics.append(m)
        else:
            print(f'WARNING: Could not parse {log_file}', file=sys.stderr)

    if not all_metrics:
        print('No valid log files parsed.', file=sys.stderr)
        sys.exit(1)

    # Collect all field names
    fieldnames = []
    for m in all_metrics:
        for k in m.keys():
            if k not in fieldnames:
                fieldnames.append(k)

    # Write CSV
    out = sys.stdout if args.output == '-' else open(args.output, 'w', newline='')
    writer = csv.DictWriter(out, fieldnames=fieldnames)
    writer.writeheader()
    for m in all_metrics:
        writer.writerow(m)

    if args.output != '-':
        out.close()
        print(f'Wrote {len(all_metrics)} rows to {args.output}', file=sys.stderr)


if __name__ == '__main__':
    main()
