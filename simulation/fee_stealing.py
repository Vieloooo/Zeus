import networkx as nx
import json
from networkx.readwrite import json_graph
from tqdm import tqdm
import random
import os
from collections import defaultdict
import numpy as np
from collateral import perturb_edge_liquidity
# Import necessary functions from collateral.py
from collateral import (
    load_graph_from_json,
    calculate_relay_fee,
    can_support_payment,
    usd_to_sats,
    create_filtered_graph
)

                             
# Constants
PAYMENT_AMOUNT_USD = 100
NUM_SAMPLES = 100
CORRUPTION_LEVELS = [2, 5, 10, 20, 50]  # Top N nodes to consider corrupted

def calculate_node_importance(graph):
    """Calculate node importance based on sum of inbound and outbound liquidity."""
    node_importance = {}
    
    for node in graph.nodes():
        # Calculate outbound liquidity
        out_edges = graph.out_edges(node, data=True)
        outbound_liquidity = sum(attr.get('htlc_maximum_msat', 0) for _, _, attr in out_edges)
        
        # Calculate inbound liquidity
        in_edges = graph.in_edges(node, data=True)
        inbound_liquidity = sum(attr.get('htlc_maximum_msat', 0) for _, _, attr in in_edges)
        
        # Total importance is sum of both
        node_importance[node] = outbound_liquidity + inbound_liquidity
    
    return node_importance

def identify_corrupted_nodes(graph, top_n):
    """Identify top N nodes by importance to consider as corrupted."""
    node_importance = calculate_node_importance(graph)
    
    # Sort nodes by importance in descending order
    sorted_nodes = sorted(node_importance.items(), key=lambda x: x[1], reverse=True)
    
    # Return top N node IDs
    return set(node_id for node_id, _ in sorted_nodes[:top_n])
def sample_node_pairs_uniform(graph, num_samples):
    """Sample source-destination node pairs uniformly at random."""
    nodes = list(graph.nodes())
    node_pairs = []
    
    for _ in range(num_samples):
        src = random.choice(nodes)
        dst = random.choice(nodes)
        
        # Ensure src and dst are different
        while src == dst:
            dst = random.choice(nodes)
        
        node_pairs.append((src, dst))
    
    return node_pairs

def sample_node_pairs(graph, num_samples):
    """Sample source-destination node pairs based on liquidity."""
    # Calculate outbound liquidity for each node
    outbound_liquidity = {}
    for node in graph.nodes():
        out_edges = graph.out_edges(node, data=True)
        outbound_sum = sum(attr.get('htlc_maximum_msat', 0) for _, _, attr in out_edges)
        outbound_liquidity[node] = max(outbound_sum, 1)  # Ensure non-zero weight
    
    # Calculate inbound liquidity for each node
    inbound_liquidity = {}
    for node in graph.nodes():
        in_edges = graph.in_edges(node, data=True)
        inbound_sum = sum(attr.get('htlc_maximum_msat', 0) for _, _, attr in in_edges)
        inbound_liquidity[node] = max(inbound_sum, 1)  # Ensure non-zero weight
    
    # Normalize weights
    total_outbound = sum(outbound_liquidity.values())
    total_inbound = sum(inbound_liquidity.values())
    
    outbound_weights = {node: val/total_outbound for node, val in outbound_liquidity.items()}
    inbound_weights = {node: val/total_inbound for node, val in inbound_liquidity.items()}
    
    # Sample nodes
    node_pairs = []
    nodes = list(graph.nodes())
    
    for _ in range(num_samples):
        src = random.choices(nodes, weights=[outbound_weights.get(node, 0) for node in nodes], k=1)[0]
        dst = random.choices(nodes, weights=[inbound_weights.get(node, 0) for node in nodes], k=1)[0]
        
        # Ensure src and dst are different
        while src == dst:
            dst = random.choices(nodes, weights=[inbound_weights.get(node, 0) for node in nodes], k=1)[0]
        
        node_pairs.append((src, dst))
    
    return node_pairs

