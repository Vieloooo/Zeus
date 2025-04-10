import os
import json
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from matplotlib.ticker import FuncFormatter

# Constants
PAYMENT_AMOUNTS = [10, 20, 50, 100]  # USD
PROTOCOLS = ["LN/AMHL", "Blitz", "Zeus"]
RESULTS_DIR = "./evaluation_results_25_80Delta"
OUTPUT_DIR = "./plots_25_80Delta"
BTC_USD_RATE = 82000  # BTC price in USD from collateral.py
BLOCK_TIME_HOURS = 1/6  # 10min = 1/6 hour per block

# Create output directory if it doesn't exist
os.makedirs(OUTPUT_DIR, exist_ok=True)

# Function to format y-axis in USD·h
def usd_hour_formatter(x, pos):
    # Convert from sats·blocks to USD·h
    # 1 sat = BTC_USD_RATE / 100_000_000 USD
    # 1 block = BLOCK_TIME_HOURS hours
    usd_h_value = (x * BLOCK_TIME_HOURS * BTC_USD_RATE) / 100_000_000
    return f'${usd_h_value:.1f}'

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

def extract_protocol_data(data, sample_type='weighted_samples'):
    """Extract protocol collateral data from results"""
    protocol_data = {
        "LN/AMHL": {"collateral": [], "relay_fees": []},
        "Blitz": {"total": [], "optimistic": [], "relay_fees": []},
        "Zeus": {"total": [], "op_payer": [], "op_payee": [], "relay_fees": []}
    }
    
    # Get path length data for reference
    path_lengths = []
    
    # Process each sample
    for sample in data[sample_type]:
        metrics = sample.get('metrics', {})
        
        # Get basic path info
        if 'Basic' in metrics:
            path_lengths.append(metrics['Basic'].get('path_length', 0))
        
        # Extract LN/AMHL data
        if 'LN/AMHL' in metrics:
            ln_collateral = metrics['LN/AMHL'].get('total_collateral')
            ln_fees = metrics['LN/AMHL'].get('relay_fees', 0)
            
            if ln_collateral is not None:
                protocol_data['LN/AMHL']['collateral'].append(ln_collateral)
            protocol_data['LN/AMHL']['relay_fees'].append(ln_fees)
        
        # Extract Blitz data
        if 'Blitz' in metrics:
            blitz_total = metrics['Blitz'].get('total_collateral')
            blitz_op = metrics['Blitz'].get('op_collateral')
            blitz_fees = metrics['Blitz'].get('relay_fees', 0)
            
            if blitz_total is not None:
                protocol_data['Blitz']['total'].append(blitz_total)
            if blitz_op is not None:
                protocol_data['Blitz']['optimistic'].append(blitz_op)
            protocol_data['Blitz']['relay_fees'].append(blitz_fees)
        
        # Extract Zeus data
        if 'Zeus' in metrics:
            zeus_total = metrics['Zeus'].get('total_collateral')
            zeus_op_payer = metrics['Zeus'].get('op_collateral_payer')
            zeus_op_payee = metrics['Zeus'].get('op_collateral_payee')
            zeus_fees = metrics['Zeus'].get('relay_fees', 0)
            
            if zeus_total is not None:
                protocol_data['Zeus']['total'].append(zeus_total)
            if zeus_op_payer is not None:
                protocol_data['Zeus']['op_payer'].append(zeus_op_payer)
            if zeus_op_payee is not None:
                protocol_data['Zeus']['op_payee'].append(zeus_op_payee)
            protocol_data['Zeus']['relay_fees'].append(zeus_fees)
    
    avg_path_length = np.mean(path_lengths) if path_lengths else 0
    return protocol_data, avg_path_length

