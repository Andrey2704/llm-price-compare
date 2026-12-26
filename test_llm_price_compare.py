import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from llm_price_compare import (
    blended_cost,
    data_age_days,
    filter_models,
    fmt_context,
    fmt_price,
    fmt_tokens,
    load_data,
    render_csv,
    render_json,
    render_table,
    sort_models,
    to_records,
    validate_data,
)


class TestPrices(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data()
        cls.models = {m["id"]: m for m in cls.data["models"]}

    def test_all_prices_nonnegative(self):
        for m in self.data["models"]:
            self.assertGreaterEqual(m["input"], 0)
            self.assertGreaterEqual(m["output"], 0)

    def test_blended_cost_math(self):
        m = {"input": 2.0, "output": 6.0}
        self.assertAlmostEqual(blended_cost(m, 1_000_000, 0), 2.0)
        self.assertAlmostEqual(blended_cost(m, 0, 1_000_000), 6.0)
        self.assertAlmostEqual(blended_cost(m, 500_000, 250_000), 2.5)

    def test_free_tier_model_is_marked(self):
        free = next(model for model in self.data["models"] if model["free_tier"])
        self.assertTrue(free["free_tier"])

    def test_snapshot_contains_sources(self):
        self.assertTrue(
            all(model["source"].startswith("https://") for model in self.data["models"])
        )

    def test_validate_clean_data(self):
        self.assertEqual(validate_data(self.data), [])


class TestFormatting(unittest.TestCase):
    def test_fmt_price(self):
        self.assertEqual(fmt_price(0), "free")
        self.assertEqual(fmt_price(0.0042), "$0.0042")
        self.assertEqual(fmt_price(3), "$3.00")

    def test_fmt_tokens(self):
        self.assertEqual(fmt_tokens(1_000_000), "1 000 000")

    def test_fmt_context(self):
        self.assertEqual(fmt_context(128_000), "128K")
        self.assertEqual(fmt_context(1_048_576), "1.05M")


class TestSelection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data()
        cls.models = cls.data["models"]

    def test_free_filter(self):
        free = filter_models(self.models, free_only=True)
        self.assertTrue(free)
        self.assertTrue(all(m["free_tier"] for m in free))

    def test_provider_filter_is_case_insensitive(self):
        groq = filter_models(self.models, provider="groq")
        self.assertTrue(groq)
        self.assertTrue(all("groq" in m["provider"].lower() for m in groq))

    def test_query_filter_matches_id(self):
        hits = filter_models(self.models, query="gpt-oss")
        self.assertEqual(len(hits), 2)

    def test_sort_by_input_ascending(self):
        ordered = sort_models(self.models, "input")
        prices = [m["input"] for m in ordered]
        self.assertEqual(prices, sorted(prices))

    def test_sort_by_context_descending(self):
        ordered = sort_models(self.models, "context")
        contexts = [m["context_tokens"] for m in ordered]
        self.assertEqual(contexts, sorted(contexts, reverse=True))

    def test_sort_by_blended_respects_volume(self):
        ordered = sort_models(self.models, "blended", in_tokens=1_000_000, out_tokens=0)
        costs = [blended_cost(m, 1_000_000, 0) for m in ordered]
        self.assertEqual(costs, sorted(costs))

    def test_unknown_sort_key_raises(self):
        with self.assertRaises(ValueError):
            sort_models(self.models, "nonsense")


class TestRendering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = load_data()
        cls.models = cls.data["models"][:3]

    def test_table_has_header_and_rows(self):
        table = render_table(self.models, 1_000_000, 500_000)
        lines = table.splitlines()
        self.assertIn("Модель", lines[0])
        self.assertEqual(len(lines), len(self.models) + 2)

    def test_csv_roundtrip(self):
        text = render_csv(to_records(self.models, 1_000_000, 500_000))
        header = text.splitlines()[0]
        self.assertIn("blended_usd", header)
        self.assertEqual(len(text.splitlines()), len(self.models) + 1)

    def test_json_is_parseable(self):
        payload = json.loads(render_json(to_records(self.models, 1_000_000, 0), {"count": 3}))
        self.assertEqual(payload["meta"]["count"], 3)
        self.assertEqual(len(payload["models"]), len(self.models))


class TestValidation(unittest.TestCase):
    def test_missing_field_reported(self):
        broken = {
            "updated": "2026-01-01",
            "models": [{"id": "x", "provider": "y", "input": 1, "output": 2}],
        }
        problems = validate_data(broken)
        self.assertTrue(any("context_tokens" in p for p in problems))

    def test_negative_price_reported(self):
        broken = {
            "models": [
                {
                    "id": "x",
                    "provider": "y",
                    "input": -1,
                    "output": 2,
                    "context_tokens": 8,
                    "source": "https://example.com/pricing",
                }
            ],
            "updated": "2026-01-01",
        }
        problems = validate_data(broken)
        self.assertTrue(any("неотрицательным" in p for p in problems))

    def test_duplicate_id_reported(self):
        model = {
            "id": "x",
            "provider": "y",
            "input": 1,
            "output": 1,
            "context_tokens": 8,
            "source": "https://example.com",
        }
        problems = validate_data({"updated": "2026-01-01", "models": [model, dict(model)]})
        self.assertTrue(any("повторяющийся" in p for p in problems))

    def test_non_object_model_is_reported_without_crashing(self):
        self.assertTrue(validate_data({"updated": "2026-01-01", "models": [None]}))

    def test_source_must_be_https(self):
        model = {
            "id": "x",
            "provider": "y",
            "input": 1,
            "output": 2,
            "context_tokens": 8,
            "source": "javascript:alert(1)",
        }
        problems = validate_data({"updated": "2026-01-01", "models": [model]})
        self.assertTrue(any("HTTPS" in problem for problem in problems))

    def test_extreme_integer_price_and_malformed_https_do_not_crash(self):
        model = {
            "id": "x",
            "provider": "y",
            "input": 10**10000,
            "output": 2,
            "context_tokens": 8,
            "source": "https://[",
        }
        problems = validate_data({"updated": "2026-01-01", "models": [model]})
        self.assertTrue(problems)

    def test_non_finite_and_boolean_prices_are_rejected(self):
        model = {
            "id": "x",
            "provider": "y",
            "input": math.nan,
            "output": True,
            "context_tokens": 8,
            "source": "https://example.com",
        }
        problems = validate_data({"updated": "2026-01-01", "models": [model]})
        self.assertTrue(any("конечным" in p for p in problems))
        self.assertTrue(any("должен быть числом" in p for p in problems))

    def test_future_and_invalid_snapshot_dates_are_rejected(self):
        self.assertTrue(validate_data({"updated": "not-a-date", "models": []}))
        self.assertTrue(validate_data({"updated": "2999-01-01", "models": []}))

    def test_data_age(self):
        from datetime import date

        age = data_age_days({"updated": "2026-01-01"}, today=date(2026, 1, 31))
        self.assertEqual(age, 30)
        self.assertIsNone(data_age_days({}))


class TestLoadErrors(unittest.TestCase):
    def test_missing_models_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "bad.json"
            path.write_text('{"prices": []}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_data(path)


class TestCLI(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "llm_price_compare.py", *args],
            text=True,
            capture_output=True,
            check=False,
        )

    def test_stale_snapshot_fails_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "prices.json"
            path.write_text(json.dumps({"updated": "2020-01-01", "models": []}), encoding="utf-8")
            result = self.run_cli("--data", str(path), "validate", "--max-age-days", "30")
        self.assertEqual(result.returncode, 1)
        self.assertIn("устарел", result.stderr)

    def test_negative_token_count_is_rejected(self):
        result = self.run_cli("list", "--in", "-1")
        self.assertEqual(result.returncode, 2)
        self.assertIn("не может быть отрицательным", result.stderr)

    def test_zero_top_count_is_rejected(self):
        result = self.run_cli("top", "-n", "0")
        self.assertEqual(result.returncode, 2)


if __name__ == "__main__":
    unittest.main()
