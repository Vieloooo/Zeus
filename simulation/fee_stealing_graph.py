import networkx as nx
import json
from tqdm import tqdm
import random
import os
import numpy as np
import matplotlib.pyplot as plt
from collections import defaultdict
import argparse

# Import necessary functions from fee_stealing.py
from fee_stealing import (
    load_graph_from_json,
    calculate_relay_fee,
    identify_corrupted_nodes,
    sample_node_pairs,
    sample_node_pairs_uniform, 
    find_cheapest_path,
    calculate_stolen_fees,
    create_filtered_graph,
    usd_to_sats
)

# Constants
PAYMENT_AMOUNTS_USD = [20, 50, 100, 200, 500, 1000]
#PAYMENT_AMOUNTS_USD = [ 1000]
NUM_SAMPLES = 500
CORRUPTION_LEVELS = [2, 5,  10, 15, 20,  30, 40, 50, 100, 200, 500]  # Top N nodes to consider corrupted


def load_aggregate_results(path):
    """Load an archived aggregate JSON in the shape expected by the plotter."""
    with open(path, "r") as handle:
        summaries = json.load(handle)

    return {
        int(payment_usd): {
            "corruption_levels": {
                int(level): {"summary": summary}
                for level, summary in payment_results.items()
            }
        }
        for payment_usd, payment_results in summaries.items()
    }

def run_multi_amount_evaluation(graph_path, output_dir):
    """Run fee stealing evaluation for multiple payment amounts and corruption levels."""
    # Load the graph
    graph = load_graph_from_json(graph_path)
    
    if not graph:
        print("Failed to load graph. Exiting.")
        return
    
    print(f"Graph loaded with {graph.number_of_nodes()} nodes and {graph.number_of_edges()} edges")
    
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
   
    corrupted_node_sets = {}
    for n in CORRUPTION_LEVELS:
        corrupted_node_sets[n] = identify_corrupted_nodes(graph, n)
        print(f"Identified top {n} nodes as corrupted")
    
    # Define sampling methods with their names for file suffixes
    sampling_methods = [
        {"function": sample_node_pairs, "name": "weighted"},
        {"function": sample_node_pairs_uniform, "name": "uniform"}
    ]
    
    # Run evaluation for each sampling method
    for sampling_method in sampling_methods:
        sample_func = sampling_method["function"]
        method_name = sampling_method["name"]
        
        print(f"\n=== Running evaluation using {method_name} sampling method ===")
        
        # Store results for all payment amounts
        all_results = {}
        
        for payment_usd in PAYMENT_AMOUNTS_USD:
            print(f"\n=== Evaluating for payment amount: ${payment_usd} USD ===")
            # Convert payment amount to satoshis
            payment_amount_sats = usd_to_sats(payment_usd)
            
            # Create filtered graph with only edges that can support the payment
            print(f"Creating filtered graph for {payment_amount_sats} sats payment...")
            filtered_graph = create_filtered_graph(graph, payment_amount_sats)
            print(f"Filtered graph has {filtered_graph.number_of_nodes()} nodes and {filtered_graph.number_of_edges()} edges")

            # Find the largest connected component to ensure paths can be found
            largest_cc = max(nx.weakly_connected_components(filtered_graph), key=len)
            if len(largest_cc) < filtered_graph.number_of_nodes():
                print(f"Warning: Graph is not fully connected. Using largest component with {len(largest_cc)} nodes")
                filtered_graph = filtered_graph.subgraph(largest_cc).copy()
            
            # Sample node pairs using the current sampling method
            print(f"Sampling {NUM_SAMPLES} node pairs using {method_name} sampling...")
            node_pairs = sample_func(filtered_graph, NUM_SAMPLES)
            
            # Prepare results structure for this payment amount
            results = {
                'payment_amount_usd': payment_usd,
                'payment_amount_sats': payment_amount_sats,
                'graph_stats': {
                    'filtered_nodes': filtered_graph.number_of_nodes(),
                    'filtered_edges': filtered_graph.number_of_edges()
                },
                'corruption_levels': {}
            }
            
            # Process each node pair
            valid_paths = 0
            for src, dst in tqdm(node_pairs, desc=f"Processing payment paths"):
                path, total_fee = find_cheapest_path(filtered_graph, src, dst, payment_amount_sats)
                
                if not path:
                    continue
                if total_fee > 0 and total_fee < payment_amount_sats/100:
                    valid_paths += 1
                else:
                    continue
                
                # For each corruption level
                for n in CORRUPTION_LEVELS:
                    corrupted_nodes = corrupted_node_sets[n]
                    stolen_fee, path_total_fee = calculate_stolen_fees(path, filtered_graph, corrupted_nodes, payment_amount_sats)
                    
                    if n not in results['corruption_levels']:
                        results['corruption_levels'][n] = {
                            'stolen_fees': [],
                            'total_fees': [],
                            'stolen_ratios': []
                        }
                    
                    if path_total_fee > 0:
                        results['corruption_levels'][n]['stolen_fees'].append(stolen_fee)
                        results['corruption_levels'][n]['total_fees'].append(path_total_fee)
                        results['corruption_levels'][n]['stolen_ratios'].append(stolen_fee / path_total_fee)
            
            print(f"Found valid paths for {valid_paths} out of {NUM_SAMPLES} payment attempts")
            
            # Calculate aggregate statistics
            for n in CORRUPTION_LEVELS:
                if n in results['corruption_levels']:
                    stolen_fees = results['corruption_levels'][n]['stolen_fees']
                    total_fees = results['corruption_levels'][n]['total_fees']
                    stolen_ratios = results['corruption_levels'][n]['stolen_ratios']
                    
                    results['corruption_levels'][n]['summary'] = {
                        'avg_stolen_fee': np.mean(stolen_fees) if stolen_fees else 0,
                        'total_stolen_fee': np.sum(stolen_fees) if stolen_fees else 0,
                        'total_relay_fee': np.sum(total_fees) if total_fees else 0,
                        'overall_stolen_ratio': np.sum(stolen_fees) / np.sum(total_fees) if total_fees and np.sum(total_fees) > 0 else 0,
                        'avg_stolen_ratio': np.mean(stolen_ratios) if stolen_ratios else 0,
                        'payments_with_stealing': sum(1 for fee in stolen_fees if fee > 0),
                        'total_payments': len(total_fees)
                    }
            
            all_results[payment_usd] = results

        # Save results to JSON file with method-specific suffix
        result_file = f"{output_dir}/multi_amount_fee_stealing_results_{NUM_SAMPLES}_{method_name}.json"
        with open(result_file, 'w') as f:
            summaries = {}
            for payment_usd, payment_results in all_results.items():
                summaries[payment_usd] = {}
                for n in CORRUPTION_LEVELS:
                    if (n in payment_results['corruption_levels'] and 
                        'summary' in payment_results['corruption_levels'][n]):
                        summary = payment_results['corruption_levels'][n]['summary']
                        summaries[payment_usd][n] = summary
            json.dump(summaries, f, default=str)
        
        print(f"Results saved to {result_file}")
        
        # Generate and save graph with method-specific suffix
        generate_stolen_ratio_graph(all_results, output_dir, method_name)

