import os
import json
import numpy as np

# Constants from collateral_graph.py
PAYMENT_AMOUNTS = [20, 50, 100, 200]  # USD
#PAYMENT_AMOUNTS = [ 300, 500, 1000, 2000]  # USD
RESULTS_DIR = "./put_your_evaluation_results_here"  # Directory containing results files

BTC_USD_RATE = 82000  # BTC price in USD

# Global parameters from factor.py
T = 2        # time period hour
Delta = 1    # block delay 
fr = 3       # fee rate
c_payer = 9000  # payer collateral cost (sats)
c_relay = 1     # relay collateral cost (sats)
ir = 0.01/(24*365) # the interest rate (1% per year)
relay_fee_rate = 0.0001  # relay fee rate (fraction of payment)
f0 = 543     # base fee (sats)

def load_results():
    """Load all result files and organize data by payment amount"""
    all_data = {}
    
    for payment_amount in PAYMENT_AMOUNTS:
        result_file = f"{RESULTS_DIR}/raw_results_{payment_amount}USD.json"
        try:
            with open(result_file, 'r') as f:
                all_data[payment_amount] = json.load(f)
                print(f"Loaded {result_file}")
        except FileNotFoundError:
            print(f"Warning: File {result_file} not found")
            continue
    
    return all_data

def extract_path_lengths(data, sample_type='weighted_samples'):
    """Extract path lengths from the data"""
    path_lengths = []
    
    # Process each sample
    for sample in data[sample_type]:
        metrics = sample.get('metrics', {})
        
        # Get basic path info
        if 'Basic' in metrics:
            path_length = metrics['Basic'].get('path_length', 0)
            if path_length > 0:
                path_lengths.append(path_length)
    
    return path_lengths

def calculate_griefing_factor_zeus_payer(r, n, f):
    """Calculate Zeus Payer griefing factor (from factor.py)"""
    
    # Damage calculation
    collateral_term = (n * c_payer + (n * (n + 1) / 2) * c_relay) * T
    fee_term = (n * f0 + (n * (n + 1) / 2) * f) * (T + Delta)
    principal_term = (n * r + n * f0 + n*n*f) * T
    damage = ir * (principal_term + collateral_term + fee_term)
    
    # Cost calculation
    cost_tx = (154 + 43 * n) * fr
    cost_liquidity = ir * ((c_payer + n * c_relay) * T + (f0 + n*f + r) * T)
    cost = cost_tx + cost_liquidity
    
    # Griefing factor
    factor = damage / cost if cost != 0 else 0
    
    return factor

def analyze_griefing_factors(all_data):
    """Calculate Zeus Payer griefing factors using actual path lengths"""
    
    print("Zeus Payer Griefing Factor Analysis")
    print("=" * 60)
    
    # Bitcoin to USD conversion
    sats_per_btc = 100_000_000
    sats_to_usd = BTC_USD_RATE / sats_per_btc  # USD per satoshi
    
    sample_types = ['weighted_samples', 'uniform_samples']
    
    for sample_type in sample_types:
        print(f"\n{sample_type.replace('_', ' ').title()}:")
        print("-" * 40)
        print(f"{'Payment':>8} {'Avg Path':>10} {'Griefing':>12}")
        print(f"{'(USD)':>8} {'Length':>10} {'Factor':>12}")
        print("-" * 40)
        
        for amount in PAYMENT_AMOUNTS:
            if amount not in all_data or sample_type not in all_data[amount]:
                print(f"${amount:>7}: No data available")
                continue
                
            path_lengths = extract_path_lengths(all_data[amount], sample_type)
            
            if path_lengths:
                avg_path_length = np.mean(path_lengths)
                n = int(round(avg_path_length))  # Round to nearest integer for calculation
                
                # Convert payment amount to satoshis
                r = amount / sats_to_usd
                f = r * relay_fee_rate  # proportional fee
                
                # Calculate griefing factor
                griefing_factor = calculate_griefing_factor_zeus_payer(r, n, f)
                
                print(f"${amount:>7} {avg_path_length:>10.2f} {griefing_factor:>12.6f}")
            else:
                print(f"${amount:>7}: No valid path length data")

def compare_with_fixed_hops():
    """Compare griefing factors using actual path lengths vs fixed 20 hops"""
    
    print("\n\nComparison: Actual Path Lengths vs Fixed 20 Hops")
    print("=" * 70)
    
    all_data = load_results()
    if not all_data:
        return
    
    # Bitcoin to USD conversion
    sats_per_btc = 100_000_000
    sats_to_usd = BTC_USD_RATE / sats_per_btc
    
    sample_types = ['weighted_samples', 'uniform_samples']
    
    for sample_type in sample_types:
        print(f"\n{sample_type.replace('_', ' ').title()}:")
        print("-" * 50)
        print(f"{'Payment':>8} {'Actual':>12} {'Fixed(n=20)':>12} {'Ratio':>8}")
        print(f"{'(USD)':>8} {'GF':>12} {'GF':>12} {'(A/F)':>8}")
        print("-" * 50)
        
        for amount in PAYMENT_AMOUNTS:
            if amount not in all_data or sample_type not in all_data[amount]:
                continue
                
            path_lengths = extract_path_lengths(all_data[amount], sample_type)
            
            if path_lengths:
                avg_path_length = np.mean(path_lengths)
                n_actual = int(round(avg_path_length))
                n_fixed = 20
                
                # Convert payment amount to satoshis
                r = amount / sats_to_usd
                f = r * relay_fee_rate
                
                # Calculate griefing factors
                gf_actual = calculate_griefing_factor_zeus_payer(r, n_actual, f)
                gf_fixed = calculate_griefing_factor_zeus_payer(r, n_fixed, f)
                
                ratio = gf_actual / gf_fixed if gf_fixed != 0 else 0
                
                print(f"${amount:>7} {gf_actual:>12.6f} {gf_fixed:>12.6f} {ratio:>8.3f}")

def main():
    # Load all result files
    all_data = load_results()
    if not all_data:
        print("No data loaded. Exiting.")
        return
    
    # Analyze griefing factors with actual path lengths
    analyze_griefing_factors(all_data)
    
    # Compare with fixed hops assumption
    compare_with_fixed_hops()

if __name__ == "__main__":
    main()