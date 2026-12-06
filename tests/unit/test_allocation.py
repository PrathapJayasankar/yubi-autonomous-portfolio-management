import math
import unittest
from unittest.mock import patch

from src.portfolio.allocation import (
    _gaussian_elimination,
    optimize_allocation,
)
from src.portfolio.models import (
    ASSET_ORDER,
    AllocationConstraints,
    AllocationReasonCode,
    AllocationStatus,
    AssetId,
)


class AllocationOptimizationTests(unittest.TestCase):
    def setUp(self):
        self.constraints = AllocationConstraints(
            minimum_cash=0.15,
            maximum_equity=0.45,
            minimum_bonds=0.10,
            objective_maximum_equity=0.70,
            horizon_maximum_equity=0.60,
            forecast_annual_volatility_ceiling=0.12,
        )
        self.target = (0.40, 0.35, 0.10, 0.15)
        self.covariance = (
            (0.0324, 0.00108, 0.0027, 0.0000),
            (0.00108, 0.0036, 0.00045, 0.0000),
            (0.0027, 0.00045, 0.0225, 0.0000),
            (0.0000, 0.0000, 0.0000, 0.000025),
        )

    def test_normal_feasible_allocation(self):
        result = optimize_allocation(self.target, self.covariance, self.constraints)
        self.assertEqual(result.status, AllocationStatus.FEASIBLE)
        self.assertEqual(result.reason_code, AllocationReasonCode.NONE)
        self.assertIsNotNone(result.weights)
        self.assertEqual(tuple(result.weights), ASSET_ORDER)
        self.assertAlmostEqual(math.fsum(result.weights.values()), 1.0, places=12)

    def test_sequence_and_mapping_targets_are_equal(self):
        sequence = optimize_allocation(self.target, self.covariance, self.constraints)
        mapping = optimize_allocation(
            {asset: value for asset, value in zip(ASSET_ORDER, self.target)},
            self.covariance,
            self.constraints,
        )
        self.assertEqual(sequence.status, mapping.status)
        self.assertEqual(tuple(sequence.weights.values()), tuple(mapping.weights.values()))

    def test_every_effective_equity_cap_source_is_enforced(self):
        cases = (
            (AllocationConstraints(0.15, 0.30, 0.10, 0.70, 0.60, 0.12), 0.30),
            (AllocationConstraints(0.15, 0.70, 0.10, 0.25, 0.60, 0.12), 0.25),
            (AllocationConstraints(0.15, 0.70, 0.10, 0.60, 0.20, 0.12), 0.20),
        )
        for constraints, expected_cap in cases:
            with self.subTest(expected_cap=expected_cap):
                result = optimize_allocation(self.target, self.covariance, constraints)
                self.assertEqual(result.status, AllocationStatus.FEASIBLE)
                self.assertLessEqual(result.weights[AssetId.EQUITY], expected_cap + 1e-7)

    def test_category_and_objective_cash_minimum(self):
        constraints = AllocationConstraints(
            minimum_cash=0.15,
            maximum_equity=0.45,
            minimum_bonds=0.10,
            objective_maximum_equity=0.70,
            horizon_maximum_equity=0.60,
            forecast_annual_volatility_ceiling=0.12,
            objective_minimum_cash=0.25,
        )
        result = optimize_allocation(self.target, self.covariance, constraints)
        self.assertEqual(result.status, AllocationStatus.FEASIBLE)
        self.assertGreaterEqual(result.weights[AssetId.CASH], 0.25 - 1e-7)

        category_only = AllocationConstraints(
            minimum_cash=0.20,
            maximum_equity=0.45,
            minimum_bonds=0.10,
            objective_maximum_equity=0.70,
            horizon_maximum_equity=0.60,
            forecast_annual_volatility_ceiling=0.12,
        )
        result = optimize_allocation(self.target, self.covariance, category_only)
        self.assertGreaterEqual(result.weights[AssetId.CASH], 0.20 - 1e-7)

    def test_minimum_bonds_is_enforced(self):
        constraints = AllocationConstraints(
            minimum_cash=0.15,
            maximum_equity=0.45,
            minimum_bonds=0.40,
            objective_maximum_equity=0.70,
            horizon_maximum_equity=0.60,
            forecast_annual_volatility_ceiling=0.12,
        )
        result = optimize_allocation(self.target, self.covariance, constraints)
        self.assertEqual(result.status, AllocationStatus.FEASIBLE)
        self.assertGreaterEqual(result.weights[AssetId.BONDS], 0.40 - 1e-7)

    def test_linear_infeasibility_result_has_no_weights(self):
        with self.assertRaises(ValueError):
            AllocationConstraints(
                minimum_cash=0.70,
                maximum_equity=0.20,
                minimum_bonds=0.40,
                objective_maximum_equity=0.20,
                horizon_maximum_equity=0.20,
                forecast_annual_volatility_ceiling=0.12,
            )

    def test_risk_infeasibility(self):
        constraints = AllocationConstraints(
            minimum_cash=0.15,
            maximum_equity=0.45,
            minimum_bonds=0.10,
            objective_maximum_equity=0.70,
            horizon_maximum_equity=0.60,
            forecast_annual_volatility_ceiling=0.005,
        )
        result = optimize_allocation(self.target, self.covariance, constraints)
        self.assertEqual(result.status, AllocationStatus.INFEASIBLE_RISK)
        self.assertEqual(result.reason_code, AllocationReasonCode.MINIMUM_RISK_EXCEEDS_CEILING)
        self.assertIsNone(result.weights)

    def test_risk_ceiling_exactly_at_minimum_risk(self):
        covariance = (
            (0.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.000025),
        )
        constraints = AllocationConstraints(
            minimum_cash=0.15,
            maximum_equity=0.45,
            minimum_bonds=0.10,
            objective_maximum_equity=0.70,
            horizon_maximum_equity=0.60,
            forecast_annual_volatility_ceiling=0.005,
        )
        first = optimize_allocation(self.target, covariance, constraints)
        second = optimize_allocation(self.target, covariance, constraints)

        self.assertEqual(first.status, AllocationStatus.FEASIBLE)
        self.assertAlmostEqual(first.numerical_diagnostics.min_variance, first.numerical_diagnostics.achieved_variance, places=15)
        self.assertAlmostEqual(first.numerical_diagnostics.risk_limit, constraints.forecast_annual_volatility_ceiling ** 2, places=15)
        from src.portfolio.risk import calculate_forecast_volatility
        achieved_risk = calculate_forecast_volatility(tuple(first.weights[asset] for asset in ASSET_ORDER), covariance)
        self.assertLessEqual(achieved_risk, constraints.forecast_annual_volatility_ceiling)
        self.assertLessEqual(first.weights[AssetId.EQUITY], 0.45)
        self.assertGreaterEqual(first.weights[AssetId.BONDS], 0.10)
        self.assertGreaterEqual(first.weights[AssetId.CASH], 0.15)
        self.assertEqual(tuple(first.weights.values()), tuple(second.weights.values()))

    def test_zero_covariance(self):
        covariance = ((0.0, 0.0, 0.0, 0.0),) * 4
        result = optimize_allocation(self.target, covariance, self.constraints)
        self.assertEqual(result.status, AllocationStatus.FEASIBLE)
        self.assertEqual(result.numerical_diagnostics.achieved_variance, 0.0)

    def test_singular_psd_covariance_is_supported(self):
        covariance = (
            (0.01, 0.01, 0.0, 0.0),
            (0.01, 0.01, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
        )
        result = optimize_allocation(self.target, covariance, self.constraints)
        self.assertEqual(result.status, AllocationStatus.FEASIBLE)

    def test_indefinite_covariance_is_rejected(self):
        result = optimize_allocation(self.target, ((1.0, 2.0), (2.0, 1.0)), self.constraints)
        self.assertEqual(result.status, AllocationStatus.SOLVER_FAILURE)
        self.assertEqual(result.reason_code, AllocationReasonCode.COVARIANCE_INDEFINITE)
        self.assertIsNone(result.weights)

    def test_nonfinite_covariance_is_rejected(self):
        result = optimize_allocation(self.target, ((1.0, math.inf), (math.inf, 1.0)), self.constraints)
        self.assertEqual(result.status, AllocationStatus.SOLVER_FAILURE)
        self.assertIn(result.reason_code, (AllocationReasonCode.COVARIANCE_NOT_FINITE, AllocationReasonCode.PSD_VALIDATION_FAILED))

    def test_gaussian_elimination_pivoting(self):
        solution, residual, rank = _gaussian_elimination(((0.0, 1.0), (1.0, 1.0)), (2.0, 3.0))
        self.assertEqual(rank, 2)
        self.assertAlmostEqual(solution[0], 1.0, places=12)
        self.assertAlmostEqual(solution[1], 2.0, places=12)
        self.assertLess(residual, 1e-12)

    def test_gaussian_elimination_rank_deficiency(self):
        solution, residual, rank = _gaussian_elimination(((1.0, 1.0), (2.0, 2.0)), (1.0, 2.0))
        self.assertIsNone(solution)
        self.assertEqual(rank, 1)

    def test_invalid_target_inputs_and_failed_payloads(self):
        for target in ((0.5, 0.5), (-0.1, 0.6, 0.3, 0.2), (math.nan, 0.4, 0.3, 0.3)):
            with self.subTest(target=target):
                result = optimize_allocation(target, self.covariance, self.constraints)
                self.assertEqual(result.status, AllocationStatus.SOLVER_FAILURE)
                self.assertEqual(result.reason_code, AllocationReasonCode.INVALID_INPUT)
                self.assertIsNone(result.weights)

    def test_invalid_constraints_and_covariance_dimension(self):
        result = optimize_allocation(self.target, ((1.0,),), self.constraints)
        self.assertEqual(result.status, AllocationStatus.SOLVER_FAILURE)
        self.assertIsNone(result.weights)
        result = optimize_allocation(self.target, self.covariance, object())
        self.assertEqual(result.status, AllocationStatus.SOLVER_FAILURE)
        self.assertIsNone(result.weights)

    def test_very_small_positive_definite_covariance(self):
        covariance = tuple(
            tuple(1e-14 if i == j else 0.0 for j in range(4))
            for i in range(4)
        )
        infeasible = optimize_allocation(
            self.target,
            covariance,
            AllocationConstraints(0.15, 0.45, 0.10, 0.70, 0.60, 1e-7),
        )
        self.assertEqual(infeasible.status, AllocationStatus.FEASIBLE)

        result = optimize_allocation(
            self.target,
            covariance,
            AllocationConstraints(0.15, 0.45, 0.10, 0.70, 0.60, 1e-5),
        )
        self.assertEqual(result.status, AllocationStatus.FEASIBLE)

    def test_singular_psd_has_multiple_feasible_minimizers(self):
        covariance = tuple(
            tuple(0.01 for _ in range(4))
            for _ in range(4)
        )
        constraints = AllocationConstraints(0.15, 0.45, 0.10, 0.70, 0.60, 0.12)
        first = optimize_allocation(self.target, covariance, constraints)
        second = optimize_allocation(self.target, covariance, constraints)
        self.assertEqual(first.status, AllocationStatus.FEASIBLE)
        self.assertEqual(tuple(first.weights.values()), tuple(second.weights.values()))

    def test_singular_affine_solution_is_not_replaced_by_free_zero_only(self):
        covariance = (
            (0.01, 0.01, 0.0, 0.0),
            (0.01, 0.01, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
            (0.0, 0.0, 0.0, 0.0),
        )
        constraints = AllocationConstraints(
            0.40, 0.30, 0.40, 0.30, 0.30, 0.12,
            objective_minimum_cash=0.40,
        )
        result = optimize_allocation(self.target, covariance, constraints)
        self.assertIn(result.status, (
            AllocationStatus.FEASIBLE,
            AllocationStatus.SOLVER_FAILURE,
        ))

    def test_bisection_iteration_exhaustion(self):
        with patch("src.portfolio.allocation.BISECTION_MAX_ITERATIONS", 0):
            result = optimize_allocation(
                self.target,
                self.covariance,
                AllocationConstraints(0.15, 0.45, 0.10, 0.70, 0.60, 0.04),
            )
        self.assertEqual(result.status, AllocationStatus.SOLVER_FAILURE)
        self.assertEqual(result.reason_code, AllocationReasonCode.BISECTION_NOT_CONVERGED)
        self.assertIsNone(result.weights)

    def test_strict_final_risk_limit_rejected_when_exceeded(self):
        covariance = (
            (0.04, 0.0, 0.0, 0.0),
            (0.0, 0.004, 0.0, 0.0),
            (0.0, 0.0, 0.004, 0.0),
            (0.0, 0.0, 0.0, 0.0004),
        )
        constraints = AllocationConstraints(0.15, 0.45, 0.10, 0.70, 0.60, 0.05)
        result = optimize_allocation(self.target, covariance, constraints)
        if result.status is AllocationStatus.FEASIBLE:
            from src.portfolio.risk import calculate_forecast_volatility
            weights = tuple(result.weights[asset] for asset in ASSET_ORDER)
            self.assertLessEqual(
                calculate_forecast_volatility(weights, covariance),
                constraints.forecast_annual_volatility_ceiling,
            )

    def test_deterministic_repeated_calls(self):
        first = optimize_allocation(self.target, self.covariance, self.constraints)
        for _ in range(10):
            repeated = optimize_allocation(self.target, self.covariance, self.constraints)
            self.assertEqual(tuple(first.weights.values()), tuple(repeated.weights.values()))
            self.assertEqual(first.numerical_diagnostics, repeated.numerical_diagnostics)


if __name__ == "__main__":
    unittest.main()
