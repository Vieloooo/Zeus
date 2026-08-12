#!/usr/bin/env python3
"""Plot the joint SPE/KFS-2 payment interval."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FuncFormatter

from economic_calibration import BTC_PRICE_USD, SATS_PER_BTC, joint_payment_interval


FEE_RATES = (0.1, 0.5, 1, 2, 5, 10)
COLORS = ("#d62728", "#ff7f0e", "#2ca02c", "#1f77b4", "#9467bd", "#8c564b")


def plot(k: float, n_relays: int, outdir: Path) -> None:
    apys = np.logspace(np.log10(0.01), np.log10(0.30), 700)
    plt.figure(figsize=(14, 10))
    for fee_rate, color in zip(FEE_RATES, COLORS):
        lower, upper = [], []
        for apy in apys:
            interval = joint_payment_interval(
                n_relays=n_relays,
                fee_rate=fee_rate,
                apy=float(apy),
                k=k,
            )
            if interval is None:
                lower.append(np.nan)
                upper.append(np.nan)
            else:
                low_sats, high_sats = interval
                lower.append(low_sats / SATS_PER_BTC * BTC_PRICE_USD)
                upper.append(high_sats / SATS_PER_BTC * BTC_PRICE_USD)
        plt.plot(apys * 100, upper, label=f"fr = {fee_rate:g} upper",
                 linewidth=4, color=color)
        plt.plot(apys * 100, lower, label=f"fr = {fee_rate:g} lower",
                 linewidth=4, linestyle="--", color=color)

    plt.xscale("log")
    plt.yscale("log")
    plt.gca().xaxis.set_major_formatter(
        FuncFormatter(lambda value, _: f"{value:.0f}%")
    )
    plt.xlabel("Liquidity rate (APY)", fontsize=28, fontweight="bold")
    plt.ylabel("Feasible payment amount (USD)", fontsize=28, fontweight="bold")
    plt.legend(fontsize=20)
    plt.grid(True, which="both", linestyle="-", linewidth=0.5, alpha=0.3)
    axis = plt.gca()
    for side in ("top", "bottom", "left", "right"):
        axis.spines[side].set_linewidth(2)
    plt.xticks(fontsize=24, fontweight="bold")
    plt.yticks(fontsize=24, fontweight="bold")
    plt.tight_layout()
    outdir.mkdir(parents=True, exist_ok=True)
    destination = outdir / f"feasibility_exp4_plot_{k}_{n_relays}.png"
    plt.savefig(destination, dpi=300, bbox_inches="tight")
    plt.close()
    print(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=float, default=0.2)
    parser.add_argument("--n", type=int, default=20)
    parser.add_argument("--outdir", type=Path, default=Path("results/economic"))
    args = parser.parse_args()
    plot(args.k, args.n, args.outdir)
