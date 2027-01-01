"""Tests for the ``circuit batch`` command and its orchestration module."""
from __future__ import annotations

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from circuitgen._batch import run_batch
from circuitgen.cli import main

LED = {
    "components": [
        {"id": "V1", "type": "battery", "value": "9 V"},
        {"id": "R1", "type": "resistor", "value": "360 Ω"},
        {"id": "D1", "type": "led", "value": "red"},
    ],
    "nets": [
        {"name": "SUPPLY", "pins": ["V1.p", "R1.a"]},
        {"name": "LED_ANODE", "pins": ["R1.b", "D1.a"]},
        {"name": "RETURN", "pins": ["D1.b", "V1.n"]},
    ],
}

DIVIDER = {
    "components": [
        {"id": "V1", "type": "battery", "value": "9 V"},
        {"id": "R1", "type": "resistor", "value": "1 kΩ"},
        {"id": "R2", "type": "resistor", "value": "2 kΩ"},
    ],
    "nets": [
        {"name": "POS", "pins": ["V1.p", "R1.a"]},
        {"name": "MID", "pins": ["R1.b", "R2.a"]},
        {"name": "RETURN", "pins": ["R2.b", "V1.n"]},
    ],
}

# Structurally valid, but a definite electrical error (shorted source).
SHORT = {
    "components": [{"id": "V1", "type": "battery", "value": "9 V"}],
    "nets": [{"name": "SHORT", "pins": ["V1.p", "V1.n"]}],
}

# Structurally valid with an electrical warning only; validate accepts it.
WARNING_ONLY = {
    "components": [
        {"id": "V1", "type": "battery", "value": "9 V"},
        {"id": "V2", "type": "battery", "value": "9 V"},
    ],
    "nets": [
        {"name": "POS", "pins": ["V1.p", "V2.p"]},
        {"name": "RETURN", "pins": ["V1.n", "V2.n"]},
    ],
}

INVALID = {"components": [], "nets": []}


class BatchTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        self.out = self.root / "out"

    def write(self, relative, data):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        text = data if isinstance(data, str) else json.dumps(data)
        path.write_text(text, encoding="utf-8")
        return path

    @staticmethod
    def run_cli(args):
        output, error = io.StringIO(), io.StringIO()
        with redirect_stdout(output), redirect_stderr(error):
            code = main([str(arg) for arg in args])
        return code, output.getvalue(), error.getvalue()


