#!/usr/bin/env python3
"""Report the operating point quoted in the evaluation text."""

from economic_calibration import (
    BTC_PRICE_USD,
    SATS_PER_BTC,
    max_spe_payment,
    natural_dispute_cost,
    weighted_output,
)


N_RELAYS = 20
FEE_RATE = 9
APY = 0.05
K = 0.2
P_CONCURRENT = 483


def usd(sats: float) -> float:
    return sats / SATS_PER_BTC * BTC_PRICE_USD


result = max_spe_payment(
    n_relays=N_RELAYS, fee_rate=FEE_RATE, apy=APY, k=K
)
if result is None:
    raise RuntimeError("the reported operating point is infeasible")
payment, quote = result
kfs4 = P_CONCURRENT * quote.deposit_liquidity_cost_total / K
_, _, redemption = weighted_output(
    quote.liquidity_cost_total / K,
    natural_dispute_cost(FEE_RATE, N_RELAYS),
    FEE_RATE,
)
print(f"maximum feasible payment: {usd(payment):.9f} USD")
print(f"KFS-4-only stake: {usd(kfs4):.9f} USD")
print(f"per-MHP redemption floor: {usd(redemption):.9f} USD")
print(f"combined reusable stake: {usd(max(kfs4, redemption)):.9f} USD")