def save_metrics_to_csv(all_data, sample_type='weighted_samples'):
    """
    Extract metrics (path length, relay fees, collateral) for different protocols
    and save them to a CSV file.
    """
    # Prepare data storage
    rows = []
    
    # Extract metrics for each payment amount
    for amount, data in all_data.items():
        protocol_data, avg_path_length = extract_protocol_data(data, sample_type)
        
        # Add LN/AMHL data
        rows.append({
            'payment_amount': amount,
            'sample_type': sample_type,
            'protocol': 'LN/AMHL',
            'condition': 'standard',
            'avg_path_length': avg_path_length,
            'avg_relay_fees': np.mean(protocol_data['LN/AMHL']['relay_fees']) if protocol_data['LN/AMHL']['relay_fees'] else 0,
            'avg_collateral': np.mean(protocol_data['LN/AMHL']['collateral']) if protocol_data['LN/AMHL']['collateral'] else 0
        })
        
        # Add Blitz data - total
        rows.append({
            'payment_amount': amount,
            'sample_type': sample_type,
            'protocol': 'Blitz',
            'condition': 'total',
            'avg_path_length': avg_path_length,
            'avg_relay_fees': np.mean(protocol_data['Blitz']['relay_fees']) if protocol_data['Blitz']['relay_fees'] else 0,
            'avg_collateral': np.mean(protocol_data['Blitz']['total']) if protocol_data['Blitz']['total'] else 0
        })
        
        # Add Blitz data - optimistic
        rows.append({
            'payment_amount': amount,
            'sample_type': sample_type,
            'protocol': 'Blitz',
            'condition': 'optimistic',
            'avg_path_length': avg_path_length,
            'avg_relay_fees': np.mean(protocol_data['Blitz']['relay_fees']) if protocol_data['Blitz']['relay_fees'] else 0,
            'avg_collateral': np.mean(protocol_data['Blitz']['optimistic']) if protocol_data['Blitz']['optimistic'] else 0
        })
        
        # Add Zeus data - total
        rows.append({
            'payment_amount': amount,
            'sample_type': sample_type,
            'protocol': 'Zeus',
            'condition': 'total',
            'avg_path_length': avg_path_length,
            'avg_relay_fees': np.mean(protocol_data['Zeus']['relay_fees']) if protocol_data['Zeus']['relay_fees'] else 0,
            'avg_collateral': np.mean(protocol_data['Zeus']['total']) if protocol_data['Zeus']['total'] else 0
        })
        
        # Add Zeus data - payer optimistic
        rows.append({
            'payment_amount': amount,
            'sample_type': sample_type,
            'protocol': 'Zeus',
            'condition': 'optimistic_payer',
            'avg_path_length': avg_path_length,
            'avg_relay_fees': np.mean(protocol_data['Zeus']['relay_fees']) if protocol_data['Zeus']['relay_fees'] else 0,
            'avg_collateral': np.mean(protocol_data['Zeus']['op_payer']) if protocol_data['Zeus']['op_payer'] else 0
        })
        
        # Add Zeus data - payee optimistic
        rows.append({
            'payment_amount': amount,
            'sample_type': sample_type,
            'protocol': 'Zeus',
            'condition': 'optimistic_payee',
            'avg_path_length': avg_path_length,
            'avg_relay_fees': np.mean(protocol_data['Zeus']['relay_fees']) if protocol_data['Zeus']['relay_fees'] else 0,
            'avg_collateral': np.mean(protocol_data['Zeus']['op_payee']) if protocol_data['Zeus']['op_payee'] else 0
        })
    
    # Create DataFrame and save to CSV
    df = pd.DataFrame(rows)
    
    # Convert sats·blocks to USD·h for relay fees and collateral
    conversion_factor = (BLOCK_TIME_HOURS * BTC_USD_RATE) / 100_000_000
    df['avg_relay_fees_usd_h'] = df['avg_relay_fees'] * conversion_factor
    df['avg_collateral_usd_h'] = df['avg_collateral'] * conversion_factor
    
    # Save to CSV
    csv_filename = f"{OUTPUT_DIR}/{sample_type}_metrics.csv"
    df.to_csv(csv_filename, index=False)
    print(f"Metrics saved to {csv_filename}")

def plot_collateral_comparison(all_data, sample_type='weighted_samples'):
    """Plot collateral comparison for the different protocols and payment amounts"""
    fig, axes = plt.subplots(1, 2, figsize=(18, 8))
    
    # Prepare data for plotting
    payment_amounts = []
    ln_collateral = []
    blitz_total = []
    blitz_optimistic = []
    zeus_total = []
    zeus_op_payer = []
    zeus_op_payee = []
    avg_path_lengths = []
    
    # Extract data
    for amount, data in all_data.items():
        protocol_data, avg_path_length = extract_protocol_data(data, sample_type)
        
        payment_amounts.append(amount)
        avg_path_lengths.append(avg_path_length)
        
        ln_collateral.append(np.mean(protocol_data['LN/AMHL']['collateral']))
        blitz_total.append(np.mean(protocol_data['Blitz']['total']))
        blitz_optimistic.append(np.mean(protocol_data['Blitz']['optimistic']))
        zeus_total.append(np.mean(protocol_data['Zeus']['total']))
        zeus_op_payer.append(np.mean(protocol_data['Zeus']['op_payer']))
        zeus_op_payee.append(np.mean(protocol_data['Zeus']['op_payee']))
    
    # Plot standard comparison (total collateral)
    ax = axes[0]
    x = np.arange(len(payment_amounts))
    width = 0.25
    
    ax.bar(x - width, ln_collateral, width, label='LN/AMHL')
    ax.bar(x, blitz_total, width, label='Blitz')
    ax.bar(x + width, zeus_total, width, label='Zeus')
    
    ax.set_xlabel('Payment Amount (USD)')
    ax.set_ylabel('Average Collateral (USD·h)')
    ax.set_title(f'Total Collateral Cost by Protocol ({sample_type.split("_")[0]} sampling)')
    ax.set_xticks(x)
    ax.set_xticklabels(payment_amounts)
    ax.legend()
    ax.yaxis.set_major_formatter(FuncFormatter(usd_hour_formatter))
    
    # Plot optimistic cases comparison (only the optimistic cases)
    ax = axes[1]
    
    # Create dataframe for easier grouped bar plotting - only include optimistic cases
    df = pd.DataFrame({
        'Payment': payment_amounts * 3,
        'Protocol': ['Blitz (Optimistic)'] * len(payment_amounts) + 
                   ['Zeus (Payer)'] * len(payment_amounts) + 
                   ['Zeus (Payee)'] * len(payment_amounts),
        'Collateral': blitz_optimistic + zeus_op_payer + zeus_op_payee
    })
    
    # Use seaborn for grouped bars
    sns.barplot(x='Payment', y='Collateral', hue='Protocol', data=df, ax=ax)
    
    ax.set_xlabel('Payment Amount (USD)')
    ax.set_ylabel('Average Collateral (USD·h)')
    ax.set_title(f'Optimistic Collateral Comparison')
    ax.legend(title='Protocol')
    ax.yaxis.set_major_formatter(FuncFormatter(usd_hour_formatter))
    
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/{sample_type}_collateral_comparison.png", dpi=300)
    plt.close()

