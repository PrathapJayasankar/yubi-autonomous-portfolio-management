import math
import unittest

from src.portfolio.models import ASSET_ORDER, AssetId, Holding, MarketSnapshot, Portfolio
from src.portfolio.valuation import (
    calculate_allocation_weights,
    calculate_asset_values,
    calculate_maximum_drawdown,
    calculate_portfolio_value,
    calculate_simple_return,
    calculate_simple_returns,
)


class ValuationTests(unittest.TestCase):
    def setUp(self):
        self.portfolio = Portfolio(
            portfolio_id="P-C001-001",
            client_id="C001",
            holdings=(
                Holding(AssetId.EQUITY, 400.0),
                Holding(AssetId.BONDS, 350.0),
                Holding(AssetId.GOLD, 100.0),
            ),
            cash_balance=15000.0,
            month=1,
            state_version=1,
        )
        self.prices = {
            AssetId.EQUITY: 100.0,
            AssetId.BONDS: 100.0,
            AssetId.GOLD: 100.0,
            AssetId.CASH: 100.0,
        }

    def test_asset_values_and_total_portfolio_value(self):
        asset_values = calculate_asset_values(self.portfolio, self.prices)
        self.assertEqual(asset_values[AssetId.EQUITY], 40000.0)
        self.assertEqual(asset_values[AssetId.BONDS], 35000.0)
        self.assertEqual(asset_values[AssetId.GOLD], 10000.0)
        self.assertEqual(asset_values[AssetId.CASH], 15000.0)
        self.assertEqual(calculate_portfolio_value(self.portfolio, self.prices), 100000.0)

    def test_asset_values_from_market_snapshot(self):
        snapshot = MarketSnapshot(
            month=1,
            scenario_id="baseline",
            prices={
                AssetId.EQUITY: 101.0,
                AssetId.BONDS: 102.0,
                AssetId.GOLD: 103.0,
                AssetId.CASH: 100.0,
            },
        )
        values = calculate_asset_values(self.portfolio, snapshot)
        self.assertEqual(values[AssetId.EQUITY], 40400.0)
        self.assertEqual(values[AssetId.BONDS], 35700.0)
        self.assertEqual(values[AssetId.GOLD], 10300.0)
        self.assertEqual(calculate_portfolio_value(self.portfolio, snapshot), 101400.0)

    def test_allocation_weights_follow_asset_order_and_sum_to_one(self):
        weights = calculate_allocation_weights(self.portfolio, self.prices)
        self.assertEqual(tuple(weights), ASSET_ORDER)
        self.assertEqual(weights[AssetId.EQUITY], 0.4)
        self.assertEqual(weights[AssetId.BONDS], 0.35)
        self.assertEqual(weights[AssetId.GOLD], 0.10)
        self.assertEqual(weights[AssetId.CASH], 0.15)
        self.assertAlmostEqual(math.fsum(weights.values()), 1.0, places=12)

    def test_cash_only_portfolio_has_full_cash_weight(self):
        portfolio = Portfolio("P-C002-000", "C002", (), 250.5, 0, 0)
        weights = calculate_allocation_weights(portfolio, self.prices)
        self.assertEqual(weights[AssetId.CASH], 1.0)
        self.assertEqual(weights[AssetId.EQUITY], 0.0)
        self.assertEqual(weights[AssetId.BONDS], 0.0)
        self.assertEqual(weights[AssetId.GOLD], 0.0)

    def test_simple_return_normal_case(self):
        self.assertAlmostEqual(calculate_simple_return(110.0, 100.0), 0.10, places=12)
        self.assertAlmostEqual(calculate_simple_return(90.0, 100.0), -0.10, places=12)

    def test_simple_returns_consecutive_values(self):
        returns = calculate_simple_returns((100.0, 110.0, 99.0, 108.0))
        self.assertEqual(len(returns), 3)
        self.assertAlmostEqual(returns[0], 0.10, places=12)
        self.assertAlmostEqual(returns[1], -0.10, places=12)
        self.assertAlmostEqual(returns[2], (108.0 / 99.0) - 1.0, places=12)

    def test_simple_returns_single_value_is_insufficient_history(self):
        with self.assertRaises(ValueError):
            calculate_simple_returns((100.0,))

    def test_simple_returns_empty_input(self):
        with self.assertRaises(ValueError):
            calculate_simple_returns(())

    def test_maximum_drawdown_normal_case(self):
        self.assertAlmostEqual(
            calculate_maximum_drawdown((100.0, 120.0, 90.0, 110.0, 80.0)),
            1.0 - (80.0 / 120.0),
            places=12,
        )

    def test_maximum_drawdown_no_decline(self):
        self.assertEqual(calculate_maximum_drawdown((100.0, 105.0, 110.0)), 0.0)

    def test_maximum_drawdown_single_value(self):
        self.assertEqual(calculate_maximum_drawdown((100.0,)), 0.0)

    def test_maximum_drawdown_empty_input(self):
        with self.assertRaises(ValueError):
            calculate_maximum_drawdown(())

    def test_zero_negative_or_nonfinite_portfolio_values(self):
        for invalid in (0.0, -1.0, math.nan, math.inf, -math.inf):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    calculate_portfolio_value(
                        Portfolio("P-C001-000", "C001", (), invalid, 0, 0),
                        self.prices,
                    )
                with self.assertRaises(ValueError):
                    calculate_simple_return(invalid, 100.0)
                with self.assertRaises(ValueError):
                    calculate_simple_return(100.0, invalid)
                with self.assertRaises(ValueError):
                    calculate_maximum_drawdown((100.0, invalid))

    def test_invalid_or_missing_prices(self):
        invalid_prices = (
            dict(self.prices, **{AssetId.EQUITY: 0.0}),
            dict(self.prices, **{AssetId.BONDS: math.inf}),
            dict(self.prices, **{AssetId.GOLD: math.nan}),
            {AssetId.EQUITY: 100.0, AssetId.BONDS: 100.0, AssetId.GOLD: 100.0},
            dict(self.prices, **{"Unknown": 100.0}),
            dict(self.prices, **{AssetId.CASH: -1.0}),
        )
        for prices in invalid_prices:
            with self.subTest(prices=prices):
                with self.assertRaises(ValueError):
                    calculate_portfolio_value(self.portfolio, prices)

    def test_invalid_portfolio_cash_and_quantity_values(self):
        with self.assertRaises(ValueError):
            calculate_portfolio_value(None, self.prices)

        with self.assertRaises(ValueError):
            calculate_asset_values(
                Portfolio("P-C001-000", "C001", (), math.inf, 0, 0),
                self.prices,
            )

    def test_zero_quantity_and_missing_holdings_are_valid(self):
        portfolio = Portfolio(
            "P-C001-000",
            "C001",
            (Holding(AssetId.EQUITY, 0.0),),
            100.0,
            0,
            0,
        )
        values = calculate_asset_values(portfolio, self.prices)
        self.assertEqual(values[AssetId.EQUITY], 0.0)
        self.assertEqual(values[AssetId.CASH], 100.0)
        self.assertEqual(calculate_portfolio_value(portfolio, self.prices), 100.0)

    def test_numerical_precision_uses_finite_operations(self):
        values = tuple(100000.0 + index * 0.01 for index in range(10))
        weights = calculate_allocation_weights(
            Portfolio(
                "P-C001-000",
                "C001",
                (Holding(AssetId.EQUITY, 400.0),),
                60000.0,
                0,
                0,
            ),
            self.prices,
        )
        self.assertTrue(all(math.isfinite(weight) for weight in weights.values()))
        self.assertAlmostEqual(math.fsum(weights.values()), 1.0, places=12)

        drawdown = calculate_maximum_drawdown(values)
        self.assertTrue(math.isfinite(drawdown))
        self.assertEqual(drawdown, 0.0)

    def test_invalid_simple_return_inputs_are_explicit(self):
        with self.assertRaises(ValueError):
            calculate_simple_return(100.0, 0.0)
        with self.assertRaises(ValueError):
            calculate_simple_return(-100.0, 100.0)
        with self.assertRaises(ValueError):
            calculate_simple_returns(None)

    def test_aggregation_overflow_is_reported_as_value_error(self):
        portfolio = Portfolio(
            "P-C001-000",
            "C001",
            (
                Holding(AssetId.EQUITY, 1e308),
                Holding(AssetId.BONDS, 1e308),
                Holding(AssetId.GOLD, 1e308),
            ),
            1e308,
            0,
            0,
        )
        finite_prices = {
            AssetId.EQUITY: 1.0,
            AssetId.BONDS: 1.0,
            AssetId.GOLD: 1.0,
            AssetId.CASH: 1.0,
        }
        with self.assertRaisesRegex(ValueError, "portfolio value overflow"):
            calculate_portfolio_value(portfolio, finite_prices)

        with self.assertRaises(ValueError):
            calculate_simple_return(1e308, 1e-308)

    def test_asset_multiplication_overflow_is_reported_as_value_error(self):
        portfolio = Portfolio(
            "P-C001-000",
            "C001",
            (Holding(AssetId.EQUITY, 1e308),),
            1.0,
            0,
            0,
        )
        overflow_prices = dict(self.prices, **{AssetId.EQUITY: 10.0})
        with self.assertRaisesRegex(ValueError, "asset value for Equity"):
            calculate_asset_values(portfolio, overflow_prices)


if __name__ == "__main__":
    unittest.main()
