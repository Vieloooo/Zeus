import numpy as np
import matplotlib.pyplot as plt

# Global parameters
T = 2        # time period hour
Delta = 1    # block delay 
fr = 3       # fee rate
c_payer = 9000  # payer collateral cost (sats)
c_relay = 1     # relay collateral cost (sats)
ir = 0.01/(24*365) # the interest rate (1% per year)
relay_fee_rate = 0.0001  # relay fee rate (fraction of payment)
f0 = 543     # base fee (sats)
clv_delta = 3 #HTLC delta

def calculate_griefing_factor_zeus_payee(r, n, f):
    """
    Calculate the griefing factor based on the given formula
    
    Parameters:
    r: payment value (varies on x-axis)
    n: number of hops
    c_payer: payer collateral cost
    c_relay: relay collateral cost
    f0: base fee
    f: proportional fee
    T: time period
    Delta: additional time period
    fr: fee rate for cost calculation
    """
    # Damage calculation
    collateral_term = (n * c_payer + (n * (n + 1) / 2) * c_relay) * T
    fee_term = (n * f0 + (n * (n + 1) / 2) * f) * (T + Delta)
    principal_term = (n * r + n * f0 + n*n*f) * T
    damage = ir * (principal_term + collateral_term + fee_term)
    
    # Cost calculation
    cost = (154 + 43 * n )* fr
    
    # Griefing factor
    factor = damage / cost if cost != 0 else 0
    
    return factor

def calculate_griefing_factor_zeus_payer(r, n, f):

    # Damage calculation
    collateral_term = (n * c_payer + (n * (n + 1) / 2) * c_relay) * T
    fee_term = (n * f0 + (n * (n + 1) / 2) * f) * (T + Delta)
    principal_term = (n * r + n * f0 + n*n*f) * T
    damage = ir * (principal_term + collateral_term + fee_term)
    
    # Cost calculation
    cost_tx = (154 + 43 * n )* fr

    cost_liquidity = ir * ((c_payer + n * c_relay) * T + (f0 + n*f + r) *T )

    cost = cost_tx + cost_liquidity
    
    # Griefing factor
    factor = damage / cost if cost != 0 else 0
    
    return factor

def calculate_griefing_factor_blitz_payer(r, n,f):

    # Damage calculation
    
    principal_term = (n * r + n*(n-1)*f/2) * (4 * Delta) # t_{close} + 3\Delta = 4 hour
    damage = ir * (principal_term )
    
    # Cost calculation
    cost_tx = (154 + 43 * n )* fr

    cost_liquidity = ir * (n*f + r) * (4 * Delta)

    cost = cost_tx + cost_liquidity
    
    # Griefing factor
    factor = damage / cost if cost != 0 else 0
    
    return factor

def calculate_griefing_factor_HTLC_payer(r, n,  f):

    # Damage calculation
    damages= []
    for i in range(n):
        collateral = (r + (n - i -1) *f)
        collateral = collateral * (n - i) * clv_delta
        damages.append(ir * collateral)
    
    damage = sum(damages)
    
    # Cost calculation

    cost_liquidity = ir * (r + n * f)*(n+1) * clv_delta

    cost = cost_liquidity
    
    # Griefing factor
    factor = damage / cost if cost != 0 else 0
    
    return factor


def plot_griefing_factor():
    """Plot griefing factor vs payment value in USD for all 4 methods"""
    
    # Bitcoin to USD conversion rate
    btc_to_usd = 82000
    sats_per_btc = 100000000
    sats_to_usd = btc_to_usd / sats_per_btc  # USD per satoshi
    
    # Payment values range in USD (x-axis)
    usd_values = np.linspace(10, 3400, 1000)  # From $10 to $3400
    r_values = usd_values / sats_to_usd  # Convert to satoshis
    
    plt.figure(figsize=(14, 10))
    
    n = 20  # Number of hops
    
    # Calculate factors for Zeus Payer
    factors_zeus_payer = []
    for r in r_values:
        f = r * relay_fee_rate  # proportional fee (fraction)
        factor = calculate_griefing_factor_zeus_payer(r, n, f)
        factors_zeus_payer.append(factor)
    plt.plot(usd_values, factors_zeus_payer, label="Zeus Payer", linewidth=4)
    
    # Calculate factors for Zeus Payee
    factors_zeus_payee = []
    for r in r_values:
        f = r * relay_fee_rate  # proportional fee (fraction)
        factor = calculate_griefing_factor_zeus_payee(r, n, f)
        factors_zeus_payee.append(factor)
    plt.plot(usd_values, factors_zeus_payee, label="Zeus Payee", linewidth=4)
    
    # Calculate factors for Blitz Payer
    factors_blitz_payer = []
    for r in r_values:
        f = r * relay_fee_rate  # proportional fee (fraction)
        factor = calculate_griefing_factor_blitz_payer(r, n, f)
        factors_blitz_payer.append(factor)
    plt.plot(usd_values, factors_blitz_payer, label="Blitz Payer", linewidth=4)
    
    # Calculate factors for HTLC Payer
    factors_htlc_payer = []
    for r in r_values:
        f = r * relay_fee_rate  # proportional fee (fraction)
        factor = calculate_griefing_factor_HTLC_payer(r, n, f)
        factors_htlc_payer.append(factor)
    plt.plot(usd_values, factors_htlc_payer, label="AMHL Payer", linewidth=4)
    
    plt.xlabel('Payment Value (USD)', fontsize=28, fontweight='bold')
    plt.ylabel('Griefing Factor', fontsize=28, fontweight='bold')
    #plt.title('Griefing Factor vs Payment Value (n=10 hops)', fontsize=24, fontweight='bold')
    plt.legend(fontsize=28)
    plt.grid(True, alpha=0.3)
    plt.xticks(fontsize=24, fontweight='bold')
    plt.yticks(fontsize=24, fontweight='bold')
    
    # Add log scale option if factors vary widely
    plt.yscale('log')
    
    plt.tight_layout()
    plt.savefig('griefing_factor.png', dpi=500, bbox_inches='tight')
    plt.show()
