import numpy as np
import matplotlib.pyplot as plt
import os

# ==========================================
# Global Parameters & Configuration
# ==========================================

# Market Data
BTC_PRICE_USD = 93000           # Price of 1 BTC in USD
SATS_PER_BTC = 100_000_000

# Protocol Parameters
K_PARAM = 0.5                   # k parameter
P_PARAM = 483                   # max concurrent number
ON_CHAIN_FEE_RATE_LIMIT = 308   # sats/vB (Settlement cost factor)
DUST_LIMIT = 391                # sats (Dust limit factor)
N_MAX = 20                      # Maximum n value
MAX_X_BTC = 0.042               # Max payment amount in BTC
MAX_X_SATS = int(MAX_X_BTC * SATS_PER_BTC)

# Experiment Settings
R_VALUES = [0.1, 0.5, 1, 2, 5, 10]
R_LABELS = ["0.1", "0.5", "1", "2", "5", "10"]

# APY Range for X-axis
APY_MIN = 0.01  # 1%
APY_MAX = 1.0   # 500%
APY_NUM_POINTS = 1000

# Plotting Configuration
PLOT_COLORS = ['#d62728', '#ff7f0e', '#2ca02c', '#1f77b4', '#9467bd', '#8c564b']
FIG_SIZE = (14, 10)
LINE_WIDTH = 4
FONT_SIZE_LABEL = 28
FONT_SIZE_TICK = 24
FONT_SIZE_LEGEND = 20
SPINE_WIDTH = 2
OUTPUT_FILENAME = f'feasibility_exp4_plot_{K_PARAM }_{N_MAX}.png'

# ==========================================
# Solver Logic
# ==========================================

def solve_exp4_limits(apy_values, r, k=K_PARAM, n=N_MAX):
    """
    Calculate (x_min, x_max) for each APY given a fixed r.
    
    t derived from APY:
    t = (1 + APY)^(1/2190) - 1
    
    Constraints:
    1) n * t * x <= 308 * r
       => x <= (308 * r) / (n * t)
       
    2) x >= 391 * r + (1 + k) * n * t * x / k
       => x * (1 - (1+k)*n*t/k) >= 391 * r
       Let A = (1+k)*n*t/k
       If 1-A > 0: x >= 391 * r / (1 - A)
       If 1-A <= 0: Impossible for positive x (since 391*r > 0)
       
    3) x <= MAX_X_SATS
    """
    apy_values = np.asarray(apy_values)
    t_values = (1 + apy_values)**(1/2190) - 1
    
    # Constraint 1 (Upper Bound from Settlement)
    # Avoid division by zero if t is 0 (APY=0), though APY_MIN > 0
    # x_ub_1 = (308 * r) / (n * t)
    x_ub_1 = (ON_CHAIN_FEE_RATE_LIMIT * r) / (n * t_values)
    
    # Constraint 2 (Lower Bound from Griefing/Dust)
    # A = (1+k)*n*t / k
    A = ((1 + k) * n * t_values) / k
    
    x_lb = np.zeros_like(t_values)
    
    # We only have a valid lower bound if 1 - A > 0
    valid_A_mask = (1 - A) > 0
    
    # Initialize with infinity where impossible, or handle gracefully
    # If 1-A <= 0, x must be negative which is impossible, so effectively lower bound is +inf (unsatisfiable)
    # But for plotting, let's just set a very high LB or mark invalid.
    # Note: 391 * r is positive.
    
    x_lb[valid_A_mask] = (DUST_LIMIT * r) / (1 - A[valid_A_mask])
    x_lb[~valid_A_mask] = np.inf # Impossible condition
    
    # Constraint 3 (Hard Cap)
    x_ub_3 = np.full_like(t_values, MAX_X_SATS)
    
    # Combined Upper Bound
    x_ub = np.minimum(x_ub_1, x_ub_3)
    
    return x_lb, x_ub

# ==========================================
# Plotting Logic
# ==========================================

def plot_experiment_4():
    print("Running Experiment 4")
    
    # Generate APY values (log space usually better for wide percentages)
    apy_values = np.logspace(np.log10(APY_MIN), np.log10(APY_MAX), APY_NUM_POINTS)
    
    plt.figure(figsize=FIG_SIZE)
    
    for idx, r in enumerate(R_VALUES):
        color = PLOT_COLORS[idx % len(PLOT_COLORS)]
        label = f"r = {R_LABELS[idx]}"
        
        # Calculate limits in Sats
        x_lb_sats, x_ub_sats = solve_exp4_limits(apy_values, r)
        
        # Convert to USD
        x_lb_usd = (x_lb_sats / SATS_PER_BTC) * BTC_PRICE_USD
        x_ub_usd = (x_ub_sats / SATS_PER_BTC) * BTC_PRICE_USD
        
        # Filter where LB > UB (No feasible region)
        # We can mask them or just let plot handle it (but lines will cross)
        is_feasible = (x_lb_sats <= x_ub_sats) & (x_lb_sats != np.inf)
        
        # To plot clean lines, we can replace invalid with NaN
        x_lb_plot = x_lb_usd.copy()
        x_ub_plot = x_ub_usd.copy()
        
        x_lb_plot[~is_feasible] = np.nan
        x_ub_plot[~is_feasible] = np.nan
        
        # Plot Upper Bound (Solid)
        plt.plot(apy_values * 100, x_ub_plot, label=f"{label} Upper", linewidth=LINE_WIDTH, color=color)
        
        # Plot Lower Bound (Dashed)
        plt.plot(apy_values * 100, x_lb_plot, label=f"{label} Lower", linewidth=LINE_WIDTH, linestyle='--', color=color)
        
        # Optional: Fill between
        # plt.fill_between(apy_values * 100, x_lb_plot, x_ub_plot, color=color, alpha=0.1)

    plt.xscale('log')
    plt.yscale('log') # Amount varies, log might be better if range is huge
    
    # Format x-axis as percentage
    from matplotlib.ticker import FuncFormatter, LogLocator
    plt.gca().xaxis.set_major_formatter(FuncFormatter(lambda y, _: '{:.0f}%'.format(y))) 
    
    plt.xlabel('Liquidity Interest Rate ir (APY)', fontsize=FONT_SIZE_LABEL, fontweight='bold')
    plt.ylabel('Feasible Payment Amount x (USD)', fontsize=FONT_SIZE_LABEL, fontweight='bold')
    
    plt.legend(fontsize=FONT_SIZE_LEGEND)
    plt.grid(True, which='both', linestyle='-', linewidth=0.5, alpha=0.3)
    
    ax = plt.gca()
    for axis in ['top','bottom','left','right']:
        ax.spines[axis].set_linewidth(SPINE_WIDTH)
        
    plt.xticks(fontsize=FONT_SIZE_TICK, fontweight='bold')
    plt.yticks(fontsize=FONT_SIZE_TICK, fontweight='bold')
    
    plt.tight_layout()
    plt.savefig(OUTPUT_FILENAME, dpi=300, bbox_inches='tight')
    print(f"Plot saved to {OUTPUT_FILENAME}")

if __name__ == "__main__":
    plot_experiment_4()