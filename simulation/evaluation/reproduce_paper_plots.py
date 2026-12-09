#!/usr/bin/env python3
"""Reproduce every non-transaction figure referenced by the Zeus evaluation."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
SNAPSHOTS = ("2207", "2309", "2503")
ECONOMIC_PLOTS = (
    "feasibility_exp1_plot_local_0.2_N5_X100.png",
    "feasibility_exp1_plot_local_0.2_N10_X100.png",
    "feasibility_exp1_plot_local_0.2_N20_X100.png",
    "feasibility_exp1_plot_local_0.5_N5_X100.png",
    "feasibility_exp1_plot_local_1_N5_X100.png",
    "feasibility_exp1_plot_0.2.png",
    "feasibility_exp1_plot_0.5.png",
    "feasibility_exp1_plot_1.0.png",
    "feasibility_exp2_plot_0.5.png",
    "feasibility_exp2_plot_1.0.png",
    "feasibility_exp3_plot_0.2.png",
    "feasibility_exp3_plot_0.5.png",
    "feasibility_exp3_plot_1.0.png",
    "feasibility_exp4_plot_0.2_20.png",
    "feasibility_exp4_plot_0.5_20.png",
    "feasibility_exp4_plot_1.0_20.png",
)


def run(*args: str) -> None:
    subprocess.run([sys.executable, *args], cwd=ROOT, check=True)


def expected_outputs(outdir: Path) -> list[Path]:
    economic = [outdir / "economic" / name for name in ECONOMIC_PLOTS]
    topology: list[Path] = []
    for snapshot in SNAPSHOTS:
        fee_dir = outdir / "topology" / "fee_exposure" / snapshot
        collateral_dir = outdir / "topology" / "collateral" / snapshot / "plots"
        topology.extend(
            fee_dir / f"fee_stealing_graph_log_500_{sampling}.png"
            for sampling in ("weighted", "uniform")
        )
        topology.extend(
            collateral_dir
            / f"{sampling}_samples_total_collateral_quartiles_logy_meanannot_groupedX.png"
            for sampling in ("weighted", "uniform")
        )
    return economic + topology + [
        outdir / "auxiliary" / "auxiliary_channel_capacity.pdf",
        outdir / "relay_collateral" / "blitz_zeus_collateral.pdf",
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=int, default=1, help="Workers for KFS/SPE plots.")
    parser.add_argument("--outdir", type=Path, default=Path("reproduced"))
    args = parser.parse_args()
    outdir = args.outdir.resolve()

    run(
        "simulation/griefing_factor/reproduce_paper_plots.py",
        "--jobs",
        str(args.jobs),
        "--outdir",
        str(outdir / "economic"),
    )

    for snapshot in SNAPSHOTS:
        fee_dir = Path("results/topology/fee_exposure") / snapshot
        run(
            "simulation/fee_stealing_graph.py",
            "--input-weighted",
            str(fee_dir / "multi_amount_fee_stealing_results_500_weighted.json"),
            "--input-uniform",
            str(fee_dir / "multi_amount_fee_stealing_results_500_uniform.json"),
            "--output",
            str(outdir / "topology" / "fee_exposure" / snapshot),
        )

        collateral_root = Path("results/topology/collateral") / snapshot
        collateral_args = [
            "simulation/collateral_graph.py",
            "--results-dir",
            str(collateral_root / "raw"),
            "--output-dir",
            str(outdir / "topology" / "collateral" / snapshot / "plots"),
            "--plots-only",
        ]
        if snapshot == "2309":
            collateral_args.extend(
                ("--btc-usd-rate", "82000", "--legacy-log-label")
            )
        run(*collateral_args)

    run(
        "simulation/evaluation/auxiliary_channel_capacity.py",
        "--outdir",
        str(outdir / "auxiliary"),
    )
    run(
        "simulation/evaluation/blitz_zeus_collateral.py",
        "--outdir",
        str(outdir / "relay_collateral"),
    )

    outputs = expected_outputs(outdir)
    if len(outputs) != 30:
        raise RuntimeError(f"Expected 30 paper figures, found {len(outputs)} paths")
    missing = [str(path.relative_to(outdir)) for path in outputs if not path.is_file()]
    if missing:
        raise RuntimeError("Missing generated figures: " + ", ".join(missing))
    print(f"Reproduced all 30 non-transaction evaluation figures in {outdir}.")


if __name__ == "__main__":
    main()
