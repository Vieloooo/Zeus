#!/usr/bin/env python3
"""Reproduce the collateral-stability numbers used in the rebuttal.

The analysis is paired: every reduction compares the AMHL, Blitz, and Zeus
metrics computed for the same successfully routed payment.  Bootstrap
intervals therefore resample complete routed-payment records rather than
resampling each protocol independently.
"""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np


REPO_ROOT = Path(__file__).resolve().parents[2]
PAYMENT_AMOUNTS = (20, 50, 100, 200)
SAMPLE_TYPES = ("uniform_samples", "weighted_samples")


@dataclass(frozen=True)
class Snapshot:
    label: str


SNAPSHOTS = (
    Snapshot("2207"),
    Snapshot("2309"),
    Snapshot("2503"),
)


@dataclass(frozen=True)
class RoutedSamples:
    hops: np.ndarray
    amhl: np.ndarray
    blitz: np.ndarray
    zeus: np.ndarray

    @property
    def size(self) -> int:
        return len(self.hops)


@dataclass(frozen=True)
class Row:
    snapshot: str
    sample_type: str
    nodes: int
    edges: int
    samples: RoutedSamples
    mean_hops_ci: tuple[float, float]
    reduction_ci: tuple[float, float]

    @property
    def mean_hops(self) -> float:
        return float(np.mean(self.samples.hops))

    @property
    def amhl_reduction(self) -> float:
        return collateral_reduction(self.samples.amhl, self.samples.zeus)

    @property
    def blitz_reduction(self) -> float:
        return collateral_reduction(self.samples.blitz, self.samples.zeus)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Report cross-snapshot path lengths and collateral reductions."
    )
    parser.add_argument(
        "--payment-usd",
        type=int,
        default=100,
        choices=PAYMENT_AMOUNTS,
        help="Payment amount for the main and confidence-interval tables.",
    )
    parser.add_argument(
        "--bootstrap-resamples",
        type=int,
        default=10_000,
        help="Number of paired bootstrap resamples (0 disables intervals).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=20_260_716,
        help="Seed used only for paired bootstrap resampling.",
    )
    parser.add_argument(
        "--results-root",
        type=Path,
        default=REPO_ROOT / "results" / "topology" / "collateral",
        help="Root containing <snapshot>/raw/raw_results_<amount>USD.json.",
    )
    return parser.parse_args()


def result_path(results_root: Path, snapshot: Snapshot, payment_usd: int) -> Path:
    return results_root / snapshot.label / "raw" / f"raw_results_{payment_usd}USD.json"


def load_result(results_root: Path, snapshot: Snapshot, payment_usd: int) -> dict:
    path = result_path(results_root, snapshot, payment_usd)
    with path.open(encoding="utf-8") as handle:
        return json.load(handle)


def extract_routed_samples(result: dict, sample_type: str) -> RoutedSamples:
    hops: list[float] = []
    amhl: list[float] = []
    blitz: list[float] = []
    zeus: list[float] = []

    for sample in result[sample_type]:
        metrics = sample.get("metrics", {})
        basic = metrics.get("Basic")
        amhl_metrics = metrics.get("LN/AMHL")
        blitz_metrics = metrics.get("Blitz")
        zeus_metrics = metrics.get("Zeus")
        if not all((basic, amhl_metrics, blitz_metrics, zeus_metrics)):
            continue

        values = (
            basic.get("path_length"),
            amhl_metrics.get("total_collateral"),
            blitz_metrics.get("total_collateral"),
            zeus_metrics.get("total_collateral"),
        )
        if any(value is None for value in values):
            continue

        hop_count, amhl_value, blitz_value, zeus_value = values
        if hop_count <= 0 or amhl_value <= 0 or blitz_value <= 0 or zeus_value <= 0:
            continue

        hops.append(float(hop_count))
        amhl.append(float(amhl_value))
        blitz.append(float(blitz_value))
        zeus.append(float(zeus_value))

    if not hops:
        raise ValueError(f"No valid routed samples found for {sample_type}")

    return RoutedSamples(
        hops=np.asarray(hops),
        amhl=np.asarray(amhl),
        blitz=np.asarray(blitz),
        zeus=np.asarray(zeus),
    )


def collateral_reduction(baseline: np.ndarray, zeus: np.ndarray) -> float:
    """Return 100 * (1 - mean(Zeus) / mean(baseline))."""

    return 100.0 * (1.0 - float(np.mean(zeus)) / float(np.mean(baseline)))


def paired_bootstrap_ci(
    samples: RoutedSamples,
    resamples: int,
    rng: np.random.Generator,
) -> tuple[tuple[float, float], tuple[float, float]]:
    if resamples <= 0:
        nan_ci = (float("nan"), float("nan"))
        return nan_ci, nan_ci

    indices = rng.integers(0, samples.size, size=(resamples, samples.size))
    boot_hops = np.mean(samples.hops[indices], axis=1)
    boot_reductions = 100.0 * (
        1.0
        - np.mean(samples.zeus[indices], axis=1)
        / np.mean(samples.amhl[indices], axis=1)
    )
    mean_hops_ci = tuple(float(x) for x in np.quantile(boot_hops, (0.025, 0.975)))
    reduction_ci = tuple(
        float(x) for x in np.quantile(boot_reductions, (0.025, 0.975))
    )
    return mean_hops_ci, reduction_ci


