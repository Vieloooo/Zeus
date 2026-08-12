import os
import json
import argparse
import numpy as np
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
from matplotlib.ticker import FuncFormatter

# Constants
PAYMENT_AMOUNTS = [ 20, 50, 100, 200]  # USD
PROTOCOLS = ["LN/AMHL", "Blitz", "Zeus"]
RESULTS_DIR = None
OUTPUT_DIR = None
BTC_USD_RATE = 93000  # BTC price in USD from collateral.py
BLOCK_TIME_HOURS = 1/6  # 10min = 1/6 hour per block
LEGACY_LOG_LABEL = False

# Function to format y-axis in USD·h
def usd_hour_formatter(x, pos):
    # Convert from sats·blocks to USD·h
    # 1 sat = BTC_USD_RATE / 100_000_000 USD
    # 1 block = BLOCK_TIME_HOURS hours
    usd_h_value = (x * BLOCK_TIME_HOURS * BTC_USD_RATE) / 100_000_000
    import math
    exponent = int(math.log10(usd_h_value))
    if exponent >= 3:
        return f'$\\mathbf{{10^{{{exponent}}}}}$'  # Use \mathbf{} for bold in LaTeX
    else:
        return f'$\\mathbf{{{usd_h_value:.0f}}}$'  # Make numbers bold too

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
def plot_collateral_comparison_3_violin(all_data, sample_type='weighted_samples'):
    """Plot total collateral comparison using violin plots for better distribution visualization"""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(20, 8))
    
    # Define consistent colors for each protocol
    colors = {'HTLC/AMHL': '#1f77b4', 'Blitz': '#ff7f0e', 'Zeus': '#2ca02c'}
    
    # Process both sample types
    sample_types = ['weighted_samples', 'uniform_samples']
    axes = [ax1, ax2]
    titles = ['Weighted Sampling', 'Uniform Sampling']
    
    for idx, (current_sample_type, ax, title) in enumerate(zip(sample_types, axes, titles)):
        # Prepare data for DataFrame (required for seaborn)
        data_for_df = []
        
        for amount in PAYMENT_AMOUNTS:
            if amount not in all_data:
                continue
                
            protocol_data, _ = extract_protocol_data(all_data[amount], current_sample_type)
            
            # Add data for each protocol
            for protocol_name, data_key in [('HTLC/AMHL', 'LN/AMHL'), ('Blitz', 'Blitz'), ('Zeus', 'Zeus')]:
                if protocol_name == 'HTLC/AMHL':
                    data = protocol_data[data_key]['collateral']
                else:
                    data = protocol_data[data_key]['total']
                
                for value in data:
                    # Convert to USD·h for plotting
                    conversion_factor = (BLOCK_TIME_HOURS * BTC_USD_RATE) / 100_000_000
                    data_for_df.append({
                        'Protocol': protocol_name,
                        'Payment_Amount': f"${amount}",
                        'Collateral_USD_h': value * conversion_factor,
                        'Amount_Numeric': amount
                    })
        
        # Create DataFrame
        df = pd.DataFrame(data_for_df)
        
        # Create violin plot
        sns.violinplot(data=df, x='Payment_Amount', y='Collateral_USD_h', hue='Protocol', 
                      ax=ax, palette=[colors[p] for p in colors.keys()], inner='quartile')
        
        # Customize the plot
        ax.set_xlabel('Payment Amount (USD)', fontsize=16, fontweight='bold', )
        ax.set_ylabel('Collateral (USD·h)', fontsize=16, fontweight='bold')
        #ax.set_title(title, fontsize=18, fontweight='bold')
        ax.tick_params(axis='both', labelsize=12)
        ax.grid(True, alpha=0.3)
        
        # Remove individual legends (we'll create a unified one)
        ax.get_legend().remove()
    
    # Create a unified legend
    legend_elements = [plt.Rectangle((0,0),1,1, facecolor=color, alpha=0.7, label=protocol) 
                      for protocol, color in colors.items()]
    fig.legend(handles=legend_elements, loc='upper center', bbox_to_anchor=(0.5, 0.95), 
              ncol=3, fontsize=14)
    
    plt.tight_layout()
    plt.subplots_adjust(top=0.85)  # Make room for legend
    plt.savefig(f"{OUTPUT_DIR}/combined_total_collateral_comparison_violin.png", dpi=500, bbox_inches='tight')
    plt.close()
