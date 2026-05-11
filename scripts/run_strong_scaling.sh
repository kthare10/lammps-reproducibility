#!/bin/bash
set -euo pipefail

# =============================================================================
# LAMMPS Strong Scaling Benchmark
#
# Runs 4 benchmarks (LJ, EAM, Rhodopsin, SPCE) at fixed problem size
# across increasing core counts (1 to 96) with 3 repeats each.
#
# Problem sizes chosen so that np=1 runs complete in <30 minutes:
#   LJ/EAM:    x=2,y=2,z=2 => 256K atoms
#   Rhodopsin: x=1,y=1,z=1 => 32K atoms
#   SPCE:      x=2,y=2,z=2 => 36K atoms
# =============================================================================

export PATH=/usr/lib64/openmpi/bin:$HOME/lammps-install/bin:$PATH
export LD_LIBRARY_PATH=/usr/lib64/openmpi/lib:${LD_LIBRARY_PATH:-}

# Run from lammps-benchmarks/ because input files reference inputs/data.*
WORK_DIR="${WORK_DIR:-$HOME/lammps-benchmarks}"
RESULTS_DIR="${RESULTS_DIR:-$HOME/lammps-benchmarks/results}"
HOSTFILE="${HOSTFILE:-$HOME/hostfile}"
REPEAT="${1:-3}"

# MPI transport: use TCP over the data-plane network, suppress OFI/PSM3
MPI_TRANSPORT="--mca btl tcp,self --mca btl_tcp_if_include 192.168.1.0/24 --mca mtl ^ofi"

# Core counts for strong scaling
CORE_COUNTS=(1 2 4 8 16 32 48 64 80 96)

# Benchmark configurations: name, input_file, x, y, z replicate factors
declare -A BENCH_INPUT
declare -A BENCH_X
declare -A BENCH_Y
declare -A BENCH_Z

# LJ: 20*2 x 20*2 x 20*2 = 40^3 * 4 atoms/cell = 256K atoms
BENCH_INPUT[lj]="inputs/in.lj.extended"
BENCH_X[lj]=2
BENCH_Y[lj]=2
BENCH_Z[lj]=2

# EAM: same replication as LJ => 256K atoms
BENCH_INPUT[eam]="inputs/in.eam.extended"
BENCH_X[eam]=2
BENCH_Y[eam]=2
BENCH_Z[eam]=2

# Rhodopsin: base system (protein + membrane), 32K atoms
BENCH_INPUT[rhodo]="inputs/in.rhodo.extended"
BENCH_X[rhodo]=1
BENCH_Y[rhodo]=1
BENCH_Z[rhodo]=1

# SPCE: water box, replicate 2x2x2 => ~36K atoms
BENCH_INPUT[spce]="inputs/in.spce.extended"
BENCH_X[spce]=2
BENCH_Y[spce]=2
BENCH_Z[spce]=2

BENCHMARKS=(lj eam rhodo spce)

echo "=============================================="
echo "LAMMPS Strong Scaling Benchmark"
echo "=============================================="
echo "Work dir:    ${WORK_DIR}"
echo "Results dir: ${RESULTS_DIR}"
echo "Hostfile:    ${HOSTFILE}"
echo "Repeats:     ${REPEAT}"
echo "Core counts: ${CORE_COUNTS[*]}"
echo "Benchmarks:  ${BENCHMARKS[*]}"
echo "Start time:  $(date)"
echo "=============================================="

TOTAL_RUNS=0
COMPLETED_RUNS=0
FAILED_RUNS=0

for bench in "${BENCHMARKS[@]}"; do
    input_file="${BENCH_INPUT[$bench]}"
    rx="${BENCH_X[$bench]}"
    ry="${BENCH_Y[$bench]}"
    rz="${BENCH_Z[$bench]}"

    echo ""
    echo "--- Benchmark: ${bench} (x=${rx}, y=${ry}, z=${rz}) ---"

    for np in "${CORE_COUNTS[@]}"; do
        for rep in $(seq 1 "${REPEAT}"); do
            TOTAL_RUNS=$((TOTAL_RUNS + 1))
            run_dir="${RESULTS_DIR}/strong-scaling/${bench}/np${np}/rep${rep}"
            mkdir -p "${run_dir}"

            log_file="${run_dir}/log.lammps"

            # Skip if already completed
            if [ -f "${log_file}" ] && grep -q "Total wall time" "${log_file}" 2>/dev/null; then
                echo "  [SKIP] ${bench} np=${np} rep=${rep} (already done)"
                COMPLETED_RUNS=$((COMPLETED_RUNS + 1))
                continue
            fi

            echo -n "  [RUN]  ${bench} np=${np} rep=${rep} ($(date +%H:%M:%S)) ... "

            # Use hostfile for multi-node, direct for single-node
            if [ "${np}" -le 32 ]; then
                RUN_MPI_OPTS="-np ${np} ${MPI_TRANSPORT}"
            else
                RUN_MPI_OPTS="--hostfile ${HOSTFILE} -np ${np} ${MPI_TRANSPORT}"
            fi

            cd "${WORK_DIR}"
            if mpirun ${RUN_MPI_OPTS} \
                --bind-to core \
                --map-by core \
                lmp_mpi \
                -var x "${rx}" -var y "${ry}" -var z "${rz}" \
                -in "${input_file}" \
                -log "${log_file}" \
                > "${run_dir}/stdout.log" 2> "${run_dir}/stderr.log"; then

                # Check completion
                if grep -q "Total wall time" "${log_file}" 2>/dev/null; then
                    loop_time=$(grep "Loop time" "${log_file}" | head -1)
                    echo "OK (${loop_time})"
                    COMPLETED_RUNS=$((COMPLETED_RUNS + 1))
                else
                    echo "INCOMPLETE"
                    FAILED_RUNS=$((FAILED_RUNS + 1))
                fi
            else
                echo "FAILED (exit code $?)"
                FAILED_RUNS=$((FAILED_RUNS + 1))
            fi
        done
    done
done

echo ""
echo "=============================================="
echo "Strong scaling complete."
echo "End time:  $(date)"
echo "Results:   ${COMPLETED_RUNS}/${TOTAL_RUNS} completed, ${FAILED_RUNS} failed"
echo "Results in: ${RESULTS_DIR}/strong-scaling/"
echo "=============================================="
