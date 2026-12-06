"""Foundational immutable data models for the portfolio engine."""

from __future__ import annotations

import math
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from dataclasses import dataclass
from enum import Enum, StrEnum
from types import MappingProxyType
from typing import Mapping


class AssetId(str, Enum):
    """Approved synthetic asset classes in deterministic portfolio order."""

    EQUITY = "Equity"
    BONDS = "Bonds"
    GOLD = "Gold"
    CASH = "Cash"


ASSET_ORDER = (
    AssetId.EQUITY,
    AssetId.BONDS,
    AssetId.GOLD,
    AssetId.CASH,
)


class RiskCategory(StrEnum):
    CONSERVATIVE = "Conservative"
    MODERATE = "Moderate"
    GROWTH = "Growth"
    AGGRESSIVE = "Aggressive"


class InvestmentObjective(StrEnum):
    CAPITAL_PRESERVATION = "Capital preservation"
    INCOME = "Income"
    BALANCED_GROWTH = "Balanced growth"
    LONG_TERM_GROWTH = "Long-term growth"


class TradeSide(StrEnum):
    BUY = "BUY"
    SELL = "SELL"


class AllocationStatus(StrEnum):
    FEASIBLE = "FEASIBLE"
    INFEASIBLE_LINEAR = "INFEASIBLE_LINEAR"
    INFEASIBLE_RISK = "INFEASIBLE_RISK"
    SOLVER_FAILURE = "SOLVER_FAILURE"


class AllocationReasonCode(StrEnum):
    NONE = "NONE"
    LINEAR_CONSTRAINT_INFEASIBLE = "LINEAR_CONSTRAINT_INFEASIBLE"
    MINIMUM_RISK_EXCEEDS_CEILING = "MINIMUM_RISK_EXCEEDS_CEILING"
    SINGULAR_SYSTEM_AMBIGUITY = "SINGULAR_SYSTEM_AMBIGUITY"
    KKT_RESIDUAL_EXCEEDED = "KKT_RESIDUAL_EXCEEDED"
    PSD_VALIDATION_FAILED = "PSD_VALIDATION_FAILED"
    COVARIANCE_NOT_FINITE = "COVARIANCE_NOT_FINITE"
    COVARIANCE_INDEFINITE = "COVARIANCE_INDEFINITE"
    LAMBDA_BRACKETING_FAILED = "LAMBDA_BRACKETING_FAILED"
    BISECTION_NOT_CONVERGED = "BISECTION_NOT_CONVERGED"
    NO_VALID_ACTIVE_SET = "NO_VALID_ACTIVE_SET"
    NUMERICAL_RANK_UNCERTAIN = "NUMERICAL_RANK_UNCERTAIN"
    INVALID_INPUT = "INVALID_INPUT"


WEIGHT_SUM_TOLERANCE = 1e-8
_CENT = Decimal("0.01")
_CLIENT_ID_PATTERN = re.compile(r"^C([0-9]{3})$")
_APPROVED_RISK_PROFILE_IDS = {
    RiskCategory.CONSERVATIVE: "RP-CONSERVATIVE",
    RiskCategory.MODERATE: "RP-MODERATE",
    RiskCategory.GROWTH: "RP-GROWTH",
    RiskCategory.AGGRESSIVE: "RP-AGGRESSIVE",
}


def _finite_number(value: object, field_name: str) -> float:
    if isinstance(value, bool):
        raise ValueError(f"{field_name} must be a finite number")
    try:
        number = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be a finite number") from exc
    if not math.isfinite(number):
        raise ValueError(f"{field_name} must be finite")
    return number


def _validate_weight(value: object, field_name: str) -> float:
    number = _finite_number(value, field_name)
    if number < 0.0 or number > 1.0:
        raise ValueError(f"{field_name} must be between 0 and 1")
    return number


def _validate_asset(asset: object) -> AssetId:
    if isinstance(asset, AssetId):
        return asset
    try:
        return AssetId(asset)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid asset ID: {asset}") from exc


