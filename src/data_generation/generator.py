"""Standard-library deterministic synthetic client and market data generator."""

from __future__ import annotations

import csv
import hashlib
import json
import math
import random
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Iterable, Mapping, Sequence

ASSETS = ("Equity", "Bonds", "Gold", "Cash")
ASSET_IDS = ("EQUITY", "BONDS", "GOLD", "CASH")
ASSET_LABEL_TO_ID = dict(zip(ASSETS, ASSET_IDS))
OBJECTIVES = (
    "Capital preservation",
    "Income",
    "Balanced growth",
    "Long-term growth",
)
CATEGORY_POLICY = {
    "Conservative": "RP-CONSERVATIVE",
    "Moderate": "RP-MODERATE",
    "Growth": "RP-GROWTH",
    "Aggressive": "RP-AGGRESSIVE",
}
CATEGORY_TARGETS = {
    "Conservative": (0.15, 0.60, 0.10, 0.15),
    "Moderate": (0.40, 0.35, 0.10, 0.15),
    "Growth": (0.60, 0.20, 0.10, 0.10),
    "Aggressive": (0.75, 0.10, 0.10, 0.05),
}
CATEGORY_MIN_CASH = {"Conservative": 0.15, "Moderate": 0.15, "Growth": 0.10, "Aggressive": 0.05}
CATEGORY_MAX_EQUITY = {"Conservative": 0.20, "Moderate": 0.45, "Growth": 0.70, "Aggressive": 0.90}
CATEGORY_COUNTS = {"Conservative": 12, "Moderate": 18, "Growth": 14, "Aggressive": 6}
ANNUAL_RETURNS = (0.07, 0.035, 0.04, 0.02)
ANNUAL_VOLATILITIES = (0.18, 0.06, 0.15, 0.005)
CORRELATION = (
    (1.00, 0.10, 0.15, 0.00),
    (0.10, 1.00, 0.05, 0.00),
    (0.15, 0.05, 1.00, 0.00),
    (0.00, 0.00, 0.00, 1.00),
)
SHOCKS = {
    "equity_crash": ("Equity market crash", (-0.30, -0.05, 0.05, 0.00)),
    "inflation": ("Inflation shock", (-0.10, -0.12, 0.15, -0.01)),
    "broad_downturn": ("Broad market downturn", (-0.20, -0.10, -0.05, 0.00)),
}
STRESS_FILES = {
    "equity_crash": "stress_equity_crash.csv",
    "inflation": "stress_inflation.csv",
    "broad_downturn": "stress_broad_downturn.csv",
}
APPROVED_DATASET_NAMES = (
    "clients.csv",
    "baseline_market.csv",
    "warmup_market.csv",
    "stress_equity_crash.csv",
    "stress_inflation.csv",
    "stress_broad_downturn.csv",
)
BASELINE_STREAM_ID = "market-baseline-v1"
WARMUP_STREAM_ID = "market-warmup-v1"
MASTER_SEED = 42

CLIENT_COLUMNS = (
    "run_id", "client_id", "risk_category", "objective", "horizon_years",
    "initial_capital", "risk_profile_id", "available_assets",
)
MARKET_COLUMNS = ("month", "asset_id", "price", "simple_return", "log_return")
STRESS_COLUMNS = (
    "month", "asset_id", "baseline_log_return", "shock", "adjusted_log_return",
    "adjusted_simple_return", "baseline_price", "adjusted_price",
)
APPROVED_SCHEMAS = {
    "clients.csv": tuple(CLIENT_COLUMNS),
    "baseline_market.csv": tuple(MARKET_COLUMNS),
    "warmup_market.csv": tuple(MARKET_COLUMNS),
    "stress_equity_crash.csv": tuple(STRESS_COLUMNS),
    "stress_inflation.csv": tuple(STRESS_COLUMNS),
    "stress_broad_downturn.csv": tuple(STRESS_COLUMNS),
}
SEMANTIC_TOLERANCE = 1e-12
SEED_DERIVATION_METADATA = (
    "SHA-256 UTF-8 encoding of '<master_seed>|<stream_identifier>'; "
    "first 16 digest bytes, unsigned, big-endian"
)


class DatasetValidationError(ValueError):
    """Raised when a generated or existing dataset is invalid."""


def _finite(value: float) -> bool:
    return math.isfinite(value)


def _risk_category(n: int) -> str:
    rank = ((n - 1) * 3) % 50
    if rank <= 11:
        return "Conservative"
    if rank <= 29:
        return "Moderate"
    if rank <= 43:
        return "Growth"
    return "Aggressive"


