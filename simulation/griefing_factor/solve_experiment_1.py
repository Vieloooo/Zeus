#!/usr/bin/env python3
"""Plot the global KFS-2 weighted rollback-output bound."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from economic_calibration import BTC_PRICE_USD, SATS_PER_BTC, max_spe_payment


APYS = (0.01, 0.05, 0.10, 0.20, 0.30)
COLORS = ("#d62728", "#ff7f0e", "#2ca02c", "#1f77b4", "#9467bd")
N_MAX = 20


def plot(k: float, outdir: Path) -> dict[float, float]:
    fee_rates = np.logspace(np.log10(0.1), np.log10(500), 900)
    plt.figure(figsize=(14, 10))
    maxima = {}
    for apy, color in zip(APYS, COLORS):
        values = []
        for fee_rate in fee_rates:
            bound = 0.0
            for n_relays in range(1, N_MAX + 1):
                result = max_spe_payment(
                    n_relays=n_relays,
                    fee_rate=float(fee_rate),
                    apy=apy,
                    k=k,
                )
                if result is not None:
                    _, quote = result
                    bound = max(bound, quote.rollback_output_value)
            values.append(bound / SATS_PER_BTC * BTC_PRICE_USD)
        maxima[apy] = max(values)
        plt.plot(fee_rates, values, label=f"APY = {100 * apy:g}%",
                 linewidth=6, color=color)

    plt.xscale("log")
    _decorate_axes("Weighted output value (USD)")
    destination = outdir / f"feasibility_exp1_plot_{k}.png"
    outdir.mkdir(parents=True, exist_ok=True)
    plt.savefig(destination, dpi=300, bbox_inches="tight")
    plt.close()
    print(destination)
    for apy, maximum in maxima.items():
        print(f"APY={100 * apy:g}% max={maximum:.6f} USD")
    return maxima


def _decorate_axes(ylabel: str) -> None:
    plt.axvline(2.47, color="gray", linestyle="--", linewidth=4, alpha=0.7)
    plt.text(2.47, 0.4, " Avg", rotation=90, va="center", color="gray",
             fontsize=20, fontweight="bold",
             transform=plt.gca().get_xaxis_transform())
    plt.axvline(9, color="black", linestyle="--", linewidth=4, alpha=0.7)
    plt.text(9, 0.4, " P99", rotation=90, va="center", color="black",
             fontsize=20, fontweight="bold",
             transform=plt.gca().get_xaxis_transform())
    plt.xlabel("On-chain fee rate (sat/vByte)", fontsize=28, fontweight="bold")
    plt.ylabel(ylabel, fontsize=28, fontweight="bold")
    plt.legend(fontsize=28)
    axis = plt.gca()
    for side in ("top", "bottom", "left", "right"):
        axis.spines[side].set_linewidth(2)
    plt.xticks(fontsize=24, fontweight="bold")
    plt.yticks(fontsize=24, fontweight="bold")
    plt.tight_layout()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=float, default=0.2)
    parser.add_argument("--outdir", type=Path, default=Path("results/economic"))
    args = parser.parse_args()
    plot(args.k, args.outdir)
