import networkx as nx
import json
from networkx.readwrite import json_graph
from tqdm import tqdm
import random
import os
import argparse

# Constants
DELTA = 18  # Blocks minimal safe linear gap, approximately 13h)
Block_Delay = 6 # 6 blocks per hour
PROTOCOLS = ["LN/AMHL", "Blitz", "Zeus"]
#PAYMENT_AMOUNTS = [ 20, 50, 100, 200]  # USD
PAYMENT_AMOUNTS = [ 20, 50, 100, 200]  # USD
FAILURE_RATES = [0.01, 0.05, 0.1, 0.2]
NUM_SAMPLES = 500
BTC_USD_RATE = 93000  # BTC price in USD 
T_close =  6 # 6 blocks (1 hours)
T_splicing = 6 # 6 blocks (1 hours)

# Convert USD to satoshis
def usd_to_sats(usd_amount):
    btc_amount = usd_amount / BTC_USD_RATE
    return int(btc_amount * 100_000_000)  # 1 BTC = 100,000,000 sats

# Load graph from JSON file
def load_graph_from_json(file_path):
    try:
        with open(file_path, 'r') as f:
            data = json.load(f)
            graph = json_graph.adjacency_graph(data, directed=True)
            return graph
    except FileNotFoundError:
        print(f"Error: The file {file_path} does not exist.")
    except json.JSONDecodeError:
        print("Error: Failed to decode JSON from the file.")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
    return None

# Calculate relay fee for an edge given an amount in sats
def calculate_relay_fee(edge_attrs, amount_sats):
    amount_msat = amount_sats * 1000
    fee_base_msat = edge_attrs.get('fee_base_msat', 0)
    fee_proportional_millionths = edge_attrs.get('fee_proportional_millionths', 0)
    
    fee_msat = fee_base_msat + (amount_msat * fee_proportional_millionths) // 1_000_000
    return fee_msat / 1000  # Convert back to sats
    
# Check if an edge can support a payment of given amount
def can_support_payment(edge_attrs, amount_sats):
    amount_msat = amount_sats * 1000
    htlc_min_msat = edge_attrs.get('htlc_minimim_msat', 0)
    htlc_max_msat = edge_attrs.get('htlc_maximum_msat', float('inf'))
    
    return htlc_min_msat <= amount_msat <= htlc_max_msat

# Define edge weight function for path finding (based on fees)
def edge_weight_function(u, v, edge_attrs, amount_sats):
    if not can_support_payment(edge_attrs, amount_sats):
        return float('inf')
    
    return calculate_relay_fee(edge_attrs, amount_sats)

# Sample source and destination nodes based on liquidity
def sample_nodes_by_liquidity(graph, num_samples):
    # Calculate outbound liquidity for each node as sum of htlc_maximum_msat on outgoing edges
    outbound_liquidity = {}
    for node in graph.nodes():
        out_edges = graph.out_edges(node, data=True)
        outbound_sum = sum(attr.get('htlc_maximum_msat', 0) for _, _, attr in out_edges)
        outbound_liquidity[node] = max(outbound_sum, 1)  # Ensure non-zero weight
    
    # Calculate inbound liquidity for each node as sum of htlc_maximum_msat on incoming edges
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

# Sample nodes uniformly
def sample_nodes_uniform(graph, num_samples):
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

# Find cheapest path for a payment amount
def find_cheapest_path(graph, src, dst, amount_sats):
    # Define a custom weight function for the specific amount
    def weight_func(u, v, attrs):
        return edge_weight_function(u, v, attrs, amount_sats)
    
    try:
        path = nx.dijkstra_path(graph, src, dst, weight=weight_func)
        path_edges = list(zip(path[:-1], path[1:]))
        
        # Calculate total fee along the path
        total_fee = sum(calculate_relay_fee(graph[u][v], amount_sats) for u, v in path_edges)
        
        return path, total_fee
    except nx.NetworkXNoPath:
        return None, float('inf')