def plot_collateral_comparison_4(all_data, sample_type='weighted_samples'): # Note: sample_type param is not directly used as the function iterates over both
    """Plot total collateral comparison for weighted and uniform samples using quartile plots.
    Saves separate files with larger fonts, mean annotations, log y-axis, and legend inside.
    X-axis shows protocol names with payment amounts grouped underneath."""
    
    # Define consistent colors for each protocol
    colors = {'AMHL': '#1f77b4', 'Blitz': '#ff7f0e', 'Zeus': '#2ca02c'}
    
    sample_types_map = {'weighted_samples': 'Weighted Sampling', 'uniform_samples': 'Uniform Sampling'}
    
    # Define font sizes
    title_fontsize = 28 # Increased
    label_fontsize = 28 # Increased
    tick_fontsize = 24 # Increased for protocol names
    amount_label_fontsize = 28 # Font size for amount labels under groups
    legend_fontsize = 28 # Increased
    mean_annotation_fontsize = 22 # Increased significantly

    # Ensure global constants are accessible if not passed:
    # PAYMENT_AMOUNTS, BLOCK_TIME_HOURS, BTC_USD_RATE, OUTPUT_DIR
    # extract_protocol_data, usd_hour_formatter

    for current_sample_type_key, plot_title_prefix in sample_types_map.items():
        fig, ax = plt.subplots(figsize=(14, 10)) # Adjusted figsize for more detail and space
        
        plot_data_sats_blocks = [] 
        positions = []
        protocol_xtick_labels = [] # Will store only protocol names
        box_plot_colors = []
        
        mean_values_usd_h_for_annotation = []
        mean_values_sats_blocks_for_annotation_pos = []

        amount_group_labels_info = [] # To store (x_center, text) for amount labels

        current_pos_tracker = 0
        protocols_in_group_count = len(colors) # Assuming all protocols appear for each amount if data exists

        for amount_val in PAYMENT_AMOUNTS:
            if amount_val not in all_data:
                print(f"Warning: Data for amount ${amount_val} not found. Skipping for {plot_title_prefix} plot.")
                continue
            
            if current_sample_type_key not in all_data[amount_val]:
                print(f"Warning: Sample type '{current_sample_type_key}' not found for amount ${amount_val}. Skipping this amount for {plot_title_prefix} plot.")
                continue
                
            protocol_data_dict, _ = extract_protocol_data(all_data[amount_val], current_sample_type_key)
            
            data_added_for_current_amount = False
            current_amount_protocol_positions = []

            for protocol_name, color_code in colors.items():
                collateral_data_sats_blocks = []
                if protocol_name == 'AMHL':
                    collateral_data_sats_blocks = protocol_data_dict.get('LN/AMHL', {}).get('collateral', [])
                elif protocol_name == 'Blitz':
                    collateral_data_sats_blocks = protocol_data_dict.get('Blitz', {}).get('total', [])
                elif protocol_name == 'Zeus':
                    collateral_data_sats_blocks = protocol_data_dict.get('Zeus', {}).get('total', [])
                
                positive_collateral_data = [d for d in collateral_data_sats_blocks if d > 0]
                
                if positive_collateral_data:
                    plot_data_sats_blocks.append(positive_collateral_data)
                    positions.append(current_pos_tracker)
                    protocol_xtick_labels.append(protocol_name) # Only protocol name
                    box_plot_colors.append(color_code)
                    
                    mean_sats_blocks = np.mean(positive_collateral_data)
                    mean_usd_h = (mean_sats_blocks * BLOCK_TIME_HOURS * BTC_USD_RATE) / 100_000_000
                    mean_values_usd_h_for_annotation.append(mean_usd_h)
                    mean_values_sats_blocks_for_annotation_pos.append(mean_sats_blocks)

                    current_amount_protocol_positions.append(current_pos_tracker)
                    current_pos_tracker += 1
                    data_added_for_current_amount = True
                # else:
                    # If a protocol is missing for an amount, we might need a placeholder or adjust spacing
                    # For now, it just skips, which might make groups uneven if data is sparse.
                    # To keep consistent grouping, one might add an empty plot or adjust current_pos_tracker
                    # current_pos_tracker +=1 # if we want to reserve space

            if data_added_for_current_amount:
                if current_amount_protocol_positions:
                    group_center_x = np.mean(current_amount_protocol_positions)
                    amount_group_labels_info.append({'x': group_center_x, 'text': f"${amount_val}", 'count': len(current_amount_protocol_positions)})
                current_pos_tracker += 0.75 # Increased space between amount groups
        
        if not plot_data_sats_blocks:
            print(f"No positive data to plot for {plot_title_prefix}. Skipping plot generation.")
            plt.close(fig)
            continue

        bp = ax.boxplot(plot_data_sats_blocks, positions=positions, patch_artist=True, 
                       showmeans=False, # Mean will be shown via marker in meanprops and text annotation
                       medianprops={'color': 'black', 'linewidth': 2},
                       meanprops={'marker':'D', 'markeredgecolor':'black', 
                                  'markerfacecolor':'cyan', 'markersize':10}, # Distinct mean marker
                       showfliers=True, widths=0.6) 
        
        for patch, color_val in zip(bp['boxes'], box_plot_colors):
            patch.set_facecolor(color_val)
            patch.set_alpha(0.75)

        for i in range(len(positions)):
            y_pos_annotation = mean_values_sats_blocks_for_annotation_pos[i] 
            # Adjust y_pos slightly above the mean marker if necessary, or use marker's y.
            # For log scale, positioning needs care. Using the actual mean value as y.
            text_annotation = f'{mean_values_usd_h_for_annotation[i]:.1f}'
            
            ax.text(positions[i], y_pos_annotation * 1.05, text_annotation, # Position slightly above the mean data point
                    va='bottom', ha='center', color='black',
                    fontsize=mean_annotation_fontsize, fontweight='bold',
                    bbox=dict(boxstyle='round,pad=0.2', fc='white', alpha=0.7, ec='darkgray'))

        ax.set_xlabel('Payment Value', fontsize=label_fontsize, fontweight='bold', labelpad=40) # Labelpad for spacing
        y_label = (
            'Collateral (USD·h) (Log Scale)'
            if LEGACY_LOG_LABEL
            else 'Collateral (USD·h) '
        )
        ax.set_ylabel(y_label, fontsize=label_fontsize, fontweight='bold')
        #ax.set_title(f'{plot_title_prefix}: Total Collateral Comparison', fontsize=title_fontsize, fontweight='bold', pad=20)
        
        #ax.set_xticks(positions)
        ax.set_xticks([])  # 移除所有 x 轴刻度
        #ax.set_xticklabels(protocol_xtick_labels, rotation=45, ha='right', fontsize=tick_fontsize)
        
        # Add amount labels underneath protocol groups
        y_offset_for_amount_labels = -0.01 # Relative to X-axis, adjust as needed
        # Check if tick labels are long, might need more offset
        if any("\n" in s for s in protocol_xtick_labels) or max(len(s) for s in protocol_xtick_labels) > 5 : # Heuristic
             y_offset_for_amount_labels = -0.01 # More space if protocol labels are multiline or long

        for info in amount_group_labels_info:
            ax.text(info['x'], y_offset_for_amount_labels, info['text'], 
                    transform=ax.get_xaxis_transform(), # Make y relative to axis
                    ha='center', va='top', # va='top' to place it below the axis line
                    fontsize=amount_label_fontsize, fontweight='bold', color='black')


        ax.set_yscale('log')
        ax.yaxis.set_major_formatter(FuncFormatter(usd_hour_formatter))
        ax.tick_params(axis='y', labelsize=tick_fontsize, which='both' )
        ax.tick_params(axis='x', labelsize=tick_fontsize) # Already set by set_xticklabels
        ax.grid(True, which="both", linestyle='--', alpha=0.4, axis='y') # Y-axis grid
        ax.grid(True, which="major", linestyle='-', alpha=0.2, axis='x') # X-axis major grid (for protocols)
        
        # Add vertical lines to separate payment amounts more dynamically
        separator_line_positions = []
        for i in range(len(amount_group_labels_info) - 1):
            # Position separator midway between the end of one group and start of next
            # This requires knowing the extent of each group more precisely
            # Simpler: use the space we added (current_pos_tracker += 0.75)
            # The last position of group i is amount_group_labels_info[i]['x'] + (info['count']/2 * width_of_box) approx
            # The first position of group i+1 is amount_group_labels_info[i+1]['x'] - (info['count']/2 * width_of_box) approx
            # Let's use the midpoint of the space between the last box of one group and first of next.
            # Find last position of current group and first of next group
            
            # Find the last position in the current amount group
            last_pos_current_group = -1
            temp_pos_idx = 0
            for k_amt_idx, amt_val_loop in enumerate(PAYMENT_AMOUNTS): # This is a bit complex, need to map back
                # This logic for separators needs to be robust if protocols are missing
                # A simpler way: if amount_group_labels_info[i]['x'] gives center,
                # and we know there are 'count' items, and positions are sequential integers before spacing...
                # The space is between positions[idx] and positions[idx+1] where protocol_xtick_labels[idx+1]
                # corresponds to a new amount.
                pass # Placeholder for more robust separator logic if needed.
                     # The current `current_pos_tracker += 0.75` creates the visual gap.
                     # Lines can be drawn in these gaps.

        # Simplified separator lines based on amount_group_labels_info
        # Draw line between groups based on their center and count
        for i in range(len(amount_group_labels_info) - 1):
            current_group_info = amount_group_labels_info[i]
            next_group_info = amount_group_labels_info[i+1]
            
            # Estimate end of current group and start of next group
            # Assuming positions are somewhat contiguous within a group before the large gap
            # Find the actual max position for current group and min for next
            
            # Find all positions that belong to the current amount text
            # This is tricky because positions is flat.
            # Let's use the recorded group centers and assume the gap is between them.
            # Separator position: midpoint between the center of the last protocol of the current amount group
            # and the center of the first protocol of the next amount group.
            # This requires finding those specific positions.

            # A simpler visual separator: use the midpoint of the space created by current_pos_tracker += 0.75
            # If group 1 ends at pos X, group 2 starts at X + 0.75 (if no items were skipped)
            # The separator would be at X + 0.75 / 2.
            # This needs careful tracking of the actual last position of a group.
            
            # Fallback: if positions are available and sorted:
            # Find the index in `positions` that marks the end of the current amount group
            # This is still complex. The visual gap from `current_pos_tracker += 0.75` might be sufficient.
            # If explicit lines are needed, we need to find the boundary positions.
            # For now, relying on the increased spacing. If lines are critical, this part needs more work.


        legend_handles = [plt.Rectangle((0,0),1,1, facecolor=color, alpha=0.75, label=protocol) 
                          for protocol, color in colors.items()]
        ax.legend(handles=legend_handles, loc='lower right', ncol=1, fontsize=legend_fontsize, frameon=True, facecolor='white', framealpha=0.8)
    
        output_filename = f"{OUTPUT_DIR}/{current_sample_type_key}_total_collateral_quartiles_logy_meanannot_groupedX.png"
        try:
            plt.savefig(output_filename, dpi=300, bbox_inches='tight')
            print(f"Saved plot: {output_filename}")
        except Exception as e:
            print(f"Error saving plot {output_filename}: {e}")
        plt.close(fig)