def generate_clients(run_id: str = "run-2026-12-05-v1") -> list[dict[str, object]]:
    clients: list[dict[str, object]] = []
    for n in range(1, 51):
        category = _risk_category(n)
        objective = OBJECTIVES[(n - 1) % 4]
        horizon = 2 + ((n - 1) % 19)
        clients.append({
            "run_id": run_id,
            "client_id": f"C{n:03d}",
            "risk_category": category,
            "objective": objective,
            "horizon_years": horizon,
            "initial_capital": 100000,
            "risk_profile_id": CATEGORY_POLICY[category],
            "available_assets": "Equity;Bonds;Gold;Cash",
        })
    validate_clients(clients)
    return clients


def validate_clients(clients: Sequence[Mapping[str, object]]) -> None:
    if len(clients) != 50:
        raise DatasetValidationError("clients must contain exactly 50 rows")
    ids = [str(row["client_id"]) for row in clients]
    if len(set(ids)) != 50:
        raise DatasetValidationError("duplicate client IDs")
    counts: dict[str, int] = {name: 0 for name in CATEGORY_COUNTS}
    for row in clients:
        client_id = str(row["client_id"])
        n = int(client_id[1:])
        if client_id != f"C{n:03d}" or n < 1 or n > 50:
            raise DatasetValidationError(f"invalid client ID: {client_id}")
        category = str(row["risk_category"])
        if category not in CATEGORY_COUNTS:
            raise DatasetValidationError(f"invalid risk category: {category}")
        if category != _risk_category(n):
            raise DatasetValidationError(f"wrong risk category for {client_id}")
        counts[category] += 1
        objective = str(row["objective"])
        if objective != OBJECTIVES[(n - 1) % 4]:
            raise DatasetValidationError(f"wrong objective for {client_id}")
        horizon = int(row["horizon_years"])
        if horizon != 2 + ((n - 1) % 19):
            raise DatasetValidationError(f"wrong horizon for {client_id}")
        if not 2 <= horizon <= 20:
            raise DatasetValidationError(f"invalid horizon for {client_id}")
        if int(row["initial_capital"]) != 100000:
            raise DatasetValidationError(f"invalid initial capital for {client_id}")
        if str(row["risk_profile_id"]) != CATEGORY_POLICY[category]:
            raise DatasetValidationError(f"invalid risk profile for {client_id}")
        if str(row["available_assets"]) != "Equity;Bonds;Gold;Cash":
            raise DatasetValidationError(f"invalid available assets for {client_id}")
    if counts != CATEGORY_COUNTS:
        raise DatasetValidationError(f"incorrect category counts: {counts}")
    validate_profile_feasibility(clients)


def validate_profile_feasibility(clients: Sequence[Mapping[str, object]]) -> None:
    objective_limits = {
        "Capital preservation": (0.30, 0.35, 0.15),
        "Income": (0.50, 0.25, 0.10),
        "Balanced growth": (0.70, 0.10, 0.10),
        "Long-term growth": (0.90, 0.05, 0.05),
    }
    horizon_limits = ((2, 5, 0.20), (6, 10, 0.40), (11, 15, 0.60), (16, 20, 0.80))
    for row in clients:
        category = str(row["risk_category"])
        objective = str(row["objective"])
        horizon = int(row["horizon_years"])
        max_equity, min_bonds, min_cash = objective_limits[objective]
        horizon_equity = next(limit for low, high, limit in horizon_limits if low <= horizon <= high)
        effective_equity = min(CATEGORY_MAX_EQUITY[category], max_equity, horizon_equity)
        effective_min_cash = max(CATEGORY_MIN_CASH[category], min_cash)
        if effective_equity < 0.0:
            raise DatasetValidationError(f"negative effective equity limit for {row['client_id']}")
        if effective_min_cash > 1.0:
            raise DatasetValidationError(f"cash reserve exceeds portfolio for {row['client_id']}")
        if effective_equity + effective_min_cash > 1.0:
            raise DatasetValidationError(f"infeasible equity/cash constraint intersection for {row['client_id']}")
        if 1.0 - effective_min_cash - effective_equity < min_bonds:
            raise DatasetValidationError(f"infeasible minimum-bonds constraint for {row['client_id']}")


def derive_stream_seed(master_seed: int, stream_id: str) -> int:
    payload = f"{master_seed}|{stream_id}".encode("utf-8")
    digest = hashlib.sha256(payload).digest()
    return int.from_bytes(digest[:16], byteorder="big", signed=False)


