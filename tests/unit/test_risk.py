import math
import unittest
from unittest.mock import patch

from src.portfolio.models import ASSET_ORDER, AssetId, MarketSnapshot
from src.portfolio.risk import (
    calculate_covariance,
    calculate_forecast_volatility,
    calculate_maximum_drawdown,
    calculate_portfolio_variance,
    calculate_realized_annualized_volatility,
    calculate_warmup_portfolio_returns,
    calculate_warmup_realized_volatility,
    validate_correlation_matrix,
    validate_covariance,
)


class RiskTests(unittest.TestCase):
    def setUp(self):
        self.correlation = (
            (1.0, 0.10, 0.15, 0.0),
            (0.10, 1.0, 0.05, 0.0),
            (0.15, 0.05, 1.0, 0.0),
            (0.0, 0.0, 0.0, 1.0),
        )
        self.volatilities = (0.18, 0.06, 0.15, 0.005)
        self.weights = (0.40, 0.35, 0.10, 0.15)

    def test_calculate_covariance(self):
        covariance = calculate_covariance(self.correlation, self.volatilities)
        self.assertEqual(len(covariance), 4)
        self.assertAlmostEqual(covariance[0][0], 0.18 * 0.18, places=12)
        self.assertAlmostEqual(covariance[0][1], 0.10 * 0.18 * 0.06, places=12)
        self.assertAlmostEqual(covariance[3][3], 0.005 * 0.005, places=12)

    def test_covariance_mapping_support(self):
        volatility_map = {
            AssetId.EQUITY: 0.18,
            AssetId.BONDS: 0.06,
            AssetId.GOLD: 0.15,
            AssetId.CASH: 0.005,
        }
        covariance = calculate_covariance(self.correlation, volatility_map)
        self.assertEqual(len(covariance), 4)

    def test_portfolio_variance_and_forecast_volatility(self):
        covariance = calculate_covariance(self.correlation, self.volatilities)
        variance = calculate_portfolio_variance(self.weights, covariance)
        volatility = calculate_forecast_volatility(self.weights, covariance)
        self.assertGreaterEqual(variance, 0.0)
        self.assertAlmostEqual(volatility, math.sqrt(variance), places=12)

    def test_covariance_formula_with_known_scalar_case(self):
        covariance = calculate_covariance(((1.0,),), (0.20,))
        self.assertEqual(covariance, ((0.04000000000000001,),))

    def test_forecast_variance_is_zero_when_all_risk_is_zero(self):
        covariance = calculate_covariance(
            ((1.0, 0.0), (0.0, 1.0)),
            (0.0, 0.0),
        )
        self.assertEqual(calculate_portfolio_variance((0.5, 0.5), covariance), 0.0)
        self.assertEqual(calculate_forecast_volatility((0.5, 0.5), covariance), 0.0)

    def test_correlation_validation_accepts_identity(self):
        matrix = validate_correlation_matrix(((1.0, 0.0), (0.0, 1.0)))
        self.assertEqual(matrix, ((1.0, 0.0), (0.0, 1.0)))

    def test_correlation_validation_rejects_invalid_cases(self):
        invalid_matrices = (
            ((1.0,), ()),
            ((1.0, 0.5), (0.2, 1.0)),
            ((1.0, 1.1), (1.1, 1.0)),
            ((0.9, 0.0), (0.0, 1.0)),
            ((1.0, math.nan), (math.nan, 1.0)),
            ((1.0, math.inf), (math.inf, 1.0)),
        )
        for matrix in invalid_matrices:
            with self.subTest(matrix=matrix):
                with self.assertRaises(ValueError):
                    validate_correlation_matrix(matrix)

    def test_covariance_validation_rejects_nonfinite_and_asymmetric(self):
        invalid_matrices = (
            ((1.0, 0.1), (0.2, 1.0)),
            ((1.0, math.inf), (math.inf, 1.0)),
            ((1.0, math.nan), (math.nan, 1.0)),
            ((-0.01, 0.0), (0.0, 1.0)),
        )
        for matrix in invalid_matrices:
            with self.subTest(matrix=matrix):
                with self.assertRaises(ValueError):
                    validate_covariance(matrix)

    def test_covariance_validation_rejects_indefinite_matrix(self):
        with self.assertRaisesRegex(ValueError, "positive semidefinite"):
            validate_covariance(((1.0, 2.0), (2.0, 1.0)))

    def test_positive_semidefinite_validation_accepts_psd(self):
        matrix = ((1.0, 1.0), (1.0, 1.0))
        self.assertEqual(validate_covariance(matrix), matrix)

    def test_jacobi_eigenvalue_iteration_converges(self):
        matrix = ((2.0, 1.0), (1.0, 2.0))
        self.assertEqual(validate_covariance(matrix), matrix)

    def test_jacobi_eigenvalue_iteration_limit_is_rejected(self):
        with patch("src.portfolio.risk._JACOBI_MAX_ITERATIONS_FACTOR", 0):
            with self.assertRaisesRegex(
                ValueError,
                "Jacobi eigenvalue iteration did not converge",
            ):
                validate_covariance(((1.0, 1.0), (1.0, 1.0)))

    def test_extreme_finite_symmetric_matrix_has_no_silent_acceptance(self):
        matrices = (
            ((1e308, 1e308), (1e308, 1e308)),
            ((1e308, -1e308), (-1e308, 1e308)),
        )
        for matrix in matrices:
            with self.subTest(matrix=matrix):
                with self.assertRaisesRegex(
                    ValueError,
                    "Jacobi eigenvalue calculation overflow",
                ):
                    validate_covariance(matrix)

    def test_invalid_weight_cases(self):
        covariance = ((1.0, 0.0), (0.0, 1.0))
        invalid_weights = (
            (0.5,),
            (0.6, 0.6),
            (-0.1, 1.1),
            (0.5, math.nan),
        )
        for weights in invalid_weights:
            with self.subTest(weights=weights):
                with self.assertRaises(ValueError):
                    calculate_portfolio_variance(weights, covariance)

    def test_realized_volatility_uses_latest_24_observations(self):
        returns = tuple(float(index) / 10000.0 for index in range(30))
        actual = calculate_realized_annualized_volatility(returns)

        window = returns[-24:]
        mean = math.fsum(window) / 24
        expected = math.sqrt(
            math.fsum((value - mean) ** 2 for value in window) / 23
        ) * math.sqrt(12.0)
        self.assertAlmostEqual(actual, expected, places=12)

    def test_realized_volatility_with_full_constant_window(self):
        volatility = calculate_realized_annualized_volatility((0.01,) * 24)
        self.assertEqual(volatility, 0.0)

    def test_realized_volatility_fewer_than_24_is_none(self):
        for values in ((), (0.01,) * 23, None):
            with self.subTest(values=values):
                self.assertIsNone(calculate_realized_annualized_volatility(values))

    def test_realized_volatility_invalid_observations_are_skipped(self):
        values = [0.01] * 23 + [math.nan]
        values.extend([0.02, 0.03])
        volatility = calculate_realized_annualized_volatility(values)
        self.assertIsNotNone(volatility)

    def test_realized_volatility_all_invalid_is_none(self):
        self.assertIsNone(
            calculate_realized_annualized_volatility((math.nan, math.inf, -math.inf) * 10)
        )

    def test_realized_volatility_rejects_overflow(self):
        values = (1e308,) * 24
        with self.assertRaises(ValueError):
            calculate_realized_annualized_volatility(values)

    def test_warmup_portfolio_returns_reconstruct_simple_returns(self):
        observations = (
            {asset: 100.0 for asset in ASSET_ORDER},
            {
                AssetId.EQUITY: 110.0,
                AssetId.BONDS: 105.0,
                AssetId.GOLD: 100.0,
                AssetId.CASH: 101.0,
            },
        )
        returns = calculate_warmup_portfolio_returns(observations, (0.40, 0.35, 0.10, 0.15))
        expected = 0.40 * 0.10 + 0.35 * 0.05 + 0.10 * 0.0 + 0.15 * 0.01
        self.assertEqual(len(returns), 1)
        self.assertAlmostEqual(returns[0], expected, places=12)

    def test_warmup_observation_validates_missing_and_nonpositive_prices(self):
        missing = ({AssetId.EQUITY: 100.0},)
        nonpositive = (
            {asset: 100.0 for asset in ASSET_ORDER},
            dict({asset: 100.0 for asset in ASSET_ORDER}, **{AssetId.CASH: 0.0}),
        )
        with self.assertRaises(ValueError):
            calculate_warmup_portfolio_returns(missing, self.weights)
        with self.assertRaises(ValueError):
            calculate_warmup_portfolio_returns(nonpositive, self.weights)

    def test_warmup_realized_volatility_requires_24_valid_returns(self):
        observations = [
            MarketSnapshot(
                month=-36 + index,
                scenario_id="warmup",
                prices={asset: 100.0 * (1.0 + 0.01 * index) for asset in ASSET_ORDER},
            )
            for index in range(12)
        ]
        self.assertIsNone(calculate_warmup_realized_volatility(observations, self.weights))

    def test_warmup_realized_volatility_has_distinct_result_source(self):
        observations = (
            {asset: 100.0 for asset in ASSET_ORDER},
            *(
                {asset: 100.0 * (1.0 + (0.01 * index if asset is AssetId.EQUITY else 0.0)) for asset in ASSET_ORDER}
                for index in range(1, 25)
            ),
        )
        result = calculate_warmup_realized_volatility(observations, self.weights)
        self.assertIsInstance(result, float)

    def test_maximum_drawdown_is_reused(self):
        self.assertEqual(calculate_maximum_drawdown((100.0, 120.0, 90.0)), 0.25)

    def test_covariance_and_volatility_reject_nonfinite_inputs(self):
        with self.assertRaises(ValueError):
            calculate_covariance(((math.inf,),), (0.18,))
        with self.assertRaises(ValueError):
            calculate_covariance(((1.0,),), (math.nan,))
        with self.assertRaises(ValueError):
            calculate_portfolio_variance((1.0,), ((math.inf,),))


if __name__ == "__main__":
    unittest.main()
