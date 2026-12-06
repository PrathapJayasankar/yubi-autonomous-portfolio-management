"""Portfolio valuation and allocation-weight calculations."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, Sequence
from types import MappingProxyType

from .models import ASSET_ORDER, AssetId, MarketSnapshot, Portfolio

WEIGHT_SUM_TOLERANCE = 1e-8


def _finite_number(value: object, field_name: str) -> float:
    """Convert an input to a finite float or raise a validation error."""
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(f"{field_name} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be finite")
    return number


def _finite_sum(values: Iterable[object], field_name: str) -> float:
    """Sum finite numbers and convert aggregation overflow into ValueError."""
    try:
        total = math.fsum(_finite_number(value, field_name) for value in values)
    except (OverflowError, ValueError) as exc:
        if isinstance(exc, OverflowError):
            raise ValueError(f"{field_name} overflow") from exc
        raise
    if not math.isfinite(total):
        raise ValueError(f"{field_name} must be finite")
    return total


def _normalize_prices(prices: Mapping[AssetId, object] | MarketSnapshot) -> Mapping[AssetId, float]:
    if isinstance(prices, MarketSnapshot):
        raw_prices = dict(prices.prices)
    else:
        if not isinstance(prices, Mapping):
            raise ValueError("prices must be a mapping or MarketSnapshot")
        raw_prices = dict(prices)

    if set(raw_prices) != set(ASSET_ORDER):
        raise ValueError("prices must contain exactly the four approved assets")

    normalized: dict[AssetId, float] = {}
    for asset in ASSET_ORDER:
        if asset not in raw_prices:
            raise ValueError(f"missing price for {asset.value}")

        price = _finite_number(raw_prices[asset], f"price[{asset.value}]")
        if price <= 0.0:
            raise ValueError(f"price[{asset.value}] must be positive")
        normalized[asset] = price

    return normalized


def calculate_asset_values(
    portfolio: Portfolio,
    prices: Mapping[AssetId, object] | MarketSnapshot,
) -> Mapping[AssetId, float]:
    """Calculate the current value of each approved asset class."""
    if not isinstance(portfolio, Portfolio):
        raise ValueError("portfolio must be a Portfolio")

    normalized_prices = _normalize_prices(prices)

    holdings = {
        holding.asset: holding.quantity
        for holding in portfolio.holdings
    }

    values: dict[AssetId, float] = {}
    for asset in ASSET_ORDER:
        if asset is AssetId.CASH:
            asset_value = _finite_number(portfolio.cash_balance, "cash_balance")
        else:
            quantity = _finite_number(
                holdings.get(asset, 0.0),
                f"holding_quantity[{asset.value}]",
            )
            if quantity < 0.0:
                raise ValueError(f"holding_quantity[{asset.value}] must be nonnegative")
            try:
                asset_value = quantity * normalized_prices[asset]
            except OverflowError as exc:
                raise ValueError(f"asset value for {asset.value} overflow") from exc

        if not math.isfinite(asset_value):
            raise ValueError(f"asset value for {asset.value} must be finite")
        if asset_value < 0.0:
            raise ValueError(f"asset value for {asset.value} must be nonnegative")
        values[asset] = asset_value

    return MappingProxyType(values)


def calculate_portfolio_value(
    portfolio: Portfolio,
    prices: Mapping[AssetId, object] | MarketSnapshot,
) -> float:
    """Calculate total portfolio value: asset values plus Cash balance."""
    asset_values = calculate_asset_values(portfolio, prices)
    total_value = _finite_sum(
        (asset_values[asset] for asset in ASSET_ORDER),
        "portfolio value",
    )

    if total_value <= 0.0:
        raise ValueError("portfolio value must be positive")
    return total_value


def calculate_allocation_weights(
    portfolio: Portfolio,
    prices: Mapping[AssetId, object] | MarketSnapshot,
) -> Mapping[AssetId, float]:
    """Calculate deterministic allocation weights for all approved assets."""
    asset_values = calculate_asset_values(portfolio, prices)
    total_value = _finite_sum(
        (asset_values[asset] for asset in ASSET_ORDER),
        "portfolio value",
    )

    if total_value <= 0.0:
        raise ValueError("portfolio value must be positive")

    weights = {
        asset: asset_values[asset] / total_value
        for asset in ASSET_ORDER
    }
    weight_sum = _finite_sum(weights.values(), "allocation weights")

    if abs(weight_sum - 1.0) > WEIGHT_SUM_TOLERANCE:
        raise ValueError("allocation weights must sum to 1.0")

    return MappingProxyType(weights)


def calculate_simple_return(current_value: object, previous_value: object) -> float:
    """Calculate one simple return: current / previous - 1."""
    current = _finite_number(current_value, "current_value")
    previous = _finite_number(previous_value, "previous_value")

    if current <= 0.0:
        raise ValueError("current_value must be positive")
    if previous <= 0.0:
        raise ValueError("previous_value must be positive")

    try:
        portfolio_return = (current / previous) - 1.0
    except (OverflowError, ZeroDivisionError) as exc:
        raise ValueError("portfolio simple return overflow") from exc

    if not math.isfinite(portfolio_return):
        raise ValueError("portfolio simple return must be finite")
    return portfolio_return


def calculate_simple_returns(portfolio_values: Sequence[object] | Iterable[object]) -> tuple[float, ...]:
    """Calculate consecutive simple returns from at least two valuations."""
    if portfolio_values is None:
        raise ValueError("portfolio_values must not be empty")

    try:
        values = tuple(portfolio_values)
    except TypeError as exc:
        raise ValueError("portfolio_values must be an iterable of finite positive values") from exc

    if len(values) < 2:
        raise ValueError("at least two portfolio values are required")

    normalized = tuple(
        _finite_number(value, f"portfolio_values[{index}]")
        for index, value in enumerate(values)
    )
    if any(value <= 0.0 for value in normalized):
        raise ValueError("portfolio values must be positive")

    returns = tuple(
        calculate_simple_return(normalized[index], normalized[index - 1])
        for index in range(1, len(normalized))
    )
    return returns


def calculate_maximum_drawdown(portfolio_values: Sequence[object] | Iterable[object]) -> float:
    """Calculate maximum peak-to-trough decline as a nonnegative fraction."""
    if portfolio_values is None:
        raise ValueError("portfolio_values must not be None")

    try:
        values = tuple(portfolio_values)
    except TypeError as exc:
        raise ValueError("portfolio_values must be an iterable of finite positive values") from exc

    if not values:
        raise ValueError("portfolio_values must not be empty")

    normalized = tuple(
        _finite_number(value, f"portfolio_values[{index}]")
        for index, value in enumerate(values)
    )
    if any(value <= 0.0 for value in normalized):
        raise ValueError("portfolio values must be positive")

    running_peak = normalized[0]
    maximum_drawdown = 0.0

    for value in normalized:
        if value > running_peak:
            running_peak = value
        drawdown = (running_peak - value) / running_peak
        if not math.isfinite(drawdown):
            raise ValueError("maximum drawdown must be finite")
        maximum_drawdown = max(maximum_drawdown, drawdown)

    return maximum_drawdown


__all__ = [
    "WEIGHT_SUM_TOLERANCE",
    "calculate_asset_values",
    "calculate_portfolio_value",
    "calculate_allocation_weights",
    "calculate_simple_return",
    "calculate_simple_returns",
    "calculate_maximum_drawdown",
]