def validate_correlation(matrix: Sequence[Sequence[float]]) -> None:
    size = len(matrix)
    if size != 4 or any(len(row) != 4 for row in matrix):
        raise DatasetValidationError("correlation matrix must be 4x4")
    for i in range(size):
        for j in range(size):
            if not _finite(matrix[i][j]):
                raise DatasetValidationError("correlation matrix contains a non-finite value")
            if not -1.0 <= matrix[i][j] <= 1.0:
                raise DatasetValidationError("correlation coefficient is outside [-1, 1]")
            if abs(matrix[i][j] - matrix[j][i]) > 1e-12:
                raise DatasetValidationError("correlation matrix is not symmetric")
            if abs(matrix[i][i] - 1.0) > 1e-12:
                raise DatasetValidationError("correlation diagonal must equal 1")
    # Positive-definite check is performed by Cholesky below.


def cholesky(matrix: Sequence[Sequence[float]]) -> list[list[float]]:
    validate_correlation(matrix)
    size = len(matrix)
    lower = [[0.0] * size for _ in range(size)]
    for i in range(size):
        for j in range(i + 1):
            residual = matrix[i][j]
            for k in range(j):
                residual -= lower[i][k] * lower[j][k]
            if i == j:
                if residual <= 0.0:
                    raise DatasetValidationError("correlation matrix is not positive definite")
                lower[i][j] = math.sqrt(residual)
            else:
                lower[i][j] = residual / lower[j][j]
    return lower


def normal_samples(rng: random.Random, count: int) -> list[float]:
    samples: list[float] = []
    while len(samples) < count:
        u1 = rng.random()
        u2 = rng.random()
        if u1 == 0.0:
            u1 = 2.0 ** -53
        magnitude = math.sqrt(-2.0 * math.log(u1))
        angle = 2.0 * math.pi * u2
        samples.append(magnitude * math.cos(angle))
        if len(samples) < count:
            samples.append(magnitude * math.sin(angle))
    return samples


def generate_market(months: Iterable[int], stream_id: str) -> list[dict[str, object]]:
    month_list = list(months)
    lower = cholesky(CORRELATION)
    seed = derive_stream_seed(MASTER_SEED, stream_id)
    rng = random.Random(seed)
    monthly_drifts = tuple(
        math.log1p(annual_return) / 12.0 - 0.5 * (annual_volatility ** 2) / 12.0
        for annual_return, annual_volatility in zip(ANNUAL_RETURNS, ANNUAL_VOLATILITIES)
    )
    monthly_volatilities = tuple(volatility / math.sqrt(12.0) for volatility in ANNUAL_VOLATILITIES)
    prices = [100.0] * 4
    rows: list[dict[str, object]] = []
    for month in month_list:
        shocks = normal_samples(rng, 4)
        correlated = [sum(lower[i][j] * shocks[j] for j in range(4)) for i in range(4)]
        log_returns = [monthly_drifts[i] + monthly_volatilities[i] * correlated[i] for i in range(4)]
        for i, asset_id in enumerate(ASSET_IDS):
            if not _finite(log_returns[i]):
                raise DatasetValidationError("generated log return is not finite")
            simple_return = math.expm1(log_returns[i])
            if not _finite(simple_return):
                raise DatasetValidationError("generated simple return is not finite")
            prices[i] *= math.exp(log_returns[i])
            if not _finite(prices[i]) or prices[i] <= 0.0:
                raise DatasetValidationError("generated price is not finite and positive")
            rows.append({
                "month": month,
                "asset_id": asset_id,
                "price": prices[i],
                "simple_return": simple_return,
                "log_return": log_returns[i],
            })
    validate_market_rows(rows, month_list)
    return rows


def validate_market_rows(rows: Sequence[Mapping[str, object]], expected_months: Sequence[int]) -> None:
    if not expected_months:
        raise DatasetValidationError("expected months cannot be empty")

    seen: set[tuple[int, str]] = set()
    by_key: dict[tuple[int, str], Mapping[str, object]] = {}
    for row in rows:
        month = int(row["month"])
        asset_id = str(row["asset_id"])
        key = (month, asset_id)
        if key in seen:
            raise DatasetValidationError(f"duplicate market record: {month}/{asset_id}")
        seen.add(key)
        by_key[key] = row

        if month not in expected_months:
            raise DatasetValidationError(f"unexpected month: {month}")
        if asset_id not in ASSET_IDS:
            raise DatasetValidationError(f"invalid asset ID: {asset_id}")

    expected_keys = {(month, asset_id) for month in expected_months for asset_id in ASSET_IDS}
    if seen != expected_keys:
        raise DatasetValidationError("missing or extra month/asset records")

    previous_price = {asset_id: 100.0 for asset_id in ASSET_IDS}
    for month in expected_months:
        for asset_id in ASSET_IDS:
            row = by_key[(month, asset_id)]
            price = float(row["price"])
            simple_return = float(row["simple_return"])
            log_return = float(row["log_return"])
            if not _finite(price) or price <= 0.0:
                raise DatasetValidationError(f"invalid price: {month}/{asset_id}")
            if not _finite(simple_return) or not _finite(log_return):
                raise DatasetValidationError(f"invalid return: {month}/{asset_id}")

            expected_simple = math.expm1(log_return)
            if not math.isclose(simple_return, expected_simple, rel_tol=SEMANTIC_TOLERANCE, abs_tol=SEMANTIC_TOLERANCE):
                raise DatasetValidationError(f"inconsistent simple/log return: {month}/{asset_id}")

            expected_price = previous_price[asset_id] * math.exp(log_return)
            if not math.isclose(price, expected_price, rel_tol=SEMANTIC_TOLERANCE, abs_tol=SEMANTIC_TOLERANCE):
                raise DatasetValidationError(f"inconsistent price evolution: {month}/{asset_id}")
            previous_price[asset_id] = price


