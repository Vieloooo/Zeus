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
    generated = sorted(args.outdir.glob("feasibility_*.png"))
    if len(generated) != 16:
        raise RuntimeError(f"expected 16 paper plots, found {len(generated)}")
    print(f"Reproduced {len(generated)} paper plots in {args.outdir}")


if __name__ == "__main__":
    main()
