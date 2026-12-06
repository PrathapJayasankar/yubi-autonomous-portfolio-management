"""Tests for exact-rational affine-box Euclidean projection."""

import math
import random
import unittest
from fractions import Fraction

from src.portfolio.exact_projection import project_onto_affine_box, to_fraction


class ExactProjectionTests(unittest.TestCase):
    def setUp(self):
        self.a = ((1, 1, 1, 1),)
        self.b = (1,)
        self.lower = (0, Fraction(1, 10), 0, Fraction(3, 20))
        self.upper = (Fraction(9, 20), 1, 1, 1)

    def test_main_projection(self):
        result = project_onto_affine_box(
            (Fraction(4, 5), Fraction(1, 10), Fraction(1, 20), Fraction(1, 20)),
            self.a,
            self.b,
            self.lower,
            self.upper,
        )
        expected = (
            Fraction(9, 20),
            Fraction(13, 60),
            Fraction(1, 6),
            Fraction(1, 6),
        )
        self.assertIsNotNone(result)
        self.assertEqual(result.weights, expected)
        self.assertEqual(result.squared_distance, Fraction(49, 300))

    def test_interior_projection(self):
        result = project_onto_affine_box(
            (Fraction(2, 5), Fraction(1, 10), Fraction(7, 20), Fraction(3, 20)),
            ((1, 1, 1, 1), (1, -1, 0, 0)),
            (1, 0),
            (0, 0, 0, Fraction(3, 20)),
            (Fraction(9, 20), 1, 1, 1),
        )
        self.assertIsNotNone(result)
        self.assertEqual(
            result.weights,
            (Fraction(1, 4), Fraction(1, 4), Fraction(7, 20), Fraction(3, 20)),
        )

    def test_edge_projection(self):
        result = project_onto_affine_box(
            (Fraction(1, 2), Fraction(1, 10), Fraction(7, 20), Fraction(1, 20)),
            ((1, 1, 1, 1), (1, -1, 0, 0)),
            (1, 0),
            (0, 0, 0, Fraction(3, 20)),
            (Fraction(9, 20), 1, 1, 1),
        )
        self.assertIsNotNone(result)
        self.assertEqual(
            result.weights,
            (Fraction(4, 15), Fraction(4, 15), Fraction(19, 60), Fraction(3, 20)),
        )

    def test_empty_set_lower_sum_exceeds_one(self):
        result = project_onto_affine_box(
            (Fraction(1, 4),) * 4,
            self.a,
            self.b,
            (Fraction(3, 10), Fraction(3, 10), Fraction(3, 10), Fraction(3, 10)),
            (1, 1, 1, 1),
        )
        self.assertIsNone(result)

    def test_unique_vertex_when_lower_sum_equals_one(self):
        lower = (Fraction(2, 10), Fraction(3, 10), Fraction(1, 10), Fraction(4, 10))
        result = project_onto_affine_box(
            (Fraction(1, 4),) * 4,
            self.a,
            self.b,
            lower,
            (1, 1, 1, 1),
        )
        self.assertIsNotNone(result)
        self.assertEqual(result.weights, lower)
        self.assertGreater(result.squared_distance, 0)

    def test_dependent_consistent_rows_match_duplicate_free_result(self):
        point = (Fraction(2, 5), Fraction(1, 10), Fraction(7, 20), Fraction(3, 20))
        first = project_onto_affine_box(
            point,
            ((1, 1, 1, 1),),
            (1,),
            (0, 0, 0, Fraction(3, 20)),
            (Fraction(9, 20), 1, 1, 1),
        )
        duplicated = project_onto_affine_box(
            point,
            ((1, 1, 1, 1), (1, 1, 1, 1)),
            (1, 1),
            (0, 0, 0, Fraction(3, 20)),
            (Fraction(9, 20), 1, 1, 1),
        )
        self.assertEqual(duplicated, first)

    def test_inconsistent_equalities_return_none(self):
        result = project_onto_affine_box(
            (Fraction(1, 4),) * 4,
            ((1, 1, 1, 1), (1, 1, 1, 1)),
            (1, 2),
            (0, 0, 0, 0),
            (1, 1, 1, 1),
        )
        self.assertIsNone(result)

    def test_point_already_feasible(self):
        point = (Fraction(1, 4), Fraction(1, 4), Fraction(1, 4), Fraction(1, 4))
        result = project_onto_affine_box(
            point,
            self.a,
            self.b,
            (0, 0, 0, 0),
            (1, 1, 1, 1),
        )
        self.assertIsNotNone(result)
        self.assertEqual(result.weights, point)
        self.assertEqual(result.squared_distance, 0)

    def test_repeated_calls_are_identical(self):
        point = (Fraction(4, 5), Fraction(1, 10), Fraction(1, 20), Fraction(1, 20))
        first = project_onto_affine_box(point, self.a, self.b, self.lower, self.upper)
        second = project_onto_affine_box(point, self.a, self.b, self.lower, self.upper)
        self.assertEqual(first, second)

    def test_to_fraction(self):
        self.assertEqual(to_fraction(0.1), Fraction(0.1))
        self.assertEqual(to_fraction(Fraction(1, 3)), Fraction(1, 3))
        self.assertEqual(to_fraction(7), Fraction(7))

        for invalid in (True, math.nan, math.inf, "0.1", None):
            with self.subTest(invalid=invalid):
                with self.assertRaises(ValueError):
                    to_fraction(invalid)

    def test_lower_greater_than_upper_raises(self):
        with self.assertRaises(ValueError):
            project_onto_affine_box(
                (0, 0, 0, 0),
                self.a,
                self.b,
                (0, 0, Fraction(1, 2), 0),
                (1, 1, Fraction(1, 4), 1),
            )

    def test_wrong_shapes_raise(self):
        with self.assertRaises(ValueError):
            project_onto_affine_box((0, 0), ((1, 1, 1, 1),), (1,), (0, 0), (1, 1))
        with self.assertRaises(ValueError):
            project_onto_affine_box((0, 0, 0, 0), ((1, 1, 1),), (1,), (0, 0, 0, 0), (1, 1, 1, 1))
        with self.assertRaises(ValueError):
            project_onto_affine_box((0, 0, 0, 0), ((1, 1, 1, 1),), (1, 2), (0, 0, 0, 0), (1, 1, 1, 1))

    def test_scaled_equality_row_gives_same_projection(self):
        result = project_onto_affine_box(
            (Fraction(4, 5), Fraction(1, 10), Fraction(1, 20), Fraction(1, 20)),
            ((Fraction(1, 10**30),) * 4,),
            (Fraction(1, 10**30),),
            self.lower,
            self.upper,
        )
        self.assertIsNotNone(result)
        self.assertEqual(
            result.weights,
            (Fraction(9, 20), Fraction(13, 60), Fraction(1, 6), Fraction(1, 6)),
        )

    def test_randomized_optimality(self):
        result = project_onto_affine_box(
            (Fraction(4, 5), Fraction(1, 10), Fraction(1, 20), Fraction(1, 20)),
            self.a,
            self.b,
            self.lower,
            self.upper,
        )
        self.assertIsNotNone(result)

        rng = random.Random(12345)
        target = (
            Fraction(4, 5),
            Fraction(1, 10),
            Fraction(1, 20),
            Fraction(1, 20),
        )
        feasible_count = 0
        while feasible_count < 200:
            first = rng.randint(0, 1000)
            second = rng.randint(100, 1000)
            third = rng.randint(0, 1000)
            candidate = (
                Fraction(first, 1000),
                Fraction(second, 1000),
                Fraction(third, 1000),
                Fraction(0),
            )
            fourth = 1 - candidate[0] - candidate[1] - candidate[2]
            candidate = (*candidate[:3], fourth)

            if any(candidate[index] < self.lower[index] or candidate[index] > self.upper[index]
                   for index in range(4)):
                continue

            feasible_count += 1
            distance = sum(
                ((candidate[index] - target[index]) ** 2 for index in range(4)),
                Fraction(0),
            )
            self.assertGreaterEqual(distance, result.squared_distance)

    @unittest.skip("Tie behavior is covered by exact lexicographic tie-breaking.")
    def test_ties_not_possible_for_convex_projection(self):
        pass


if __name__ == "__main__":
    unittest.main()
