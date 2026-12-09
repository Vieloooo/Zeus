"""Recompute Fig. 11 and the absolute values in Table 2 of the revision."""

import argparse
import csv
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import NullFormatter

SIMULATION = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SIMULATION / "griefing_factor"))
import economic_calibration as ec

PAYMENTS = (20, 50, 100, 200, 500, 1000)
HOPS = (2, 6, 11, 20)
APY = 0.02
FEE_RATE = 2.47
K = 0.2
USD_PER_SAT = ec.BTC_PRICE_USD / ec.SATS_PER_BTC
# With t_close = Delta = 1 h, the Blitz principal has a four-hour timelock.
BLITZ_HOURS = 4


def compare(payment_usd, hops, fee_rate=FEE_RATE):
    relays = hops - 1
    x = payment_usd / USD_PER_SAT
    quote = ec.quote(n_relays=relays, x_sats=x, apy=APY, fee_rate=fee_rate, k=K)
    natural_rollback = ec.natural_dispute_cost(fee_rate, relays)
    if not ec.spe_feasible(quote, x, fee_rate) or quote.f_rollback != natural_rollback:
        raise ValueError("Comparison requires an SPE-feasible quote with no weighted rollback output")

    embedded_premium = quote.f_dust + sum(quote.relay_fees)
    incoming_premium = quote.f_dust
    peak_extra = 0.0
    zeus_collateral = 0.0
    blitz_collateral = 0.0
    for j, fee in enumerate(quote.relay_fees, start=1):
        deposit = quote.payee_deposit + (relays - j) * quote.relay_deposit_spread
        blitz_balance = x + sum(quote.relay_fees[j:])
        zeus_outgoing_balance = x + deposit + embedded_premium
        zeus_balance = zeus_outgoing_balance + incoming_premium
        peak_extra = max(peak_extra, zeus_balance - blitz_balance)
        zeus_collateral += ec.DEPOSIT_PRINCIPAL_HOURS * zeus_outgoing_balance
        zeus_collateral += ec.PREMIUM_HOURS * incoming_premium
        blitz_collateral += BLITZ_HOURS * blitz_balance
        incoming_premium += fee
    return {
        "hops": hops,
        "relays": relays,
        "payment_usd": payment_usd,
        "peak_extra_vs_blitz_usd": peak_extra * USD_PER_SAT,
        "peak_extra_share_of_payment_pct": 100 * peak_extra / x,
        "zeus_route_usd_h": zeus_collateral * USD_PER_SAT,
        "blitz_same_fees_route_usd_h": blitz_collateral * USD_PER_SAT,
        "reduction_vs_blitz_same_fees_pct": 100 * (1 - zeus_collateral / blitz_collateral),
    }


def plot(rows, destination):
    plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42})
    fig, axes = plt.subplots(1, 2, figsize=(3.55, 1.75))
    fig.subplots_adjust(left=.13, right=.98, bottom=.29, top=.80, wspace=.43)
    panels = (
        ("peak_extra_share_of_payment_pct", "Share of payment (%)", "(a) Peak extra balance per relay"),
        ("reduction_vs_blitz_same_fees_pct", "Saving vs. Blitz (%)", "(b) Time-weighted collateral"),
    )
    colors = ("tab:red", "tab:orange", "tab:green", "tab:blue")
    markers = ("o", "s", "^", "D")
    for ax, (key, ylabel, caption) in zip(axes, panels):
        for hops, color, marker in zip(HOPS, colors, markers):
            ax.plot(PAYMENTS, [rows[hops, payment][key] for payment in PAYMENTS],
                    label=f"{hops} hops", color=color, marker=marker, markersize=3, linewidth=1)
        ax.set_xscale("log")
        ax.set_xticks(PAYMENTS, labels=("20", "50", "100", "200", "500", "1k"))
        ax.xaxis.set_minor_formatter(NullFormatter())
        ax.tick_params(axis="both", labelsize=6, length=2, pad=1)
        ax.set_xlabel("Payment amount (USD)", fontsize=7, fontweight="bold", labelpad=3)
        ax.set_ylabel(ylabel, fontsize=7, fontweight="bold", labelpad=3)
        ax.text(.5, -.44, caption, transform=ax.transAxes, ha="center", va="top",
                fontsize=6.5, fontfamily="serif")
    axes[0].set_yscale("log")
    axes[0].set_yticks((.3, 1, 3, 10, 30), labels=("0.3", "1", "3", "10", "30"))
    axes[0].yaxis.set_minor_formatter(NullFormatter())
    axes[1].set_ylim(0, 26)
    axes[1].set_yticks(range(0, 26, 5))
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, ncol=4, loc="upper center", frameon=False,
               fontsize=7, handlelength=1.5, columnspacing=1.3)
    fig.savefig(destination, metadata={"CreationDate": None, "ModDate": None})
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--outdir", type=Path, default=Path("reproduced/relay_collateral"))
    outdir = parser.parse_args().outdir
    outdir.mkdir(parents=True, exist_ok=True)
    rows = {(h, x): compare(x, h) for h in HOPS for x in PAYMENTS}
    records = list(rows.values())
    with (outdir / "blitz_zeus_collateral.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=records[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(records)
    plot(rows, outdir / "blitz_zeus_collateral.pdf")


if __name__ == "__main__":
    main()
