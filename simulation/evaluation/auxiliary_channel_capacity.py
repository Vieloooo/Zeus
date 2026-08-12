#!/usr/bin/env python3
"""Evaluate Zeus's maximum per-relay auxiliary balance.

The experiment follows the capacity calibration used by the paper's economic
evaluation: each relay fee is the binding liquidity cost of all balances that
relay locks, while the relay deposit spread satisfies KFS-1 for the largest
deposit on the path. These mutually dependent values are solved as a fixed
point. The reported balance aggregates a relay's two adjacent channels and
excludes the ordinary outgoing payment amount x. It includes the relay's
deposit and embedded total premium on the outgoing channel and its incoming
premium on the other channel.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


PAYMENTS_USD = (20, 50, 100, 200, 500, 1000)
APYS_PERCENT = (1, 2, 10, 20, 30)
FEE_RATES_SAT_VB = (0.1, 1, 2.47, 5, 10)

BTC_PRICE_USD = 93_000
SATS_PER_BTC = 100_000_000
N_RELAYS = 5
BLOCK_MINUTES = 10
DELTA_BLOCKS = 6
T_CLOSE_BLOCKS = 6
T_BLOCKS = T_CLOSE_BLOCKS + 2 * DELTA_BLOCKS
PREMIUM_BLOCKS = T_BLOCKS + DELTA_BLOCKS
EPSILON_SATS = 1


def period_rate(apy_percent: float, blocks: int) -> float:
    """Convert APY to the effective rate over ``blocks`` Bitcoin blocks."""
    hours = blocks * BLOCK_MINUTES / 60
    return math.expm1(math.log1p(apy_percent / 100) * hours / (365 * 24))


def evaluate(payment_usd: float, apy_percent: float, fee_rate: float) -> dict[str, float]:
    x_sats = payment_usd / BTC_PRICE_USD * SATS_PER_BTC
    principal_rate = period_rate(apy_percent, T_BLOCKS)
    premium_rate = period_rate(apy_percent, PREMIUM_BLOCKS)

    rollback_fee_sats = fee_rate * (154 + 43 * N_RELAYS) + (N_RELAYS + 1) * EPSILON_SATS
    dust_enforcement_sats = 391 * fee_rate
    padding_fee_sats = dust_enforcement_sats

    # Jointly solve the binding fees f_i=LC(U_i) and the KFS-1 deposit spread.
    relay_fees_sats = [principal_rate * x_sats for _ in range(N_RELAYS)]
    for _ in range(200):
        total_relay_fee_sats = sum(relay_fees_sats)
        payee_deposit_sats = max(
            rollback_fee_sats + dust_enforcement_sats - total_relay_fee_sats,
            dust_enforcement_sats + total_relay_fee_sats,
        )
        relay_deposit_sats = (
            principal_rate
            * payee_deposit_sats
            / (1 - principal_rate * (N_RELAYS - 1))
        )
        principal_balance_sats = x_sats + padding_fee_sats + total_relay_fee_sats
        next_fees = []
        incoming_premium_sats = padding_fee_sats
        for relay_index in range(1, N_RELAYS + 1):
            deposit_sats = (
                payee_deposit_sats
                + (N_RELAYS - relay_index) * relay_deposit_sats
            )
            next_fees.append(
                principal_rate * (deposit_sats + principal_balance_sats)
                + premium_rate * incoming_premium_sats
            )
            incoming_premium_sats += relay_fees_sats[relay_index - 1]
        error = max(
            abs(new - old) for new, old in zip(next_fees, relay_fees_sats)
        )
        relay_fees_sats = next_fees
        if error <= 1e-11 * max(1.0, max(relay_fees_sats)):
            break
    else:
        raise RuntimeError("Binding relay-fee fixed point did not converge")

    total_relay_fee_sats = sum(relay_fees_sats)
    payee_deposit_sats = max(
        rollback_fee_sats + dust_enforcement_sats - total_relay_fee_sats,
        dust_enforcement_sats + total_relay_fee_sats,
    )
    relay_deposit_sats = (
        principal_rate
        * payee_deposit_sats
        / (1 - principal_rate * (N_RELAYS - 1))
    )
    binding_padding_sats = max(dust_enforcement_sats - total_relay_fee_sats, 0)
    total_premium_sats = padding_fee_sats + total_relay_fee_sats

    auxiliary_by_relay = []
    incoming_premium_sats = padding_fee_sats
    for relay_index in range(1, N_RELAYS + 1):
        deposit_sats = payee_deposit_sats + (N_RELAYS - relay_index) * relay_deposit_sats
        auxiliary_by_relay.append(deposit_sats + incoming_premium_sats + total_premium_sats)
        incoming_premium_sats += relay_fees_sats[relay_index - 1]

    peak_relay_auxiliary_sats = max(auxiliary_by_relay)
    peak_relay_auxiliary_usd = peak_relay_auxiliary_sats / SATS_PER_BTC * BTC_PRICE_USD
    individual_rationality = x_sats >= rollback_fee_sats + dust_enforcement_sats
    offchain_efficiency = total_relay_fee_sats <= 154 * fee_rate

    return {
        "payment_usd": payment_usd,
        "apy_percent": apy_percent,
        "fee_rate_sat_vbyte": fee_rate,
        "n_relays": N_RELAYS,
        "principal_lock_hours": T_BLOCKS * BLOCK_MINUTES / 60,
        "premium_lock_hours": PREMIUM_BLOCKS * BLOCK_MINUTES / 60,
        "min_relay_fee_sats": min(relay_fees_sats),
        "max_relay_fee_sats": max(relay_fees_sats),
        "total_relay_fee_sats": total_relay_fee_sats,
        "binding_padding_sats": binding_padding_sats,
        "padding_fee_sats": padding_fee_sats,
        "payee_deposit_sats": payee_deposit_sats,
        "relay_deposit_sats": relay_deposit_sats,
        "total_premium_sats": total_premium_sats,
        "peak_relay_auxiliary_sats": peak_relay_auxiliary_sats,
        "peak_relay_auxiliary_usd": peak_relay_auxiliary_usd,
        "peak_relay_auxiliary_percent_of_payment": 100 * peak_relay_auxiliary_usd / payment_usd,
        "spe_individual_rationality": individual_rationality,
        "spe_offchain_efficiency": offchain_efficiency,
        "spe_feasible": individual_rationality and offchain_efficiency,
    }


def make_plot(rows: list[dict[str, float]], output_base: Path) -> None:
    colors = ("#0072B2", "#56B4E9", "#009E73", "#E69F00", "#D55E00")
    markers = ("o", "s", "^", "D", "P")
    plt.rcParams.update(
        {
            "font.size": 6.2,
            "axes.labelsize": 6.5,
            "axes.titlesize": 6.5,
            "legend.fontsize": 5.5,
            "xtick.labelsize": 5.8,
            "ytick.labelsize": 5.8,
            "pdf.fonttype": 42,
            "ps.fonttype": 42,
        }
    )
    fig, axes = plt.subplots(1, 2, figsize=(3.45, 2.05), constrained_layout=True)

    for apy, color, marker in zip(APYS_PERCENT, colors, markers):
        subset = sorted(
            (
                row
                for row in rows
                if row["apy_percent"] == apy and row["fee_rate_sat_vbyte"] == 2.47
            ),
            key=lambda row: row["payment_usd"],
        )
        axes[0].plot(
            [row["payment_usd"] for row in subset],
            [row["peak_relay_auxiliary_percent_of_payment"] for row in subset],
            color=color,
            marker=marker,
            linewidth=1.35,
            markersize=3.5,
            label=f"{apy}% APY",
        )
        infeasible = [row for row in subset if not row["spe_feasible"]]
        if infeasible:
            axes[0].scatter(
                [row["payment_usd"] for row in infeasible],
                [row["peak_relay_auxiliary_percent_of_payment"] for row in infeasible],
                marker=marker,
                facecolors="white",
                edgecolors=color,
                linewidths=1.1,
                s=22,
                zorder=4,
            )
    axes[0].set_xscale("log")
    axes[0].set_yscale("log")
    axes[0].set_xticks(PAYMENTS_USD, [str(value) for value in PAYMENTS_USD])
    axes[0].set_xlabel("Payment amount (USD)")
    axes[0].set_ylabel("Auxiliary balance / payment (%)")
    axes[0].set_title("(a) Fee rate:\n2.47 sat/vByte")
    axes[0].grid(axis="y", color="#d9d9d9", linewidth=0.55)

    for apy, color, marker in zip(APYS_PERCENT, colors, markers):
        subset = sorted(
            (
                row
                for row in rows
                if row["apy_percent"] == apy and row["payment_usd"] == 100
            ),
            key=lambda row: row["fee_rate_sat_vbyte"],
        )
        axes[1].plot(
            [row["fee_rate_sat_vbyte"] for row in subset],
            [row["peak_relay_auxiliary_usd"] for row in subset],
            color=color,
            marker=marker,
            linewidth=1.35,
            markersize=3.5,
            label=f"{apy}% APY",
        )
        infeasible = [row for row in subset if not row["spe_feasible"]]
        if infeasible:
            axes[1].scatter(
                [row["fee_rate_sat_vbyte"] for row in infeasible],
                [row["peak_relay_auxiliary_usd"] for row in infeasible],
                marker=marker,
                facecolors="white",
                edgecolors=color,
                linewidths=1.1,
                s=22,
                zorder=4,
            )
    axes[1].set_xscale("log")
    axes[1].set_yscale("log")
    axes[1].set_xticks(FEE_RATES_SAT_VB, [str(value) for value in FEE_RATES_SAT_VB])
    axes[1].set_xlabel("On-chain fee rate (sat/vByte)")
    axes[1].set_ylabel("Per-relay auxiliary balance (USD)")
    axes[1].set_title("(b) Payment amount:\n100 USD")
    axes[1].grid(axis="y", which="both", color="#d9d9d9", linewidth=0.55)
    axes[1].text(
        0.03,
        0.96,
        "Hollow: outside SPE region",
        transform=axes[1].transAxes,
        ha="left",
        va="top",
        fontsize=5.2,
    )

    for axis in axes:
        axis.spines["top"].set_visible(False)
        axis.spines["right"].set_visible(False)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles,
        labels,
        ncol=3,
        frameon=False,
        loc="outside upper center",
        handlelength=1.4,
        columnspacing=0.8,
    )

    fig.savefig(output_base.with_suffix(".pdf"), bbox_inches="tight")
    fig.savefig(output_base.with_suffix(".png"), dpi=300, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, default=Path(__file__).resolve().parent)
    args = parser.parse_args()
    args.outdir.mkdir(parents=True, exist_ok=True)

    rows = [
        evaluate(payment, apy, fee_rate)
        for payment in PAYMENTS_USD
        for apy in APYS_PERCENT
        for fee_rate in FEE_RATES_SAT_VB
    ]
    if len(rows) != 150:
        raise RuntimeError("The configured 6 x 5 x 5 grid must contain exactly 150 rows.")

    csv_path = args.outdir / "auxiliary_channel_capacity.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=list(rows[0]), lineterminator="\n"
        )
        writer.writeheader()
        writer.writerows(rows)

    make_plot(rows, args.outdir / "auxiliary_channel_capacity")

    representative = next(
        row
        for row in rows
        if row["payment_usd"] == 100
        and row["apy_percent"] == 2
        and row["fee_rate_sat_vbyte"] == 2.47
    )
    feasible_rows = [row for row in rows if row["spe_feasible"]]
    summary = {
        "grid_rows": len(rows),
        "spe_feasible_rows": len(feasible_rows),
        "spe_infeasible_rows": len(rows) - len(feasible_rows),
        "peak_relay_auxiliary_usd_range": [
            min(row["peak_relay_auxiliary_usd"] for row in rows),
            max(row["peak_relay_auxiliary_usd"] for row in rows),
        ],
        "peak_relay_auxiliary_percent_range": [
            min(row["peak_relay_auxiliary_percent_of_payment"] for row in rows),
            max(row["peak_relay_auxiliary_percent_of_payment"] for row in rows),
        ],
        "feasible_peak_relay_auxiliary_usd_range": [
            min(row["peak_relay_auxiliary_usd"] for row in feasible_rows),
            max(row["peak_relay_auxiliary_usd"] for row in feasible_rows),
        ],
        "feasible_peak_relay_auxiliary_percent_range": [
            min(row["peak_relay_auxiliary_percent_of_payment"] for row in feasible_rows),
            max(row["peak_relay_auxiliary_percent_of_payment"] for row in feasible_rows),
        ],
        "representative_100usd_2apy_2.47satvb": representative,
    }
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
