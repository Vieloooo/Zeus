#!/usr/bin/env python3
"""Plot the local KFS-2 weighted rollback-output bound."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from economic_calibration import BTC_PRICE_USD, SATS_PER_BTC, quote
from solve_experiment_1 import APYS, COLORS, _decorate_axes


def k_label(k: float) -> str:
    return str(int(k)) if float(k).is_integer() else str(k)


def plot(
    k: float, n_relays: int, payment_usd: float, outdir: Path
) -> dict[float, float]:
    x_sats = payment_usd / BTC_PRICE_USD * SATS_PER_BTC
    fee_rates = np.logspace(np.log10(0.1), np.log10(500), 900)
    plt.figure(figsize=(14, 10))
    maxima = {}
    for apy, color in zip(APYS, COLORS):
        values = []
        for fee_rate in fee_rates:
            result = quote(
                n_relays=n_relays,
                x_sats=x_sats,
                fee_rate=float(fee_rate),
                apy=apy,
                k=k,
            )
            values.append(result.rollback_output_value / SATS_PER_BTC * BTC_PRICE_USD)
        maxima[apy] = max(values)
        plt.plot(fee_rates, values, label=f"APY = {100 * apy:g}%",
                 linewidth=6, color=color)

    plt.xscale("log")
    _decorate_axes("Weighted output value (USD)")
    outdir.mkdir(parents=True, exist_ok=True)
    destination = outdir / (
        f"feasibility_exp1_plot_local_{k_label(k)}_N{n_relays}_X{payment_usd:g}.png"
    )
    plt.savefig(destination, dpi=300, bbox_inches="tight")
    plt.close()
    print(destination)
    for apy, maximum in maxima.items():
        print(f"APY={100 * apy:g}% max={maximum:.6f} USD")
    return maxima


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=float, default=0.2)
    parser.add_argument("--n", type=int, default=5)
    parser.add_argument("--payment", type=float, default=100)
    parser.add_argument("--outdir", type=Path, default=Path("results/economic"))
    args = parser.parse_args()
    plot(args.k, args.n, args.payment, args.outdir)
