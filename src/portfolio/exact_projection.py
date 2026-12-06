"""Exact rational projection onto an affine box.

The module exists so affine-box projections are deterministic and use exact
Fractions; it has no floating-point arithmetic in any solve or comparison.
"""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass
from decimal import Decimal
from fractions import Fraction
from typing import Sequence

_LOWER = 0
_FREE = 1
_UPPER = 2


def to_fraction(value: object) -> Fraction:
    """Convert a supported scalar to an exact Fraction, rejecting invalid values.

    Float inputs deliberately use Fraction(value), which preserves the exact
    binary float rather than rounding through a decimal representation.
    """
    if isinstance(value, bool) or value is None:
        raise ValueError("value must be a supported finite scalar")

    if isinstance(value, Fraction):
        return value
    if isinstance(value, int):
        return Fraction(value)
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("value must be finite")
        return Fraction(value)
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("value must be finite")
        return Fraction(value)
    raise ValueError("value must be int, float, Fraction, or Decimal")


def _sequence(value: object, name: str) -> tuple[object, ...]:
    """Turn an input sequence into a tuple while rejecting strings and mappings.

    This gives shape checks a stable representation and prevents ambiguous
    string or mapping iteration from accidentally becoming numeric data.
    """
    if isinstance(value, (str, bytes, dict)):
        raise ValueError(f"{name} must be a sequence")
    try:
        return tuple(value)
    except TypeError as exc:
        raise ValueError(f"{name} must be a sequence") from exc


@dataclass(frozen=True)
class ProjectionResult:
    """Store the exact projected weights and exact squared Euclidean distance."""

    weights: tuple[Fraction, ...]
    squared_distance: Fraction


def _rref_reduced_system(
    matrix: Sequence[Sequence[Fraction]],
    rhs: Sequence[Fraction],
) -> tuple[list[list[Fraction]], list[Fraction]] | None:
    """Return independent exact RREF rows and RHS values, or infeasibility.

    A row that becomes ``0 = nonzero`` proves that an affine state is infeasible.
    """
    row_count = len(matrix)
    column_count = len(matrix[0]) if row_count else 0
    augmented = [
        [Fraction(value) for value in matrix[row]] + [Fraction(rhs[row])]
        for row in range(row_count)
    ]

    pivot_row = 0
    pivot_columns: list[int] = []
    for column in range(column_count):
        pivot = next(
            (row for row in range(pivot_row, row_count) if augmented[row][column] != 0),
            None,
        )
        if pivot is None:
            continue

        augmented[pivot_row], augmented[pivot] = augmented[pivot], augmented[pivot_row]
        divisor = augmented[pivot_row][column]
        for index in range(column, column_count + 1):
            augmented[pivot_row][index] /= divisor

        for row in range(row_count):
            if row == pivot_row:
                continue
            factor = augmented[row][column]
            if factor == 0:
                continue
            for index in range(column, column_count + 1):
                augmented[row][index] -= factor * augmented[pivot_row][index]

        pivot_columns.append(column)
        pivot_row += 1
        if pivot_row == row_count:
            break

    for row in range(row_count):
        if all(augmented[row][column] == 0 for column in range(column_count)):
            if augmented[row][column_count] != 0:
                return None

    independent_rows: list[list[Fraction]] = []
    independent_rhs: list[Fraction] = []
    for row in range(row_count):
        coefficients = augmented[row][:column_count]
        if any(value != 0 for value in coefficients):
            independent_rows.append(coefficients)
            independent_rhs.append(augmented[row][column_count])

    return independent_rows, independent_rhs


def _solve_square_system(
    matrix: Sequence[Sequence[Fraction]],
    rhs: Sequence[Fraction],
) -> tuple[Fraction, ...] | None:
    """Solve a guaranteed nonsingular square Fraction system exactly.

    Returning None handles an unexpected singular or inconsistent certificate.
    """
    size = len(matrix)
    if size == 0:
        return tuple()
    if len(rhs) != size or any(len(row) != size for row in matrix):
        raise ValueError("square system shape is invalid")

    augmented = [
        [Fraction(value) for value in matrix[row]] + [Fraction(rhs[row])]
        for row in range(size)
    ]

    for column in range(size):
        pivot = next(
            (row for row in range(column, size) if augmented[row][column] != 0),
            None,
        )
        if pivot is None:
            return None
        augmented[column], augmented[pivot] = augmented[pivot], augmented[column]

        divisor = augmented[column][column]
        for index in range(column, size + 1):
            augmented[column][index] /= divisor

        for row in range(size):
            if row == column:
                continue
            factor = augmented[row][column]
            if factor == 0:
                continue
            for index in range(column, size + 1):
                augmented[row][index] -= factor * augmented[column][index]

    return tuple(augmented[row][size] for row in range(size))