def find_cheapest_path(graph, src, dst, amount_sats):
    """Find the cheapest path for routing a payment."""
    try:
        path = nx.dijkstra_path(graph, src, dst, 
                              weight=lambda u, v, attrs: calculate_relay_fee(attrs, amount_sats))
        
        path_edges = list(zip(path[:-1], path[1:]))
        if len(path) < 2:
            return path, 0
        path_edges = path_edges[0: -1] # the last edge does not charge fee
        total_fee = sum(calculate_relay_fee(graph[u][v], amount_sats) for u, v in path_edges)
        
        return path, total_fee
    except nx.NetworkXNoPath:
        return None, float('inf')

def calculate_stolen_fees(path, graph, corrupted_nodes, amount_sats):
    """Calculate how much relay fee can be stolen by corrupted nodes."""
    if not path or len(path) < 3:  # Need at least 3 nodes (src, relay, dst) for fee stealing
        return 0, 0
    # Convert path to list if it's not already
    path_list = list(path)
    # Calculate total relay fee along the path
    path_edges = list(zip(path_list[:-1], path_list[1:]))
    edge_fees = [calculate_relay_fee(graph[u][v], amount_sats) for u, v in path_edges]
    total_fee = sum(edge_fees[0: -1])
    
    if total_fee > 100000: 
        return 0, 0
    
    # Find positions of corrupted nodes in the path
    corrupted_positions = [i for i, node in enumerate(path_list) if node in corrupted_nodes]

    
    
    if not corrupted_positions:
        return 0,  total_fee  # No corrupted nodes in path
    
    
   
    # If there's just one corrupted node, no fee can be stolen
    if len(corrupted_positions) < 2:
        return 0, total_fee
    
    # Find leftmost and rightmost corrupted relay 
    leftmost = min(corrupted_positions)
    rightmost = max(corrupted_positions)
    if leftmost == 0 and rightmost == len(path_list) - 1:
        total_corrupted_fee = total_fee
    if leftmost == 0 and rightmost < len(path_list) - 1:
        total_corrupted_fee = sum(edge_fees[0:rightmost-1])
    if leftmost > 0 and rightmost == len(path_list) - 1:
        total_corrupted_fee = sum(edge_fees[leftmost-1:rightmost-2])
    if leftmost > 0 and rightmost < len(path_list) - 1:
        total_corrupted_fee = sum(edge_fees[leftmost-1:rightmost-1])
    
    # Calculate stolen fees (fees paid to nodes between leftmost and rightmost)
    stolen_fee = 0 
    if rightmost - leftmost <= 1: 
        stolen_fee = sum(edge_fees[leftmost+1:rightmost-1])
    return total_corrupted_fee, total_fee