class TestBatchRender(BatchTestCase):
    def test_multiple_files_render_with_summary(self):
        led = self.write("led.json", LED)
        divider = self.write("divider.json", DIVIDER)
        code, output, error = self.run_cli(
            ["batch", led, divider, "--out-dir", self.out])
        self.assertEqual(0, code, error)
        self.assertIn("<svg", (self.out / "led.svg").read_text(encoding="utf-8"))
        self.assertIn("<svg", (self.out / "divider.svg").read_text(encoding="utf-8"))
        self.assertIn("Summary: 2 succeeded, 0 failed, 0 skipped (2 total).", output)
        self.assertEqual("", error)

    def test_default_out_dir_and_format(self):
        led = self.write("led.json", LED)
        previous = os.getcwd()
        os.chdir(self.root)
        try:
            code, _, error = self.run_cli(["batch", "led.json"])
        finally:
            os.chdir(previous)
        self.assertEqual(0, code, error)
        self.assertTrue((self.root / "batch-output" / "led.svg").is_file())
        self.assertTrue(led.is_file())

    def test_nested_out_dir_is_created(self):
        led = self.write("led.json", LED)
        nested = self.root / "a" / "b" / "figures"
        code, _, error = self.run_cli(["batch", led, "--out-dir", nested])
        self.assertEqual(0, code, error)
        self.assertTrue((nested / "led.svg").is_file())

    def test_export_formats_use_library_extensions(self):
        led = self.write("led.json", LED)
        for fmt, name in (("kicad", "led.kicad_sch"), ("json", "led.json")):
            with self.subTest(format=fmt):
                out = self.root / fmt
                code, _, error = self.run_cli(
                    ["batch", led, "--format", fmt, "--out-dir", out])
                self.assertEqual(0, code, error)
                self.assertTrue((out / name).is_file())

    def test_spice_format_with_reference_net(self):
        simple = self.write("simple.json", {
            "components": [
                {"id": "V1", "type": "battery", "value": "9 V"},
                {"id": "R1", "type": "resistor", "value": "1 kΩ"},
            ],
            "nets": [
                {"name": "POS", "pins": ["V1.p", "R1.a"]},
                {"name": "RETURN", "pins": ["R1.b", "V1.n"]},
            ],
        })
        code, _, error = self.run_cli(
            ["batch", simple, "--format", "spice",
             "--reference-net", "RETURN", "--out-dir", self.out])
        self.assertEqual(0, code, error)
        self.assertIn(".end", (self.out / "simple.cir").read_text(encoding="utf-8"))

    def test_mixed_success_and_failure_continues_and_exits_nonzero(self):
        bad = self.write("bad.json", INVALID)
        broken = self.write("broken.json", "{not json")
        led = self.write("led.json", LED)
        code, output, _ = self.run_cli(
            ["batch", bad, broken, led, "--out-dir", self.out])
        self.assertEqual(1, code)
        self.assertTrue((self.out / "led.svg").is_file())
        # Failed inputs leave no partial output behind.
        self.assertFalse((self.out / "bad.svg").exists())
        self.assertFalse((self.out / "broken.svg").exists())
        self.assertIn("FAILED", output)
        self.assertIn("Summary: 1 succeeded, 2 failed, 0 skipped (3 total).", output)

    def test_directory_scan_and_recursive_flag(self):
        self.write("netlists/led.json", LED)
        self.write("netlists/notes.txt", "not a netlist")
        self.write("netlists/nested/divider.json", DIVIDER)

        code, output, _ = self.run_cli(
            ["batch", self.root / "netlists", "--out-dir", self.out])
        self.assertEqual(0, code)
        self.assertTrue((self.out / "led.svg").is_file())
        self.assertFalse((self.out / "divider.svg").exists())
        self.assertIn("1 succeeded", output)

        recursive_out = self.root / "recursive-out"
        code, output, _ = self.run_cli(
            ["batch", self.root / "netlists", "--recursive",
             "--out-dir", recursive_out])
        self.assertEqual(0, code)
        self.assertTrue((recursive_out / "led.svg").is_file())
        self.assertTrue((recursive_out / "divider.svg").is_file())
        self.assertIn("2 succeeded", output)

    def test_same_stem_collisions_are_disambiguated_in_order(self):
        first = self.write("a/led.json", LED)
        second = self.write("b/led.json", DIVIDER)
        third = self.write("c/led-2.json", LED)
        code, _, error = self.run_cli(
            ["batch", first, second, third, "--out-dir", self.out])
        self.assertEqual(0, code, error)
        self.assertEqual(
            {"led.svg", "led-2.svg", "led-2-2.svg"},
            {path.name for path in self.out.iterdir()},
        )

    def test_duplicate_inputs_are_skipped_not_failed(self):
        led = self.write("netlists/led.json", LED)
        code, output, _ = self.run_cli(
            ["batch", led, led, self.root / "netlists", "--out-dir", self.out])
        self.assertEqual(0, code)
        self.assertTrue((self.out / "led.svg").is_file())
        self.assertIn("Summary: 1 succeeded, 0 failed, 2 skipped (3 total).", output)

    def test_existing_output_needs_force_and_is_left_untouched(self):
        led = self.write("led.json", LED)
        self.out.mkdir()
        existing = self.out / "led.svg"
        existing.write_text("previous", encoding="utf-8")

        code, output, _ = self.run_cli(["batch", led, "--out-dir", self.out])
        self.assertEqual(1, code)
        self.assertIn("--force", output)
        self.assertEqual("previous", existing.read_text(encoding="utf-8"))

        code, _, error = self.run_cli(
            ["batch", led, "--out-dir", self.out, "--force"])
        self.assertEqual(0, code, error)
        self.assertIn("<svg", existing.read_text(encoding="utf-8"))

    def test_failed_render_with_force_preserves_existing_output(self):
        bad = self.write("led.json", INVALID)
        self.out.mkdir()
        existing = self.out / "led.svg"
        existing.write_text("previous", encoding="utf-8")
        code, _, _ = self.run_cli(
            ["batch", bad, "--out-dir", self.out, "--force"])
        self.assertEqual(1, code)
        self.assertEqual("previous", existing.read_text(encoding="utf-8"))

    def test_output_must_not_replace_its_input(self):
        led = self.write("led.json", LED)
        before = led.read_text(encoding="utf-8")
        code, output, _ = self.run_cli(
            ["batch", led, "--format", "json", "--out-dir", self.root, "--force"])
        self.assertEqual(1, code)
        self.assertIn("overwrite the input", output)
        self.assertEqual(before, led.read_text(encoding="utf-8"))

    def test_fail_fast_skips_remaining_inputs(self):
        bad = self.write("bad.json", INVALID)
        led = self.write("led.json", LED)
        code, output, _ = self.run_cli(
            ["batch", bad, led, "--out-dir", self.out, "--fail-fast"])
        self.assertEqual(1, code)
        self.assertFalse((self.out / "led.svg").exists())
        self.assertIn("SKIPPED", output)
        self.assertIn("Summary: 0 succeeded, 1 failed, 1 skipped (2 total).", output)

    def test_missing_path_and_empty_directory_are_failures(self):
        empty = self.root / "empty"
        empty.mkdir()
        led = self.write("led.json", LED)
        code, output, _ = self.run_cli(
            ["batch", self.root / "missing.json", empty, led,
             "--out-dir", self.out])
        self.assertEqual(1, code)
        self.assertTrue((self.out / "led.svg").is_file())
        self.assertIn("does not exist", output)
        self.assertIn("No JSON netlist files", output)
        self.assertIn("Summary: 1 succeeded, 2 failed, 0 skipped (3 total).", output)

    def test_empty_directory_alone_fails_without_creating_output(self):
        empty = self.root / "empty"
        empty.mkdir()
        (empty / "notes.txt").write_text("hi", encoding="utf-8")
        code, _, _ = self.run_cli(["batch", empty, "--out-dir", self.out])
        self.assertEqual(1, code)
        self.assertFalse(self.out.exists())

    def test_quiet_suppresses_success_lines_but_keeps_summary(self):
        led = self.write("led.json", LED)
        bad = self.write("bad.json", INVALID)
        code, output, _ = self.run_cli(
            ["batch", led, bad, "--out-dir", self.out, "--quiet"])
        self.assertEqual(1, code)
        self.assertNotIn("OK ", output)
        self.assertIn("FAILED", output)
        self.assertIn("Summary:", output)


