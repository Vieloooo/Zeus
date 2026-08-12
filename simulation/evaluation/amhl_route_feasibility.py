#!/usr/bin/env python3
"""Sample exactly N retained LN routes and audit AMHL relay placement.

This script reuses the graph loader, routing rule, endpoint samplers, and
designated-node ranking from the original fee-stealing experiment.  Unlike the
aggregate plotting script, it keeps sampling until exactly ``target_routes``
paths pass the fee filter and stores each retained path's relay positions.
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

import networkx as nx
import numpy as np

SIMULATION_DIR = Path(__file__).resolve().parents[1]
if str(SIMULATION_DIR) not in sys.path:
    sys.path.insert(0, str(SIMULATION_DIR))

from fee_stealing import (
    calculate_stolen_fees,
    create_filtered_graph,
    find_cheapest_path,
    identify_corrupted_nodes,
    load_graph_from_json,
    sample_node_pairs,
    sample_node_pairs_uniform,
    usd_to_sats,
)


def percent(count: int, total: int) -> float:
    return 100.0 * count / total if total else 0.0


def placement_record(path, designated_nodes):
    """Return explicit AMHL placement predicates for one routed payment."""
    path = list(path)
    all_positions = [i for i, node in enumerate(path) if node in designated_nodes]
    relay_positions = [
        i for i, node in enumerate(path[1:-1], start=1)
        if node in designated_nodes
    ]

    has_two_path_nodes = len(all_positions) >= 2
    has_two_relays = len(relay_positions) >= 2
    sandwiches_any_relay = False
    sandwiches_honest_relay = False

    if has_two_relays:
        leftmost = min(relay_positions)
        rightmost = max(relay_positions)
        intermediate_positions = range(leftmost + 1, rightmost)
        sandwiches_any_relay = rightmost - leftmost >= 2
        sandwiches_honest_relay = any(
            path[i] not in designated_nodes for i in intermediate_positions
        )

    return {
        "designated_path_positions": all_positions,
        "designated_relay_positions": relay_positions,
        "contains_two_designated_path_nodes": has_two_path_nodes,
        "contains_two_designated_interior_relays": has_two_relays,
        "designated_relays_sandwich_any_relay": sandwiches_any_relay,
        "designated_relays_sandwich_honest_relay": sandwiches_honest_relay,
    }


def run(args):
    random.seed(args.seed)
    np.random.seed(args.seed)

    graph = load_graph_from_json(args.graph)
    if graph is None:
        raise RuntimeError(f"Failed to load graph: {args.graph}")

    payment_amount_sats = usd_to_sats(args.payment_usd)
    designated_nodes = identify_corrupted_nodes(graph, args.designated_nodes)

    filtered_graph = create_filtered_graph(graph, payment_amount_sats)
    largest_cc = max(nx.weakly_connected_components(filtered_graph), key=len)
    filtered_graph = filtered_graph.subgraph(largest_cc).copy()

    sample_func = (
        sample_node_pairs if args.sampling == "weighted"
        else sample_node_pairs_uniform
    )

    records = []
    attempts_evaluated = 0
    pairs_generated = 0

    while len(records) < args.target_routes:
        if attempts_evaluated >= args.max_attempts:
            raise RuntimeError(
                f"Only retained {len(records)} routes after "
                f"{attempts_evaluated} attempts"
            )

        batch_size = min(args.batch_size, args.max_attempts - attempts_evaluated)
        pairs = sample_func(filtered_graph, batch_size)
        pairs_generated += len(pairs)

        for src, dst in pairs:
            attempts_evaluated += 1
            path, total_fee = find_cheapest_path(
                filtered_graph, src, dst, payment_amount_sats
            )
            if not path:
                continue

            # This is the fee filter used by the original aggregate experiment.
            if not (total_fee > 0 and total_fee < payment_amount_sats / 100):
                continue

            legacy_captured_fee, path_total_fee = calculate_stolen_fees(
                path,
                filtered_graph,
                designated_nodes,
                payment_amount_sats,
            )
            placement = placement_record(path, designated_nodes)
            records.append({
                "source": src,
                "destination": dst,
                "path": list(path),
                "directed_hops": len(path) - 1,
                "total_relay_fee_sat": float(path_total_fee),
                "legacy_computed_captured_fee_sat": float(legacy_captured_fee),
                **placement,
            })

            if len(records) % 100 == 0:
                print(
                    f"retained={len(records)}/{args.target_routes}, "
                    f"attempts={attempts_evaluated}",
                    flush=True,
                )
            if len(records) == args.target_routes:
                break

    metric_keys = [
        "contains_two_designated_path_nodes",
        "contains_two_designated_interior_relays",
        "designated_relays_sandwich_any_relay",
        "designated_relays_sandwich_honest_relay",
    ]
    counts = {key: sum(bool(record[key]) for record in records) for key in metric_keys}
    counts["legacy_positive_computed_capture"] = sum(
        record["legacy_computed_captured_fee_sat"] > 0 for record in records
    )

    summary = {
        "configuration": {
            "graph": str(args.graph),
            "payment_usd": args.payment_usd,
            "payment_amount_sats": payment_amount_sats,
            "sampling": args.sampling,
            "designated_nodes": args.designated_nodes,
            "seed": args.seed,
            "fee_filter": "0 < total_relay_fee < payment_amount_sats / 100",
            "target_retained_routes": args.target_routes,
        },
        "graph_stats": {
            "original_nodes": graph.number_of_nodes(),
            "original_directed_edges": graph.number_of_edges(),
            "retained_component_nodes": filtered_graph.number_of_nodes(),
            "retained_component_directed_edges": filtered_graph.number_of_edges(),
            "designated_nodes_in_retained_component": sum(
                node in filtered_graph for node in designated_nodes
            ),
        },
        "sampling_stats": {
            "pairs_generated": pairs_generated,
            "endpoint_pair_attempts_evaluated": attempts_evaluated,
            "retained_routes_after_fee_filter": len(records),
        },
        "placement_counts": {
            key: {
                "routes": value,
                "percent_of_retained_routes": percent(value, len(records)),
            }
            for key, value in counts.items()
        },
        "retained_routes": records,
    }

    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps({
        "graph_stats": summary["graph_stats"],
        "sampling_stats": summary["sampling_stats"],
        "placement_counts": summary["placement_counts"],
        "output": str(output_path),
    }, indent=2))


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--graph", default="./Dataset/2503.json")
    parser.add_argument("--output", required=True)
    parser.add_argument("--payment-usd", type=int, default=100)
    parser.add_argument("--sampling", choices=("weighted", "uniform"), default="weighted")
    parser.add_argument("--designated-nodes", type=int, default=50)
    parser.add_argument("--target-routes", type=int, default=500)
    parser.add_argument("--seed", type=int, default=202503)
    parser.add_argument("--batch-size", type=int, default=1000)
    parser.add_argument("--max-attempts", type=int, default=100000)
    return parser.parse_args()


if __name__ == "__main__":
    run(parse_args())
