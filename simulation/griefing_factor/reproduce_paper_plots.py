#!/usr/bin/env python3
"""Reproduce the 16 KFS/SPE figures referenced by the paper."""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys


HERE = Path(__file__).resolve().parent


def commands(outdir: Path) -> list[list[str]]:
    python = sys.executable
    common = ["--outdir", str(outdir)]
    return [
        [python, str(HERE / "solve_experiment_1_local.py"), "--k", "0.2", "--n", "5", "--payment", "100", *common],
        [python, str(HERE / "solve_experiment_1_local.py"), "--k", "0.2", "--n", "10", "--payment", "100", *common],
        [python, str(HERE / "solve_experiment_1_local.py"), "--k", "0.2", "--n", "20", "--payment", "100", *common],
        [python, str(HERE / "solve_experiment_1_local.py"), "--k", "0.5", "--n", "5", "--payment", "100", *common],
        [python, str(HERE / "solve_experiment_1_local.py"), "--k", "1", "--n", "5", "--payment", "100", *common],
        *[
            [python, str(HERE / "solve_experiment_1.py"), "--k", k, *common]
            for k in ("0.2", "0.5", "1.0")
        ],
        *[
            [python, str(HERE / "solve_experiment_2.py"), "--k", k, *common]
            for k in ("0.5", "1.0")
        ],
        *[
            [python, str(HERE / "solve_experiment_3.py"), "--k", k, *common]
            for k in ("0.2", "0.5", "1.0")
        ],
        *[
            [python, str(HERE / "solve_experiment_4.py"), "--k", k, "--n", "20", *common]
            for k in ("0.2", "0.5", "1.0")
        ],
    ]


def run(command: list[str]) -> None:
    print("+", " ".join(command), flush=True)
    subprocess.run(command, check=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--outdir", type=Path, default=Path("results/economic"))
    parser.add_argument("--jobs", type=int, default=1)
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("--jobs must be positive")
    args.outdir.mkdir(parents=True, exist_ok=True)
    work = commands(args.outdir)
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        list(pool.map(run, work))
    expected = {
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
    }
    missing = sorted(name for name in expected if not (args.outdir / name).is_file())
    if missing:
        raise RuntimeError(f"missing reproduced plots: {', '.join(missing)}")
    print(f"Reproduced {len(expected)} paper plots in {args.outdir}")


if __name__ == "__main__":
    main()
