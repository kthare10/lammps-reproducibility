#!/usr/bin/env python3
"""Generate all figures for the LAMMPS benchmarks on FABRIC.

Produces PDF and PNG versions of:
- Fig 1: Strong scaling (timesteps/s vs cores, 4-panel)
- Fig 2: Strong scaling parallel efficiency
- Fig 3: Weak scaling (time-per-timestep vs cores, 4-panel)
- Fig 4: Communication overhead breakdown (stacked bar)

Usage:
    python generate_all_figures.py [--results-dir ../results] [--figures-dir ../figures]
"""

import argparse
import os
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

# Benchmark display names and colors
BENCH_NAMES = {
    'lj': 'LJ (Lennard-Jones)',
    'eam': 'EAM (Copper)',
    'rhodo': 'Rhodopsin',
    'spce': 'SPC/E Water',
}
BENCH_COLORS = {
    'lj': '#4e79a7',
    'eam': '#f28e2b',
    'rhodo': '#e15759',
    'spce': '#76b7b2',
}
BENCH_ORDER = ['lj', 'eam', 'rhodo', 'spce']


def save_fig(fig, figures_dir, name):
    """Save figure as both PDF and PNG."""
    for ext in ['pdf', 'png']:
        path = os.path.join(figures_dir, f'{name}.{ext}')
        fig.savefig(path, dpi=300, bbox_inches='tight')
    print(f'  Saved {name}.pdf and {name}.png')