def generate_stress(baseline_rows: Sequence[Mapping[str, object]], scenario_key: str) -> list[dict[str, object]]:
    scenario_name, shocks = SHOCKS[scenario_key]
    del scenario_name
    baseline_by_key = {(int(row["month"]), str(row["asset_id"])): row for row in baseline_rows}
    result: list[dict[str, object]] = []
    adjusted_prices = {asset_id: 100.0 for asset_id in ASSET_IDS}
    for month in range(1, 25):
        for i, asset_id in enumerate(ASSET_IDS):
            base = baseline_by_key[(month, asset_id)]
            baseline_log = float(base["log_return"])
            baseline_simple = float(base["simple_return"])
            baseline_price = float(base["price"])
            shock = shocks[i]
            if shock <= -1.0:
                raise DatasetValidationError("stress shock must be greater than -1")
            if month == 12:
                adjusted_log = baseline_log + math.log1p(shock)
                adjusted_simple = (1.0 + baseline_simple) * (1.0 + shock) - 1.0
            else:
                adjusted_log = baseline_log
                adjusted_simple = baseline_simple
            if not _finite(adjusted_log) or not _finite(adjusted_simple):
                raise DatasetValidationError("invalid adjusted stress return")
            adjusted_prices[asset_id] *= math.exp(adjusted_log)
            adjusted_price = adjusted_prices[asset_id]
            if not _finite(adjusted_price) or adjusted_price <= 0.0:
                raise DatasetValidationError("invalid adjusted stress price")
            result.append({
                "month": month,
                "asset_id": asset_id,
                "baseline_log_return": baseline_log,
                "shock": shock,
                "adjusted_log_return": adjusted_log,
                "adjusted_simple_return": adjusted_simple,
                "baseline_price": baseline_price,
                "adjusted_price": adjusted_price,
            })
    validate_stress_rows(result, baseline_rows, scenario_key)
    return result


