"""Shared economic calibration for the Zeus KFS and SPE plots.

Deposits and principal are locked for three hours; incoming premiums are
locked for four hours.  Relay fees, KFS-1 deposits, and the KFS-2 rollback
cost are solved jointly as fixed points.
"""

from __future__ import annotations

from dataclasses import dataclass
import math


BTC_PRICE_USD = 93_000
SATS_PER_BTC = 100_000_000
MAX_X_SATS = int(0.042 * SATS_PER_BTC)
DIRECT_PAYMENT_VBYTES = 154
DISPUTE_BASE_VBYTES = 154
PER_RELAY_TRIGGER_VBYTES = 43
WEIGHTED_OUTPUT_VBYTES = 43
ENFORCEMENT_VBYTES = 391
EPSILON_SATS = 1
DEPOSIT_PRINCIPAL_HOURS = 3
PREMIUM_HOURS = 4


def period_rate(apy: float, hours: float) -> float:
    """Return the effective liquidity rate over ``hours`` for decimal APY."""
    return math.expm1(math.log1p(apy) * hours / (365 * 24))


def direct_payment_cost(fee_rate: float) -> float:
    return DIRECT_PAYMENT_VBYTES * fee_rate


def natural_dispute_cost(fee_rate: float, n_relays: int) -> float:
    return (
        fee_rate * (DISPUTE_BASE_VBYTES + PER_RELAY_TRIGGER_VBYTES * n_relays)
        + (n_relays + 1) * EPSILON_SATS
    )


def weighted_output(
    required_cost: float, natural_cost: float, fee_rate: float
) -> tuple[float, bool, float]:
    """Return (burn value, output-present flag, resulting external cost)."""
    if required_cost <= natural_cost:
        return 0.0, False, natural_cost
    cost_with_output = natural_cost + WEIGHTED_OUTPUT_VBYTES * fee_rate
    burn_value = max(required_cost - cost_with_output, 0.0)
    return burn_value, True, cost_with_output + burn_value


@dataclass(frozen=True)
class Quote:
    relay_fees: tuple[float, ...]
    total_fee_upper: float
    relay_liquidity_costs: tuple[float, ...]
    liquidity_cost_total: float
    f_dust: float
    f_rollback: float
    rollback_output_value: float
    payee_deposit: float
    relay_deposit_spread: float
    deposit_liquidity_cost_total: float
    relay_compensation_holds: bool


def quote(
    *, n_relays: int, x_sats: float, fee_rate: float, apy: float, k: float | None
) -> Quote:
    """Compute a binding cost-based route quote.

    When ``k`` is provided, the rollback path is provisioned for KFS-2.
    """
    if n_relays < 1:
        raise ValueError("n_relays must be positive")

    q3 = period_rate(apy, DEPOSIT_PRINCIPAL_HOURS)
    q4 = period_rate(apy, PREMIUM_HOURS)
    denominator = 1 - q3 * (n_relays - 1)
    if denominator <= 0:
        raise ValueError("KFS-1 deposit fixed point is infeasible")

    f_dust = ENFORCEMENT_VBYTES * fee_rate
    natural_rollback = natural_dispute_cost(fee_rate, n_relays)

    def binding_fees(
        f_rollback: float,
    ) -> tuple[tuple[float, ...], float, float, list[float]]:
        fees = [q3 * x_sats for _ in range(n_relays)]
        for _ in range(200):
            total_fee = sum(fees)
            payee_deposit = max(
                f_rollback + f_dust - total_fee,
                f_dust + total_fee,
            )
            relay_deposit_spread = q3 * payee_deposit / denominator
            principal_balance = x_sats + f_dust + total_fee
            next_fees = []
            incoming_premium = f_dust
            for relay_index in range(1, n_relays + 1):
                deposit = (
                    payee_deposit
                    + (n_relays - relay_index) * relay_deposit_spread
                )
                next_fees.append(
                    q3 * (deposit + principal_balance) + q4 * incoming_premium
                )
                incoming_premium += fees[relay_index - 1]
            error = max(abs(new - old) for new, old in zip(next_fees, fees))
            fees = next_fees
            if error <= 1e-11 * max(1.0, max(fees)):
                break
        else:
            raise RuntimeError("Binding relay-fee fixed point did not converge")

        total_fee = sum(fees)
        payee_deposit = max(
            f_rollback + f_dust - total_fee,
            f_dust + total_fee,
        )
        relay_deposit_spread = q3 * payee_deposit / denominator
        deposit_costs = [
            q3 * (payee_deposit + (n_relays - i) * relay_deposit_spread)
            for i in range(1, n_relays + 1)
        ]
        return tuple(fees), payee_deposit, relay_deposit_spread, deposit_costs

    if k is None:
        f_rollback = natural_rollback
        rollback_output_value = 0.0
        relay_fees, payee_deposit, relay_deposit_spread, deposit_costs = (
            binding_fees(f_rollback)
        )
    else:
        natural_fees, _, _, _ = binding_fees(natural_rollback)
        required_rollback = (1 + k) * sum(natural_fees) / k
        if natural_rollback >= required_rollback:
            f_rollback = natural_rollback
            rollback_output_value = 0.0
            relay_fees, payee_deposit, relay_deposit_spread, deposit_costs = (
                binding_fees(f_rollback)
            )
        else:
            base_with_output = natural_rollback + WEIGHTED_OUTPUT_VBYTES * fee_rate
            f_rollback = max(base_with_output, required_rollback)
            for _ in range(100):
                fees, _, _, _ = binding_fees(f_rollback)
                next_rollback = max(base_with_output, (1 + k) * sum(fees) / k)
                if abs(next_rollback - f_rollback) <= 1e-10 * max(
                    1.0, next_rollback
                ):
                    f_rollback = next_rollback
                    break
                f_rollback = next_rollback
            else:
                raise RuntimeError("KFS-2 rollback fixed point did not converge")
            rollback_output_value = max(f_rollback - base_with_output, 0.0)
            relay_fees, payee_deposit, relay_deposit_spread, deposit_costs = (
                binding_fees(f_rollback)
            )

    total_fee_upper = sum(relay_fees)
    principal_balance = x_sats + f_dust + total_fee_upper
    liquidity_costs = []
    incoming_premium = f_dust
    for relay_index in range(1, n_relays + 1):
        deposit = (
            payee_deposit
            + (n_relays - relay_index) * relay_deposit_spread
        )
        liquidity_costs.append(
            q3 * (deposit + principal_balance) + q4 * incoming_premium
        )
        incoming_premium += relay_fees[relay_index - 1]
    relay_compensation_holds = all(
        abs(fee - cost) <= 1e-8 * max(1.0, cost)
        for fee, cost in zip(relay_fees, liquidity_costs)
    ) and relay_deposit_spread + 1e-8 >= max(deposit_costs)
    return Quote(
        relay_fees=relay_fees,
        total_fee_upper=total_fee_upper,
        relay_liquidity_costs=tuple(liquidity_costs),
        liquidity_cost_total=sum(liquidity_costs),
        f_dust=f_dust,
        f_rollback=f_rollback,
        rollback_output_value=rollback_output_value,
        payee_deposit=payee_deposit,
        relay_deposit_spread=relay_deposit_spread,
        deposit_liquidity_cost_total=sum(deposit_costs),
        relay_compensation_holds=relay_compensation_holds,
    )