def run_fee_stealing_evaluation():
    """Run the fee stealing evaluation and generate results."""
    # Load the graph
    graph_path = "./Dataset/0309_3m.json"
    graph = load_graph_from_json(graph_path)
    
    if not graph:
        print("Failed to load graph. Exiting.")
        return
    
    print(f"Graph loaded with {graph.number_of_nodes()} nodes and {graph.number_of_edges()} edges")
    
    # Convert payment amount to satoshis
    payment_amount_sats = usd_to_sats(PAYMENT_AMOUNT_USD)
    
    # Create filtered graph with only edges that can support the payment
    print(f"Creating filtered graph for {payment_amount_sats} sats payment...")
    filtered_graph = create_filtered_graph(graph, payment_amount_sats)
    print(f"Filtered graph has {filtered_graph.number_of_nodes()} nodes and {filtered_graph.number_of_edges()} edges")
    
    # Find the largest connected component to ensure paths can be found
    largest_cc = max(nx.weakly_connected_components(filtered_graph), key=len)
    if len(largest_cc) < filtered_graph.number_of_nodes():
        print(f"Warning: Graph is not fully connected. Using largest component with {len(largest_cc)} nodes")
        filtered_graph = filtered_graph.subgraph(largest_cc).copy()
    
    # Identify corrupted nodes for each corruption level
    corrupted_node_sets = {}
    for n in CORRUPTION_LEVELS:
        corrupted_node_sets[n] = identify_corrupted_nodes(filtered_graph, n)
        print(f"Identified top {n} nodes as corrupted")
    
    # Sample node pairs
    print(f"Sampling {NUM_SAMPLES} node pairs...")
    node_pairs = sample_node_pairs(filtered_graph, NUM_SAMPLES)
    
    # Prepare results structure
    results = {
        'payment_amount_usd': PAYMENT_AMOUNT_USD,
        'payment_amount_sats': payment_amount_sats,
        'graph_stats': {
            'original_nodes': graph.number_of_nodes(),
            'original_edges': graph.number_of_edges(),
            'filtered_nodes': filtered_graph.number_of_nodes(),
            'filtered_edges': filtered_graph.number_of_edges()
        },
        'corruption_levels': {},
        'individual_results': []
    }
    
    # Process each node pair
    for i, (src, dst) in enumerate(tqdm(node_pairs, desc=f"Processing payment paths")):
        path, total_fee = find_cheapest_path(filtered_graph, src, dst, payment_amount_sats)
        
        if not path:
            continue
        
        pair_result = {
            'source': src,
            'destination': dst,
            'path_length': len(path),
            'total_relay_fee': total_fee,
            'corruption_results': {}
        }
        
        # For each corruption level
        for n in CORRUPTION_LEVELS:
            corrupted_nodes = corrupted_node_sets[n]
            stolen_fee, path_total_fee = calculate_stolen_fees(path, filtered_graph, corrupted_nodes, payment_amount_sats)
            
            pair_result['corruption_results'][n] = {
                'stolen_fee': stolen_fee,
                'total_fee': path_total_fee,
                'stolen_ratio': stolen_fee / path_total_fee if path_total_fee > 0 else 0
            }
        
        results['individual_results'].append(pair_result)
        perturb_edge_liquidity(filtered_graph)
    
    # Calculate aggregate statistics
    for n in CORRUPTION_LEVELS:
        stolen_fees = [r['corruption_results'][n]['stolen_fee'] for r in results['individual_results'] 
                      if r['corruption_results'][n]['total_fee'] > 0]
        total_fees = [r['corruption_results'][n]['total_fee'] for r in results['individual_results'] 
                     if r['corruption_results'][n]['total_fee'] > 0]
        
        stolen_ratios = [r['corruption_results'][n]['stolen_ratio'] for r in results['individual_results'] 
                        if r['corruption_results'][n]['total_fee'] > 0]
        
        results['corruption_levels'][n] = {
            'avg_stolen_fee': np.mean(stolen_fees) if stolen_fees else 0,
            'median_stolen_fee': np.median(stolen_fees) if stolen_fees else 0,
            'total_stolen_fee': np.sum(stolen_fees) if stolen_fees else 0,
            'total_relay_fee': np.sum(total_fees) if total_fees else 0,
            'overall_stolen_ratio': np.sum(stolen_fees) / np.sum(total_fees) if total_fees and np.sum(total_fees) > 0 else 0,
            'avg_stolen_ratio': np.mean(stolen_ratios) if stolen_ratios else 0,
            'median_stolen_ratio': np.median(stolen_ratios) if stolen_ratios else 0,
            'payments_with_stealing': sum(1 for fee in stolen_fees if fee > 0),
            'total_payments': len(total_fees)
        }
    
    # Create output directory if it doesn't exist
    output_dir = "./evaluation_results"
    os.makedirs(output_dir, exist_ok=True)
    
    # Save results to JSON file
    result_file = f"{output_dir}/fee_stealing_results_{PAYMENT_AMOUNT_USD}USD_{NUM_SAMPLES}.json"
    with open(result_file, 'w') as f:
        json.dump(results, f, default=str)
    
    print(f"Results saved to {result_file}")
    
    # Print summary statistics
    print("\nFee Stealing Evaluation Summary:")
    print(f"Payment amount: {PAYMENT_AMOUNT_USD} USD ({payment_amount_sats} sats)")
    
    for n in CORRUPTION_LEVELS:
        stats = results['corruption_levels'][n]
        print(f"\nTop {n} corrupted nodes:")
        print(f"  Total payments analyzed: {stats['total_payments']}")
        print(f"  Payments vulnerable to fee stealing: {stats['payments_with_stealing']} ({stats['payments_with_stealing']/stats['total_payments']*100:.2f}%)")
        print(f"  Total relay fees: {stats['total_relay_fee']:.2f} sats")
        print(f"  Total stolen fees: {stats['total_stolen_fee']:.2f} sats ({stats['overall_stolen_ratio']*100:.2f}%)")
        print(f"  Average stolen ratio per payment: {stats['avg_stolen_ratio']*100:.2f}%")

if __name__ == "__main__":
    run_fee_stealing_evaluation()