#!/usr/bin/env python3
"""Plot the global KFS-3 weighted redeem-output bound."""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from economic_calibration import (
    BTC_PRICE_USD,
    SATS_PER_BTC,
    max_spe_payment,
    natural_dispute_cost,
    weighted_output,
)
from solve_experiment_1 import APYS, COLORS, N_MAX, _decorate_axes


def plot(k: float, outdir: Path) -> None:
    fee_rates = np.logspace(np.log10(0.1), np.log10(500), 900)
    plt.figure(figsize=(14, 10))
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
                if result is None:
                    continue
                _, quote = result
                required = quote.liquidity_cost_total / k
                value, _, _ = weighted_output(
                    required,
                    natural_dispute_cost(float(fee_rate), n_relays),
                    float(fee_rate),
                )
                bound = max(bound, value)
            values.append(bound / SATS_PER_BTC * BTC_PRICE_USD)
        plt.plot(fee_rates, values, label=f"APY = {100 * apy:g}%",
                 linewidth=6, color=color)

    plt.xscale("log")
    _decorate_axes("Weighted output value (USD)")
    outdir.mkdir(parents=True, exist_ok=True)
    destination = outdir / f"feasibility_exp2_plot_{k}.png"
    plt.savefig(destination, dpi=300, bbox_inches="tight")
    plt.close()
    print(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--k", type=float, default=0.2)
    parser.add_argument("--outdir", type=Path, default=Path("results/economic"))
    args = parser.parse_args()
    plot(args.k, args.outdir)
