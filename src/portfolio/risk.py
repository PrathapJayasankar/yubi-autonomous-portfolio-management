"""Forecast and realized portfolio-risk calculations."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence

from .models import ASSET_ORDER, AssetId, MarketSnapshot
from .valuation import calculate_maximum_drawdown

WEIGHT_SUM_TOLERANCE = 1e-8
REALIZED_WINDOW = 24
SYMMETRY_TOLERANCE = 1e-10
PSD_TOLERANCE = 1e-10
_JACOBI_MAX_ITERATIONS_FACTOR = 100


def _finite_number(value: object, field_name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field_name} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be finite")
    return number


def _validate_square_matrix(matrix: object, field_name: str) -> tuple[tuple[float, ...], ...]:
    if not isinstance(matrix, Sequence) and not isinstance(matrix, Iterable):
        raise ValueError(f"{field_name} must be a square matrix")

    try:
        rows = tuple(tuple(row) if isinstance(row, Iterable) and not isinstance(row, (str, bytes)) else () for row in matrix)
    except TypeError as exc:
        raise ValueError(f"{field_name} must be a square matrix") from exc

    if not rows:
        raise ValueError(f"{field_name} must not be empty")
    size = len(rows)
    if any(len(row) != size for row in rows):
        raise ValueError(f"{field_name} must be square")

    normalized = tuple(
        tuple(_finite_number(rows[i][j], f"{field_name}[{i}][{j}]") for j in range(size))
        for i in range(size)
    )
    return normalized


def _validate_weights(weights: Sequence[object] | Mapping[AssetId, object], size: int | None = None) -> tuple[float, ...]:
    if isinstance(weights, Mapping):
        try:
            ordered = tuple(_finite_number(weights[asset], f"weights[{asset.value}]") for asset in ASSET_ORDER)
        except KeyError as exc:
            raise ValueError("weights must contain exactly the four approved assets") from exc
        if set(weights) != set(ASSET_ORDER):
            raise ValueError("weights must contain exactly the four approved assets")
    else:
        if isinstance(weights, (str, bytes)):
            raise ValueError("weights must be a sequence of finite numbers")
        try:
            ordered = tuple(_finite_number(value, f"weights[{index}]") for index, value in enumerate(weights))
        except TypeError as exc:
            raise ValueError("weights must be a sequence of finite numbers") from exc

    if size is not None and len(ordered) != size:
        raise ValueError("weights dimensions must match covariance")
    if any(weight < 0.0 or weight > 1.0 for weight in ordered):
        raise ValueError("portfolio weights must be between 0 and 1")
    if abs(math.fsum(ordered) - 1.0) > WEIGHT_SUM_TOLERANCE:
        raise ValueError("portfolio weights must sum to 1.0")
    return ordered


def validate_correlation_matrix(correlation: object) -> tuple[tuple[float, ...], ...]:
    """Validate a finite, symmetric, PSD correlation matrix."""
    matrix = _validate_square_matrix(correlation, "correlation")
    size = len(matrix)

    for i in range(size):
        if abs(matrix[i][i] - 1.0) > SYMMETRY_TOLERANCE:
            raise ValueError("correlation diagonal entries must equal 1")
        for j in range(size):
            if abs(matrix[i][j] - matrix[j][i]) > SYMMETRY_TOLERANCE:
                raise ValueError("correlation matrix must be symmetric")
            if matrix[i][j] < -1.0 - SYMMETRY_TOLERANCE or matrix[i][j] > 1.0 + SYMMETRY_TOLERANCE:
                raise ValueError("correlation entries must be between -1 and 1")

    _validate_symmetric_psd(matrix, "correlation")
    return matrix


def _validate_symmetric_psd(matrix: tuple[tuple[float, ...], ...], field_name: str) -> None:
    size = len(matrix)
    for i in range(size):
        for j in range(size):
            if abs(matrix[i][j] - matrix[j][i]) > SYMMETRY_TOLERANCE:
                raise ValueError(f"{field_name} matrix must be symmetric")

    eigenvalues = _symmetric_eigenvalues(matrix)
    if any(not math.isfinite(value) for value in eigenvalues):
        raise ValueError(f"{field_name} matrix eigenvalues must be finite")
    if min(eigenvalues) < -PSD_TOLERANCE:
        raise ValueError(f"{field_name} matrix must be positive semidefinite")


def _symmetric_eigenvalues(matrix: tuple[tuple[float, ...], ...]) -> tuple[float, ...]:
    """Return eigenvalues using Jacobi rotations for the small standard-library matrices."""
    size = len(matrix)
    values = [list(row) for row in matrix]
    converged = False

    for _ in range(_JACOBI_MAX_ITERATIONS_FACTOR * size * size):
        pivot_row = 0
        pivot_col = 0
        pivot = 0.0
        for i in range(size):
            for j in range(i + 1, size):
                magnitude = abs(values[i][j])
                if magnitude > pivot:
                    pivot = magnitude
                    pivot_row = i
                    pivot_col = j

        if pivot <= 1e-12:
            converged = True
            break

        p = pivot_row
        q = pivot_col
        app = values[p][p]
        aqq = values[q][q]
        apq = values[p][q]
        rotation_scale = max(abs(app), abs(aqq), abs(apq))
        if rotation_scale == 0.0:
            values[p][q] = 0.0
            values[q][p] = 0.0
            continue

        app_scaled = app / rotation_scale
        aqq_scaled = aqq / rotation_scale
        apq_scaled = apq / rotation_scale

        delta_scaled = aqq_scaled - app_scaled
        doubled_apq_scaled = 2.0 * apq_scaled
        denominator = delta_scaled + math.copysign(
            math.hypot(delta_scaled, doubled_apq_scaled),
            delta_scaled,
        )
        if denominator == 0.0:
            tangent = 1.0
        else:
            tangent = doubled_apq_scaled / denominator

        cosine = 1.0 / math.hypot(1.0, tangent)
        sine = tangent * cosine

        try:
            diagonal_p = app - tangent * apq
            diagonal_q = aqq + tangent * apq
        except OverflowError as exc:
            raise ValueError("Jacobi eigenvalue calculation overflow") from exc
        if not math.isfinite(diagonal_p) or not math.isfinite(diagonal_q):
            raise ValueError("Jacobi eigenvalue calculation overflow")

        values[p][p] = diagonal_p
        values[q][q] = diagonal_q
        values[p][q] = 0.0
        values[q][p] = 0.0

        for k in range(size):
            if k == p or k == q:
                continue
            akp = values[k][p]
            akq = values[k][q]
            try:
                rotated_kp = cosine * akp - sine * akq
                rotated_kq = sine * akp + cosine * akq
            except OverflowError as exc:
                raise ValueError("Jacobi eigenvalue calculation overflow") from exc
            if not math.isfinite(rotated_kp) or not math.isfinite(rotated_kq):
                raise ValueError("Jacobi eigenvalue calculation overflow")
            values[k][p] = rotated_kp
            values[p][k] = rotated_kp
            values[k][q] = rotated_kq
            values[q][k] = rotated_kq

    if not converged:
        raise ValueError("Jacobi eigenvalue iteration did not converge")

    eigenvalues = tuple(_finite_number(values[i][i], f"eigenvalue[{i}]") for i in range(size))
    return eigenvalues


def calculate_covariance(
    correlation: object,
    annual_volatilities: Sequence[object] | Mapping[AssetId, object],
) -> tuple[tuple[float, ...], ...]:
    """Calculate covariance[i][j] = correlation[i][j] * volatility[i] * volatility[j]."""
    correlation_matrix = validate_correlation_matrix(correlation)

    if isinstance(annual_volatilities, Mapping):
        try:
            volatilities = tuple(
                _finite_number(annual_volatilities[asset], f"annual_volatility[{asset.value}]")
                for asset in ASSET_ORDER
            )
        except KeyError as exc:
            raise ValueError("annual_volatilities must contain exactly the four approved assets") from exc
        if set(annual_volatilities) != set(ASSET_ORDER):
            raise ValueError("annual_volatilities must contain exactly the four approved assets")
    else:
        if isinstance(annual_volatilities, (str, bytes)):
            raise ValueError("annual_volatilities must be a sequence")
        try:
            volatilities = tuple(
                _finite_number(value, f"annual_volatility[{index}]")
                for index, value in enumerate(annual_volatilities)
            )
        except TypeError as exc:
            raise ValueError("annual_volatilities must be a sequence") from exc

    size = len(correlation_matrix)
    if len(volatilities) != size:
        raise ValueError("annual_volatilities dimensions must match correlation")
    if any(volatility < 0.0 for volatility in volatilities):
        raise ValueError("annual_volatilities must be nonnegative")

    covariance_rows: list[tuple[float, ...]] = []
    for i in range(size):
        row: list[float] = []
        for j in range(size):
            try:
                covariance = correlation_matrix[i][j] * volatilities[i] * volatilities[j]
            except OverflowError as exc:
                raise ValueError("covariance calculation overflow") from exc
            if not math.isfinite(covariance):
                raise ValueError("covariance values must be finite")
            row.append(covariance)
        covariance_rows.append(tuple(row))

    covariance = tuple(covariance_rows)
    validate_covariance(covariance)
    return covariance


def validate_covariance(covariance: object) -> tuple[tuple[float, ...], ...]:
    """Validate finite, symmetric, positive-semidefinite covariance dimensions."""
    matrix = _validate_square_matrix(covariance, "covariance")
    for i in range(len(matrix)):
        for j in range(len(matrix)):
            if abs(matrix[i][j] - matrix[j][i]) > SYMMETRY_TOLERANCE:
                raise ValueError("covariance matrix must be symmetric")
            if i == j and matrix[i][i] < -PSD_TOLERANCE:
                raise ValueError("covariance diagonal entries must be nonnegative")
    _validate_symmetric_psd(matrix, "covariance")
    return matrix


def calculate_portfolio_variance(
    weights: Sequence[object] | Mapping[AssetId, object],
    covariance: object,
) -> float:
    """Calculate w.T @ covariance @ w."""
    covariance_matrix = validate_covariance(covariance)
    size = len(covariance_matrix)
    ordered_weights = _validate_weights(weights, size)

    try:
        variance = math.fsum(
            ordered_weights[i] * covariance_matrix[i][j] * ordered_weights[j]
            for i in range(size)
            for j in range(size)
        )
    except (OverflowError, ValueError) as exc:
        raise ValueError("portfolio variance overflow") from exc

    if not math.isfinite(variance):
        raise ValueError("portfolio variance must be finite")
    if variance < -PSD_TOLERANCE:
        raise ValueError("portfolio variance must be nonnegative")
    return 0.0 if variance < 0.0 else variance


def calculate_forecast_volatility(
    weights: Sequence[object] | Mapping[AssetId, object],
    covariance: object,
) -> float:
    """Calculate annual forecast volatility as sqrt(portfolio variance)."""
    variance = calculate_portfolio_variance(weights, covariance)
    volatility = math.sqrt(variance)
    if not math.isfinite(volatility):
        raise ValueError("forecast annual volatility must be finite")
    return volatility


def calculate_realized_annualized_volatility(monthly_returns: Sequence[object] | Iterable[object]) -> float | None:
    """Calculate latest-24 sample annualized volatility; return None if insufficient."""
    if monthly_returns is None:
        return None
    try:
        values = tuple(monthly_returns)
    except TypeError:
        return None

    normalized: list[float] = []
    for index, value in enumerate(values):
        try:
            number = _finite_number(value, f"monthly_return[{index}]")
        except ValueError:
            continue
        normalized.append(number)

    if len(normalized) < REALIZED_WINDOW:
        return None

    window = normalized[-REALIZED_WINDOW:]
    try:
        mean = math.fsum(window) / REALIZED_WINDOW
        squared_deviations = math.fsum((value - mean) ** 2 for value in window)
        variance = squared_deviations / (REALIZED_WINDOW - 1)
    except (OverflowError, ValueError, ZeroDivisionError) as exc:
        raise ValueError("realized volatility calculation overflow") from exc
    if not math.isfinite(variance):
        raise ValueError("realized volatility variance must be finite")
    if variance < 0.0:
        raise ValueError("realized volatility variance must be nonnegative")

    annualized = math.sqrt(variance) * math.sqrt(12.0)
    if not math.isfinite(annualized):
        raise ValueError("realized annualized volatility must be finite")
    return annualized


def calculate_warmup_portfolio_returns(
    warmup_observations: Sequence[MarketSnapshot | Mapping[AssetId, object]],
    initial_weights: Sequence[object] | Mapping[AssetId, object],
) -> tuple[float, ...]:
    """Reconstruct hypothetical portfolio returns from consecutive warm-up prices."""
    try:
        observations = tuple(warmup_observations)
    except TypeError as exc:
        raise ValueError("warmup_observations must be a sequence") from exc
    weights = _validate_weights(initial_weights, 4)

    portfolio_returns: list[float] = []
    previous_prices: tuple[float, ...] | None = None

    for observation in observations:
        if isinstance(observation, MarketSnapshot):
            raw_prices = dict(observation.prices)
        elif isinstance(observation, Mapping):
            raw_prices = dict(observation)
        else:
            raise ValueError("warmup observations must be MarketSnapshot or asset-price mappings")

        if set(raw_prices) != set(ASSET_ORDER):
            raise ValueError("warmup observations must contain exactly the four approved asset prices")
        prices = tuple(
            _finite_number(raw_prices[asset], f"warmup_price[{asset.value}]")
            for asset in ASSET_ORDER
        )
        if any(price <= 0.0 for price in prices):
            raise ValueError("warmup prices must be positive")

        if previous_prices is not None:
            try:
                simple_asset_returns = tuple(
                    (prices[index] / previous_prices[index]) - 1.0
                    for index in range(4)
                )
                portfolio_return = math.fsum(
                    weights[index] * simple_asset_returns[index]
                    for index in range(4)
                )
            except (OverflowError, ZeroDivisionError, ValueError) as exc:
                raise ValueError("warmup portfolio return calculation overflow") from exc
            if not math.isfinite(portfolio_return):
                raise ValueError("warmup portfolio returns must be finite")
            portfolio_returns.append(portfolio_return)
        previous_prices = prices

    return tuple(portfolio_returns)


def calculate_warmup_realized_volatility(
    warmup_observations: Sequence[MarketSnapshot | Mapping[AssetId, object]],
    initial_weights: Sequence[object] | Mapping[AssetId, object],
) -> float | None:
    """Clearly return the month-zero warm-up-based realized-risk estimate."""
    returns = calculate_warmup_portfolio_returns(warmup_observations, initial_weights)
    return calculate_realized_annualized_volatility(returns)


# Existing API-compatible names retained as clear call surfaces.
calculate_covariance_matrix = calculate_covariance
calculate_forecast_portfolio_variance = calculate_portfolio_variance
calculate_realized_volatility = calculate_realized_annualized_volatility
calculate_warmup_estimate = calculate_warmup_realized_volatility


__all__ = [
    "WEIGHT_SUM_TOLERANCE",
    "REALIZED_WINDOW",
    "validate_correlation_matrix",
    "calculate_covariance",
    "calculate_covariance_matrix",
    "validate_covariance",
    "calculate_portfolio_variance",
    "calculate_forecast_portfolio_variance",
    "calculate_forecast_volatility",
    "calculate_realized_annualized_volatility",
    "calculate_realized_volatility",
    "calculate_warmup_portfolio_returns",
    "calculate_warmup_realized_volatility",
    "calculate_warmup_estimate",
    "calculate_maximum_drawdown",
]