def _projection_for_free_variables(
    point_free: Sequence[Fraction],
    equality_free: Sequence[Sequence[Fraction]],
    rhs: Sequence[Fraction],
) -> tuple[Fraction, ...] | None:
    """Project free coordinates onto one exact affine subspace.

    RREF first drops dependent equalities.  If R is the resulting independent
    row matrix, solving (R R^T) y = R t - rhs and taking x = t - R^T y gives
    the unique Euclidean projection.
    """
    free_count = len(point_free)
    if free_count == 0:
        return tuple()

    reduced = _rref_reduced_system(equality_free, rhs)
    if reduced is None:
        return None
    independent_rows, independent_rhs = reduced

    if not independent_rows:
        return tuple(point_free)

    gram = [
        [sum((left[column] * right[column] for column in range(free_count)), Fraction(0))
         for right in independent_rows]
        for left in independent_rows
    ]
    gram_rhs = tuple(
        sum((independent_rows[row][column] * point_free[column]
             for column in range(free_count)), Fraction(0))
        - independent_rhs[row]
        for row in range(len(independent_rows))
    )

    multipliers = _solve_square_system(gram, gram_rhs)
    if multipliers is None:
        return None

    projected = tuple(
        point_free[column]
        - sum((independent_rows[row][column] * multipliers[row]
               for row in range(len(independent_rows))), Fraction(0))
        for column in range(free_count)
    )
    return projected


def project_onto_affine_box(
    point: Sequence[object],
    equality_matrix: Sequence[Sequence[object]],
    equality_rhs: Sequence[object],
    lower: Sequence[object],
    upper: Sequence[object],
) -> ProjectionResult | None:
    """Return exact Euclidean projection onto Aw=b with componentwise bounds.

    Enumerating every lower/free/upper state is exhaustive: it covers vertices,
    edges, faces, and the interior.  Exact comparisons select the global minimum
    and lexicographic ties are resolved deterministically.
    """
    point_raw = _sequence(point, "point")
    lower_raw = _sequence(lower, "lower")
    upper_raw = _sequence(upper, "upper")
    rhs_raw = _sequence(equality_rhs, "equality_rhs")

    row_raw = _sequence(equality_matrix, "equality_matrix")

    n = len(point_raw)
    if len(lower_raw) != n or len(upper_raw) != n:
        raise ValueError("point, lower, and upper must have the same shape")

    matrix_rows = tuple(_sequence(row, "equality_matrix row") for row in row_raw)

    row_count = len(matrix_rows)
    if any(len(row) != n for row in matrix_rows):
        raise ValueError("equality_matrix has the wrong shape")
    if len(rhs_raw) != row_count:
        raise ValueError("equality_rhs has the wrong shape")

    point_fraction = tuple(to_fraction(value) for value in point_raw)
    lower_fraction = tuple(to_fraction(value) for value in lower_raw)
    upper_fraction = tuple(to_fraction(value) for value in upper_raw)
    rhs_fraction = tuple(to_fraction(value) for value in rhs_raw)
    matrix_fraction = tuple(
        tuple(to_fraction(value) for value in row)
        for row in matrix_rows
    )

    for index in range(n):
        if lower_fraction[index] > upper_fraction[index]:
            raise ValueError("lower cannot exceed upper")

    best_weights: tuple[Fraction, ...] | None = None
    best_squared_distance: Fraction | None = None

    for state in itertools.product((_LOWER, _FREE, _UPPER), repeat=n):
        weights = [Fraction(0) for _ in range(n)]
        free_indices: list[int] = []

        for index, bound_state in enumerate(state):
            if bound_state == _LOWER:
                weights[index] = lower_fraction[index]
            elif bound_state == _UPPER:
                weights[index] = upper_fraction[index]
            else:
                free_indices.append(index)

        rhs_after_fixed: list[Fraction] = []
        for row in range(row_count):
            fixed_term = sum(
                (matrix_fraction[row][index] * weights[index]
                 for index in range(n)
                 if index not in free_indices),
                Fraction(0),
            )
            adjusted = rhs_fraction[row] - fixed_term
            rhs_after_fixed.append(adjusted)

        equality_free = tuple(
            tuple(matrix_fraction[row][index] for index in free_indices)
            for row in range(row_count)
        )

        if free_indices:
            point_free = tuple(point_fraction[index] for index in free_indices)
            projected_free = _projection_for_free_variables(
                point_free,
                equality_free,
                rhs_after_fixed,
            )
            if projected_free is None:
                continue
            for position, index in enumerate(free_indices):
                weights[index] = projected_free[position]
        else:
            if any(
                sum((matrix_fraction[row][index] * weights[index]
                     for index in range(n)), Fraction(0))
                != rhs_fraction[row]
                for row in range(row_count)
            ):
                continue

        candidate = tuple(weights)
        if any(candidate[index] < lower_fraction[index] or candidate[index] > upper_fraction[index]
               for index in range(n)):
            continue

        squared_distance = sum(
            ((candidate[index] - point_fraction[index]) ** 2 for index in range(n)),
            Fraction(0),
        )
        if (
            best_squared_distance is None
            or squared_distance < best_squared_distance
            or (
                squared_distance == best_squared_distance
                and candidate < best_weights
            )
        ):
            best_weights = candidate
            best_squared_distance = squared_distance

    if best_weights is None or best_squared_distance is None:
        return None
    return ProjectionResult(weights=best_weights, squared_distance=best_squared_distance)
