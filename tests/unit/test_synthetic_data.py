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
    validate_correlation,
    validate_manifest,
    validate_market_rows,
    validate_stress_rows,
)


class SyntheticDataTests(unittest.TestCase):
    def test_clients_exact_counts_and_assignments(self):
        clients = generate_clients()
        counts = {name: 0 for name in CATEGORY_COUNTS}
        objective_counts = {
            "Capital preservation": 0,
            "Income": 0,
            "Balanced growth": 0,
            "Long-term growth": 0,
        }
        for n, client in enumerate(clients, 1):
            self.assertEqual(client["client_id"], f"C{n:03d}")
            counts[str(client["risk_category"])] += 1
            objective_counts[str(client["objective"])] += 1
            self.assertEqual(int(client["initial_capital"]), 100000)
            self.assertEqual(int(client["horizon_years"]), 2 + ((n - 1) % 19))
        self.assertEqual(counts, CATEGORY_COUNTS)
        self.assertEqual(objective_counts, {
            "Capital preservation": 13,
            "Income": 13,
            "Balanced growth": 12,
            "Long-term growth": 12,
        })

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

    def test_all_stress_scenarios_reuse_baseline_and_shock_only_month12(self):
        from src.data_generation.generator import SHOCKS

        baseline = generate_market(range(1, 25), "market-baseline-v1")
        baseline_snapshot = [dict(row) for row in baseline]
        for scenario_key, (_, approved_shocks) in SHOCKS.items():
            stress = generate_stress(baseline, scenario_key)
            validate_stress_rows(stress, baseline_rows=baseline, scenario_key=scenario_key)
            self.assertEqual(len(stress), 96)
            month12 = [row for row in stress if int(row["month"]) == 12]
            self.assertEqual(len(month12), 4)
            for asset_index, asset_id in enumerate(ASSET_IDS):
                row = next(row for row in month12 if row["asset_id"] == asset_id)
                baseline_row = next(
                    item for item in baseline
                    if int(item["month"]) == 12 and item["asset_id"] == asset_id
                )
                shock = approved_shocks[asset_index]
                self.assertAlmostEqual(float(row["shock"]), shock)
                expected_log = float(baseline_row["log_return"]) + math.log1p(shock)
                expected_simple = (1.0 + float(baseline_row["simple_return"])) * (1.0 + shock) - 1.0
                self.assertAlmostEqual(float(row["adjusted_log_return"]), expected_log)
                self.assertAlmostEqual(float(row["adjusted_simple_return"]), expected_simple)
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

    def test_separate_directory_reproducibility(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            first_dir = root / "first"
            second_dir = root / "second"
            generate_all(first_dir)
            generate_all(second_dir)
            names = [
                "clients.csv", "baseline_market.csv", "warmup_market.csv",
                "stress_equity_crash.csv", "stress_inflation.csv", "stress_broad_downturn.csv",
                "manifest.json",
            ]
            for name in names:
                self.assertEqual((first_dir / name).read_bytes(), (second_dir / name).read_bytes())

    def test_invalid_correlation_coefficients_are_rejected(self):
        invalid_above = [list(row) for row in CORRELATION]
        invalid_above[0][1] = 1.1
        invalid_above[1][0] = 1.1
        with self.assertRaises(DatasetValidationError):
            validate_correlation(invalid_above)

        invalid_below = [list(row) for row in CORRELATION]
        invalid_below[0][2] = -1.1
        invalid_below[2][0] = -1.1
        with self.assertRaises(DatasetValidationError):
            validate_correlation(invalid_below)

    def test_missing_extra_market_rows_assets_and_months_are_rejected(self):
        baseline = generate_market(range(1, 25), "market-baseline-v1")
        with self.assertRaises(DatasetValidationError):
            validate_market_rows(list(baseline[:-1]), list(range(1, 25)))

        extra_month = list(baseline) + [dict(baseline[0], month=25)]
        with self.assertRaises(DatasetValidationError):
            validate_market_rows(extra_month, list(range(1, 25)))

        missing_asset = [row for row in baseline if row["asset_id"] != "CASH"]
        with self.assertRaises(DatasetValidationError):
            validate_market_rows(missing_asset, list(range(1, 25)))

    def test_stress_completeness_missing_extra_and_month12_validation(self):
        baseline = generate_market(range(1, 25), "market-baseline-v1")
        stress = generate_stress(baseline, "equity_crash")

        with self.assertRaises(DatasetValidationError):
            validate_stress_rows(stress[:-1], baseline_rows=baseline, scenario_key="equity_crash")

        extra = list(stress) + [dict(stress[0], month=25)]
        with self.assertRaises(DatasetValidationError):
            validate_stress_rows(extra, baseline_rows=baseline, scenario_key="equity_crash")

        outside_month12 = [dict(row) for row in stress]
        row = next(item for item in outside_month12 if int(item["month"]) == 11 and item["asset_id"] == "EQUITY")
        row["adjusted_log_return"] = float(row["baseline_log_return"]) + 0.01
        with self.assertRaises(DatasetValidationError):
            validate_stress_rows(outside_month12, baseline_rows=baseline, scenario_key="equity_crash")

    def test_manifest_schema_and_row_count_mismatches_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)

            schema_dir = root / "schema"
            generate_all(schema_dir)
            schema_manifest_path = schema_dir / "manifest.json"
            manifest = json.loads(schema_manifest_path.read_text(encoding="utf-8"))
            manifest["schemas"]["clients.csv"] = ["wrong_header"]
            schema_manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            with self.assertRaises(DatasetValidationError):
                validate_manifest(schema_dir)

            row_dir = root / "row_count"
            generate_all(row_dir)
            row_manifest_path = row_dir / "manifest.json"
            manifest = json.loads(row_manifest_path.read_text(encoding="utf-8"))
            manifest["datasets"]["clients.csv"]["row_count"] = 49
            row_manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            with self.assertRaises(DatasetValidationError):
                validate_manifest(row_dir)

    def test_scalar_and_array_manifest_json_are_rejected(self):
        for value in ([], "manifest", 42, True, None):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as temp:
                data_dir = Path(temp)
                data_dir.joinpath("manifest.json").write_text(json.dumps(value), encoding="utf-8")
                with self.assertRaises(DatasetValidationError):
                    validate_manifest(data_dir)

    def test_incorrect_initial_and_evolving_market_prices_are_rejected(self):
        baseline = generate_market(range(1, 25), "market-baseline-v1")

        incorrect_initial = [dict(row) for row in baseline]
        first = next(row for row in incorrect_initial if int(row["month"]) == 1)
        first["price"] += 0.125
        with self.assertRaises(DatasetValidationError):
            validate_market_rows(incorrect_initial, list(range(1, 25)))

        inconsistent_evolution = [dict(row) for row in baseline]
        month_two = next(row for row in inconsistent_evolution if int(row["month"]) == 2)
        month_two["price"] += 0.125
        with self.assertRaises(DatasetValidationError):
            validate_market_rows(inconsistent_evolution, list(range(1, 25)))

    def test_inconsistent_simple_and_log_returns_are_rejected(self):
        baseline = generate_market(range(1, 25), "market-baseline-v1")
        malformed = [dict(row) for row in baseline]
        malformed[0]["simple_return"] += 0.25
        with self.assertRaises(DatasetValidationError):
            validate_market_rows(malformed, list(range(1, 25)))

    def test_month12_stress_is_validated_without_baseline(self):
        baseline = generate_market(range(1, 25), "market-baseline-v1")
        stress = generate_stress(baseline, "inflation")
        validate_stress_rows(stress, scenario_key="inflation")

        malformed = [dict(row) for row in stress]
        row = next(item for item in malformed if int(item["month"]) == 12 and item["asset_id"] == "EQUITY")
        row["adjusted_log_return"] += 0.01
        with self.assertRaises(DatasetValidationError):
            validate_stress_rows(malformed, scenario_key="inflation")

    def test_altered_and_reordered_csv_schemas_are_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            data_dir = Path(temp)
            generate_all(data_dir)

            manifest_path = data_dir / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["schemas"]["baseline_market.csv"] = [
                "month", "asset_id", "log_return", "simple_return", "price"
            ]
            manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            with self.assertRaises(DatasetValidationError):
                validate_manifest(data_dir)

        with tempfile.TemporaryDirectory() as temp:
            data_dir = Path(temp)
            generate_all(data_dir)
            market_path = data_dir / "baseline_market.csv"
            with market_path.open("r", encoding="utf-8", newline="") as handle:
                rows = list(csv.reader(handle))
            rows[0] = ["asset_id", "month", "price", "simple_return", "log_return"]
            with market_path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.writer(handle, lineterminator="\n")
                writer.writerows(rows)
            manifest_path = data_dir / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["datasets"]["baseline_market.csv"]["sha256"] = sha256_file(market_path)
            manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
            with self.assertRaises(DatasetValidationError):
                validate_manifest(data_dir)

    def test_altered_manifest_financial_and_stream_metadata_are_rejected(self):
        alterations = (
            ("annual_returns", lambda p: p["annual_returns"].update({"Equity": 0.08})),
            ("annual_volatilities", lambda p: p["annual_volatilities"].update({"Bonds": 0.07})),
            ("correlation", lambda p: p.update({"correlation_matrix": [[1.0, 0.9, 0.0, 0.0], [0.9, 1.0, 0.0, 0.0], [0.0, 0.0, 1.0, 0.0], [0.0, 0.0, 0.0, 1.0]]})),
            ("stream_ids", lambda p: None),
        )
        for name, alter in alterations:
            with self.subTest(name=name), tempfile.TemporaryDirectory() as temp:
                data_dir = Path(temp)
                generate_all(data_dir)
                manifest_path = data_dir / "manifest.json"
                manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
                if name == "annual_returns":
                    alter(manifest["generation_parameters"])
                elif name == "annual_volatilities":
                    alter(manifest["generation_parameters"])
                elif name == "correlation":
                    alter(manifest["generation_parameters"])
                else:
                    manifest["stream_identifiers"]["baseline"] = "changed-stream"
                manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
                with self.assertRaises(DatasetValidationError):
                    validate_manifest(data_dir)


if __name__ == "__main__":
    unittest.main()