def validate_stress_rows(
    rows: Sequence[Mapping[str, object]],
    baseline_rows: Sequence[Mapping[str, object]] | None = None,
    scenario_key: str | None = None,
) -> None:
    seen: set[tuple[int, str]] = set()
    observed_assets: set[str] = set()
    baseline_by_key: dict[tuple[int, str], Mapping[str, object]] = {}
    if baseline_rows is not None:
        baseline_by_key = {
            (int(row["month"]), str(row["asset_id"])): row
            for row in baseline_rows
        }

    expected_shocks = None
    if scenario_key is not None:
        if scenario_key not in SHOCKS:
            raise DatasetValidationError(f"unknown stress scenario: {scenario_key}")
        expected_shocks = SHOCKS[scenario_key][1]

    for row in rows:
        month = int(row["month"])
        asset_id = str(row["asset_id"])
        key = (month, asset_id)
        if key in seen:
            raise DatasetValidationError(f"duplicate stress record: {key}")
        seen.add(key)
        observed_assets.add(asset_id)
        if not 1 <= month <= 24:
            raise DatasetValidationError(f"invalid stress month: {month}")
        if asset_id not in ASSET_IDS:
            raise DatasetValidationError(f"invalid stress asset: {asset_id}")

        shock = float(row["shock"])
        if not _finite(shock) or shock <= -1.0:
            raise DatasetValidationError("invalid stress shock")
        for field in ("baseline_log_return", "adjusted_log_return", "adjusted_simple_return", "baseline_price", "adjusted_price"):
            value = float(row[field])
            if not _finite(value):
                raise DatasetValidationError(f"non-finite stress field {field}")
        if float(row["baseline_price"]) <= 0.0 or float(row["adjusted_price"]) <= 0.0:
            raise DatasetValidationError("stress price must be positive")

        if expected_shocks is not None:
            asset_index = ASSET_IDS.index(asset_id)
            if not math.isclose(shock, expected_shocks[asset_index], rel_tol=0.0, abs_tol=1e-15):
                raise DatasetValidationError(f"wrong shock for {scenario_key}/{asset_id}")

        baseline_log = float(row["baseline_log_return"])
        baseline_simple = math.expm1(baseline_log)
        if month == 12:
            if expected_shocks is not None:
                approved_shock = expected_shocks[ASSET_IDS.index(asset_id)]
                expected_adjusted_log = baseline_log + math.log1p(approved_shock)
                expected_adjusted_simple = (1.0 + baseline_simple) * (1.0 + approved_shock) - 1.0
            else:
                expected_adjusted_log = baseline_log + math.log1p(shock)
                expected_adjusted_simple = (1.0 + baseline_simple) * (1.0 + shock) - 1.0
            if not math.isclose(float(row["adjusted_log_return"]), expected_adjusted_log, rel_tol=0.0, abs_tol=1e-12):
                raise DatasetValidationError(f"incorrect Month 12 adjusted log return: {key}")
            if not math.isclose(float(row["adjusted_simple_return"]), expected_adjusted_simple, rel_tol=0.0, abs_tol=1e-12):
                raise DatasetValidationError(f"incorrect Month 12 adjusted simple return: {key}")
        else:
            if not math.isclose(float(row["adjusted_log_return"]), baseline_log, rel_tol=0.0, abs_tol=1e-12):
                raise DatasetValidationError(f"stress applied outside Month 12: {key}")
            if not math.isclose(float(row["adjusted_simple_return"]), baseline_simple, rel_tol=0.0, abs_tol=1e-12):
                raise DatasetValidationError(f"stress simple return applied outside Month 12: {key}")

        baseline = baseline_by_key.get(key)
        if baseline is not None:
            if not math.isclose(float(row["baseline_log_return"]), float(baseline["log_return"]), rel_tol=0.0, abs_tol=1e-12):
                raise DatasetValidationError(f"baseline log return mismatch: {key}")
            if not math.isclose(float(row["baseline_price"]), float(baseline["price"]), rel_tol=0.0, abs_tol=1e-12):
                raise DatasetValidationError(f"baseline price mismatch: {key}")
            baseline_simple = float(baseline["simple_return"])
            if not math.isclose(math.expm1(float(baseline["log_return"])), baseline_simple, rel_tol=1e-12, abs_tol=1e-12):
                raise DatasetValidationError(f"baseline simple/log return mismatch: {key}")
            if month == 12:
                if expected_shocks is not None:
                    shock = expected_shocks[ASSET_IDS.index(asset_id)]
                    adjusted_log = baseline_log + math.log1p(shock)
                    adjusted_simple = (1.0 + baseline_simple) * (1.0 + shock) - 1.0
                    if not math.isclose(float(row["adjusted_log_return"]), adjusted_log, rel_tol=0.0, abs_tol=1e-12):
                        raise DatasetValidationError(f"incorrect Month 12 adjusted log return: {key}")
                    if not math.isclose(float(row["adjusted_simple_return"]), adjusted_simple, rel_tol=0.0, abs_tol=1e-12):
                        raise DatasetValidationError(f"incorrect Month 12 adjusted simple return: {key}")
            else:
                if not math.isclose(float(row["adjusted_log_return"]), baseline_log, rel_tol=0.0, abs_tol=1e-12):
                    raise DatasetValidationError(f"stress applied outside Month 12: {key}")
                if not math.isclose(float(row["adjusted_simple_return"]), baseline_simple, rel_tol=0.0, abs_tol=1e-12):
                    raise DatasetValidationError(f"stress simple return applied outside Month 12: {key}")

    if len(seen) != 96:
        raise DatasetValidationError(f"stress dataset must have exactly 96 unique month/asset records, found {len(seen)}")
    if observed_assets != set(ASSET_IDS):
        raise DatasetValidationError("stress dataset must contain all four assets")
    expected_keys = {(month, asset_id) for month in range(1, 25) for asset_id in ASSET_IDS}
    if seen != expected_keys:
        raise DatasetValidationError("stress dataset must contain months 1-24 for all four assets")


def _float_text(value: object) -> str:
    number = float(value)
    if not math.isfinite(number):
        raise DatasetValidationError("cannot serialize non-finite number")
    if abs(number) < 5e-15:
        return "0"
    return format(number, ".15g")


