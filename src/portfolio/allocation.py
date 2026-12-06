"""Deterministic four-asset allocation optimization.

The implementation uses small active-set enumerations and standard-library
Gaussian elimination.  It deliberately avoids external numerical dependencies.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Mapping, Sequence

from .models import (
    ASSET_ORDER,
    AllocationConstraints,
    AllocationReasonCode,
    AllocationResult,
    AllocationStatus,
    AssetId,
    NumericalDiagnostics,
)
from .risk import (
    calculate_forecast_volatility,
    calculate_portfolio_variance,
    validate_covariance,
)

LINEAR_FEASIBILITY_TOLERANCE = 1e-8
WEIGHT_SUM_TOLERANCE = 1e-8
PIVOT_RELATIVE_TOLERANCE = 1e-12
SOLVER_RESIDUAL_TOLERANCE = 1e-8
RISK_COMPARISON_RELATIVE_TOLERANCE = 1e-10
RISK_COMPARISON_ABSOLUTE_TOLERANCE = 1e-12
BISECTION_MAX_ITERATIONS = 100


class _NumericalRankError(Exception):
    pass


class _KKTResidualError(Exception):
    pass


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


def _pivot_tolerance(matrix: Sequence[Sequence[float]]) -> float:
    scale = 0.0
    for row in matrix:
        for value in row:
            scale = max(scale, abs(value))
    if scale == 0.0:
        return 0.0
    return PIVOT_RELATIVE_TOLERANCE * scale


def _gaussian_elimination(
    matrix: Sequence[Sequence[float]],
    right_hand_side: Sequence[float],
) -> tuple[list[float] | None, float, int]:
    """Solve a square system with partial pivoting.

    Returns ``(solution, residual, rank)``.  A rank-deficient system returns
    ``solution=None``; callers decide whether to use a deterministic
    rank-deficient solver or report a numerical ambiguity.
    """
    n = len(matrix)
    if n != len(right_hand_side) or any(len(row) != n for row in matrix):
        raise ValueError("linear system must be square")

    augmented = [
        [float(matrix[row][column]) for column in range(n)]
        + [float(right_hand_side[row])]
        for row in range(n)
    ]
    tolerance = _pivot_tolerance(matrix)
    rank = 0

    for column in range(n):
        pivot_row = max(range(column, n), key=lambda row: abs(augmented[row][column]))
        pivot = abs(augmented[pivot_row][column])
        if pivot <= tolerance:
            continue

        if pivot_row != column:
            augmented[column], augmented[pivot_row] = augmented[pivot_row], augmented[column]

        rank += 1
        pivot_value = augmented[column][column]
        if not math.isfinite(pivot_value) or pivot_value == 0.0:
            return None, math.inf, rank - 1

        for row in range(column + 1, n):
            factor = augmented[row][column] / pivot_value
            if not math.isfinite(factor):
                return None, math.inf, rank - 1
            augmented[row][column] = 0.0
            for k in range(column + 1, n + 1):
                augmented[row][k] -= factor * augmented[column][k]

    if rank != n:
        return None, 0.0, rank

    solution = [0.0] * n
    for row in range(n - 1, -1, -1):
        known = math.fsum(
            augmented[row][column] * solution[column]
            for column in range(row + 1, n)
        )
        diagonal = augmented[row][row]
        solution[row] = (augmented[row][n] - known) / diagonal
        if not math.isfinite(solution[row]):
            return None, math.inf, rank

    residual = max(
        abs(math.fsum(matrix[row][column] * solution[column] for column in range(n))
            - right_hand_side[row])
        for row in range(n)
    )
    return solution, residual, rank


_partial_pivot_gaussian_elimination = _gaussian_elimination
_solve_linear_system = _gaussian_elimination


def _solve_full_system(matrix: Sequence[Sequence[float]], rhs: Sequence[float]) -> tuple[list[float], float, int]:
    solution, residual, rank = _gaussian_elimination(matrix, rhs)
    n = len(matrix)
    if rank != n or solution is None:
        raise _NumericalRankError("linear system is rank deficient")

    rhs_scale = max(1.0, *(abs(value) for value in rhs))
    if not math.isfinite(residual) or residual > SOLVER_RESIDUAL_TOLERANCE * rhs_scale:
        raise _KKTResidualError("linear-system residual exceeded tolerance")
    return solution, residual, rank


def _solve_rank_deficient_system(
    matrix: Sequence[Sequence[float]],
    rhs: Sequence[float],
    free_indices: Sequence[int] | None = None,
    lower: Sequence[float] | None = None,
    upper: Sequence[float] | None = None,
) -> tuple[list[float] | None, float, int]:
    """Solve a consistent rank-deficient KKT system and choose a bounded member."""
    n = len(matrix)
    augmented = [
        [float(matrix[row][column]) for column in range(n)] + [float(rhs[row])]
        for row in range(n)
    ]
    tolerance = _pivot_tolerance(matrix)
    pivot_row = 0
    pivot_columns: list[int] = []

    for column in range(n):
        pivot = max(range(pivot_row, n), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) <= tolerance:
            continue
        augmented[pivot_row], augmented[pivot] = augmented[pivot], augmented[pivot_row]
        divisor = augmented[pivot_row][column]
        if divisor == 0.0:
            continue
        for k in range(column, n + 1):
            augmented[pivot_row][k] /= divisor
        for row in range(n):
            if row == pivot_row:
                continue
            factor = augmented[row][column]
            if factor == 0.0:
                continue
            for k in range(column, n + 1):
                augmented[row][k] -= factor * augmented[pivot_row][k]
        pivot_columns.append(column)
        pivot_row += 1
        if pivot_row == n:
            break

    rank = len(pivot_columns)
    free_columns = tuple(column for column in range(n) if column not in pivot_columns)

    for row in range(rank, n):
        coefficient = max((abs(augmented[row][column]) for column in range(n)), default=0.0)
        residual_rhs = abs(augmented[row][n])
        if coefficient <= tolerance and residual_rhs > SOLVER_RESIDUAL_TOLERANCE:
            return None, residual_rhs, rank

    particular = [0.0] * n
    for row, column in enumerate(pivot_columns):
        particular[column] = augmented[row][n]

    directions: list[list[float]] = []
    for free_column in free_columns:
        direction = [0.0] * n
        direction[free_column] = 1.0
        for row, pivot_column in enumerate(pivot_columns):
            direction[pivot_column] = -augmented[row][free_column]
        directions.append(direction)

    solution_candidates: list[tuple[float, ...]] = [tuple(particular)]

    if free_indices is not None and lower is not None and upper is not None and directions:
        coefficient_values = (-2.0, -1.0, -0.5, 0.0, 0.5, 1.0, 2.0)
        for coefficients in itertools.product(coefficient_values, repeat=len(directions)):
            candidate = list(particular)
            for coefficient, direction in zip(coefficients, directions):
                for index in range(n):
                    candidate[index] += coefficient * direction[index]
            if all(math.isfinite(value) for value in candidate):
                solution_candidates.append(tuple(candidate))

    residual = math.inf
    chosen: tuple[float, ...] | None = None
    for candidate in solution_candidates:
        if free_indices is not None and lower is not None and upper is not None:
            infeasible = False
            for position, asset_index in enumerate(free_indices):
                if position >= n:
                    infeasible = True
                    break
                if candidate[position] < lower[asset_index] - LINEAR_FEASIBILITY_TOLERANCE or candidate[position] > upper[asset_index] + LINEAR_FEASIBILITY_TOLERANCE:
                    infeasible = True
                    break
            if infeasible:
                continue

        candidate_residual = max(
            abs(math.fsum(matrix[row][column] * candidate[column] for column in range(n)) - rhs[row])
            for row in range(n)
        )
        if not math.isfinite(candidate_residual) or candidate_residual > SOLVER_RESIDUAL_TOLERANCE:
            continue
        if chosen is None or tuple(round(value, 15) for value in candidate) < tuple(round(value, 15) for value in chosen):
            chosen = candidate
            residual = candidate_residual

    if chosen is None:
        return None, residual, rank
    return list(chosen), residual, rank


def _validate_target(target_weights: object) -> tuple[float, ...]:
    if isinstance(target_weights, Mapping):
        if set(target_weights) != set(ASSET_ORDER):
            raise ValueError("target_weights must contain exactly the four approved assets")
        values = tuple(_finite_number(target_weights[asset], f"target_weights[{asset.value}]") for asset in ASSET_ORDER)
    else:
        if isinstance(target_weights, (str, bytes)):
            raise ValueError("target_weights must be a sequence or mapping")
        try:
            values = tuple(_finite_number(value, f"target_weights[{index}]") for index, value in enumerate(target_weights))
        except TypeError as exc:
            raise ValueError("target_weights must be a sequence or mapping") from exc

    if len(values) != 4:
        raise ValueError("target_weights must contain exactly four values")
    if any(value < 0.0 or value > 1.0 for value in values):
        raise ValueError("target weights must be between 0 and 1")
    if abs(math.fsum(values) - 1.0) > WEIGHT_SUM_TOLERANCE:
        raise ValueError("target weights must sum to 1.0")
    return values


def _effective_constraints(constraints: AllocationConstraints) -> tuple[float, float, float, float]:
    equity_cap = min(
        constraints.maximum_equity,
        constraints.objective_maximum_equity,
        constraints.horizon_maximum_equity,
    )
    cash_min = max(constraints.minimum_cash, constraints.objective_minimum_cash)
    return equity_cap, cash_min, constraints.minimum_bonds, constraints.forecast_annual_volatility_ceiling


def _portfolio_variance(weights: Sequence[float], covariance: Sequence[Sequence[float]]) -> float:
    terms = (
        weights[i] * covariance[i][j] * weights[j]
        for i in range(4)
        for j in range(4)
    )
    try:
        variance = math.fsum(terms)
    except (OverflowError, ValueError) as exc:
        raise ValueError("portfolio variance overflow") from exc
    if not math.isfinite(variance):
        raise ValueError("portfolio variance must be finite")
    if variance < -RISK_COMPARISON_ABSOLUTE_TOLERANCE:
        raise ValueError("portfolio variance must be nonnegative")
    return 0.0 if variance < 0.0 else variance


def _objective_value(
    weights: Sequence[float],
    target: Sequence[float] | None,
    covariance: Sequence[Sequence[float]],
    lambda_value: float,
) -> float:
    if target is None:
        variance = _portfolio_variance(weights, covariance)
        value = 0.5 * variance
    else:
        deviation = math.fsum((weights[i] - target[i]) ** 2 for i in range(4))
        variance = _portfolio_variance(weights, covariance)
        value = 0.5 * deviation + (lambda_value / 2.0) * variance
    if not math.isfinite(value):
        raise ValueError("objective value overflow")
    return value


def _weight_key(weights: Sequence[float]) -> tuple[float, ...]:
    return tuple(round(value, 15) for value in weights)


def _candidate_better(candidate: tuple, existing: tuple | None) -> bool:
    if existing is None:
        return True
    objective_difference = candidate[1] - existing[1]
    if abs(objective_difference) <= 1e-12:
        return _weight_key(candidate[0]) < _weight_key(existing[0])
    return objective_difference < 0.0


def _enumerate_quadratic_candidates(
    hessian: Sequence[Sequence[float]],
    target: Sequence[float] | None,
    equity_cap: float,
    cash_min: float,
    bonds_min: float,
    lambda_value: float,
    allow_rank_deficient: bool,
    covariance_matrix: Sequence[Sequence[float]] | None = None,
) -> list[tuple[tuple[float, ...], float, float, int, float]]:
    """Return (weights, objective, residual, rank, pivot_tolerance)."""
    candidates: list[tuple[tuple[float, ...], float, float, int, float]] = []

    lower = (0.0, bonds_min, 0.0, cash_min)
    upper = (equity_cap, 1.0, 1.0, 1.0)

    covariance = covariance_matrix if covariance_matrix is not None else hessian
    for states in itertools.product((-1, 0, 1), repeat=4):
        fixed = [None] * 4
        free: list[int] = []
        for index, state in enumerate(states):
            if state == -1:
                fixed[index] = lower[index]
            elif state == 1:
                fixed[index] = upper[index]
            else:
                free.append(index)

        weights = [0.0] * 4
        for index, value in enumerate(fixed):
            if value is not None:
                weights[index] = value

        residual = 0.0
        rank = 0
        if free:
            size = len(free) + 1
            kkt = [[0.0] * size for _ in range(size)]
            rhs = [0.0] * size

            for row_position, row_index in enumerate(free):
                fixed_contribution = math.fsum(
                    hessian[row_index][fixed_index] * fixed_value
                    for fixed_index, fixed_value in enumerate(fixed)
                    if fixed_value is not None
                )

                for column_position, column_index in enumerate(free):
                    kkt[row_position][column_position] = hessian[row_index][column_index]
                kkt[row_position][-1] = 1.0

                if target is None:
                    rhs[row_position] = -fixed_contribution
                else:
                    rhs[row_position] = target[row_index] - fixed_contribution

            kkt[-1][:len(free)] = [1.0] * len(free)
            kkt[-1][-1] = 0.0

            fixed_sum = math.fsum(value for value in fixed if value is not None)
            rhs[-1] = 1.0 - fixed_sum

            try:
                if allow_rank_deficient:
                    solution, residual, rank = _solve_rank_deficient_system(
                        kkt,
                        rhs,
                        tuple(free),
                        lower,
                        upper,
                    )
                    if solution is None:
                        continue
                else:
                    solution, residual, rank = _solve_full_system(kkt, rhs)
            except (_NumericalRankError, _KKTResidualError, OverflowError, ValueError):
                continue

            for position, index in enumerate(free):
                weights[index] = solution[position]
        else:
            rank = 1

        if abs(math.fsum(weights) - 1.0) > WEIGHT_SUM_TOLERANCE:
            continue
        if any(weights[index] < lower[index] - LINEAR_FEASIBILITY_TOLERANCE or weights[index] > upper[index] + LINEAR_FEASIBILITY_TOLERANCE for index in range(4)):
            continue

        weights_tuple = tuple(max(0.0, value) if abs(value) <= LINEAR_FEASIBILITY_TOLERANCE else value for value in weights)
        if abs(math.fsum(weights_tuple) - 1.0) > WEIGHT_SUM_TOLERANCE:
            continue
        if any(weights_tuple[index] < lower[index] - LINEAR_FEASIBILITY_TOLERANCE or weights_tuple[index] > upper[index] + LINEAR_FEASIBILITY_TOLERANCE for index in range(4)):
            continue

        try:
            objective = _objective_value(weights_tuple, target, covariance, lambda_value)
        except (OverflowError, ValueError):
            continue
        if not math.isfinite(objective):
            continue
        candidates.append((weights_tuple, objective, residual, rank, _pivot_tolerance(kkt) if free else PIVOT_RELATIVE_TOLERANCE))

    return candidates


def _choose_candidate(
    candidates: list[tuple[tuple[float, ...], float, float, int, float]],
) -> tuple[tuple[float, ...], float, float, int, float] | None:
    chosen: tuple[tuple[float, ...], float, float, int, float] | None = None
    for candidate in candidates:
        if _candidate_better(candidate, chosen):
            chosen = candidate
    return chosen


def _failed_result(
    status: AllocationStatus,
    reason: AllocationReasonCode,
    message: str,
    diagnostics: NumericalDiagnostics | None = None,
) -> AllocationResult:
    return AllocationResult(status, reason, message, numerical_diagnostics=diagnostics)


def optimize_allocation(
    target_weights: object,
    covariance: object,
    constraints: AllocationConstraints,
) -> AllocationResult:
    """Optimize a deterministic four-asset allocation under linear and risk limits."""
    if not isinstance(constraints, AllocationConstraints):
        return _failed_result(
            AllocationStatus.SOLVER_FAILURE,
            AllocationReasonCode.INVALID_INPUT,
            "constraints must be an AllocationConstraints instance.",
        )

    try:
        target = _validate_target(target_weights)
    except (TypeError, ValueError) as exc:
        return _failed_result(
            AllocationStatus.SOLVER_FAILURE,
            AllocationReasonCode.INVALID_INPUT,
            f"Invalid target weights: {exc}",
        )

    try:
        covariance_matrix = validate_covariance(covariance)
        if len(covariance_matrix) != 4:
            return _failed_result(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.PSD_VALIDATION_FAILED,
                "Covariance must be a 4-by-4 matrix.",
                NumericalDiagnostics(risk_limit=_effective_constraints(constraints)[3] ** 2),
            )
    except ValueError as exc:
        message = str(exc)
        if "positive semidefinite" in message or "diagonal entries" in message:
            reason = AllocationReasonCode.COVARIANCE_INDEFINITE
        elif "finite" in message:
            reason = AllocationReasonCode.COVARIANCE_NOT_FINITE
        else:
            reason = AllocationReasonCode.PSD_VALIDATION_FAILED
        return _failed_result(
            AllocationStatus.SOLVER_FAILURE,
            reason,
            f"Covariance validation failed: {message}",
            NumericalDiagnostics(risk_limit=_effective_constraints(constraints)[3] ** 2),
        )

    equity_cap, cash_min, bonds_min, risk_ceiling = _effective_constraints(constraints)
    risk_limit = risk_ceiling ** 2

    identity = tuple(tuple(1.0 if i == j else 0.0 for j in range(4)) for i in range(4))
    target_candidates = _enumerate_quadratic_candidates(
        identity,
        target,
        equity_cap,
        cash_min,
        bonds_min,
        0.0,
        False,
        covariance_matrix,
    )
    target_candidate = _choose_candidate(target_candidates)

    if target_candidate is None:
        return _failed_result(
            AllocationStatus.INFEASIBLE_LINEAR,
            AllocationReasonCode.LINEAR_CONSTRAINT_INFEASIBLE,
            "No allocation satisfies the effective linear constraints.",
            NumericalDiagnostics(risk_limit=risk_limit),
        )

    zero_covariance = all(value == 0.0 for row in covariance_matrix for value in row)
    if zero_covariance:
        minimum_candidate = target_candidate
    else:
        minimum_candidates = _enumerate_quadratic_candidates(
            covariance_matrix,
            None,
            equity_cap,
            cash_min,
            bonds_min,
            0.0,
            True,
            covariance_matrix,
        )
        minimum_candidate = _choose_candidate(minimum_candidates)
        if minimum_candidate is None:
            return _failed_result(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.NO_VALID_ACTIVE_SET,
                "No valid minimum-variance active set was found.",
                NumericalDiagnostics(risk_limit=risk_limit),
            )

    try:
        minimum_variance = calculate_portfolio_variance(minimum_candidate[0], covariance_matrix)
    except (TypeError, ValueError) as exc:
        return _failed_result(
            AllocationStatus.SOLVER_FAILURE,
            AllocationReasonCode.PSD_VALIDATION_FAILED,
            f"Minimum-variance result could not be revalidated: {exc}",
            NumericalDiagnostics(risk_limit=risk_limit),
        )

    risk_comparison_tolerance = max(
        RISK_COMPARISON_ABSOLUTE_TOLERANCE,
        RISK_COMPARISON_RELATIVE_TOLERANCE * abs(risk_limit),
    )
    if minimum_variance > risk_limit + risk_comparison_tolerance:
        return _failed_result(
            AllocationStatus.INFEASIBLE_RISK,
            AllocationReasonCode.MINIMUM_RISK_EXCEEDS_CEILING,
            "The minimum achievable forecast variance exceeds the approved risk ceiling.",
            NumericalDiagnostics(
                min_variance=minimum_variance,
                risk_limit=risk_limit,
                residual=minimum_candidate[2],
                rank=minimum_candidate[3],
                pivot_tolerance=minimum_candidate[4],
            ),
        )

    exact_boundary = (
        minimum_variance >= risk_limit - risk_comparison_tolerance
        and minimum_variance <= risk_limit + risk_comparison_tolerance
    )
    if exact_boundary:
        boundary_candidate = _solve_exact_minimum_risk_boundary(
            target,
            covariance_matrix,
            minimum_variance,
            equity_cap,
            cash_min,
            bonds_min,
        )
        if boundary_candidate is None:
            return _failed_result(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.NO_VALID_ACTIVE_SET,
                "No verified allocation could be found in the minimum-variance solution set.",
                NumericalDiagnostics(
                    min_variance=minimum_variance,
                    risk_limit=risk_limit,
                ),
            )

        boundary_variance = calculate_portfolio_variance(boundary_candidate[0], covariance_matrix)
        boundary_risk = calculate_forecast_volatility(boundary_candidate[0], covariance_matrix)
        if boundary_risk > risk_ceiling:
            return _failed_result(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.BISECTION_NOT_CONVERGED,
                "Exact-boundary allocation exceeded the actual forecast risk ceiling.",
                NumericalDiagnostics(
                    min_variance=minimum_variance,
                    achieved_variance=boundary_variance,
                    risk_limit=risk_limit,
                    residual=boundary_candidate[2],
                    rank=boundary_candidate[3],
                    pivot_tolerance=boundary_candidate[4],
                ),
            )

        weights = {ASSET_ORDER[i]: boundary_candidate[0][i] for i in range(4)}
        objective = _objective_value(boundary_candidate[0], target, covariance_matrix, 0.0)
        return AllocationResult(
            AllocationStatus.FEASIBLE,
            AllocationReasonCode.NONE,
            "Allocation achieves the exact minimum-risk boundary and satisfies all constraints.",
            weights,
            NumericalDiagnostics(
                min_variance=minimum_variance,
                achieved_variance=boundary_variance,
                risk_limit=risk_limit,
                residual=boundary_candidate[2],
                rank=boundary_candidate[3],
                pivot_tolerance=boundary_candidate[4],
                lambda_value=0.0,
                bisection_iterations=0,
                objective_value=objective,
            ),
        )

    try:
        target_variance = calculate_portfolio_variance(target_candidate[0], covariance_matrix)
    except (TypeError, ValueError) as exc:
        return _failed_result(
            AllocationStatus.SOLVER_FAILURE,
            AllocationReasonCode.PSD_VALIDATION_FAILED,
            f"Target-deviation candidate could not be revalidated: {exc}",
            NumericalDiagnostics(min_variance=minimum_variance, risk_limit=risk_limit),
        )

    if target_variance <= risk_limit + risk_comparison_tolerance:
        weights = {ASSET_ORDER[i]: target_candidate[0][i] for i in range(4)}
        try:
            forecast_risk = calculate_forecast_volatility(target_candidate[0], covariance_matrix)
            objective = _objective_value(target_candidate[0], target, covariance_matrix, 0.0)
        except (TypeError, ValueError) as exc:
            return _failed_result(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.PSD_VALIDATION_FAILED,
                f"Final allocation revalidation failed: {exc}",
                NumericalDiagnostics(min_variance=minimum_variance, achieved_variance=target_variance, risk_limit=risk_limit),
            )
        if forecast_risk > risk_ceiling:
            return _failed_result(
                AllocationStatus.INFEASIBLE_RISK,
                AllocationReasonCode.MINIMUM_RISK_EXCEEDS_CEILING,
                "Final target-deviation allocation exceeds the forecast risk ceiling.",
                NumericalDiagnostics(min_variance=minimum_variance, achieved_variance=target_variance, risk_limit=risk_limit),
            )
        return AllocationResult(
            AllocationStatus.FEASIBLE,
            AllocationReasonCode.NONE,
            "Allocation satisfies all approved linear and forecast-risk constraints.",
            weights,
            NumericalDiagnostics(
                min_variance=minimum_variance,
                achieved_variance=target_variance,
                risk_limit=risk_limit,
                residual=target_candidate[2],
                rank=target_candidate[3],
                pivot_tolerance=target_candidate[4],
                lambda_value=0.0,
                bisection_iterations=0,
                objective_value=objective,
            ),
        )

    upper_lambda = 1.0
    upper_candidate = None
    upper_variance = math.inf
    bracket_iterations = 0

    for _ in range(64):
        hessian = tuple(
            tuple(identity[i][j] + upper_lambda * covariance_matrix[i][j] for j in range(4))
            for i in range(4)
        )
        if any(not math.isfinite(value) for row in hessian for value in row):
            return _failed_result(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.LAMBDA_BRACKETING_FAILED,
                "Lambda bracketing produced non-finite quadratic coefficients.",
                NumericalDiagnostics(min_variance=minimum_variance, risk_limit=risk_limit),
            )

        candidates = _enumerate_quadratic_candidates(
            hessian,
            target,
            equity_cap,
            cash_min,
            bonds_min,
            upper_lambda,
            False,
            covariance_matrix,
        )
        candidate = _choose_candidate(candidates)
        bracket_iterations += 1
        if candidate is None:
            return _failed_result(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.NO_VALID_ACTIVE_SET,
                "No valid active set exists while bracketing lambda.",
                NumericalDiagnostics(min_variance=minimum_variance, risk_limit=risk_limit),
            )
        try:
            variance = calculate_portfolio_variance(candidate[0], covariance_matrix)
        except (TypeError, ValueError) as exc:
            return _failed_result(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.PSD_VALIDATION_FAILED,
                f"Bracket candidate revalidation failed: {exc}",
                NumericalDiagnostics(min_variance=minimum_variance, risk_limit=risk_limit),
            )
        upper_candidate = candidate
        upper_variance = variance
        if variance <= risk_limit + risk_comparison_tolerance:
            break
        if upper_lambda >= 1e12:
            break
        upper_lambda *= 2.0

    if upper_candidate is None or upper_variance > risk_limit + risk_comparison_tolerance:
        return _failed_result(
            AllocationStatus.SOLVER_FAILURE,
            AllocationReasonCode.LAMBDA_BRACKETING_FAILED,
            "Could not bracket a forecast-risk-feasible allocation.",
            NumericalDiagnostics(
                min_variance=minimum_variance,
                achieved_variance=upper_variance if upper_variance != math.inf else None,
                risk_limit=risk_limit,
            ),
        )

    low_lambda = 0.0
    high_lambda = upper_lambda
    best_candidate = upper_candidate
    bisection_iterations = 0
    bisection_converged = False

    for iteration in range(BISECTION_MAX_ITERATIONS):
        bisection_iterations = iteration + 1
        midpoint = (low_lambda + high_lambda) / 2.0
        hessian = tuple(
            tuple(identity[i][j] + midpoint * covariance_matrix[i][j] for j in range(4))
            for i in range(4)
        )
        if any(not math.isfinite(value) for row in hessian for value in row):
            return _failed_result(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.BISECTION_NOT_CONVERGED,
                "Bisection encountered non-finite quadratic coefficients.",
                NumericalDiagnostics(min_variance=minimum_variance, risk_limit=risk_limit),
            )

        candidates = _enumerate_quadratic_candidates(
            hessian,
            target,
            equity_cap,
            cash_min,
            bonds_min,
            midpoint,
            False,
            covariance_matrix,
        )
        candidate = _choose_candidate(candidates)
        if candidate is None:
            return _failed_result(
                AllocationStatus.SOLVER_FAILURE,
                AllocationReasonCode.NO_VALID_ACTIVE_SET,
                "No valid active set exists during lambda bisection.",
                NumericalDiagnostics(min_variance=minimum_variance, risk_limit=risk_limit),
            )
        variance = calculate_portfolio_variance(candidate[0], covariance_matrix)

        if variance <= risk_limit + risk_comparison_tolerance:
            best_candidate = candidate
            high_lambda = midpoint
        else:
            low_lambda = midpoint

        if high_lambda - low_lambda <= 1e-10 * max(1.0, high_lambda):
            bisection_converged = True
            break

    if not bisection_converged:
        return _failed_result(
            AllocationStatus.SOLVER_FAILURE,
            AllocationReasonCode.BISECTION_NOT_CONVERGED,
            "Lambda bisection exhausted the iteration limit before converging.",
            NumericalDiagnostics(
                min_variance=minimum_variance,
                achieved_variance=calculate_portfolio_variance(best_candidate[0], covariance_matrix),
                risk_limit=risk_limit,
                residual=best_candidate[2],
                rank=best_candidate[3],
                pivot_tolerance=best_candidate[4],
                lambda_value=high_lambda,
                bisection_iterations=bisection_iterations,
            ),
        )

    try:
        final_variance = calculate_portfolio_variance(best_candidate[0], covariance_matrix)
        final_risk = calculate_forecast_volatility(best_candidate[0], covariance_matrix)
    except (TypeError, ValueError) as exc:
        return _failed_result(
            AllocationStatus.SOLVER_FAILURE,
            AllocationReasonCode.PSD_VALIDATION_FAILED,
            f"Bisected allocation revalidation failed: {exc}",
            NumericalDiagnostics(min_variance=minimum_variance, risk_limit=risk_limit),
        )

    if final_variance > risk_limit + risk_comparison_tolerance or final_risk > risk_ceiling:
        return _failed_result(
            AllocationStatus.SOLVER_FAILURE,
            AllocationReasonCode.BISECTION_NOT_CONVERGED,
            "Lambda bisection did not retain a verified forecast-risk-feasible allocation.",
            NumericalDiagnostics(
                min_variance=minimum_variance,
                achieved_variance=final_variance,
                risk_limit=risk_limit,
                residual=best_candidate[2],
                rank=best_candidate[3],
                pivot_tolerance=best_candidate[4],
                bisection_iterations=bisection_iterations,
            ),
        )

    weights = {ASSET_ORDER[i]: best_candidate[0][i] for i in range(4)}
    try:
        objective = _objective_value(best_candidate[0], target, covariance_matrix, high_lambda)
    except (TypeError, ValueError) as exc:
        return _failed_result(
            AllocationStatus.SOLVER_FAILURE,
            AllocationReasonCode.PSD_VALIDATION_FAILED,
            f"Final objective calculation failed: {exc}",
            NumericalDiagnostics(min_variance=minimum_variance, achieved_variance=final_variance, risk_limit=risk_limit),
        )

    return AllocationResult(
        AllocationStatus.FEASIBLE,
        AllocationReasonCode.NONE,
        "Allocation satisfies all approved linear and forecast-risk constraints.",
        weights,
        NumericalDiagnostics(
            min_variance=minimum_variance,
            achieved_variance=final_variance,
            risk_limit=risk_limit,
            residual=best_candidate[2],
            rank=best_candidate[3],
            pivot_tolerance=best_candidate[4],
            lambda_value=high_lambda,
            bisection_iterations=bisection_iterations,
            objective_value=objective,
        ),
    )


def _risk_comparison_tolerance(reference_value: float) -> float:
    return max(
        RISK_COMPARISON_ABSOLUTE_TOLERANCE,
        RISK_COMPARISON_RELATIVE_TOLERANCE * abs(reference_value),
    )


def _risk_values_close(left: float, right: float) -> bool:
    return abs(left - right) <= _risk_comparison_tolerance(max(abs(left), abs(right)))


def _solve_rank_deficient_affine_solutions(
    matrix: Sequence[Sequence[float]],
    rhs: Sequence[float],
) -> tuple[list[float] | None, tuple[tuple[float, ...], ...], float, int]:
    """Build an RREF particular solution and null-space directions."""
    n = len(matrix)
    augmented = [
        [float(matrix[row][column]) for column in range(n)] + [float(rhs[row])]
        for row in range(n)
    ]
    tolerance = _pivot_tolerance(matrix)
    pivot_row = 0
    pivot_columns: list[int] = []

    for column in range(n):
        pivot = max(range(pivot_row, n), key=lambda row: abs(augmented[row][column]))
        if abs(augmented[pivot][column]) <= tolerance:
            continue
        augmented[pivot_row], augmented[pivot] = augmented[pivot], augmented[pivot_row]
        divisor = augmented[pivot_row][column]
        if divisor == 0.0:
            continue
        for k in range(column, n + 1):
            augmented[pivot_row][k] /= divisor
        for row in range(n):
            if row == pivot_row:
                continue
            factor = augmented[row][column]
            if factor == 0.0:
                continue
            for k in range(column, n + 1):
                augmented[row][k] -= factor * augmented[pivot_row][k]
        pivot_columns.append(column)
        pivot_row += 1
        if pivot_row == n:
            break

    rank = len(pivot_columns)
    free_columns = tuple(column for column in range(n) if column not in pivot_columns)

    for row in range(rank, n):
        coefficient = max((abs(augmented[row][column]) for column in range(n)), default=0.0)
        residual_rhs = abs(augmented[row][n])
        if coefficient <= tolerance and residual_rhs > SOLVER_RESIDUAL_TOLERANCE:
            return None, (), residual_rhs, rank

    particular = [0.0] * n
    for row, column in enumerate(pivot_columns):
        particular[column] = augmented[row][n]

    directions: list[tuple[float, ...]] = []
    for free_column in free_columns:
        direction = [0.0] * n
        direction[free_column] = 1.0
        for row, pivot_column in enumerate(pivot_columns):
            direction[pivot_column] = -augmented[row][free_column]
        directions.append(tuple(direction))

    residual = max(
        abs(math.fsum(matrix[row][column] * particular[column] for column in range(n)) - rhs[row])
        for row in range(n)
    )
    if not math.isfinite(residual) or residual > SOLVER_RESIDUAL_TOLERANCE:
        return None, (), residual, rank
    return particular, tuple(directions), residual, rank


def _solve_exact_minimum_risk_boundary(
    target: Sequence[float],
    covariance_matrix: Sequence[Sequence[float]],
    minimum_variance: float,
    equity_cap: float,
    cash_min: float,
    bonds_min: float,
) -> tuple[tuple[float, ...], float, float, int, float] | None:
    identity = tuple(
        tuple(1.0 if i == j else 0.0 for j in range(4))
        for i in range(4)
    )

    tolerance = max(
        RISK_COMPARISON_ABSOLUTE_TOLERANCE,
        RISK_COMPARISON_RELATIVE_TOLERANCE * abs(minimum_variance),
    )
    candidates: list[tuple[tuple[float, ...], float, float, int, float]] = []

    identity_candidates = _enumerate_quadratic_candidates(
        identity,
        target,
        equity_cap,
        cash_min,
        bonds_min,
        0.0,
        False,
        covariance_matrix,
    )

    minimum_candidates = _enumerate_quadratic_candidates(
        covariance_matrix,
        None,
        equity_cap,
        cash_min,
        bonds_min,
        0.0,
        True,
        covariance_matrix,
    )

    for candidate in identity_candidates + minimum_candidates:
        weights = candidate[0]
        try:
            variance = calculate_portfolio_variance(weights, covariance_matrix)
        except (TypeError, ValueError, OverflowError):
            continue
        if abs(variance - minimum_variance) <= tolerance:
            candidates.append(candidate)

    if not candidates:
        return None

    chosen = candidates[0]
    chosen_deviation = math.fsum(
        (chosen[0][i] - target[i]) ** 2
        for i in range(4)
    )
    for candidate in candidates[1:]:
        deviation = math.fsum(
            (candidate[0][i] - target[i]) ** 2
            for i in range(4)
        )
        if deviation < chosen_deviation - SOLVER_RESIDUAL_TOLERANCE:
            chosen = candidate
            chosen_deviation = deviation
        elif abs(deviation - chosen_deviation) <= SOLVER_RESIDUAL_TOLERANCE:
            if tuple(round(value, 15) for value in candidate[0]) < tuple(round(value, 15) for value in chosen[0]):
                chosen = candidate
                chosen_deviation = deviation

    return chosen


__all__ = ["optimize_allocation"]