class TestBatchValidateOnly(BatchTestCase):
    def test_validate_only_writes_nothing_and_matches_validate_semantics(self):
        led = self.write("led.json", LED)
        warning = self.write("warning.json", WARNING_ONLY)
        short = self.write("short.json", SHORT)
        invalid = self.write("invalid.json", INVALID)
        code, output, _ = self.run_cli(
            ["batch", led, warning, short, invalid,
             "--validate-only", "--out-dir", self.out])
        self.assertEqual(1, code)
        self.assertFalse(self.out.exists())
        # Warnings alone pass, like `circuit validate`; electrical errors fail.
        self.assertIn("Summary: 2 succeeded, 2 failed, 0 skipped (4 total).", output)

    def test_validate_only_all_valid_exits_zero(self):
        self.write("netlists/led.json", LED)
        self.write("netlists/divider.json", DIVIDER)
        code, output, _ = self.run_cli(
            ["batch", self.root / "netlists", "--validate-only"])
        self.assertEqual(0, code)
        self.assertIn("2 succeeded", output)
        self.assertFalse((self.root / "batch-output").exists())


class TestBatchJsonSummary(BatchTestCase):
    def test_json_summary_reports_counts_and_per_file_status(self):
        led = self.write("led.json", LED)
        bad = self.write("bad.json", INVALID)
        code, output, error = self.run_cli(
            ["batch", led, bad, led, "--out-dir", self.out, "--json"])
        self.assertEqual(1, code)
        self.assertEqual("", error)
        payload = json.loads(output)
        self.assertFalse(payload["ok"])
        self.assertFalse(payload["validate_only"])
        self.assertEqual("svg", payload["format"])
        self.assertEqual(
            {"succeeded": 1, "failed": 1, "skipped": 1, "total": 3},
            payload["summary"],
        )
        statuses = [item["status"] for item in payload["results"]]
        self.assertEqual(["ok", "failed", "skipped"], statuses)
        self.assertTrue(payload["results"][0]["output"].endswith("led.svg"))
        self.assertIsNone(payload["results"][0]["error"])
        self.assertTrue(payload["results"][1]["error"])

    def test_json_option_error_keeps_summary_shape(self):
        led = self.write("led.json", LED)
        code, output, _ = self.run_cli(
            ["batch", led, "--format", "json", "--color", "#FF0000",
             "--out-dir", self.out, "--json"])
        self.assertEqual(1, code)
        payload = json.loads(output)
        self.assertFalse(payload["ok"])
        self.assertIn("--color", payload["error"])
        self.assertEqual([], payload["results"])
        self.assertFalse(self.out.exists())


class TestBatchFunctionAndParser(BatchTestCase):
    def test_run_batch_is_usable_without_argparse(self):
        led = self.write("led.json", LED)
        result = run_batch([led], out_dir=self.out)
        self.assertTrue(result.ok)
        self.assertEqual(0, result.exit_code)
        self.assertEqual(1, result.succeeded)
        self.assertTrue((self.out / "led.svg").is_file())

    def test_run_batch_rejects_batch_level_option_errors(self):
        led = self.write("led.json", LED)
        with self.assertRaises(ValueError):
            run_batch([], out_dir=self.out)
        with self.assertRaises(ValueError):
            run_batch([led], out_dir=self.out, output_format="bmp")
        with self.assertRaises(ValueError):
            run_batch([led], out_dir=led)  # output directory is a file

    def test_batch_help_topic_and_missing_paths(self):
        code, output, _ = self.run_cli(["help", "batch"])
        self.assertEqual(0, code)
        self.assertIn("--validate-only", output)
        self.assertIn("--recursive", output)

        output_io, error_io = io.StringIO(), io.StringIO()
        with redirect_stdout(output_io), redirect_stderr(error_io):
            with self.assertRaises(SystemExit) as caught:
                main(["batch"])
        self.assertEqual(2, caught.exception.code)


if __name__ == "__main__":
    unittest.main()