def write_csv(path: Path, columns: Sequence[str], rows: Sequence[Mapping[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp")
    with temp.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="raise", lineterminator="\n")
        writer.writeheader()
        for row in rows:
            serialized = {column: _float_text(row[column]) if isinstance(row[column], float) else str(row[column]) for column in columns}
            writer.writerow(serialized)
    temp.replace(path)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _validate_existing_outputs(data_dir: Path, csv_names: Sequence[str]) -> None:
    existing = [data_dir / name for name in csv_names if (data_dir / name).exists()]
    extra_csvs = [path.name for path in data_dir.glob("*.csv") if path.name not in csv_names]
    if extra_csvs:
        raise DatasetValidationError(f"unexpected CSV dataset files: {sorted(extra_csvs)}")
    if not existing:
        return

    manifest_path = data_dir / "manifest.json"
    if not manifest_path.exists():
        raise DatasetValidationError("existing dataset files found but data/manifest.json is missing; refusing to overwrite")
    try:
        with manifest_path.open("r", encoding="utf-8") as handle:
            manifest = _require_manifest_object(json.load(handle))
    except json.JSONDecodeError as exc:
        raise DatasetValidationError("existing data/manifest.json is invalid JSON") from exc

    datasets_section = manifest.get("datasets")
    if not isinstance(datasets_section, dict):
        raise DatasetValidationError("existing data/manifest.json datasets section is missing")
    for path in existing:
        entry = datasets_section.get(path.name)
        if not isinstance(entry, dict):
            raise DatasetValidationError(f"existing file has no manifest entry: {path.name}")
        if entry.get("sha256") != sha256_file(path):
            raise DatasetValidationError(f"existing file checksum mismatch: refusing to overwrite {path.name}")

    validate_manifest(data_dir)


def read_csv_rows(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    try:
        with path.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None:
                raise DatasetValidationError(f"CSV header is missing: {path.name}")
            return list(reader.fieldnames), list(reader)
    except csv.Error as exc:
        raise DatasetValidationError(f"invalid CSV format: {path.name}") from exc


def validate_csv_semantics(
    name: str,
    rows: Sequence[Mapping[str, str]],
    baseline_rows: Sequence[Mapping[str, object]] | None = None,
) -> None:
    if name == "clients.csv":
        client_rows: list[dict[str, object]] = []
        for row in rows:
            client_rows.append({
                "run_id": row["run_id"],
                "client_id": row["client_id"],
                "risk_category": row["risk_category"],
                "objective": row["objective"],
                "horizon_years": int(row["horizon_years"]),
                "initial_capital": int(row["initial_capital"]),
                "risk_profile_id": row["risk_profile_id"],
                "available_assets": row["available_assets"],
            })
        validate_clients(client_rows)
        return

    if name in ("baseline_market.csv", "warmup_market.csv"):
        market_rows: list[dict[str, object]] = []
        expected_months = range(1, 25) if name == "baseline_market.csv" else range(-36, 0)
        for row in rows:
            market_rows.append({
                "month": int(row["month"]),
                "asset_id": row["asset_id"],
                "price": float(row["price"]),
                "simple_return": float(row["simple_return"]),
                "log_return": float(row["log_return"]),
            })
        validate_market_rows(market_rows, list(expected_months))
        if name == "warmup_market.csv" and len(market_rows) != 144:
            raise DatasetValidationError("warmup_market.csv must contain exactly 144 records")
        return

    stress_scenario = {
        "stress_equity_crash.csv": "equity_crash",
        "stress_inflation.csv": "inflation",
        "stress_broad_downturn.csv": "broad_downturn",
    }[name]
    stress_rows: list[dict[str, object]] = []
    for row in rows:
        stress_rows.append({
            "month": int(row["month"]),
            "asset_id": row["asset_id"],
            "baseline_log_return": float(row["baseline_log_return"]),
            "shock": float(row["shock"]),
            "adjusted_log_return": float(row["adjusted_log_return"]),
            "adjusted_simple_return": float(row["adjusted_simple_return"]),
            "baseline_price": float(row["baseline_price"]),
            "adjusted_price": float(row["adjusted_price"]),
        })
    validate_stress_rows(stress_rows, baseline_rows=baseline_rows, scenario_key=stress_scenario)


def generate_all(data_dir: str | Path, run_id: str = "run-2026-12-05-v1") -> dict[str, object]:
    data_path = Path(data_dir)
    data_path.mkdir(parents=True, exist_ok=True)
    csv_names = [
        "clients.csv", "baseline_market.csv", "warmup_market.csv",
        "stress_equity_crash.csv", "stress_inflation.csv", "stress_broad_downturn.csv",
    ]
    _validate_existing_outputs(data_path, csv_names)

    cholesky(CORRELATION)
    clients = generate_clients(run_id)
    warmup = generate_market(range(-36, 0), WARMUP_STREAM_ID)
    baseline = generate_market(range(1, 25), BASELINE_STREAM_ID)

    stress_rows = {key: generate_stress(baseline, key) for key in SHOCKS}

    write_csv(data_path / "clients.csv", CLIENT_COLUMNS, clients)
    write_csv(data_path / "baseline_market.csv", MARKET_COLUMNS, baseline)
    write_csv(data_path / "warmup_market.csv", MARKET_COLUMNS, warmup)
    for key, filename in STRESS_FILES.items():
        write_csv(data_path / filename, STRESS_COLUMNS, stress_rows[key])

    datasets: dict[str, object] = {}
    for name in csv_names:
        path = data_path / name
        with path.open("r", encoding="utf-8") as handle:
            row_count = sum(1 for _ in handle) - 1
        datasets[name] = {
            "schema_version": "1.0",
            "sha256": sha256_file(path),
            "row_count": row_count,
        }

    manifest = {
        "manifest_version": "1.0",
        "run_id": run_id,
        "master_seed": MASTER_SEED,
        "stream_identifiers": {
            "baseline": BASELINE_STREAM_ID,
            "warmup": WARMUP_STREAM_ID,
            "stress": "none; stress paths reuse baseline observations",
        },
        "seed_derivation": SEED_DERIVATION_METADATA,
        "python_version": sys.version,
        "generation_parameters": {
            "annual_returns": dict(zip(ASSETS, ANNUAL_RETURNS)),
            "annual_volatilities": dict(zip(ASSETS, ANNUAL_VOLATILITIES)),
            "correlation_matrix": CORRELATION,
            "warmup_months": [-36, -1],
            "simulation_months": [1, 24],
            "starting_price": 100.0,
            "stress_shocks": {key: dict(zip(ASSETS, shocks)) for key, (_, shocks) in SHOCKS.items()},
        },
        "schemas": {
            "clients.csv": list(CLIENT_COLUMNS),
            "baseline_market.csv": list(MARKET_COLUMNS),
            "warmup_market.csv": list(MARKET_COLUMNS),
            **{filename: list(STRESS_COLUMNS) for filename in STRESS_FILES.values()},
        },
        "datasets": datasets,
    }

    manifest_path = data_path / "manifest.json"
    temp_manifest = manifest_path.with_name(manifest_path.name + ".tmp")
    with temp_manifest.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(manifest, handle, indent=2, sort_keys=True)
        handle.write("\n")
    temp_manifest.replace(manifest_path)

    validate_manifest(data_path)
    return manifest


def _require_manifest_object(manifest: object) -> dict[str, object]:
    if not isinstance(manifest, dict):
        raise DatasetValidationError("data/manifest.json must contain a JSON object")
    return manifest


def validate_manifest_provenance(manifest: Mapping[str, object]) -> None:
    if manifest.get("master_seed") != MASTER_SEED:
        raise DatasetValidationError("manifest master seed mismatch")

    stream_identifiers = manifest.get("stream_identifiers")
    if not isinstance(stream_identifiers, dict):
        raise DatasetValidationError("manifest stream identifiers are missing")
    if stream_identifiers != {
        "baseline": BASELINE_STREAM_ID,
        "warmup": WARMUP_STREAM_ID,
        "stress": "none; stress paths reuse baseline observations",
    }:
        raise DatasetValidationError("manifest stream identifiers mismatch")
    if manifest.get("seed_derivation") != SEED_DERIVATION_METADATA:
        raise DatasetValidationError("manifest seed derivation metadata mismatch")

    parameters = manifest.get("generation_parameters")
    if not isinstance(parameters, dict):
        raise DatasetValidationError("manifest generation parameters are missing")

    annual_returns = parameters.get("annual_returns")
    annual_volatilities = parameters.get("annual_volatilities")
    if annual_returns != dict(zip(ASSETS, ANNUAL_RETURNS)):
        raise DatasetValidationError("manifest annual return assumptions mismatch")
    if annual_volatilities != dict(zip(ASSETS, ANNUAL_VOLATILITIES)):
        raise DatasetValidationError("manifest annual volatility assumptions mismatch")

    correlation = parameters.get("correlation_matrix")
    if not isinstance(correlation, list):
        raise DatasetValidationError("manifest correlation matrix must be a list")
    try:
        validate_correlation([[float(value) for value in row] for row in correlation])
    except (TypeError, ValueError) as exc:
        raise DatasetValidationError("manifest correlation matrix is invalid") from exc
    if [[float(value) for value in row] for row in correlation] != [list(row) for row in CORRELATION]:
        raise DatasetValidationError("manifest correlation matrix mismatch")

    if parameters.get("warmup_months") != [-36, -1]:
        raise DatasetValidationError("manifest warm-up month range mismatch")
    if parameters.get("simulation_months") != [1, 24]:
        raise DatasetValidationError("manifest simulation month range mismatch")
    if parameters.get("starting_price") != 100.0:
        raise DatasetValidationError("manifest starting price mismatch")

    stress_shocks = parameters.get("stress_shocks")
    expected_stress = {
        key: dict(zip(ASSETS, shocks))
        for key, (_, shocks) in SHOCKS.items()
    }
    if stress_shocks != expected_stress:
        raise DatasetValidationError("manifest stress shock assumptions mismatch")

    schemas = manifest.get("schemas")
    if not isinstance(schemas, dict):
        raise DatasetValidationError("manifest schemas section is missing")
    if set(schemas) != set(APPROVED_SCHEMAS):
        raise DatasetValidationError("manifest schema filenames mismatch")
    for name, approved_schema in APPROVED_SCHEMAS.items():
        if schemas.get(name) != list(approved_schema):
            raise DatasetValidationError(f"manifest schema mismatch: {name}")


def validate_manifest(data_dir: str | Path) -> dict[str, object]:
    data_path = Path(data_dir)
    manifest_path = data_path / "manifest.json"
    if not manifest_path.exists():
        raise DatasetValidationError("data/manifest.json is missing")
    try:
        with manifest_path.open("r", encoding="utf-8") as handle:
            manifest = _require_manifest_object(json.load(handle))
    except json.JSONDecodeError as exc:
        raise DatasetValidationError("data/manifest.json is invalid JSON") from exc

    validate_manifest_provenance(manifest)

    datasets = manifest.get("datasets")
    schemas = manifest.get("schemas")
    if not isinstance(datasets, dict):
        raise DatasetValidationError("manifest datasets section is missing")
    if not isinstance(schemas, dict):
        raise DatasetValidationError("manifest schemas section is missing")

    actual_csv_names = {path.name for path in data_path.glob("*.csv")}
    expected_names = set(APPROVED_DATASET_NAMES)
    if set(datasets) != expected_names:
        raise DatasetValidationError(
            f"manifest dataset filenames mismatch: {sorted(expected_names)}, found {sorted(datasets)}"
        )
    if actual_csv_names != expected_names:
        raise DatasetValidationError(
            f"disk dataset filenames mismatch: expected {sorted(expected_names)}, found {sorted(actual_csv_names)}"
        )

    for name in APPROVED_DATASET_NAMES:
        path = data_path / name
        entry = datasets[name]
        if not isinstance(entry, dict):
            raise DatasetValidationError(f"manifest entry must be an object: {name}")
        if entry.get("sha256") != sha256_file(path):
            raise DatasetValidationError(f"manifest checksum mismatch: {name}")

        headers, rows = read_csv_rows(path)
        expected_headers = schemas.get(name)
        approved_headers = APPROVED_SCHEMAS[name]
        if not isinstance(expected_headers, list):
            raise DatasetValidationError(f"manifest schema missing: {name}")
        if expected_headers != list(approved_headers):
            raise DatasetValidationError(f"manifest schema mismatch: {name}")
        if headers != list(approved_headers):
            raise DatasetValidationError(f"CSV header mismatch: {name}")

        actual_row_count = len(rows)
        if entry.get("row_count") != actual_row_count:
            raise DatasetValidationError(
                f"manifest row count mismatch: {name} has {actual_row_count}, manifest says {entry.get('row_count')}"
            )

        baseline_rows = None
        if name in STRESS_FILES.values():
            baseline_headers, baseline_csv_rows = read_csv_rows(data_path / "baseline_market.csv")
            if baseline_headers != list(MARKET_COLUMNS):
                raise DatasetValidationError("CSV header mismatch: baseline_market.csv")
            baseline_rows = [
                {
                    "month": int(row["month"]),
                    "asset_id": row["asset_id"],
                    "price": float(row["price"]),
                    "simple_return": float(row["simple_return"]),
                    "log_return": float(row["log_return"]),
                }
                for row in baseline_csv_rows
            ]
            validate_market_rows(baseline_rows, list(range(1, 25)))

        try:
            validate_csv_semantics(name, rows, baseline_rows=baseline_rows)
        except DatasetValidationError:
            raise
        except (KeyError, ValueError, TypeError) as exc:
            raise DatasetValidationError(f"invalid semantic CSV data: {name}") from exc

    return manifest
