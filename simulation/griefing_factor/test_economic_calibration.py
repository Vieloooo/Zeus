#!/usr/bin/env python3
"""Small invariant checks for the economic calibration."""

from __future__ import annotations

import unittest

from economic_calibration import (
    BTC_PRICE_USD,
    SATS_PER_BTC,
    period_rate,
    quote,
)


class EconomicCalibrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.n = 5
        cls.k = 0.2
        cls.result = quote(
            n_relays=cls.n,
            x_sats=100 / BTC_PRICE_USD * SATS_PER_BTC,
            fee_rate=0.1,
            apy=0.30,
            k=cls.k,
        )

    def test_each_fee_equals_component_liquidity_cost(self) -> None:
        for fee, cost in zip(
            self.result.relay_fees, self.result.relay_liquidity_costs
        ):
            self.assertAlmostEqual(fee, cost, places=8)

    def test_kfs1_deposit_spread_covers_largest_deposit_cost(self) -> None:
        q3 = period_rate(0.30, 3)
        largest_deposit_cost = q3 * (
            self.result.payee_deposit
            + (self.n - 1) * self.result.relay_deposit_spread
        )
        self.assertAlmostEqual(
            self.result.relay_deposit_spread, largest_deposit_cost, places=8
        )

    def test_kfs2_rollback_inequality(self) -> None:
        required = (1 + self.k) * self.result.liquidity_cost_total / self.k
        self.assertGreaterEqual(self.result.f_rollback + 1e-8, required)


if __name__ == "__main__":
    unittest.main()