def plot_relative_collateral(all_data, sample_type='weighted_samples'):
    """Plot relative collateral compared to LN/AMHL as baseline"""
    plt.figure(figsize=(12, 8))
    
    # Prepare data for plotting
    payment_amounts = []
    ln_collateral = []
    blitz_total = []
    blitz_optimistic = []
    zeus_total = []
    zeus_op_payer = []
    zeus_op_payee = []
    
    # Extract data
    for amount, data in all_data.items():
        protocol_data, _ = extract_protocol_data(data, sample_type)
        
        payment_amounts.append(amount)
        
        ln_collateral.append(np.mean(protocol_data['LN/AMHL']['collateral']))
        blitz_total.append(np.mean(protocol_data['Blitz']['total']))
        blitz_optimistic.append(np.mean(protocol_data['Blitz']['optimistic']))
        zeus_total.append(np.mean(protocol_data['Zeus']['total']))
        zeus_op_payer.append(np.mean(protocol_data['Zeus']['op_payer']))
        zeus_op_payee.append(np.mean(protocol_data['Zeus']['op_payee']))
    
    # Calculate relative values
    blitz_total_rel = [b/l for b, l in zip(blitz_total, ln_collateral)]
    blitz_opt_rel = [b/l for b, l in zip(blitz_optimistic, ln_collateral)]
    zeus_total_rel = [z/l for z, l in zip(zeus_total, ln_collateral)]
    zeus_payer_rel = [z/l for z, l in zip(zeus_op_payer, ln_collateral)]
    zeus_payee_rel = [z/l for z, l in zip(zeus_op_payee, ln_collateral)]
    
    # Create dataframe for plotting - include only optimistic cases
    df = pd.DataFrame({
        'Payment': payment_amounts * 3,
        'Protocol': ['Blitz (Optimistic)'] * len(payment_amounts) + 
                   ['Zeus (Payer)'] * len(payment_amounts) + 
                   ['Zeus (Payee)'] * len(payment_amounts),
        'Relative Collateral': blitz_opt_rel + zeus_payer_rel + zeus_payee_rel
    })
    
    # Plot relative collateral
    sns.barplot(x='Payment', y='Relative Collateral', hue='Protocol', data=df)
    
    plt.axhline(y=1.0, color='red', linestyle='--', label='LN/AMHL baseline')
    plt.xlabel('Payment Amount (USD)')
    plt.ylabel('Collateral Relative to LN/AMHL')
    plt.title(f'Relative Collateral Cost ({sample_type.split("_")[0]} sampling)')
    plt.legend()
    
    plt.tight_layout()
    plt.savefig(f"{OUTPUT_DIR}/{sample_type}_relative_collateral.png", dpi=300)
    plt.close()

def main():
    # Load all result files
    all_data = load_results()
    if not all_data:
        print("No data loaded. Exiting.")
        return
    
    # Process weighted samples
    print("Generating plots for weighted samples...")
    plot_collateral_comparison(all_data, sample_type='weighted_samples')
    plot_relative_collateral(all_data, sample_type='weighted_samples')
    save_metrics_to_csv(all_data, sample_type='weighted_samples')
    
    # Process uniform samples
    print("Generating plots for uniform samples...")
    plot_collateral_comparison(all_data, sample_type='uniform_samples')
    plot_relative_collateral(all_data, sample_type='uniform_samples')
    save_metrics_to_csv(all_data, sample_type='uniform_samples')
    
    print(f"Plots saved in {OUTPUT_DIR} directory")
    print(f"Metrics saved in {OUTPUT_DIR} directory")

if __name__ == "__main__":
    main()