def spe_feasible(q: Quote, x_sats: float, fee_rate: float) -> bool:
    return (
        x_sats + 1e-8 >= q.f_dust + q.f_rollback
        and q.total_fee_upper <= direct_payment_cost(fee_rate) + 1e-8
        and q.relay_compensation_holds
    )


def max_spe_payment(
    *,
    n_relays: int,
    fee_rate: float,
    apy: float,
    k: float,
    cap_sats: float = MAX_X_SATS,
) -> tuple[float, Quote] | None:
    """Return the largest joint SPE/KFS-2 payment, if one exists."""
    direct_cost = direct_payment_cost(fee_rate)
    q_cap = quote(
        n_relays=n_relays,
        x_sats=cap_sats,
        fee_rate=fee_rate,
        apy=apy,
        k=k,
    )
    if q_cap.total_fee_upper <= direct_cost + 1e-8:
        upper, q_upper = cap_sats, q_cap
    else:
        low, high = 0.0, cap_sats
        q_zero = quote(
            n_relays=n_relays, x_sats=0.0, fee_rate=fee_rate, apy=apy, k=k
        )
        if q_zero.total_fee_upper > direct_cost + 1e-8:
            return None
        for _ in range(55):
            mid = (low + high) / 2
            q_mid = quote(
                n_relays=n_relays,
                x_sats=mid,
                fee_rate=fee_rate,
                apy=apy,
                k=k,
            )
            if q_mid.total_fee_upper <= direct_cost:
                low = mid
            else:
                high = mid
        upper = low
        q_upper = quote(
            n_relays=n_relays,
            x_sats=upper,
            fee_rate=fee_rate,
            apy=apy,
            k=k,
        )
    return (upper, q_upper) if spe_feasible(q_upper, upper, fee_rate) else None


def joint_payment_interval(
    *, n_relays: int, fee_rate: float, apy: float, k: float
) -> tuple[float, float] | None:
    """Return the joint SPE/KFS-2 payment interval in satoshis."""
    upper_result = max_spe_payment(
        n_relays=n_relays, fee_rate=fee_rate, apy=apy, k=k
    )
    if upper_result is None:
        return None
    upper, _ = upper_result
    low, high = 0.0, upper
    for _ in range(55):
        mid = (low + high) / 2
        q_mid = quote(
            n_relays=n_relays,
            x_sats=mid,
            fee_rate=fee_rate,
            apy=apy,
            k=k,
        )
        if mid >= q_mid.f_dust + q_mid.f_rollback:
            high = mid
        else:
            low = mid
    return high, upper
