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
X_USD = 3906                   # Payment amount in USD
X_SATS = int((X_USD / BTC_PRICE_USD) * SATS_PER_BTC)
K_PARAM = 0.5                     # k parameter

# Simulation Range
R_MIN = 0.1                     # Minimum on-chain fee rate (sats/vB)
R_MAX = 500                    # Maximum on-chain fee rate (sats/vB)
R_NUM_POINTS = 10000             # Number of points for r calculation

# Fee Rates t derived from APY (Annual Percentage Yield)
# Assumption: t is the interest rate for a 4-hour period.
# 1 year = 24 * 365 = 8760 hours.
# Number of periods per year n = 8760 / 4 = 2190. 4h = 4 Delta = t_{close} + 3\Delta. 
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
ON_CHAIN_FEE_RATE_LIMIT = 308  # sats/vB
OUTPUT_FILENAME = f'feasibility_exp1_plot_{K_PARAM}.png'
N_MAX = 20                       # Maximum n value
# ==========================================
# Solver Logic
# ==========================================

def solve_exp1(r_values, t, x=X_SATS, k=K_PARAM, n = 1.0):
    """
    Calculate minimum w for each r.
    Returns w_values (in sats) and b_values.
    
    Exp 1: EQ1 = C - (1+k)nf/k >= 0
    C = r(154 + 43n) + 1 + n + b(43r + w)
    """
   
    
    w_values = []
    b_values = []
    
    # We want C - (1+k)nf/k >= 0 for all n in [0, N_{max}]
    # Let TermF = (1+k)f/k
    # Expression = r(154 + 43n) + 1 + n + b(43r + w) - n*TermF
    # Expression = n(43r + 1 - TermF) + [154r + 1 + b(43r+w)]
    # Slope S = 43r + 1 - TermF
    
    
    for r in r_values:
        x_1 = ON_CHAIN_FEE_RATE_LIMIT * r / (n * t)  
        # get the payment value upper bound. 
        x_2 = min(x, x_1)
        f = t * x_2
        term_f = (1 + k) * f / k
        RHS_limit = n * term_f
        S = 43 * r + 1 - term_f
        
        # If slope S >= 0, minimum is at n=0.
        # At n=0: 154r + 1 + b(43r+w) >= 0. Always true for b=0, w=0.
        if S >= 0:
            w_values.append(0)
            b_values.append(0)
            continue
            
        # If slope S < 0, minimum is at n=20.
        # We need C(n=20) >= 20 * TermF
        # C(n=20) = r(154 + 860) + 1 + 20 + b(43r + w)
        #         = 1014r + 21 + b(43r + w)
        
        # Case b=0
        cost_b0 = (154 + 43 * n) * r + n + 1
        if cost_b0 >= RHS_limit:
            w_values.append(0)
            b_values.append(0)
            continue
            
        # Case b=1, w=0
        # C(n=20)|b=1,w=0 = 1014r + n + 1 + 43r = 1057r + n + 1
        cost_b1_w0 = (154 + 43 * n)  * r + n + 1
        
        if cost_b1_w0 >= RHS_limit:
            w_values.append(0)
            b_values.append(1)
            continue
            
        # Case b=1, w>0
        # 1057r + n + 1 + w = RHS_limit
        w = RHS_limit - cost_b1_w0
        w_values.append(w)
        b_values.append(1)
        
    return np.array(w_values), np.array(b_values)

# ==========================================
# Plotting Logic
# ==========================================

def plot_experiment_1():
    print(f"Running Experiment 1 with X_USD={X_USD} (={X_SATS} sats)")
    
    r_values = np.logspace(np.log10(R_MIN), np.log10(R_MAX), R_NUM_POINTS)
    
    plt.figure(figsize=FIG_SIZE)
    
    for idx, ir in enumerate(APY_VALUES):
        # Calculate t from APY
        t = (1 + ir)**(1/2190) - 1
        
        color = PLOT_COLORS[idx % len(PLOT_COLORS)]
        label = f"ir = {APY_LABELS[idx]}"
        n =  1
        w_sats = np.zeros_like(r_values)
        b_values = np.zeros_like(r_values)
        while n <= N_MAX: 
            w_sats_tmp, b_values_tmp = solve_exp1(r_values, t, X_SATS, K_PARAM, n)
            w_sats, b_values = np.maximum(w_sats, w_sats_tmp), np.maximum(b_values, b_values_tmp)
            n = n + 1
        
        # Convert w from sats to USD
        w_usd = (w_sats / SATS_PER_BTC) * BTC_PRICE_USD
        
        plt.plot(r_values, w_usd, label=label, linewidth=LINE_WIDTH, color=color)

    plt.xscale('log')
    # Y-axis is linear in USD
    
    # Mark Avg (2.47) and P99 (9)
    plt.axvline(x=2.47, color='gray', linestyle='--', linewidth=4, alpha=0.7)
    plt.text(2.47, 0.4, ' Avg', rotation=90, verticalalignment='center', color='gray', fontsize=20, fontweight='bold', transform=plt.gca().get_xaxis_transform())

    plt.axvline(x=9, color='black', linestyle='--', linewidth=4, alpha=0.7)
    plt.text(9, 0.4, ' P99', rotation=90, verticalalignment='center', color='black', fontsize=20, fontweight='bold', transform=plt.gca().get_xaxis_transform())

    plt.xlabel('On-chain Fee Rate r (sats/vB)', fontsize=FONT_SIZE_LABEL, fontweight='bold')
    plt.ylabel('Weighted Size w (USD)', fontsize=FONT_SIZE_LABEL, fontweight='bold')
    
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
    plot_experiment_1()