# ...existing code...
def main():
    global RESULTS_DIR, OUTPUT_DIR, BTC_USD_RATE, LEGACY_LOG_LABEL

    parser = argparse.ArgumentParser(
        description="Plot collateral results produced by collateral.py."
    )
    parser.add_argument(
        "--results-dir",
        default="results/topology/collateral/2503/raw",
        help="Directory containing raw_results_<amount>USD.json files.",
    )
    parser.add_argument(
        "--output-dir",
        default="results/topology/collateral/2503/plots",
        help="Directory for generated plots and summary CSV files.",
    )
    parser.add_argument(
        "--plots-only",
        action="store_true",
        help="Generate only the two collateral figures.",
    )
    parser.add_argument(
        "--btc-usd-rate",
        type=float,
        default=93000,
        help="BTC/USD conversion used for labels (default: 93000).",
    )
    parser.add_argument(
        "--legacy-log-label",
        action="store_true",
        help="Use the log-scale y-axis label from the archived 2023 panels.",
    )
    args = parser.parse_args()
    RESULTS_DIR = args.results_dir
    OUTPUT_DIR = args.output_dir
    BTC_USD_RATE = args.btc_usd_rate
    LEGACY_LOG_LABEL = args.legacy_log_label
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    # Load all result files
    all_data = load_results()
    if not all_data:
        print("No data loaded. Exiting.")
        return
    
    # Generate combined plot for both sample types
    print("Generating combined plot for weighted and uniform samples...")
    plot_collateral_comparison_4(all_data)
   
    if not args.plots_only:
        save_metrics_to_csv(all_data, sample_type='weighted_samples')
        save_metrics_to_csv(all_data, sample_type='uniform_samples')

    print(f"Plots saved in {OUTPUT_DIR} directory")
    if not args.plots_only:
        print(f"Metrics saved in {OUTPUT_DIR} directory")

if __name__ == "__main__":
    main()