def plot_griefing_factor_vs_hops():
    """Plot griefing factor vs number of hops for all 4 methods with fixed payment value of $3400"""
    
    # Bitcoin to USD conversion rate
    btc_to_usd = 82000
    sats_per_btc = 100000000
    sats_to_usd = btc_to_usd / sats_per_btc  # USD per satoshi
    
    # Fixed payment value in USD
    payment_usd = 3400
    r = payment_usd / sats_to_usd  # Convert to satoshis
    f = r * relay_fee_rate  # proportional fee (fraction)
    
    # Number of hops range (x-axis)
    n_values = np.arange(1, 21)  # From 1 to 20 hops
    
    plt.figure(figsize=(14, 10))
    
    # Calculate factors for Zeus Payer
    factors_zeus_payer = []
    for n in n_values:
        factor = calculate_griefing_factor_zeus_payer(r, n, f)
        factors_zeus_payer.append(factor)
    plt.plot(n_values, factors_zeus_payer, label="Zeus Payer", linewidth=4, marker='o', markersize=8)
    
    # Calculate factors for Zeus Payee
    factors_zeus_payee = []
    for n in n_values:
        factor = calculate_griefing_factor_zeus_payee(r, n, f)
        factors_zeus_payee.append(factor)
    plt.plot(n_values, factors_zeus_payee, label="Zeus Payee", linewidth=4, marker='s', markersize=8)
    
    # Calculate factors for Blitz Payer
    factors_blitz_payer = []
    for n in n_values:
        factor = calculate_griefing_factor_blitz_payer(r, n, f)
        factors_blitz_payer.append(factor)
    plt.plot(n_values, factors_blitz_payer, label="Blitz Payer", linewidth=4, marker='^', markersize=8)
    
    # Calculate factors for HTLC Payer
    factors_htlc_payer = []
    for n in n_values:
        factor = calculate_griefing_factor_HTLC_payer(r, n, f)
        factors_htlc_payer.append(factor)
    plt.plot(n_values, factors_htlc_payer, label="AMHL Payer", linewidth=4, marker='d', markersize=8)
    
    plt.xlabel('Number of Hops (n)', fontsize=28, fontweight='bold')
    plt.ylabel('Griefing Factor', fontsize=28, fontweight='bold')
    #plt.title('Griefing Factor vs Number of Hops (Payment = $3400)', fontsize=20, fontweight='bold')
    plt.legend(fontsize=28)
    plt.grid(True, alpha=0.3)
    plt.xticks(ticks=np.arange(2, 21, 4), labels=[str(i) for i in range(2, 21, 4)], fontsize=24, fontweight='bold')
    plt.yticks(fontsize=24, fontweight='bold')
    
    # Add log scale option if factors vary widely
    plt.yscale('log')
    plt.tight_layout()
    plt.savefig('griefing_factor_vs_hops.png', dpi=500, bbox_inches='tight')
    plt.show()

def plot_stake_vs_griefing_factor():
    """Plot required on-chain stake vs number of hops for different griefing factor levels"""
    
    # Fixed parameters
    n_max = 20  # This is now the number of hops (will be varied)
    T_close = 1
    Delta = 1
    #p = 1  # Number of paths (fixed at 1)
    
    # Different griefing factor levels
    griefing_factor_levels = [0.1, 0.2, 0.4, 0.8, 1.0]
    
    # Number of hops range (x-axis)
    p_values = np.arange(1, 501)  # From 1 to 500 hops
    
    plt.figure(figsize=(14, 10))
    
    for gf in griefing_factor_levels:
        required_stakes_usd = []
        
        for p in p_values:
            # Calculate damage for this number of hops
            damage = ir * p * (c_payer * n_max + (n_max * (n_max + 1) / 2) * c_relay) * (2 * T_close + Delta)
            
            # Calculate required stake for this griefing factor
            # griefing_factor = damage / stake
            # Therefore: stake = damage / griefing_factor
            required_stake = damage / gf
            
            # Convert stakes from satoshis to USD
            btc_to_usd = 82000
            sats_per_btc = 100000000
            sats_to_usd = btc_to_usd / sats_per_btc
            stake_usd = required_stake * sats_to_usd
            
            required_stakes_usd.append(stake_usd)
        
        plt.plot(p_values, required_stakes_usd, label=f'k = {gf}', linewidth=4)
    
    plt.xlabel('Number of Grieved Payments', fontsize=28, fontweight='bold')
    plt.ylabel('Minimum Payee on-chain Stake (USD)', fontsize=28, fontweight='bold')
    plt.legend(fontsize=28)
    plt.grid(True, alpha=0.3)
    plt.xticks(fontsize=24, fontweight='bold')
    plt.yticks(fontsize=24, fontweight='bold')
    
    # Use log scale for y-axis since stakes can vary widely
    #plt.yscale('log')
    
    plt.tight_layout()
    plt.savefig('stake_vs_hops.png', dpi=500, bbox_inches='tight')
    plt.show()
if __name__ == "__main__":
    # Plot basic griefing factor vs payment value
    plot_griefing_factor()
    
    # Plot griefing factor vs number of hops
    plot_griefing_factor_vs_hops()
     
    # Plot stake vs griefing factor
    plot_stake_vs_griefing_factor()