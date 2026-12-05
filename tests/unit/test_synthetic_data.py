import csv
import json
import math
import tempfile
import unittest
from pathlib import Path

from src.data_generation.generator import (
    ASSET_IDS,
    CATEGORY_COUNTS,
    CORRELATION,
    DatasetValidationError,
    cholesky,
    derive_stream_seed,
    generate_all,
    generate_clients,
    generate_market,
    generate_stress,
    sha256_file,
    validate_manifest,
)


class SyntheticDataTests(unittest.TestCase):
    def test_clients_exact_counts_and_assignments(self):
        clients = generate_clients()
        counts = {name: 0 for name in CATEGORY_COUNTS}
        for n, client in enumerate(clients, 1):
            self.assertEqual(client["client_id"], f"C{n:03d}")
            counts[str(client["risk_category"])] += 1
            self.assertEqual(int(client["initial_capital"]), 100000)
            self.assertEqual(int(client["horizon_years"]), 2 + ((n - 1) % 19))
        self.assertEqual(counts, CATEGORY_COUNTS)

    def test_correlation_cholesky_is_positive_definite(self):
        lower = cholesky(CORRELATION)
        self.assertEqual(len(lower), 4)
        for i in range(4):
            self.assertGreater(lower[i][i], 0.0)

    def test_seed_derivation_is_stable_and_utf8_documented(self):
        first = derive_stream_seed(42, "market-baseline-v1")
        second = derive_stream_seed(42, "market-baseline-v1")
        self.assertEqual(first, second)
        self.assertNotEqual(first, derive_stream_seed(42, "market-warmup-v1"))

    def test_warmup_and_baseline_rows(self):
        warmup = generate_market(range(-36, 0), "market-warmup-v1")
        baseline = generate_market(range(1, 25), "market-baseline-v1")
        self.assertEqual(len(warmup), 36 * 4)
        self.assertEqual(len(baseline), 24 * 4)
        self.assertTrue(all(row["asset_id"] in ASSET_IDS for row in warmup))
        self.assertTrue(all(float(row["price"]) > 0 for row in baseline))

    def test_stress_reuses_baseline_month12_and_preserves_baseline(self):
        baseline = generate_market(range(1, 25), "market-baseline-v1")
        baseline_snapshot = [dict(row) for row in baseline]
        stress = generate_stress(baseline, "equity_crash")
        month12 = [row for row in stress if int(row["month"]) == 12]
        self.assertEqual(len(month12), 4)
        equity = next(row for row in month12 if row["asset_id"] == "EQUITY")
        self.assertAlmostEqual(float(equity["shock"]), -0.30)
        baseline_simple = math.expm1(float(equity["baseline_log_return"]))
        expected_adjusted_log = float(equity["baseline_log_return"]) + math.log1p(-0.30)
        self.assertAlmostEqual(float(equity["adjusted_log_return"]), expected_adjusted_log)
        expected_adjusted_simple = (1.0 + baseline_simple) * (1.0 - 0.30) - 1.0
        self.assertAlmostEqual(float(equity["adjusted_simple_return"]), expected_adjusted_simple)
        self.assertEqual(baseline, baseline_snapshot)

    def test_generation_manifest_and_reproducibility(self):
        with tempfile.TemporaryDirectory() as temp:
            data_dir = Path(temp)
            first = generate_all(data_dir)
            names = [
                "clients.csv", "baseline_market.csv", "warmup_market.csv",
                "stress_equity_crash.csv", "stress_inflation.csv", "stress_broad_downturn.csv",
                "manifest.json",
            ]
            first_bytes = {name: (data_dir / name).read_bytes() for name in names}
            manifest = validate_manifest(data_dir)
            self.assertEqual(manifest["master_seed"], 42)
            second = generate_all(data_dir)
            second_bytes = {name: (data_dir / name).read_bytes() for name in names}
            self.assertEqual(first_bytes, second_bytes)
            self.assertEqual(first["datasets"], second["datasets"])

            with (data_dir / "clients.csv").open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(len(rows), 50)

    def test_invalid_existing_checksum_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            data_dir = Path(temp)
            generate_all(data_dir)
            clients = data_dir / "clients.csv"
            with clients.open("a", encoding="utf-8", newline="") as handle:
                handle.write("invalid\n")
            with self.assertRaises(DatasetValidationError):
                generate_all(data_dir)


if __name__ == "__main__":
    unittest.main()