def _validate_client_id(client_id: object) -> str:
    value = str(client_id)
    match = _CLIENT_ID_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError(f"invalid client ID: {value}")
    number = int(match.group(1))
    if not 1 <= number <= 50:
        raise ValueError(f"invalid client ID: {value}")
    return value


def _round_cent(value: object) -> Decimal:
    try:
        decimal_value = Decimal(str(value))
        if not decimal_value.is_finite():
            raise ValueError("monetary value must be finite")
        return decimal_value.quantize(_CENT, rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("monetary value must be finite and cent-roundable") from exc


@dataclass(frozen=True)
class RiskProfile:
    """Approved category allocation policy and forecast-risk limits."""

    category: RiskCategory
    target_weights: tuple[float, float, float, float]
    maximum_equity: float
    minimum_cash: float
    forecast_annual_volatility_ceiling: float

    def __post_init__(self) -> None:
        if not isinstance(self.category, RiskCategory):
            try:
                object.__setattr__(self, "category", RiskCategory(self.category))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid risk category: {self.category}") from exc

        target_weights = tuple(
            _validate_weight(weight, f"target_weights[{index}]")
            for index, weight in enumerate(self.target_weights)
        )
        if len(target_weights) != 4:
            raise ValueError("target_weights must contain exactly four values")
        if abs(sum(target_weights) - 1.0) > WEIGHT_SUM_TOLERANCE:
            raise ValueError("target weights must sum to 1.0")

        maximum_equity = _validate_weight(self.maximum_equity, "maximum_equity")
        minimum_cash = _validate_weight(self.minimum_cash, "minimum_cash")
        risk_ceiling = _finite_number(
            self.forecast_annual_volatility_ceiling,
            "forecast_annual_volatility_ceiling",
        )
        if risk_ceiling <= 0.0:
            raise ValueError("forecast_annual_volatility_ceiling must be positive")

        object.__setattr__(self, "target_weights", target_weights)
        object.__setattr__(self, "maximum_equity", maximum_equity)
        object.__setattr__(self, "minimum_cash", minimum_cash)
        object.__setattr__(self, "forecast_annual_volatility_ceiling", risk_ceiling)

        approved_policy = {
            RiskCategory.CONSERVATIVE: ((0.15, 0.60, 0.10, 0.15), 0.20, 0.15, 0.09),
            RiskCategory.MODERATE: ((0.40, 0.35, 0.10, 0.15), 0.45, 0.15, 0.12),
            RiskCategory.GROWTH: ((0.60, 0.20, 0.10, 0.10), 0.70, 0.10, 0.16),
            RiskCategory.AGGRESSIVE: ((0.75, 0.10, 0.10, 0.05), 0.90, 0.05, 0.21),
        }
        approved_targets, approved_equity, approved_cash, approved_risk = approved_policy[self.category]
        if target_weights != approved_targets:
            raise ValueError("target_weights do not match the approved risk-category target")
        if maximum_equity != approved_equity:
            raise ValueError("maximum_equity does not match the approved risk-category limit")
        if minimum_cash != approved_cash:
            raise ValueError("minimum_cash does not match the approved risk-category reserve")
        if abs(risk_ceiling - approved_risk) > 1e-12:
            raise ValueError("forecast risk ceiling does not match the approved risk-category limit")


@dataclass(frozen=True)
class ClientProfile:
    """Validated synthetic client identity and suitability policy."""

    client_id: str
    objective: InvestmentObjective
    horizon_years: int
    risk_category: RiskCategory
    risk_profile_id: str
    initial_capital: float
    available_assets: tuple[AssetId, ...] = ASSET_ORDER

    def __post_init__(self) -> None:
        client_id = _validate_client_id(self.client_id)

        if not isinstance(self.objective, InvestmentObjective):
            try:
                object.__setattr__(self, "objective", InvestmentObjective(self.objective))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid investment objective: {self.objective}") from exc

        if isinstance(self.horizon_years, bool):
            raise ValueError("horizon_years must be an integer from 2 through 20")
        try:
            horizon = int(self.horizon_years)
        except (TypeError, ValueError) as exc:
            raise ValueError("horizon_years must be an integer from 2 through 20") from exc
        if horizon != self.horizon_years or not 2 <= horizon <= 20:
            raise ValueError("horizon_years must be an integer from 2 through 20")

        if not isinstance(self.risk_category, RiskCategory):
            try:
                object.__setattr__(self, "risk_category", RiskCategory(self.risk_category))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid risk category: {self.risk_category}") from exc

        risk_profile_id = str(self.risk_profile_id).strip()
        if not risk_profile_id:
            raise ValueError("risk_profile_id must not be empty")
        if risk_profile_id != _APPROVED_RISK_PROFILE_IDS[self.risk_category]:
            raise ValueError("risk_category does not match the referenced risk_profile_id")

        initial_capital = _finite_number(self.initial_capital, "initial_capital")
        if initial_capital != 100000.0:
            raise ValueError("initial_capital must equal 100000")

        validated_assets = tuple(_validate_asset(asset) for asset in self.available_assets)
        if set(validated_assets) != set(ASSET_ORDER) or len(validated_assets) != 4:
            raise ValueError("available_assets must contain each of the four approved assets exactly once")
        if validated_assets != ASSET_ORDER:
            raise ValueError("available_assets must use the approved asset order")

        object.__setattr__(self, "client_id", client_id)
        object.__setattr__(self, "horizon_years", horizon)
        object.__setattr__(self, "risk_profile_id", risk_profile_id)
        object.__setattr__(self, "initial_capital", initial_capital)
        object.__setattr__(self, "available_assets", validated_assets)


@dataclass(frozen=True)
class Holding:
    """A fractional non-cash holding; Cash is never represented as a Holding."""

    asset: AssetId
    quantity: float

    def __post_init__(self) -> None:
        asset = _validate_asset(self.asset)
        if asset is AssetId.CASH:
            raise ValueError("Cash must be represented only by Portfolio.cash_balance")
        quantity = _finite_number(self.quantity, "quantity")
        if quantity < 0.0:
            raise ValueError("holding quantity must be nonnegative")
        object.__setattr__(self, "asset", asset)
        object.__setattr__(self, "quantity", quantity)


@dataclass(frozen=True)
class Portfolio:
    """Immutable authoritative portfolio state snapshot input model."""

    portfolio_id: str
    client_id: str
    holdings: tuple[Holding, ...]
    cash_balance: float
    month: int
    state_version: int

    def __post_init__(self) -> None:
        portfolio_id = str(self.portfolio_id).strip()
        if not portfolio_id:
            raise ValueError("portfolio_id must not be empty")

        client_id = _validate_client_id(self.client_id)
        cash_balance = _finite_number(self.cash_balance, "cash_balance")
        if cash_balance < 0.0:
            raise ValueError("cash_balance must be nonnegative")

        if isinstance(self.month, bool):
            raise ValueError("month must be an integer from 0 through 24")
        try:
            month = int(self.month)
        except (TypeError, ValueError) as exc:
            raise ValueError("month must be an integer from 0 through 24") from exc
        if month != self.month or not 0 <= month <= 24:
            raise ValueError("month must be an integer from 0 through 24")

        if isinstance(self.state_version, bool):
            raise ValueError("state_version must be a nonnegative integer")
        try:
            state_version = int(self.state_version)
        except (TypeError, ValueError) as exc:
            raise ValueError("state_version must be a nonnegative integer") from exc
        if state_version != self.state_version or state_version < 0:
            raise ValueError("state_version must be a nonnegative integer")

        holdings = tuple(self.holdings)
        seen: set[AssetId] = set()
        for holding in holdings:
            if not isinstance(holding, Holding):
                raise ValueError("holdings must contain Holding objects")
            if holding.asset is AssetId.CASH:
                raise ValueError("Cash must not appear in holdings")
            if holding.asset in seen:
                raise ValueError("duplicate holding asset")
            seen.add(holding.asset)

        if any(asset not in ASSET_ORDER for asset in seen):
            raise ValueError("holding contains an invalid asset")

        object.__setattr__(self, "portfolio_id", portfolio_id)
        object.__setattr__(self, "client_id", client_id)
        object.__setattr__(self, "holdings", holdings)
        object.__setattr__(self, "cash_balance", cash_balance)
        object.__setattr__(self, "month", month)
        object.__setattr__(self, "state_version", state_version)


@dataclass(frozen=True)
class MarketSnapshot:
    """Finite month-bounded market prices for the four approved assets."""

    month: int
    scenario_id: str
    prices: Mapping[AssetId, float]
    returns: Mapping[AssetId, float] | None = None

    def __post_init__(self) -> None:
        if isinstance(self.month, bool):
            raise ValueError("month must be in warm-up or simulation ranges")
        try:
            month = int(self.month)
        except (TypeError, ValueError) as exc:
            raise ValueError("month must be in warm-up or simulation ranges") from exc
        if month != self.month or not -36 <= month <= 24:
            raise ValueError("month must be between -36 and 24")

        scenario_id = str(self.scenario_id).strip()
        if not scenario_id:
            raise ValueError("scenario_id must not be empty")

        try:
            raw_prices = dict(self.prices)
        except (TypeError, ValueError) as exc:
            raise ValueError("prices must map every approved asset to a positive finite number") from exc

        normalized_prices: dict[AssetId, float] = {}
        for asset in ASSET_ORDER:
            if asset not in raw_prices:
                raise ValueError(f"missing market price: {asset.value}")
            price = _finite_number(raw_prices[asset], f"price[{asset.value}]")
            if price <= 0.0:
                raise ValueError(f"price[{asset.value}] must be positive")
            normalized_prices[asset] = price

        if len(raw_prices) != 4:
            raise ValueError("prices must contain exactly the four approved assets")

        normalized_returns: Mapping[AssetId, float] | None = None
        if self.returns is not None:
            try:
                raw_returns = dict(self.returns)
            except (TypeError, ValueError) as exc:
                raise ValueError("returns must map approved assets to finite numbers") from exc
            if set(raw_returns) != set(ASSET_ORDER):
                raise ValueError("returns must contain exactly the four approved assets")
            normalized_returns_map: dict[AssetId, float] = {}
            for asset in ASSET_ORDER:
                normalized_returns_map[asset] = _finite_number(
                    raw_returns[asset], f"return[{asset.value}]"
                )
            normalized_returns = MappingProxyType(normalized_returns_map)

        object.__setattr__(self, "month", month)
        object.__setattr__(self, "scenario_id", scenario_id)
        object.__setattr__(self, "prices", MappingProxyType(normalized_prices))
        object.__setattr__(self, "returns", normalized_returns)


@dataclass(frozen=True)
class AllocationConstraints:
    """Complete linear and forecast-risk constraints for one client profile."""

    minimum_cash: float
    maximum_equity: float
    minimum_bonds: float
    objective_maximum_equity: float
    horizon_maximum_equity: float
    forecast_annual_volatility_ceiling: float
    objective_minimum_cash: float = 0.0

    def __post_init__(self) -> None:
        minimum_cash = _validate_weight(self.minimum_cash, "minimum_cash")
        maximum_equity = _validate_weight(self.maximum_equity, "maximum_equity")
        minimum_bonds = _validate_weight(self.minimum_bonds, "minimum_bonds")
        objective_maximum_equity = _validate_weight(
            self.objective_maximum_equity, "objective_maximum_equity"
        )
        horizon_maximum_equity = _validate_weight(
            self.horizon_maximum_equity, "horizon_maximum_equity"
        )
        objective_minimum_cash = _validate_weight(
            self.objective_minimum_cash, "objective_minimum_cash"
        )
        risk_ceiling = _finite_number(
            self.forecast_annual_volatility_ceiling,
            "forecast_annual_volatility_ceiling",
        )
        if risk_ceiling <= 0.0:
            raise ValueError("forecast_annual_volatility_ceiling must be positive")

        effective_minimum_cash = max(minimum_cash, objective_minimum_cash)
        if effective_minimum_cash + minimum_bonds > 1.0 + WEIGHT_SUM_TOLERANCE:
            raise ValueError("linear constraint intersection is infeasible")

        object.__setattr__(self, "minimum_cash", minimum_cash)
        object.__setattr__(self, "maximum_equity", maximum_equity)
        object.__setattr__(self, "minimum_bonds", minimum_bonds)
        object.__setattr__(self, "objective_maximum_equity", objective_maximum_equity)
        object.__setattr__(self, "horizon_maximum_equity", horizon_maximum_equity)
        object.__setattr__(
            self,
            "forecast_annual_volatility_ceiling",
            risk_ceiling,
        )
        object.__setattr__(self, "objective_minimum_cash", objective_minimum_cash)


@dataclass(frozen=True)
class TradeProposal:
    """An immutable proposed trade for a non-cash asset only."""

    order_id: str
    batch_id: str
    client_id: str
    portfolio_id: str
    portfolio_version: int
    month: int
    asset: AssetId
    side: TradeSide
    quantity: float
    price: float
    gross_notional: float
    fee: float

    def __post_init__(self) -> None:
        order_id = str(self.order_id).strip()
        batch_id = str(self.batch_id).strip()
        if not order_id:
            raise ValueError("order_id must not be empty")
        if not batch_id:
            raise ValueError("batch_id must not be empty")

        client_id = _validate_client_id(self.client_id)
        portfolio_id = str(self.portfolio_id).strip()
        if not portfolio_id:
            raise ValueError("portfolio_id must not be empty")

        if isinstance(self.portfolio_version, bool):
            raise ValueError("portfolio_version must be a nonnegative integer")
        try:
            portfolio_version = int(self.portfolio_version)
        except (TypeError, ValueError) as exc:
            raise ValueError("portfolio_version must be a nonnegative integer") from exc
        if portfolio_version != self.portfolio_version or portfolio_version < 0:
            raise ValueError("portfolio_version must be a nonnegative integer")

        if isinstance(self.month, bool):
            raise ValueError("month must be an integer from 1 through 24")
        try:
            month = int(self.month)
        except (TypeError, ValueError) as exc:
            raise ValueError("month must be an integer from 1 through 24") from exc
        if month != self.month or not 1 <= month <= 24:
            raise ValueError("month must be an integer from 1 through 24")

        asset = _validate_asset(self.asset)
        if asset is AssetId.CASH:
            raise ValueError("TradeProposal cannot trade Cash")

        if not isinstance(self.side, TradeSide):
            try:
                object.__setattr__(self, "side", TradeSide(self.side))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid trade side: {self.side}") from exc

        quantity = _finite_number(self.quantity, "quantity")
        price = _finite_number(self.price, "price")
        gross_notional = _finite_number(self.gross_notional, "gross_notional")
        fee = _finite_number(self.fee, "fee")
        if quantity <= 0.0:
            raise ValueError("quantity must be positive")
        if price <= 0.0:
            raise ValueError("price must be positive")
        if gross_notional < 1.0:
            raise ValueError("gross_notional must be at least 1.00")
        rounded_notional = _round_cent(gross_notional)
        if abs(gross_notional - float(rounded_notional)) > WEIGHT_SUM_TOLERANCE:
            raise ValueError("gross_notional must already be rounded to cents")
        fee_decimal = _round_cent(fee)
        expected_fee = _round_cent(rounded_notional * Decimal("0.001"))
        if fee_decimal != expected_fee:
            raise ValueError("fee must equal 0.001 of gross_notional rounded to cents")
        fee = float(fee_decimal)
        if abs(quantity * price - float(rounded_notional)) > 1e-6:
            raise ValueError("quantity multiplied by price must equal rounded gross_notional")

        object.__setattr__(self, "order_id", order_id)
        object.__setattr__(self, "batch_id", batch_id)
        object.__setattr__(self, "client_id", client_id)
        object.__setattr__(self, "portfolio_id", portfolio_id)
        object.__setattr__(self, "portfolio_version", portfolio_version)
        object.__setattr__(self, "month", month)
        object.__setattr__(self, "asset", asset)
        object.__setattr__(self, "quantity", quantity)
        object.__setattr__(self, "price", price)
        object.__setattr__(self, "gross_notional", gross_notional)
        object.__setattr__(self, "fee", fee)


@dataclass(frozen=True)
class RebalanceBatch:
    """Immutable staged rebalance batch representation; no portfolio mutation."""

    batch_id: str
    scenario_id: str
    client_id: str
    portfolio_id: str
    month: int
    portfolio_version: int
    proposals: tuple[TradeProposal, ...]
    staged_cash: float
    staged_total_value: float
    staged_weights: Mapping[AssetId, float]
    total_fees: float

    def __post_init__(self) -> None:
        batch_id = str(self.batch_id).strip()
        scenario_id = str(self.scenario_id).strip()
        if not batch_id:
            raise ValueError("batch_id must not be empty")
        if not scenario_id:
            raise ValueError("scenario_id must not be empty")

        client_id = _validate_client_id(self.client_id)
        portfolio_id = str(self.portfolio_id).strip()
        if not portfolio_id:
            raise ValueError("portfolio_id must not be empty")

        if isinstance(self.month, bool):
            raise ValueError("month must be an integer from 1 through 24")
        try:
            month = int(self.month)
        except (TypeError, ValueError) as exc:
            raise ValueError("month must be an integer from 1 through 24") from exc
        if month != self.month or not 1 <= month <= 24:
            raise ValueError("month must be an integer from 1 through 24")

        if isinstance(self.portfolio_version, bool):
            raise ValueError("portfolio_version must be a nonnegative integer")
        try:
            portfolio_version = int(self.portfolio_version)
        except (TypeError, ValueError) as exc:
            raise ValueError("portfolio_version must be a nonnegative integer") from exc
        if portfolio_version != self.portfolio_version or portfolio_version < 0:
            raise ValueError("portfolio_version must be a nonnegative integer")

        staged_cash = _finite_number(self.staged_cash, "staged_cash")
        staged_total_value = _finite_number(self.staged_total_value, "staged_total_value")
        total_fees = _finite_number(self.total_fees, "total_fees")
        if staged_cash < 0.0:
            raise ValueError("staged_cash must be nonnegative")
        if staged_total_value <= 0.0:
            raise ValueError("staged_total_value must be positive")
        if total_fees < 0.0:
            raise ValueError("total_fees must be nonnegative")

        try:
            raw_weights = dict(self.staged_weights)
        except (TypeError, ValueError) as exc:
            raise ValueError("staged_weights must contain exactly four approved weights") from exc
        if set(raw_weights) != set(ASSET_ORDER):
            raise ValueError("staged_weights must contain exactly four approved weights")
        normalized_weights: dict[AssetId, float] = {}
        for asset in ASSET_ORDER:
            normalized_weights[asset] = _validate_weight(
                raw_weights[asset], f"staged_weights[{asset.value}]"
            )
        if abs(sum(normalized_weights.values()) - 1.0) > WEIGHT_SUM_TOLERANCE:
            raise ValueError("staged_weights must sum to 1.0")

        expected_cash_weight = staged_cash / staged_total_value
        if abs(normalized_weights[AssetId.CASH] - expected_cash_weight) > WEIGHT_SUM_TOLERANCE:
            raise ValueError("Cash staged weight must equal staged_cash / staged_total_value")

        proposals = tuple(self.proposals)
        order_ids: set[str] = set()
        calculated_fees = 0.0
        for proposal in proposals:
            if not isinstance(proposal, TradeProposal):
                raise ValueError("proposals must contain TradeProposal objects")
            if proposal.batch_id != batch_id:
                raise ValueError("proposal batch_id does not match batch")
            if proposal.client_id != client_id:
                raise ValueError("proposal client_id does not match batch")
            if proposal.portfolio_id != portfolio_id:
                raise ValueError("proposal portfolio_id does not match batch")
            if proposal.portfolio_version != portfolio_version:
                raise ValueError("proposal portfolio_version does not match batch")
            if proposal.month != month:
                raise ValueError("proposal month does not match batch")
            if proposal.asset is AssetId.CASH:
                raise ValueError("batch cannot contain a Cash trade")
            if proposal.order_id in order_ids:
                raise ValueError("duplicate order_id in rebalance batch")
            order_ids.add(proposal.order_id)
            calculated_fees += proposal.fee
        if abs(calculated_fees - total_fees) > WEIGHT_SUM_TOLERANCE:
            raise ValueError("total_fees must equal the sum of proposal fees")

        object.__setattr__(self, "batch_id", batch_id)
        object.__setattr__(self, "scenario_id", scenario_id)
        object.__setattr__(self, "client_id", client_id)
        object.__setattr__(self, "portfolio_id", portfolio_id)
        object.__setattr__(self, "month", month)
        object.__setattr__(self, "portfolio_version", portfolio_version)
        object.__setattr__(self, "proposals", proposals)
        object.__setattr__(self, "staged_cash", staged_cash)
        object.__setattr__(self, "staged_total_value", staged_total_value)
        object.__setattr__(self, "staged_weights", MappingProxyType(normalized_weights))
        object.__setattr__(self, "total_fees", total_fees)


@dataclass(frozen=True)
class NumericalDiagnostics:
    """Optional numerical evidence for an allocation attempt."""

    min_variance: float | None = None
    achieved_variance: float | None = None
    risk_limit: float | None = None
    residual: float | None = None
    rank: int | None = None
    pivot_tolerance: float | None = None
    lambda_value: float | None = None
    bisection_iterations: int | None = None
    objective_value: float | None = None

    def __post_init__(self) -> None:
        for field_name in (
            "min_variance",
            "achieved_variance",
            "risk_limit",
            "residual",
            "pivot_tolerance",
            "lambda_value",
            "objective_value",
        ):
            value = getattr(self, field_name)
            if value is not None:
                number = _finite_number(value, field_name)
                if number < 0.0:
                    raise ValueError(f"{field_name} must be nonnegative")
                object.__setattr__(self, field_name, number)

        if self.rank is not None:
            if isinstance(self.rank, bool):
                raise ValueError("rank must be a nonnegative integer")
            try:
                rank = int(self.rank)
            except (TypeError, ValueError) as exc:
                raise ValueError("rank must be a nonnegative integer") from exc
            if rank != self.rank or rank < 0:
                raise ValueError("rank must be a nonnegative integer")
            object.__setattr__(self, "rank", rank)

        if self.bisection_iterations is not None:
            if isinstance(self.bisection_iterations, bool):
                raise ValueError("bisection_iterations must be a nonnegative integer")
            try:
                iterations = int(self.bisection_iterations)
            except (TypeError, ValueError) as exc:
                raise ValueError("bisection_iterations must be a nonnegative integer") from exc
            if iterations != self.bisection_iterations or iterations < 0:
                raise ValueError("bisection_iterations must be a nonnegative integer")
            object.__setattr__(self, "bisection_iterations", iterations)


@dataclass(frozen=True)
class AllocationResult:
    """Stable allocation outcome. Failed outcomes never contain weights."""

    status: AllocationStatus
    reason_code: AllocationReasonCode
    diagnostic_message: str
    weights: Mapping[AssetId, float] | None = None
    numerical_diagnostics: NumericalDiagnostics | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.status, AllocationStatus):
            try:
                object.__setattr__(self, "status", AllocationStatus(self.status))
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid allocation status: {self.status}") from exc

        if not isinstance(self.reason_code, AllocationReasonCode):
            try:
                object.__setattr__(
                    self,
                    "reason_code",
                    AllocationReasonCode(self.reason_code),
                )
            except (TypeError, ValueError) as exc:
                raise ValueError(f"invalid allocation reason code: {self.reason_code}") from exc

        message = str(self.diagnostic_message).strip()
        if not message:
            raise ValueError("diagnostic_message must not be empty")

        if self.status is not AllocationStatus.FEASIBLE:
            if self.weights is not None:
                raise ValueError("failed AllocationResult must not contain weights")
        else:
            if self.reason_code is not AllocationReasonCode.NONE:
                raise ValueError("FEASIBLE AllocationResult must use reason_code NONE")
            if self.weights is None:
                raise ValueError("FEASIBLE AllocationResult must contain weights")

            try:
                raw_weights = dict(self.weights)
            except (TypeError, ValueError) as exc:
                raise ValueError("weights must contain exactly four approved weights") from exc
            if set(raw_weights) != set(ASSET_ORDER):
                raise ValueError("weights must contain exactly four approved weights")

            normalized_weights: dict[AssetId, float] = {}
            for asset in ASSET_ORDER:
                normalized_weights[asset] = _validate_weight(
                    raw_weights[asset], f"weights[{asset.value}]"
                )
            if abs(sum(normalized_weights.values()) - 1.0) > WEIGHT_SUM_TOLERANCE:
                raise ValueError("weights must sum to 1.0")
            object.__setattr__(self, "weights", MappingProxyType(normalized_weights))

        allowed_reasons = {
            AllocationStatus.FEASIBLE: {AllocationReasonCode.NONE},
            AllocationStatus.INFEASIBLE_LINEAR: {AllocationReasonCode.LINEAR_CONSTRAINT_INFEASIBLE, AllocationReasonCode.INVALID_INPUT},
            AllocationStatus.INFEASIBLE_RISK: {AllocationReasonCode.MINIMUM_RISK_EXCEEDS_CEILING, AllocationReasonCode.INVALID_INPUT},
            AllocationStatus.SOLVER_FAILURE: {
                AllocationReasonCode.SINGULAR_SYSTEM_AMBIGUITY,
                AllocationReasonCode.KKT_RESIDUAL_EXCEEDED,
                AllocationReasonCode.PSD_VALIDATION_FAILED,
                AllocationReasonCode.COVARIANCE_NOT_FINITE,
                AllocationReasonCode.COVARIANCE_INDEFINITE,
                AllocationReasonCode.LAMBDA_BRACKETING_FAILED,
                AllocationReasonCode.BISECTION_NOT_CONVERGED,
                AllocationReasonCode.NO_VALID_ACTIVE_SET,
                AllocationReasonCode.NUMERICAL_RANK_UNCERTAIN,
                AllocationReasonCode.INVALID_INPUT,
            },
        }
        if self.reason_code not in allowed_reasons[self.status]:
            raise ValueError("allocation status and reason_code combination is invalid")
        if self.numerical_diagnostics is not None and not isinstance(self.numerical_diagnostics, NumericalDiagnostics):
            raise ValueError("numerical_diagnostics must be NumericalDiagnostics")
        object.__setattr__(self, "diagnostic_message", message)


__all__ = [
    "ASSET_ORDER",
    "AssetId",
    "RiskCategory",
    "InvestmentObjective",
    "TradeSide",
    "AllocationStatus",
    "AllocationReasonCode",
    "RiskProfile",
    "ClientProfile",
    "Holding",
    "Portfolio",
    "MarketSnapshot",
    "AllocationConstraints",
    "TradeProposal",
    "RebalanceBatch",
    "NumericalDiagnostics",
    "AllocationResult",
]
