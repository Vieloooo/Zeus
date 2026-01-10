import numpy as np
import matplotlib.pyplot as plt
import os

# ==========================================
# Global Parameters & Configuration
# ==========================================

# Market Data
BTC_PRICE_USD = 93000           # Price of 1 BTC in USD
SATS_PER_BTC = 100_000_000

# Payment & Protocol Parameters
X_USD = 3906.0                    # Payment amount in USD
X_SATS = int((X_USD / BTC_PRICE_USD) * SATS_PER_BTC)
K_PARAM = 0.5                       # k parameter
P_PARAM = 483                   # max concurrent number
ON_CHAIN_FEE_RATE_LIMIT = 308  # sats/vB
# Simulation Range
R_MIN = 0.1                     # Minimum on-chain fee rate (sats/vB)
R_MAX = 100                    # Maximum on-chain fee rate (sats/vB)
R_NUM_POINTS = 2000             # Number of points for r calculation

# Fee Rates t derived from APY (Annual Percentage Yield)
# Assumption: t is the interest rate for a 4-hour period.
# 1 year = 24 * 365 = 8760 hours.
# Number of periods per year n = 8760 / 4 = 2190.
# (1 + t)^2190 = 1 + APY  =>  t = (1 + APY)^(1/2190) - 1

APY_VALUES = [0.01, 0.05, 0.1, 0.2, 0.3]
APY_LABELS = ["1%", "5%", "10%", "20%", "30%"]

# Plotting Configuration
PLOT_COLORS = ['#d62728', '#ff7f0e', '#2ca02c', '#1f77b4', '#9467bd']
FIG_SIZE = (14, 10)
LINE_WIDTH = 6
FONT_SIZE_LABEL = 28
FONT_SIZE_TICK = 24
FONT_SIZE_LEGEND = 28
SPINE_WIDTH = 2
N_MAX = 20                       # Maximum n value
OUTPUT_FILENAME = f'feasibility_exp3_plot_{K_PARAM}.png'


# ==========================================
# Solver Logic
# ==========================================

def solve_exp3(r_values, t, x=X_SATS, k=K_PARAM, p=P_PARAM, N = N_MAX):
    """
    Calculate Max Stake for each r.

    dep = max((1+k)nf/k + 391r - nf, 391r + nf), here 391 is the size of dust limit. (tx_close + tx_settle for each channel)
    Stake = p * (n * dep * t) / k

    This version uses f_arr (per-r) so per-r calculations use f_arr[i].
    """
    r_values = np.asarray(r_values)
    x_1 = ON_CHAIN_FEE_RATE_LIMIT * r_values / (N * t)
    x_2 = np.minimum(x, x_1)
    f_arr = t * x_2
    n = N

    # term1 = (1+k) * n * f_arr / k + 391 * r - n * f_arr
    term1 = (1 + k) * n * f_arr / k + 391 * r_values - n * f_arr

    # term2 = 391r + n * f_arr
    term2 = 391 * r_values + n * f_arr

    dep_values = np.maximum(term1, term2)

    # Stake = p * (n * dep * t) / k
    stake_values = p * (n * dep_values * t) / k

    return stake_values

# ==========================================
# Plotting Logic
# ==========================================

def plot_experiment_3():
    print(f"Running Experiment 3 with X_USD={X_USD} (={X_SATS} sats)")
    
    r_values = np.logspace(np.log10(R_MIN), np.log10(R_MAX), R_NUM_POINTS)
    
    plt.figure(figsize=FIG_SIZE)
    
    for idx, ir in enumerate(APY_VALUES):
        # Calculate t from APY
        t = (1 + ir)**(1/2190) - 1
        
        color = PLOT_COLORS[idx % len(PLOT_COLORS)]
        label = f"ir = {APY_LABELS[idx]}"
        n = 1 
        while n <= N_MAX:
            stake_sats_tmp = solve_exp3(r_values, t, X_SATS, K_PARAM, P_PARAM, n)
            if n == 1:
                stake_sats = stake_sats_tmp
            else:
                stake_sats = np.maximum(stake_sats, stake_sats_tmp)
            n = n + 1
        stake_sats = solve_exp3(r_values, t, X_SATS, K_PARAM, P_PARAM)
        
        # Convert Stake from sats to USD
        stake_usd = (stake_sats / SATS_PER_BTC) * BTC_PRICE_USD
        
        plt.plot(r_values, stake_usd, label=label, linewidth=LINE_WIDTH, color=color)

    plt.xscale('log')
    # Y-axis is linear in USD
    plt.yscale('log')

    # Mark Avg (2.47) and P99 (9)
    plt.axvline(x=2.47, color='gray', linestyle='--', linewidth=4, alpha=0.7)
    plt.text(2.47, 0.4, ' Avg', rotation=90, verticalalignment='center', color='gray', fontsize=20, fontweight='bold', transform=plt.gca().get_xaxis_transform())

    plt.axvline(x=9, color='black', linestyle='--', linewidth=4, alpha=0.7)
    plt.text(9, 0.4, ' P99', rotation=90, verticalalignment='center', color='black', fontsize=20, fontweight='bold', transform=plt.gca().get_xaxis_transform())
    
    plt.xlabel('On-chain Fee Rate r (sats/vB)', fontsize=FONT_SIZE_LABEL, fontweight='bold')
    plt.ylabel('Stake (USD)', fontsize=FONT_SIZE_LABEL, fontweight='bold')
    
    plt.legend(fontsize=FONT_SIZE_LEGEND)
    plt.grid(False) # No internal grid
    
    ax = plt.gca()
    for axis in ['top','bottom','left','right']:
        ax.spines[axis].set_linewidth(SPINE_WIDTH)
        
    plt.xticks(fontsize=FONT_SIZE_TICK, fontweight='bold')
    plt.yticks(fontsize=FONT_SIZE_TICK, fontweight='bold')
    
    plt.tight_layout()
    plt.savefig(OUTPUT_FILENAME, dpi=300, bbox_inches='tight')
    print(f"Plot saved to {OUTPUT_FILENAME}")

if __name__ == "__main__":
    plot_experiment_3()