def generate_strong_scaling(results_dir, figures_dir):
    """Fig 1: Strong scaling - timesteps/s vs cores (4-panel)."""
    csv_path = os.path.join(results_dir, 'strong-scaling.csv')
    if not os.path.exists(csv_path):
        print(f'  SKIP: {csv_path} not found')
        return
    df = pd.read_csv(csv_path)

    fig, axes = plt.subplots(2, 2, figsize=(12, 10), sharex=True)
    fig.suptitle('LAMMPS Strong Scaling on FABRIC (5-node cluster, 96 cores)', fontsize=14)

    for idx, bench in enumerate(BENCH_ORDER):
        ax = axes[idx // 2][idx % 2]
        bdf = df[df['benchmark'] == bench]
        if bdf.empty:
            ax.set_title(f'{BENCH_NAMES[bench]} (no data)')
            continue

        grouped = bdf.groupby('nprocs_requested')['timesteps_per_s'].agg(['mean', 'std']).reset_index()

        ax.errorbar(
            grouped['nprocs_requested'],
            grouped['mean'],
            yerr=grouped['std'],
            marker='o',
            color=BENCH_COLORS[bench],
            linewidth=2,
            capsize=4,
            label='FABRIC',
        )

        # Ideal scaling reference line (from single-core baseline)
        if 1 in grouped['nprocs_requested'].values:
            base = grouped[grouped['nprocs_requested'] == 1]['mean'].values[0]
            cores = grouped['nprocs_requested'].values
            ax.plot(
                cores,
                base * cores,
                '--',
                color='gray',
                alpha=0.5,
                label='Ideal scaling',
            )

        ax.set_title(BENCH_NAMES[bench])
        ax.set_ylabel('Timesteps/s')
        ax.set_xscale('log', base=2)
        ax.set_yscale('log')
        ax.legend(fontsize=9)
        ax.grid(True, alpha=0.3)

    for ax in axes[1]:
        ax.set_xlabel('Number of Cores')

    fig.tight_layout()
    save_fig(fig, figures_dir, 'fig1_strong_scaling_throughput')
    plt.close(fig)


def generate_parallel_efficiency(results_dir, figures_dir):
    """Fig 2: Parallel efficiency vs cores."""
    csv_path = os.path.join(results_dir, 'strong-scaling.csv')
    if not os.path.exists(csv_path):
        print(f'  SKIP: {csv_path} not found')
        return
    df = pd.read_csv(csv_path)

    fig, ax = plt.subplots(figsize=(8, 6))
    fig.suptitle('Parallel Efficiency (Strong Scaling)', fontsize=14)

    for bench in BENCH_ORDER:
        bdf = df[df['benchmark'] == bench]
        if bdf.empty:
            continue

        grouped = bdf.groupby('nprocs_requested')['timesteps_per_s'].mean().reset_index()

        if 1 not in grouped['nprocs_requested'].values:
            continue

        base = grouped[grouped['nprocs_requested'] == 1]['timesteps_per_s'].values[0]
        grouped['efficiency'] = (
            grouped['timesteps_per_s'] / (base * grouped['nprocs_requested']) * 100
        )

        ax.plot(
            grouped['nprocs_requested'],
            grouped['efficiency'],
            marker='o',
            color=BENCH_COLORS[bench],
            linewidth=2,
            label=BENCH_NAMES[bench],
        )

    ax.axhline(y=100, color='gray', linestyle='--', alpha=0.5, label='Ideal (100%)')
    ax.axvline(x=32, color='red', linestyle=':', alpha=0.3, label='Single-node limit')
    ax.set_xlabel('Number of Cores')
    ax.set_ylabel('Parallel Efficiency (%)')
    ax.set_xscale('log', base=2)
    ax.set_ylim(0, 110)
    ax.legend()
    ax.grid(True, alpha=0.3)

    fig.tight_layout()
    save_fig(fig, figures_dir, 'fig2_parallel_efficiency')
    plt.close(fig)


def generate_weak_scaling(results_dir, figures_dir):
    """Fig 3: Weak scaling - time per timestep vs cores (4-panel)."""
    csv_path = os.path.join(results_dir, 'weak-scaling.csv')
    if not os.path.exists(csv_path):
        print(f'  SKIP: {csv_path} not found')
        return
    df = pd.read_csv(csv_path)

    fig, axes = plt.subplots(2, 2, figsize=(12, 10), sharex=True)
    fig.suptitle('LAMMPS Weak Scaling on FABRIC (atoms/core held constant)', fontsize=14)

    for idx, bench in enumerate(BENCH_ORDER):
        ax = axes[idx // 2][idx % 2]
        bdf = df[df['benchmark'] == bench]
        if bdf.empty:
            ax.set_title(f'{BENCH_NAMES[bench]} (no data)')
            continue

        # Compute time per timestep
        bdf = bdf.copy()
        bdf['time_per_step_ms'] = bdf['loop_time_s'] / bdf['nsteps'] * 1000

        grouped = bdf.groupby('nprocs_requested')['time_per_step_ms'].agg(
            ['mean', 'std']
        ).reset_index()

        ax.errorbar(
            grouped['nprocs_requested'],
            grouped['mean'],
            yerr=grouped['std'],
            marker='s',
            color=BENCH_COLORS[bench],
            linewidth=2,
            capsize=4,
            label='FABRIC',
        )

        # Ideal: flat line at single-core value
        if 1 in grouped['nprocs_requested'].values:
            base = grouped[grouped['nprocs_requested'] == 1]['mean'].values[0]
            ax.axhline(y=base, color='gray', linestyle='--', alpha=0.5, label='Ideal (flat)')

        ax.set_title(BENCH_NAMES[bench])
        ax.set_ylabel('Time per Timestep (ms)')
        ax.set_xscale('log', base=2)
        ax.legend(fontsize=9)
        ax.grid(True, alpha=0.3)

    for ax in axes[1]:
        ax.set_xlabel('Number of Cores')

    fig.tight_layout()
    save_fig(fig, figures_dir, 'fig3_weak_scaling')
    plt.close(fig)


def generate_comm_overhead(results_dir, figures_dir):
    """Fig 4: Communication overhead breakdown (stacked bar)."""
    csv_path = os.path.join(results_dir, 'strong-scaling.csv')
    if not os.path.exists(csv_path):
        print(f'  SKIP: {csv_path} not found')
        return
    df = pd.read_csv(csv_path)

    # Categories for stacked bar (in display order, bottom to top)
    categories = ['pair_pct', 'kspace_pct', 'neigh_pct', 'comm_pct', 'bond_pct', 'modify_pct', 'other_pct']
    cat_labels = ['Pair', 'Kspace', 'Neighbor', 'Comm', 'Bond', 'Modify', 'Other']
    cat_colors = ['#4e79a7', '#f28e2b', '#e15759', '#76b7b2', '#59a14f', '#edc948', '#b07aa1']

    fig, axes = plt.subplots(2, 2, figsize=(14, 10))
    fig.suptitle('LAMMPS Timing Breakdown vs Core Count (Strong Scaling)', fontsize=14)

    for idx, bench in enumerate(BENCH_ORDER):
        ax = axes[idx // 2][idx % 2]
        bdf = df[df['benchmark'] == bench]
        if bdf.empty:
            ax.set_title(f'{BENCH_NAMES[bench]} (no data)')
            continue

        # Average across repeats
        available_cats = [c for c in categories if c in bdf.columns]
        if not available_cats:
            ax.set_title(f'{BENCH_NAMES[bench]} (no timing data)')
            continue

        grouped = bdf.groupby('nprocs_requested')[available_cats].mean().reset_index()
        x = np.arange(len(grouped))
        labels = [str(int(n)) for n in grouped['nprocs_requested']]

        bottom = np.zeros(len(grouped))
        for cat, label, color in zip(available_cats, cat_labels, cat_colors):
            if cat in grouped.columns:
                values = grouped[cat].values
                ax.bar(x, values, bottom=bottom, label=label, color=color, width=0.7)
                bottom += values

        ax.set_title(BENCH_NAMES[bench])
        ax.set_ylabel('% of Total Time')
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=45)
        ax.set_xlabel('Cores')
        ax.set_ylim(0, 105)
        ax.legend(fontsize=7, loc='upper right')

    fig.tight_layout()
    save_fig(fig, figures_dir, 'fig4_communication_overhead')
    plt.close(fig)


def generate_summary_table(results_dir):
    """Print a summary table to stdout."""
    print('\n=== Performance Summary ===\n')

    for exp_type in ['strong-scaling', 'weak-scaling']:
        csv_path = os.path.join(results_dir, f'{exp_type}.csv')
        if not os.path.exists(csv_path):
            continue

        df = pd.read_csv(csv_path)
        print(f'--- {exp_type} ---')

        for bench in BENCH_ORDER:
            bdf = df[df['benchmark'] == bench]
            if bdf.empty:
                continue

            grouped = bdf.groupby('nprocs_requested').agg({
                'timesteps_per_s': ['mean', 'std'],
                'natoms': 'first',
                'loop_time_s': 'mean',
            }).reset_index()

            print(f'\n  {BENCH_NAMES[bench]}:')
            for _, row in grouped.iterrows():
                np_val = int(row['nprocs_requested'].iloc[0]) if hasattr(row['nprocs_requested'], 'iloc') else int(row[('nprocs_requested', '')])
                ts_mean = row[('timesteps_per_s', 'mean')]
                ts_std = row[('timesteps_per_s', 'std')]
                atoms = row[('natoms', 'first')]
                print(f'    np={np_val:3d}: {ts_mean:10.1f} +/- {ts_std:8.1f} timesteps/s ({int(atoms):,} atoms)')

        print()


def main():
    parser = argparse.ArgumentParser(description='Generate LAMMPS benchmark figures')
    parser.add_argument(
        '--results-dir',
        default=os.path.join(os.path.dirname(__file__), '..', 'results'),
        help='Path to results directory',
    )
    parser.add_argument(
        '--figures-dir',
        default=os.path.join(os.path.dirname(__file__), '..', 'figures'),
        help='Path to figures directory',
    )
    args = parser.parse_args()

    os.makedirs(args.figures_dir, exist_ok=True)

    print('Generating figures...')
    generate_strong_scaling(args.results_dir, args.figures_dir)
    generate_parallel_efficiency(args.results_dir, args.figures_dir)
    generate_weak_scaling(args.results_dir, args.figures_dir)
    generate_comm_overhead(args.results_dir, args.figures_dir)
    generate_summary_table(args.results_dir)


if __name__ == '__main__':
    main()
