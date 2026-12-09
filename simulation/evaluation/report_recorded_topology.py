"""Read the archived Fig. 10 fee totals and recompute Table 4 counts."""

import json
from math import isclose
from pathlib import Path


TOPOLOGY = Path(__file__).resolve().parents[2] / "results" / "topology"
PLACEMENT_FIELDS = (
    "contains_two_designated_interior_relays",
    "designated_relays_sandwich_honest_relay",
)


def main() -> None:
    print("Fig. 10(a,e), USD 100 with 100 designated nodes (March 2025)")
    for sampling in ("weighted", "uniform"):
        source = TOPOLOGY / "fee_exposure" / "2503" / (
            f"multi_amount_fee_stealing_results_500_{sampling}.json"
        )
        aggregate = json.loads(source.read_text(encoding="utf-8"))["100"]["100"]
        ratio = aggregate["total_stolen_fee"] / aggregate["total_relay_fee"]
        if not isclose(ratio, aggregate["overall_stolen_ratio"]):
            raise ValueError(f"The recorded totals and ratio disagree in {source}")
        print(f"  {sampling}: {ratio:.2%} over {aggregate['total_payments']} retained routes")

    print("\nTable 4, USD | attempts | two designated interior relays | honest relay between")
    rows = []
    for source in (TOPOLOGY / "amhl").glob("*.json"):
        recorded = json.loads(source.read_text(encoding="utf-8"))
        routes = recorded["retained_routes"]
        attempts = recorded["sampling_stats"]["endpoint_pair_attempts_evaluated"]
        counts = [sum(route[field] for route in routes) for field in PLACEMENT_FIELDS]
        expected = [recorded["placement_counts"][field]["routes"] for field in PLACEMENT_FIELDS]
        if counts != expected or len(routes) != recorded["sampling_stats"]["retained_routes_after_fee_filter"]:
            raise ValueError(f"The recorded routes and counts disagree in {source}")
        rows.append((recorded["configuration"]["payment_usd"], attempts, len(routes), counts))

    if sorted(row[0] for row in rows) != [20, 50, 100, 200]:
        raise ValueError("Expected one placement record for each Table 4 payment amount")
    for amount, attempts, total, counts in sorted(rows):
        summaries = [f"{count}/{total} ({count / total:.1%})" for count in counts]
        print(f"  {amount} | {attempts:,} | {' | '.join(summaries)}")


if __name__ == "__main__":
    main()