def calculate_protocol_metrics(path, amount_sats, graph):
    if not path:
        return {proto: {'total_collateral': None, 'relay_fee': None} for proto in PROTOCOLS}
    
    path_length = len(path) - 1  # Number of edges
    path_edges = list(zip(path[:-1], path[1:]))
    relay_fees = [calculate_relay_fee(graph[u][v], amount_sats) for u, v in path_edges]
    total_relay_fee = sum(relay_fees)
    if total_relay_fee > 1000:
        print(f"Warning: Total relay fee exceeds on-chain fee ({total_relay_fee} sats for {amount_sats} sats payment")
        return {proto: {'total_collateral': None, 'relay_fee': None} for proto in PROTOCOLS}
              
    # Calculate edge-by-edge collateral
    edge_collaterals = []
    edge_funds = []
    for i, (u, v) in enumerate(path_edges):
        edge_fee = relay_fees[i]
        total_edge_fee_i = sum(relay_fees[i:])  # Total fee from edge i to the end of the path
        # For edge i, collateral = DELTA * (N-i+1) * (amount + relay_fee)
        remaining_edges = path_length - i  # N-i+1 where i is 0-indexed
        edge_collateral = DELTA * remaining_edges * (amount_sats +  total_edge_fee_i)
        edge_collaterals.append(edge_collateral)
    
    total_collateral = sum(edge_collaterals)
    edge_funds = []
    for i, (u, v) in enumerate(path_edges):
        edge_fee = relay_fees[i]
        total_edge_fee_i = sum(relay_fees[i:])  # Total fee from edge i to the end of the path
        # For edge i, collateral = DELTA * (N-i+1) * (amount + relay_fee)
        remaining_edges = path_length - i  # N-i+1 where i is 0-indexed
        edge_collateral = DELTA * remaining_edges * (amount_sats +  total_edge_fee_i)
        edge_collaterals.append(edge_collateral)
        # add (amount_sats +  total_edge_fee_i) to edge_funds[i]
        edge_funds.append(amount_sats + total_edge_fee_i)
    
    metrics = {}
    
   
    
    metrics["Basic"] = {
        'path_length': path_length,
        'relay_fee': total_relay_fee, 
    }
    metrics["LN/AMHL"] = {
        'total_collateral': total_collateral, # the collateral cost if the all payments have to timeout to be refunded. 
    }
    
    metrics["Blitz"] = {
        'total_collateral':  sum(edge_funds) * (T_close + 3 * Block_Delay), 
        'op_collateral': sum(edge_funds) * (Block_Delay), # the optimistic collateral, when payer submit the global tx intime. 
    }
    
    metrics["Zeus"] = {
        'total_collateral':  (path_length * amount_sats) * (T_close + T_splicing + Block_Delay) + (sum(edge_funds) - path_length * amount_sats) * (T_close + T_splicing + 2*Block_Delay),
        'op_collateral_payer': (path_length * amount_sats) * (Block_Delay) + (total_relay_fee ) * (T_close + T_splicing + 2*Block_Delay), # the optimistic collateral, when payer submit the global tx in time. 
        'op_collateral_payee': (path_length * amount_sats) * (Block_Delay) + (total_relay_fee ) * (2 *Block_Delay), # the optimistic collateral, when payee submit the global tx in time.
    }
    
    return metrics

# Create a subgraph with only edges that can support the payment amount
def create_filtered_graph(graph, amount_sats):
    filtered_graph = nx.DiGraph()
    
    # Add all nodes
    for node in graph.nodes():
        filtered_graph.add_node(node)
    
    # Add only edges that can support the payment
    for u, v, attrs in graph.edges(data=True):
        if can_support_payment(attrs, amount_sats):
            # Copy all attributes to the new edge
            filtered_graph.add_edge(u, v, **attrs)
    
    return filtered_graph

def perturb_edge_liquidity(graph, fraction=0.1):
    edges = list(graph.edges(data=True))
    if not edges:
        return
    num_to_update = max(1, int(len(edges) * fraction))
    num_to_update = min(num_to_update, len(edges))
    for u, v, attrs in random.sample(edges, num_to_update):
        max_msat = attrs.get('htlc_maximum_msat')
        if max_msat in (None, float('inf')):
            continue
        delta = random.uniform(-0.01, 0.01)
        new_max = max_msat * (1 + delta)
        attrs['htlc_maximum_msat'] = max(1, int(new_max))