def generate_stolen_ratio_graph(all_results, output_dir, sampling_method):
    """Generate a graph showing stolen ratio vs corruption level for different payment amounts."""
    # Define font sizes matching collateral_graph.py
    label_fontsize = 28
    tick_fontsize = 24
    legend_fontsize = 28

    plt.figure(figsize=(14, 10))
    
    markers = ['o', 's', 'D', '^', 'v', '<', '>']
    colors = ['#1f77b4', '#ff7f0e', '#2ca02c', '#d62728', '#9467bd', '#8c564b', '#e377c2']
    
    for i, payment_usd in enumerate(PAYMENT_AMOUNTS_USD):
        results = all_results[payment_usd]
        
        x_values = []
        y_values = []
        
        for n in CORRUPTION_LEVELS:
            if n in results['corruption_levels'] and 'summary' in results['corruption_levels'][n]:
                summary = results['corruption_levels'][n]['summary']
                x_values.append(n)
                y_values.append(summary['overall_stolen_ratio'] * 100)  # Convert to percentage
        
        plt.plot(
            x_values, y_values,
            marker=markers[i % len(markers)],
            color=colors[i % len(colors)],
            label=f"${payment_usd} USD",
            linewidth=2.5,
            markersize=10
        )
    
    plt.xlabel('Number of Corrupted Nodes', fontsize=label_fontsize, fontweight='bold', labelpad=20)
    plt.ylabel('Collected Fee Ratio (%)', fontsize=label_fontsize, fontweight='bold')
    #plt.title(f'Fee Stealing by Corruption Level and Payment Amount ({sampling_method.capitalize()} Sampling)', fontsize=label_fontsize, fontweight='bold')
    plt.grid(True, linestyle='--', alpha=0.4)
    plt.legend(title='Payment Amount', title_fontsize=legend_fontsize, fontsize=legend_fontsize, frameon=True, facecolor='white', framealpha=0.8)
    plt.xticks(CORRUPTION_LEVELS, fontsize=tick_fontsize, fontweight='bold')
    plt.yticks(fontsize=tick_fontsize, fontweight='bold')
    plt.tight_layout()
    
    # Save the figure with method-specific suffix
    graph_file = f"{output_dir}/fee_stealing_graph_{NUM_SAMPLES}_{sampling_method}.png"
    plt.savefig(graph_file, dpi=300)
    print(f"Graph saved to {graph_file}")
    
    # Also create a second plot with log scale for corruption levels
    plt.figure(figsize=(14, 10))
    
    for i, payment_usd in enumerate(PAYMENT_AMOUNTS_USD):
        results = all_results[payment_usd]
        
        x_values = []
        y_values = []
        
        for n in CORRUPTION_LEVELS:
            if n in results['corruption_levels'] and 'summary' in results['corruption_levels'][n]:
                summary = results['corruption_levels'][n]['summary']
                x_values.append(n)
                y_values.append(summary['overall_stolen_ratio'] * 100)
        
        plt.plot(
            x_values, y_values,
            marker=markers[i % len(markers)],
            color=colors[i % len(colors)],
            label=f"${payment_usd} USD",
            linewidth=2.5,
            markersize=10
        )
    
    plt.xlabel('Number of Corrupted Nodes', fontsize=label_fontsize, fontweight='bold', labelpad=20)
    plt.ylabel('Collected Fee Ratio (%)', fontsize=label_fontsize, fontweight='bold')
    #plt.title(f'Fee Stealing by Corruption Level and Payment Amount (Log Scale, {sampling_method.capitalize()} Sampling)', fontsize=label_fontsize)
    plt.grid(True, linestyle='--', alpha=0.4)
    plt.legend(title='Payment Amount', title_fontsize=legend_fontsize, fontsize=legend_fontsize, frameon=True, facecolor='white', framealpha=0.8)
    plt.xscale('log')
    plt.xticks(fontsize=tick_fontsize, fontweight='bold')
    plt.yticks(fontsize=tick_fontsize, fontweight='bold')
    plt.tick_params(axis='both', which='major', labelsize=tick_fontsize)
    plt.tight_layout()
    
    # Save the log scale figure with method-specific suffix
    log_graph_file = f"{output_dir}/fee_stealing_graph_log_{NUM_SAMPLES}_{sampling_method}.png"
    plt.savefig(log_graph_file, dpi=300)
    print(f"Log-scale graph saved to {log_graph_file}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description='Evaluate fee stealing in Lightning Network')
    parser.add_argument('--graph', '-g', type=str, default="./Dataset/2503.json", 
                        help='Path to the JSON graph file')
    parser.add_argument('--output', '-o', type=str, default="./evaluation_results_25",
                        help='Directory to save evaluation results')
    parser.add_argument('--input-weighted', type=str,
                        help='Archived weighted aggregate JSON to plot without resampling')
    parser.add_argument('--input-uniform', type=str,
                        help='Archived uniform aggregate JSON to plot without resampling')
    parser.add_argument('--seed', type=int, help='Random seed for fresh sampling')
    args = parser.parse_args()

    if bool(args.input_weighted) != bool(args.input_uniform):
        parser.error('--input-weighted and --input-uniform must be provided together')
    if args.seed is not None:
        random.seed(args.seed)
        np.random.seed(args.seed)

    print(f"Output directory: {args.output}")
    print(f"Number of samples: {NUM_SAMPLES}")

    if args.input_weighted and args.input_uniform:
        os.makedirs(args.output, exist_ok=True)
        generate_stolen_ratio_graph(
            load_aggregate_results(args.input_weighted), args.output, "weighted"
        )
        generate_stolen_ratio_graph(
            load_aggregate_results(args.input_uniform), args.output, "uniform"
        )
    else:
        print(f"Using graph: {args.graph}")
        run_multi_amount_evaluation(args.graph, args.output)
