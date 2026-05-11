#!/bin/bash
set -euo pipefail

# =============================================================================
# LAMMPS Weak Scaling Benchmark
#
# Scales atom count proportionally with core count (~32K atoms/core for LJ/EAM).
# Uses increasing replicate factors as cores increase.
# =============================================================================

export PATH=/usr/lib64/openmpi/bin:$HOME/lammps-install/bin:$PATH
export LD_LIBRARY_PATH=/usr/lib64/openmpi/lib:${LD_LIBRARY_PATH:-}

WORK_DIR="${WORK_DIR:-$HOME/lammps-benchmarks}"
RESULTS_DIR="${RESULTS_DIR:-$HOME/lammps-benchmarks/results}"
HOSTFILE="${HOSTFILE:-$HOME/hostfile}"
REPEAT="${1:-3}"

# MPI transport: use TCP over the data-plane network, suppress OFI/PSM3
MPI_TRANSPORT="--mca btl tcp,self --mca btl_tcp_if_include 192.168.1.0/24 --mca mtl ^ofi"

# Core counts and corresponding replicate factors for weak scaling
# Target: ~32K atoms/core for LJ/EAM (base unit cell = 32K atoms at x=y=z=1)
# np=1:  1x1x1 = 1 unit   -> 32K atoms
# np=2:  2x1x1 = 2 units  -> 64K atoms
# np=4:  2x2x1 = 4 units  -> 128K atoms
# np=8:  2x2x2 = 8 units  -> 256K atoms
# np=16: 4x2x2 = 16 units -> 512K atoms
# np=32: 4x4x2 = 32 units -> 1M atoms
# np=64: 4x4x4 = 64 units -> 2M atoms
# np=96: 6x4x4 = 96 units -> 3M atoms

CORE_COUNTS=(1 2 4 8 16 32 64 96)
declare -A REPLICATE_X
declare -A REPLICATE_Y
declare -A REPLICATE_Z

REPLICATE_X[1]=1;  REPLICATE_Y[1]=1;  REPLICATE_Z[1]=1
REPLICATE_X[2]=2;  REPLICATE_Y[2]=1;  REPLICATE_Z[2]=1
REPLICATE_X[4]=2;  REPLICATE_Y[4]=2;  REPLICATE_Z[4]=1
REPLICATE_X[8]=2;  REPLICATE_Y[8]=2;  REPLICATE_Z[8]=2
REPLICATE_X[16]=4; REPLICATE_Y[16]=2; REPLICATE_Z[16]=2
REPLICATE_X[32]=4; REPLICATE_Y[32]=4; REPLICATE_Z[32]=2
REPLICATE_X[64]=4; REPLICATE_Y[64]=4; REPLICATE_Z[64]=4
REPLICATE_X[96]=6; REPLICATE_Y[96]=4; REPLICATE_Z[96]=4

# Benchmarks to run
declare -A BENCH_INPUT
BENCH_INPUT[lj]="inputs/in.lj.extended"
BENCH_INPUT[eam]="inputs/in.eam.extended"
BENCH_INPUT[rhodo]="inputs/in.rhodo.extended"
BENCH_INPUT[spce]="inputs/in.spce.extended"

BENCHMARKS=(lj eam rhodo spce)

echo "=============================================="
echo "LAMMPS Weak Scaling Benchmark"
echo "=============================================="
echo "Work dir:    ${WORK_DIR}"
echo "Results dir: ${RESULTS_DIR}"
echo "Hostfile:    ${HOSTFILE}"
echo "Repeats:     ${REPEAT}"
echo "Core counts: ${CORE_COUNTS[*]}"
echo "Benchmarks:  ${BENCHMARKS[*]}"
echo "=============================================="

for bench in "${BENCHMARKS[@]}"; do
    input_file="${BENCH_INPUT[$bench]}"

    echo ""
    echo "--- Benchmark: ${bench} ---"

    for np in "${CORE_COUNTS[@]}"; do
        rx="${REPLICATE_X[$np]}"
        ry="${REPLICATE_Y[$np]}"
        rz="${REPLICATE_Z[$np]}"

        for rep in $(seq 1 "${REPEAT}"); do
            run_dir="${RESULTS_DIR}/weak-scaling/${bench}/np${np}/rep${rep}"
            mkdir -p "${run_dir}"

            log_file="${run_dir}/log.lammps"

            # Skip if already completed
            if [ -f "${log_file}" ] && grep -q "Total wall time" "${log_file}" 2>/dev/null; then
                echo "  [SKIP] ${bench} np=${np} (x=${rx},y=${ry},z=${rz}) rep=${rep} (already done)"
                continue
            fi

            echo -n "  [RUN]  ${bench} np=${np} (x=${rx},y=${ry},z=${rz}) rep=${rep} ... "

            # Use hostfile for multi-node
            if [ "${np}" -le 32 ]; then
                RUN_MPI_OPTS="-np ${np} ${MPI_TRANSPORT}"
            else
                RUN_MPI_OPTS="--hostfile ${HOSTFILE} -np ${np} ${MPI_TRANSPORT}"
            fi

            cd "${WORK_DIR}"
            mpirun ${RUN_MPI_OPTS} \
                --bind-to core \
                --map-by core \
                lmp_mpi \
                -var x "${rx}" -var y "${ry}" -var z "${rz}" \
                -in "${input_file}" \
                -log "${log_file}" \
                > "${run_dir}/stdout.log" 2> "${run_dir}/stderr.log"

            # Check completion
            if grep -q "Total wall time" "${log_file}" 2>/dev/null; then
                loop_time=$(grep "Loop time" "${log_file}" | head -1)
                echo "OK (${loop_time})"
            else
                echo "FAILED (check ${run_dir}/stderr.log)"
            fi
        done
    done
done

echo ""
echo "=============================================="
echo "Weak scaling complete."
echo "Results in: ${RESULTS_DIR}/weak-scaling/"
echo "=============================================="