# Run evaluation for a specific payment amount and failure rate
def run_evaluation(filtered_graph, payment_amount_usd, num_samples):
    payment_amount_sats = usd_to_sats(payment_amount_usd)
    
    
    # Prepare results structure
    results = {
        'payment_amount_usd': payment_amount_usd,
        'payment_amount_sats': payment_amount_sats,
        'graph_stats': {
            'filtered_nodes': filtered_graph.number_of_nodes(),
            'filtered_edges': filtered_graph.number_of_edges()
        },
        'weighted_samples': [],
        'uniform_samples': []
    }
    
    # Process for weighted sampling
    weighted_pairs = sample_nodes_by_liquidity(filtered_graph, num_samples)
    
    for src, dst in tqdm(weighted_pairs, desc=f"Processing weighted pairs ({payment_amount_usd} USD"):
        try:
            # Find shortest path by fee
            path = nx.dijkstra_path(filtered_graph, src, dst, 
                                   weight=lambda u, v, attrs: calculate_relay_fee(attrs, payment_amount_sats))
            
            # Get metrics for this path
            metrics = calculate_protocol_metrics(path, payment_amount_sats, filtered_graph)
            
            # Store path information and metrics
            sample_result = {
                'source': src,
                'destination': dst,
                # 'path': path,
                'metrics': metrics
            }
            
            results['weighted_samples'].append(sample_result)
            
        except nx.NetworkXNoPath:
            # No path found between these nodes
            continue
        perturb_edge_liquidity(filtered_graph)
    # Process for uniform sampling (using the filtered graph)
    uniform_pairs = sample_nodes_uniform(filtered_graph, num_samples)
    
    for src, dst in tqdm(uniform_pairs, desc=f"Processing uniform pairs ({payment_amount_usd} USD"):
        try:
            # Find shortest path by fee
            path = nx.dijkstra_path(filtered_graph, src, dst, 
                                   weight=lambda u, v, attrs: calculate_relay_fee(attrs, payment_amount_sats))
            
            # Get metrics for this path
            metrics = calculate_protocol_metrics(path, payment_amount_sats, filtered_graph)
            
            # Store path information and metrics
            sample_result = {
                'source': src,
                'destination': dst,
                 #'path': path,
                'metrics': metrics
            }
            
            results['uniform_samples'].append(sample_result)
            
        except nx.NetworkXNoPath:
            # No path found between these nodes
            continue
        perturb_edge_liquidity(filtered_graph)
    return results

# Main evaluation function
def main():
    parser = argparse.ArgumentParser(description="Run collateral evaluation on Lightning Network graph.")
    parser.add_argument('--graph', type=str, default="./Dataset/2503.json", help="Path to the graph JSON file.")
    parser.add_argument('--num_samples', type=int, default=500, help="Number of samples for evaluation.")
    parser.add_argument('--output_dir', type=str, default=None, help="Output directory for results. If not provided, defaults to './evaluation_results_dynamic_2503_samples{num_samples}'.")
    
    args = parser.parse_args()
    
    graph_path = args.graph
    num_samples = args.num_samples
    if args.output_dir is None:
        output_dir = f"./evaluation_results_dynamic_2503_samples{num_samples}"
    else:
        output_dir = args.output_dir
    
    # Load the graph
    graph = load_graph_from_json(graph_path)
    
    if not graph:
        print("Failed to load graph. Exiting.")
        return
    
    print(f"Graph loaded with {graph.number_of_nodes()} nodes and {graph.number_of_edges()} edges")
    
    
    # Create output directory if it doesn't exist
    os.makedirs(output_dir, exist_ok=True)
    
    # Run evaluations for all combinations of payment amounts and failure rates
    for payment_amount in PAYMENT_AMOUNTS:
      
        print(f"\nRunning evaluation for {payment_amount} USD.")
        payment_amount_sats = usd_to_sats(payment_amount)
        # Create filtered graph with only edges that can support the payment
        print(f"Creating filtered graph for {payment_amount_sats} sats payment...")
        filtered_graph = create_filtered_graph(graph, payment_amount_sats)
        print(f"Filtered graph has {filtered_graph.number_of_nodes()} nodes and {filtered_graph.number_of_edges()} edges")
        
        # Find the largest connected component to ensure paths can be found
        largest_cc = max(nx.weakly_connected_components(filtered_graph), key=len)
        if len(largest_cc) < filtered_graph.number_of_nodes():
            print(f"Warning: Graph is not fully connected. Using largest component with {len(largest_cc)} nodes")
            filtered_graph = filtered_graph.subgraph(largest_cc).copy()
        # Get raw results from evaluation
        results = run_evaluation(filtered_graph, payment_amount, num_samples)
            
        # Save raw results to JSON file
        result_file = f"{output_dir}/raw_results_{payment_amount}USD.json"
        with open(result_file, 'w') as f:
            json.dump(results, f, indent=2)
            
        print(f"Results saved to {result_file}")
    
    print(f"\nEvaluation complete. All raw results saved to {output_dir}")

if __name__ == "__main__":
    main()