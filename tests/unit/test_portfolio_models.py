import math
import unittest
from dataclasses import FrozenInstanceError
from types import MappingProxyType

from src.portfolio.models import (
    ASSET_ORDER,
    AllocationConstraints,
    AllocationReasonCode,
    AllocationResult,
    AllocationStatus,
    AssetId,
    ClientProfile,
    Holding,
    InvestmentObjective,
    MarketSnapshot,
    NumericalDiagnostics,
    Portfolio,
    RebalanceBatch,
    RiskCategory,
    RiskProfile,
    TradeProposal,
    TradeSide,
)


class PortfolioModelTests(unittest.TestCase):
    def setUp(self):
        self.risk_profile = RiskProfile(
            category=RiskCategory.MODERATE,
            target_weights=(0.40, 0.35, 0.10, 0.15),
            maximum_equity=0.45,
            minimum_cash=0.15,
            forecast_annual_volatility_ceiling=0.12,
        )
        self.client = ClientProfile(
            client_id="C001",
            objective=InvestmentObjective.BALANCED_GROWTH,
            horizon_years=12,
            risk_category=RiskCategory.MODERATE,
            risk_profile_id="RP-MODERATE",
            initial_capital=100000.0,
        )

    def test_asset_order_is_exact_and_deterministic(self):
        self.assertEqual(
            ASSET_ORDER,
            (AssetId.EQUITY, AssetId.BONDS, AssetId.GOLD, AssetId.CASH),
        )

    def test_risk_profile_normal_case(self):
        self.assertEqual(self.risk_profile.target_weights, (0.40, 0.35, 0.10, 0.15))
        self.assertEqual(self.risk_profile.category, RiskCategory.MODERATE)

    def test_risk_profile_rejects_invalid_weights_and_ceiling(self):
        with self.assertRaises(ValueError):
            RiskProfile(RiskCategory.MODERATE, (0.40, 0.35, 0.10, 0.14), 0.45, 0.15, 0.12)
        with self.assertRaises(ValueError):
            RiskProfile(RiskCategory.MODERATE, (0.40, 0.35, 0.10, 0.15), 1.20, 0.15, 0.12)
        with self.assertRaises(ValueError):
            RiskProfile(RiskCategory.MODERATE, (0.40, 0.35, 0.10, 0.15), 0.45, 0.15, math.inf)

    def test_client_profile_normal_case(self):
        self.assertEqual(self.client.client_id, "C001")
        self.assertEqual(self.client.available_assets, ASSET_ORDER)

    def test_client_profile_rejects_invalid_fields(self):
        invalid_cases = (
            {"client_id": "C051"},
            {"horizon_years": 21},
            {"horizon_years": 12.5},
            {"initial_capital": 99999.0},
            {"objective": "Unknown objective"},
            {"available_assets": (AssetId.EQUITY, AssetId.BONDS, AssetId.GOLD)},
            {"available_assets": (AssetId.CASH, AssetId.BONDS, AssetId.GOLD, AssetId.EQUITY)},
        )
        for changes in invalid_cases:
            values = {
                "client_id": self.client.client_id,
                "objective": self.client.objective,
                "horizon_years": self.client.horizon_years,
                "risk_category": self.client.risk_category,
                "risk_profile_id": self.client.risk_profile_id,
                "initial_capital": self.client.initial_capital,
                "available_assets": self.client.available_assets,
            }
            values.update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                ClientProfile(**values)

    def test_holding_normal_and_cash_rejection(self):
        holding = Holding(AssetId.EQUITY, 125.25)
        self.assertEqual(holding.asset, AssetId.EQUITY)
        with self.assertRaises(ValueError):
            Holding(AssetId.CASH, 100.0)
        with self.assertRaises(ValueError):
            Holding(AssetId.GOLD, -1.0)
        with self.assertRaises(ValueError):
            Holding("Crypto", 1.0)
        with self.assertRaises(ValueError):
            Holding(AssetId.BONDS, math.nan)

    def test_portfolio_cash_only_and_immutability(self):
        portfolio = Portfolio(
            portfolio_id="P-C001-000",
            client_id="C001",
            holdings=(Holding(AssetId.EQUITY, 400.0), Holding(AssetId.BONDS, 350.0)),
            cash_balance=15000.0,
            month=0,
            state_version=0,
        )
        self.assertEqual(portfolio.cash_balance, 15000.0)
        self.assertFalse(any(holding.asset is AssetId.CASH for holding in portfolio.holdings))
        with self.assertRaises(FrozenInstanceError):
            portfolio.cash_balance = 20000.0

    def test_portfolio_rejects_negative_duplicate_and_cash_holdings(self):
        with self.assertRaises(ValueError):
            Portfolio("P", "C001", (), -1.0, 0, 0)
        with self.assertRaises(ValueError):
            Portfolio(
                "P", "C001",
                (Holding(AssetId.EQUITY, 1.0), Holding(AssetId.EQUITY, 2.0)),
                1000.0, 0, 0,
            )
        with self.assertRaises(ValueError):
            Holding(AssetId.CASH, 1.0)

    def test_market_snapshot_normal_and_mapping_immutability(self):
        snapshot = MarketSnapshot(
            month=1,
            scenario_id="baseline",
            prices={
                AssetId.EQUITY: 101.0,
                AssetId.BONDS: 100.5,
                AssetId.GOLD: 99.0,
                AssetId.CASH: 100.1,
            },
            returns={
                AssetId.EQUITY: 0.01,
                AssetId.BONDS: 0.005,
                AssetId.GOLD: -0.01,
                AssetId.CASH: 0.001,
            },
        )
        self.assertIsInstance(snapshot.prices, MappingProxyType)
        self.assertEqual(snapshot.prices[AssetId.CASH], 100.1)
        with self.assertRaises(TypeError):
            snapshot.prices[AssetId.CASH] = 99.0

    def test_market_snapshot_rejects_missing_or_invalid_prices(self):
        valid = {
            AssetId.EQUITY: 100.0,
            AssetId.BONDS: 100.0,
            AssetId.GOLD: 100.0,
            AssetId.CASH: 100.0,
        }
        with self.assertRaises(ValueError):
            MarketSnapshot(1, "baseline", {AssetId.EQUITY: 100.0})
        with self.assertRaises(ValueError):
            MarketSnapshot(1, "baseline", dict(valid, **{AssetId.EQUITY: 0.0}))
        with self.assertRaises(ValueError):
            MarketSnapshot(1, "baseline", dict(valid, **{AssetId.GOLD: math.inf}))
        with self.assertRaises(ValueError):
            MarketSnapshot(25, "baseline", valid)

    def test_allocation_constraints_normal_and_invalid_intersections(self):
        constraints = AllocationConstraints(
            minimum_cash=0.15,
            maximum_equity=0.45,
            minimum_bonds=0.10,
            objective_maximum_equity=0.70,
            horizon_maximum_equity=0.60,
            forecast_annual_volatility_ceiling=0.12,
        )
        self.assertEqual(constraints.minimum_cash, 0.15)
        with self.assertRaises(ValueError):
            AllocationConstraints(0.70, 0.20, 0.40, 0.30, 0.20, 0.12)

    def test_trade_proposal_normal_and_rejects_cash_or_invalid_values(self):
        proposal = TradeProposal(
            order_id="O-C001-baseline-12-EQUITY-001",
            batch_id="B-C001-baseline-12",
            client_id="C001",
            portfolio_id="P-C001-012",
            portfolio_version=12,
            month=12,
            asset=AssetId.EQUITY,
            side=TradeSide.BUY,
            quantity=10.0,
            price=100.0,
            gross_notional=1000.0,
            fee=1.0,
        )
        self.assertEqual(proposal.asset, AssetId.EQUITY)
        with self.assertRaises(ValueError):
            TradeProposal(
                "O1", "B1", "C001", "P1", 1, 12,
                AssetId.CASH, TradeSide.BUY, 1.0, 100.0, 100.0, 0.10,
            )
        with self.assertRaises(ValueError):
            TradeProposal(
                "O1", "B1", "C001", "P1", 1, 12,
                AssetId.GOLD, TradeSide.SELL, 1.0, 100.0, 0.99, 0.01,
            )

    def test_rebalance_batch_normal_and_immutability(self):
        proposal = TradeProposal(
            "O1", "B1", "C001", "P1", 1, 12,
            AssetId.EQUITY, TradeSide.BUY, 10.0, 100.0, 1000.0, 1.0,
        )
        batch = RebalanceBatch(
            batch_id="B1",
            scenario_id="baseline",
            client_id="C001",
            portfolio_id="P1",
            month=12,
            portfolio_version=1,
            proposals=(proposal,),
            staged_cash=14998.5,
            staged_total_value=99990.0,
            staged_weights={
                AssetId.EQUITY: 0.40,
                AssetId.BONDS: 0.35,
                AssetId.GOLD: 0.10,
                AssetId.CASH: 0.15,
            },
            total_fees=1.0,
        )
        self.assertIsInstance(batch.staged_weights, MappingProxyType)
        with self.assertRaises(TypeError):
            batch.staged_weights[AssetId.CASH] = 0.20

    def test_rebalance_batch_rejects_negative_cash_mismatches_and_duplicate_orders(self):
        proposal = TradeProposal(
            "O1", "B1", "C001", "P1", 1, 12,
            AssetId.BONDS, TradeSide.SELL, 10.0, 100.0, 1000.0, 1.0,
        )
        base = {
            "batch_id": "B1", "scenario_id": "baseline", "client_id": "C001",
            "portfolio_id": "P1", "month": 12, "portfolio_version": 1,
            "proposals": (proposal,), "staged_cash": 14998.5,
            "staged_total_value": 99990.0,
            "staged_weights": {
                AssetId.EQUITY: 0.40, AssetId.BONDS: 0.35,
                AssetId.GOLD: 0.10, AssetId.CASH: 0.15,
            }, "total_fees": 1.0,
        }
        with self.assertRaises(ValueError):
            RebalanceBatch(**dict(base, staged_cash=-1.0))
        with self.assertRaises(ValueError):
            RebalanceBatch(**dict(base, staged_weights={
                AssetId.EQUITY: 0.40, AssetId.BONDS: 0.35,
                AssetId.GOLD: 0.10, AssetId.CASH: 0.14,
            }))
        with self.assertRaises(ValueError):
            RebalanceBatch(**dict(base, proposals=(proposal, proposal)))

    def test_rebalance_batch_rejects_mismatched_cash_weight(self):
        proposal = TradeProposal(
            "O1", "B1", "C001", "P1", 1, 12,
            AssetId.EQUITY, TradeSide.BUY, 10.0, 100.0, 1000.0, 1.00,
        )
        with self.assertRaises(ValueError):
            RebalanceBatch(
                batch_id="B1", scenario_id="baseline", client_id="C001",
                portfolio_id="P1", month=12, portfolio_version=1,
                proposals=(proposal,), staged_cash=14998.5,
                staged_total_value=100000.0,
                staged_weights={
                    AssetId.EQUITY: 0.40, AssetId.BONDS: 0.35,
                    AssetId.GOLD: 0.10, AssetId.CASH: 0.15,
                }, total_fees=1.0,
            )

    def test_trade_proposal_rejects_wrong_cent_fee_or_notional(self):
        with self.assertRaises(ValueError):
            TradeProposal(
                "O1", "B1", "C001", "P1", 1, 12,
                AssetId.EQUITY, TradeSide.BUY, 10.0, 100.01, 1000.101, 1.00,
            )
        with self.assertRaises(ValueError):
            TradeProposal(
                "O1", "B1", "C001", "P1", 1, 12,
                AssetId.EQUITY, TradeSide.BUY, 10.0, 100.0, 1000.0, 1.01,
            )

    def test_allocation_result_success(self):
        weights = {
            AssetId.EQUITY: 0.40,
            AssetId.BONDS: 0.35,
            AssetId.GOLD: 0.10,
            AssetId.CASH: 0.15,
        }
        result = AllocationResult(
            AllocationStatus.FEASIBLE,
            AllocationReasonCode.NONE,
            "Allocation satisfies all approved constraints.",
            weights,
            NumericalDiagnostics(
                min_variance=0.005,
                achieved_variance=0.006,
                risk_limit=0.0144,
                residual=1e-10,
            ),
        )
        self.assertIsInstance(result.weights, MappingProxyType)

    def test_failed_allocation_results_never_contain_weights(self):
        for status, reason in (
            (AllocationStatus.INFEASIBLE_LINEAR, AllocationReasonCode.LINEAR_CONSTRAINT_INFEASIBLE),
            (AllocationStatus.INFEASIBLE_RISK, AllocationReasonCode.MINIMUM_RISK_EXCEEDS_CEILING),
            (AllocationStatus.SOLVER_FAILURE, AllocationReasonCode.NUMERICAL_RANK_UNCERTAIN),
        ):
            result = AllocationResult(status, reason, "No feasible verified allocation.")
            self.assertIsNone(result.weights)

        with self.assertRaises(ValueError):
            AllocationResult(
                AllocationStatus.INFEASIBLE_RISK,
                AllocationReasonCode.MINIMUM_RISK_EXCEEDS_CEILING,
                "Invalid failure payload.",
                {AssetId.EQUITY: 0.4, AssetId.BONDS: 0.35,
                 AssetId.GOLD: 0.1, AssetId.CASH: 0.15},
            )

    def test_failed_feasible_reason_and_missing_weights_are_invalid(self):
        with self.assertRaises(ValueError):
            AllocationResult(
                AllocationStatus.FEASIBLE,
                AllocationReasonCode.NUMERICAL_RANK_UNCERTAIN,
                "Contradictory feasible result.",
                {AssetId.EQUITY: 0.4, AssetId.BONDS: 0.35,
                 AssetId.GOLD: 0.1, AssetId.CASH: 0.15},
            )
        with self.assertRaises(ValueError):
            AllocationResult(
                AllocationStatus.FEASIBLE,
                AllocationReasonCode.NONE,
                "Missing weights.",
            )

    def test_allocation_constraints_accepts_cash_bonds_with_upper_equity_bound(self):
        constraints = AllocationConstraints(
            minimum_cash=0.40,
            maximum_equity=0.30,
            minimum_bonds=0.40,
            objective_maximum_equity=0.30,
            horizon_maximum_equity=0.30,
            forecast_annual_volatility_ceiling=0.12,
            objective_minimum_cash=0.40,
        )
        self.assertEqual(constraints.minimum_cash, 0.40)
        self.assertEqual(constraints.minimum_bonds, 0.40)
        self.assertEqual(constraints.maximum_equity, 0.30)

    def test_client_profile_rejects_risk_profile_category_mismatch(self):
        with self.assertRaises(ValueError):
            ClientProfile(
                client_id="C001",
                objective=InvestmentObjective.BALANCED_GROWTH,
                horizon_years=12,
                risk_category=RiskCategory.MODERATE,
                risk_profile_id="RP-CONSERVATIVE",
                initial_capital=100000.0,
            )

    def test_numerical_diagnostics_reject_negative_values(self):
        negative_values = (
            {"min_variance": -0.001}, {"achieved_variance": -0.001},
            {"risk_limit": -0.12}, {"residual": -1e-10},
            {"pivot_tolerance": -1e-10}, {"lambda_value": -1.0},
            {"objective_value": -1.0}, {"rank": -1},
            {"bisection_iterations": -1},
        )
        for values in negative_values:
            with self.subTest(values=values), self.assertRaises(ValueError):
                NumericalDiagnostics(**values)

    def test_allocation_result_validates_failure_diagnostics_type(self):
        with self.assertRaises(ValueError):
            AllocationResult(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.NUMERICAL_RANK_UNCERTAIN,
                "Invalid diagnostics type.",
                numerical_diagnostics={"rank": 2},
            )

    def test_allocation_result_rejects_inconsistent_status_reason(self):
        with self.assertRaises(ValueError):
            AllocationResult(
                AllocationStatus.INFEASIBLE_LINEAR,
                AllocationReasonCode.MINIMUM_RISK_EXCEEDS_CEILING,
                "Contradictory status and reason.",
            )
        with self.assertRaises(ValueError):
            AllocationResult(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.LINEAR_CONSTRAINT_INFEASIBLE,
                "Contradictory status and reason.",
            )


if __name__ == "__main__":
    unittest.main()