def build_rows(
    payment_usd: int,
    resamples: int,
    rng: np.random.Generator,
    results_root: Path,
) -> list[Row]:
    rows: list[Row] = []
    for snapshot in SNAPSHOTS:
        result = load_result(results_root, snapshot, payment_usd)
        graph_stats = result["graph_stats"]
        for sample_type in SAMPLE_TYPES:
            samples = extract_routed_samples(result, sample_type)
            mean_hops_ci, reduction_ci = paired_bootstrap_ci(samples, resamples, rng)
            rows.append(
                Row(
                    snapshot=snapshot.label,
                    sample_type=sample_type,
                    nodes=int(graph_stats["filtered_nodes"]),
                    edges=int(graph_stats["filtered_edges"]),
                    samples=samples,
                    mean_hops_ci=mean_hops_ci,
                    reduction_ci=reduction_ci,
                )
            )
    return rows


def sample_label(sample_type: str) -> str:
    return "Uniform" if sample_type == "uniform_samples" else "Liquidity-weighted"


def print_main_table(rows: Iterable[Row], payment_usd: int) -> None:
    print(f"## Main table (${payment_usd} payment)")
    print()
    print(
        "| Snapshot | Filtered graph (nodes/edges) | Sampling | "
        "Successful routes | Avg. hops | Zeus reduction vs. AMHL |"
    )
    print("|---|---:|---|---:|---:|---:|")
    for row in rows:
        print(
            f"| {row.snapshot} | {row.nodes:,}/{row.edges:,} | "
            f"{sample_label(row.sample_type)} | {row.samples.size} | "
            f"{row.mean_hops:.2f} | {row.amhl_reduction:.2f}% |"
        )
    print()


def print_ci_table(rows: Iterable[Row], resamples: int, seed: int) -> None:
    print("## Appendix table (point estimate and paired-bootstrap 95% CI)")
    print()
    print(f"Bootstrap resamples: {resamples:,}; seed: {seed}.")
    print()
    print("| Snapshot | Sampling | Avg. hops [95% CI] | Reduction [95% CI] |")
    print("|---|---|---:|---:|")
    for row in rows:
        hop_lo, hop_hi = row.mean_hops_ci
        red_lo, red_hi = row.reduction_ci
        print(
            f"| {row.snapshot} | {sample_label(row.sample_type)} | "
            f"{row.mean_hops:.3f} [{hop_lo:.3f}, {hop_hi:.3f}] | "
            f"{row.amhl_reduction:.2f}% [{red_lo:.2f}%, {red_hi:.2f}%] |"
        )
    print()


def reductions_for_all_amounts(sample_type: str, results_root: Path) -> list[float]:
    reductions: list[float] = []
    for snapshot in SNAPSHOTS:
        for payment_usd in PAYMENT_AMOUNTS:
            result = load_result(results_root, snapshot, payment_usd)
            samples = extract_routed_samples(result, sample_type)
            reductions.append(collateral_reduction(samples.amhl, samples.zeus))
    return reductions


def print_summary(rows: list[Row], results_root: Path) -> None:
    all_reductions = [row.amhl_reduction for row in rows]
    uniform = [
        row.amhl_reduction for row in rows if row.sample_type == "uniform_samples"
    ]
    weighted = [
        row.amhl_reduction for row in rows if row.sample_type == "weighted_samples"
    ]
    blitz = [row.blitz_reduction for row in rows]
    uniform_all_amounts = reductions_for_all_amounts("uniform_samples", results_root)
    weighted_all_amounts = reductions_for_all_amounts("weighted_samples", results_root)

    print("## Summary checks")
    print()
    print(
        f"- Six-condition AMHL reduction: mean {np.mean(all_reductions):.2f}%; "
        f"range {min(all_reductions):.2f}%--{max(all_reductions):.2f}%."
    )
    print(
        f"- Uniform AMHL reduction: mean {np.mean(uniform):.2f}%; "
        f"range {min(uniform):.2f}%--{max(uniform):.2f}%."
    )
    print(
        f"- Liquidity-weighted AMHL reduction: mean {np.mean(weighted):.2f}%; "
        f"range {min(weighted):.2f}%--{max(weighted):.2f}%."
    )
    print(
        "- Across all snapshots and $20--$200 payments, uniform AMHL reduction: "
        f"{min(uniform_all_amounts):.2f}%--{max(uniform_all_amounts):.2f}%."
    )
    print(
        "- Across all snapshots and $20--$200 payments, liquidity-weighted "
        f"AMHL reduction: {min(weighted_all_amounts):.2f}%--"
        f"{max(weighted_all_amounts):.2f}%."
    )
    print(
        "- Zeus reduction vs. Blitz in the stored principal-plus-routing-fee "
        f"metric: {min(blitz):.2f}%--{max(blitz):.2f}%."
    )


def main() -> None:
    args = parse_args()
    rng = np.random.default_rng(args.seed)
    rows = build_rows(
        args.payment_usd, args.bootstrap_resamples, rng, args.results_root
    )
    print_main_table(rows, args.payment_usd)
    if args.bootstrap_resamples > 0:
        print_ci_table(rows, args.bootstrap_resamples, args.seed)
    print_summary(rows, args.results_root)


if __name__ == "__main__":
    main()
