import asyncio
import io
import json
import os
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

from textual.events import Key

from circuitgen.cli import main
from circuitgen import __version__, from_netlist
from circuitgen.tui.app import CircuitGenApp
from circuitgen.tui.screens.generate import GenerateScreen
from circuitgen.tui.screens.help import EXAMPLES, HelpScreen, LED_NETLIST
from circuitgen.tui.screens.home import HomeScreen
from circuitgen.tui.screens.render import RenderPasteScreen
from circuitgen.tui.screens.settings import SettingsScreen
from circuitgen.tui.services.config import AppConfig, ConfigService
from circuitgen.tui.widgets import JsonEditor, SelectableMenu


class TestDirectCommands(unittest.TestCase):
    @staticmethod
    def run_cli(args, input_text=""):
        output = io.StringIO()
        error = io.StringIO()
        with (patch("sys.stdin", io.StringIO(input_text)),
              redirect_stdout(output), redirect_stderr(error)):
            code = main(args)
        return code, output.getvalue(), error.getvalue()

    @staticmethod
    def warning_only_netlist():
        return {
            "components": [
                {"id": "V1", "type": "battery", "value": "9 V"},
                {"id": "V2", "type": "battery", "value": "9 V"},
            ],
            "nets": [
                {"name": "POS", "pins": ["V1.p", "V2.p"]},
                {"name": "RETURN", "pins": ["V1.n", "V2.n"]},
            ],
        }

    def test_validate_json_reports_structure_and_electrical_results(self):
        code, output, error = self.run_cli(["validate", "examples/wheatstone.json", "--json"])
        payload = json.loads(output)
        self.assertEqual(0, code)
        self.assertTrue(payload["valid"])
        self.assertTrue(payload["structural"]["valid"])
        self.assertEqual(6, payload["structural"]["components"])
        self.assertEqual(4, payload["structural"]["nets"])
        self.assertEqual(0, payload["electrical"]["summary"]["errors"])
        self.assertEqual("", error)

    def test_validate_json_returns_failure_for_electrical_errors(self):
        bad_short = {
            "components": [{"id": "V1", "type": "battery", "value": "9 V"}],
            "nets": [{"name": "SHORT", "pins": ["V1.p", "V1.n"]}],
        }
        code, output, error = self.run_cli(
            ["validate", "--stdin", "--json"], json.dumps(bad_short)
        )
        payload = json.loads(output)
        self.assertEqual(1, code)
        self.assertTrue(payload["structural"]["valid"])
        self.assertFalse(payload["valid"])
        self.assertGreater(payload["electrical"]["summary"]["errors"], 0)
        self.assertEqual("", error)

    def test_validate_json_warning_only_netlist_is_valid(self):
        code, output, error = self.run_cli(
            ["validate", "--stdin", "--json"], json.dumps(self.warning_only_netlist())
        )
        payload = json.loads(output)
        self.assertEqual(0, code)
        self.assertTrue(payload["valid"])
        self.assertEqual(0, payload["electrical"]["summary"]["errors"])
        self.assertGreater(payload["electrical"]["summary"]["warnings"], 0)
        self.assertEqual("", error)

    def test_validate_json_structural_and_parse_errors_stay_json_only(self):
        for source in ('{"components": [], "nets": []}', "{"):
            with self.subTest(source=source):
                code, output, error = self.run_cli(
                    ["validate", "--stdin", "--json"], source
                )
                payload = json.loads(output)
                self.assertEqual(1, code)
                self.assertFalse(payload["valid"])
                self.assertFalse(payload["structural"]["valid"])
                self.assertIsNone(payload["electrical"])
                self.assertEqual("", error)

    def test_validate_human_output_is_unchanged_without_json_flag(self):
        code, output, error = self.run_cli(["validate", "examples/wheatstone.json"])
        self.assertEqual(0, code)
        self.assertIn("Netlist structure is valid.", output)
        self.assertNotIn('"structural"', output)
        self.assertEqual("", error)

    def test_erc_command_reports_errors_and_warning_policy(self):
        bad_short = {
            "components": [{"id": "V1", "type": "battery", "value": "9 V"}],
            "nets": [{"name": "SHORT", "pins": ["V1.p", "V1.n"]}],
        }
        code, output, error = self.run_cli(
            ["erc", "--stdin", "--json"], json.dumps(bad_short)
        )
        self.assertEqual(1, code)
        self.assertGreater(json.loads(output)["summary"]["errors"], 0)
        self.assertEqual("", error)

        warning = json.dumps(self.warning_only_netlist())
        code, output, error = self.run_cli(["erc", "--stdin", "--json"], warning)
        self.assertEqual(0, code)
        self.assertGreater(json.loads(output)["summary"]["warnings"], 0)
        self.assertEqual("", error)

        code, output, error = self.run_cli(
            ["erc", "--stdin", "--json", "--fail-on-warning"], warning
        )
        self.assertEqual(1, code)
        self.assertGreater(json.loads(output)["summary"]["warnings"], 0)
        self.assertEqual("", error)

    def test_erc_command_invalid_input_is_json_and_input_error_exit_code(self):
        code, output, error = self.run_cli(["erc", "--stdin", "--json"], "{")
        payload = json.loads(output)
        self.assertEqual(2, code)
        self.assertFalse(payload["ok"])
        self.assertIn("validation_error", payload)
        self.assertEqual("", error)

    def test_render_color_is_validated_and_keeps_saved_component_colors(self):
        config = AppConfig(
            component_color="#FF0000",
            wire_color="#00AA00",
            text_color="#0000FF",
        )
        with (patch.object(ConfigService, "load", return_value=config),
              patch("circuitgen.tui.services.file_io.FileIOService.save_output",
                    return_value=(True, "saved")) as save):
            code, output, error = self.run_cli(
                ["render", "examples/led.json", "--color", "#12ABEF", "-o", "color.svg"]
            )
        self.assertEqual(0, code, error)
        svg = save.call_args.args[0]
        self.assertIn("#12ABEF", svg)
        self.assertIn("stroke:#FF0000", svg)
        self.assertIn("stroke:#00AA00", svg)
        self.assertIn("fill:#0000FF", svg)

    def test_render_color_defaults_to_black_and_rejects_invalid_values(self):
        with (patch("circuitgen.from_netlist", wraps=from_netlist) as render,
              patch("circuitgen.tui.services.file_io.FileIOService.save_output",
                    return_value=(True, "saved"))):
            code, _, error = self.run_cli(["render", "examples/led.json", "-o", "default.svg"])
        self.assertEqual(0, code, error)
        self.assertEqual("#000000", render.call_args.kwargs["color"])

        with patch("circuitgen.tui.services.file_io.FileIOService.save_output") as save:
            code, _, error = self.run_cli(
                ["render", "examples/led.json", "--color", "not-a-color", "-o", "invalid.svg"]
            )
        self.assertEqual(1, code)
        self.assertIn("six-digit hex", error)
        save.assert_not_called()

    def test_generate_color_is_forwarded_and_invalid_color_stops_before_provider(self):
        def generate_netlist(*args, on_model=None, **kwargs):
            if on_model:
                on_model("test-model")
            return LED_NETLIST

        with (patch("circuitgen.ai.generate_netlist", side_effect=generate_netlist),
              patch("circuitgen.tui.services.credentials.CredentialService.resolve_key",
                    return_value=("test-key", "test")),
              patch("circuitgen.from_netlist", wraps=from_netlist) as render,
              patch("circuitgen.tui.services.file_io.FileIOService.save_output",
                    return_value=(True, "saved"))):
            code, _, error = self.run_cli(
                ["generate", "an LED circuit", "--provider", "gemini", "--model", "test-model",
                 "--color", "#aabbcc", "-o", "generated.svg"]
            )
        self.assertEqual(0, code, error)
        self.assertEqual("#aabbcc", render.call_args.kwargs["color"])

        with patch("circuitgen.ai.generate_netlist") as request:
            code, _, error = self.run_cli(
                ["generate", "an LED circuit", "--provider", "gemini", "--model", "test-model",
                 "--color", "xyz"]
            )
        self.assertEqual(1, code)
        self.assertIn("six-digit hex", error)
        request.assert_not_called()

    def test_render_quiet_suppresses_success_summary_but_keeps_warnings(self):
        with patch("circuitgen.tui.services.file_io.FileIOService.save_output",
                   return_value=(True, "saved")):
            code, normal, error = self.run_cli(
                ["render", "examples/wheatstone.json", "-o", "normal.svg"]
            )
            self.assertEqual(0, code, error)
            self.assertIn("Saved ", normal)
            self.assertIn("normal.svg", normal)

            code, quiet, error = self.run_cli(
                ["render", "examples/wheatstone.json", "-q", "-o", "quiet.svg"]
            )
        self.assertEqual(0, code, error)
        self.assertEqual("", quiet)

        with patch("circuitgen.tui.services.file_io.FileIOService.save_output",
                   return_value=(True, "saved")):
            code, output, error = self.run_cli(
                ["render", "--stdin", "--quiet", "-o", "warning.svg"],
                json.dumps(self.warning_only_netlist()),
            )
        self.assertEqual(0, code, error)
        self.assertNotIn("Saved", output)
        self.assertIn("Warning:", output)

    def test_generate_quiet_hides_saved_path_and_model_but_not_errors(self):
        def generate_netlist(*args, on_model=None, **kwargs):
            if on_model:
                on_model("test-model")
            return LED_NETLIST

        with (patch("circuitgen.ai.generate_netlist", side_effect=generate_netlist),
              patch("circuitgen.tui.services.credentials.CredentialService.resolve_key",
                    return_value=("test-key", "test")),
              patch("circuitgen.tui.services.file_io.FileIOService.save_output",
                    return_value=(True, "saved"))):
            code, output, error = self.run_cli(
                ["generate", "an LED circuit", "--provider", "gemini", "--model", "test-model",
                 "--quiet", "-o", "quiet-generated.svg"]
            )
        self.assertEqual(0, code, error)
        self.assertEqual("", output)

        code, output, error = self.run_cli(["render", "missing-quiet-input.json", "--quiet"])
        self.assertEqual(1, code)
        self.assertEqual("", output)
        self.assertIn("Error:", error)

    def test_render_optimize_is_forwarded_only_when_requested(self):
        with (patch("circuitgen.from_netlist", wraps=from_netlist) as render,
              patch("circuitgen.tui.services.file_io.FileIOService.save_output",
                    return_value=(True, "saved")) as save):
            code, _, error = self.run_cli(
                ["render", "examples/layout_optimization.json", "--optimize", "-o", "optimized.svg"]
            )
        self.assertEqual(0, code, error)
        self.assertTrue(render.call_args.kwargs["optimize"])
        self.assertTrue(save.call_args.args[0].startswith("<svg"))

        with (patch("circuitgen.from_netlist", wraps=from_netlist) as render,
              patch("circuitgen.tui.services.file_io.FileIOService.save_output",
                    return_value=(True, "saved"))):
            code, _, error = self.run_cli(["render", "examples/layout_optimization.json", "-o", "default.svg"])
        self.assertEqual(0, code, error)
        self.assertFalse(render.call_args.kwargs["optimize"])

    def test_example_topologies_render(self):
        components = [
            {"id": "B1", "type": "battery", "value": "9V"},
            {"id": "R1", "type": "resistor", "value": ""},
            {"id": "R2", "type": "resistor", "value": ""},
        ]
        series = [
            {"name": "POS", "pins": ["B1.p", "R1.a"]},
            {"name": "MID", "pins": ["R1.b", "R2.a"]},
            {"name": "GND", "pins": ["R2.b", "B1.n"]},
        ]
        parallel = [
            {"name": "POS", "pins": ["B1.p", "R1.a", "R2.a"]},
            {"name": "GND", "pins": ["B1.n", "R1.b", "R2.b"]},
        ]
        for nets in (series, parallel):
            self.assertIn("<svg", from_netlist({"components": components, "nets": nets}, output=None).svg)

    def test_help_and_version_are_noninteractive(self):
        output = io.StringIO()
        with redirect_stdout(output):
            with self.assertRaises(SystemExit) as caught:
                main(["--help"])
        self.assertEqual(caught.exception.code, 0)
        self.assertIn("render", output.getvalue())
        output = io.StringIO()
        with redirect_stdout(output):
            with self.assertRaises(SystemExit) as caught:
                main(["--version"])
        self.assertEqual(caught.exception.code, 0)
        self.assertEqual(f"CircuitGen {__version__}\n", output.getvalue())

    def test_erc_is_available_in_command_help(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(0, main(["help", "erc"]))
        self.assertIn("--fail-on-warning", output.getvalue())

    def test_symbols_is_available_in_command_help(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(0, main(["help", "symbols"]))
        self.assertIn("--json", output.getvalue())
        self.assertIn("--no-color", output.getvalue())

    def test_symbols_json_and_text_output(self):
        code, output, error = self.run_cli(["symbols", "--json"])
        symbols = json.loads(output)
        self.assertEqual(0, code)
        self.assertIn("resistor", symbols)
        self.assertEqual("", error)

        code, output, error = self.run_cli(["symbols"])
        self.assertEqual(0, code)
        self.assertIn("resistor\n", output)
        self.assertEqual("", error)

    def test_validate_stdin_exit_codes(self):
        output = io.StringIO()
        with patch("sys.stdin", io.StringIO(json.dumps(LED_NETLIST))), redirect_stdout(output):
            self.assertEqual(main(["validate", "--stdin", "--no-color"]), 0)
        self.assertIn("valid", output.getvalue())
        error = io.StringIO()
        with patch("sys.stdin", io.StringIO("{")), redirect_stderr(error):
            self.assertEqual(main(["validate", "--stdin"]), 1)
        self.assertIn("line 1, column 2", error.getvalue())

    def test_render_stdin_uses_library_and_atomic_writer(self):
        output = io.StringIO()
        with (patch("sys.stdin", io.StringIO(json.dumps(LED_NETLIST))),
              patch("circuitgen.tui.services.file_io.FileIOService.save_output",
                    return_value=(True, "saved")) as save,
              redirect_stdout(output)):
            self.assertEqual(main(["render", "--stdin", "-o", "phase13-test.svg"]), 0)
        self.assertTrue(save.call_args.args[0].startswith("<svg"))
        self.assertIn("Saved", output.getvalue())

    def test_existing_file_needs_force(self):
        error = io.StringIO()
        with (patch("sys.stdin", io.StringIO(json.dumps(LED_NETLIST))),
              patch("pathlib.Path.exists", return_value=True), redirect_stderr(error)):
            self.assertEqual(main(["render", "--stdin", "-o", "existing.svg"]), 1)
        self.assertIn("--force", error.getvalue())

    def test_generate_reports_actual_model(self):
        def netlist(*args, on_model=None, **kwargs):
            on_model("model-used")
            return LED_NETLIST
        output = io.StringIO()
        with (patch("circuitgen.ai.generate_netlist", side_effect=netlist),
              patch.object(ConfigService, "load", return_value=AppConfig()),
              patch("circuitgen.tui.services.file_io.FileIOService.save_output",
                    return_value=(True, "saved")), redirect_stdout(output)):
            self.assertEqual(main(["generate", EXAMPLES["led"][1], "--provider", "gemini",
                                   "--model", "test-model", "-o", "phase13-test.svg"]), 0)
        self.assertIn("Model: model-used", output.getvalue())

    def test_generate_requires_provider_and_model_without_settings(self):
        error = io.StringIO()
        with (patch.object(ConfigService, "load", return_value=AppConfig()),
              redirect_stderr(error)):
            self.assertEqual(main(["generate", EXAMPLES["led"][1]]), 1)
        self.assertIn("Choose a provider", error.getvalue())

        error = io.StringIO()
        with (patch.object(ConfigService, "load", return_value=AppConfig()),
              redirect_stderr(error)):
            self.assertEqual(main(["generate", EXAMPLES["led"][1], "--provider", "gemini"]), 1)
        self.assertIn("Choose a model", error.getvalue())

    def test_config_show_omits_keys(self):
        output = io.StringIO()
        with (patch.object(ConfigService, "load", return_value=AppConfig()),
              redirect_stdout(output)):
            self.assertEqual(main(["config", "--show"]), 0)
        data = json.loads(output.getvalue())
        self.assertEqual(data["default_provider"], "")
        self.assertFalse(any("key" in field for field in data))


class TestHelpNavigation(unittest.TestCase):
    def test_commands_menu_opens_erc_and_symbols_help(self):
        async def run():
            with patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed")):
                app = CircuitGenApp()
                async with app.run_test(size=(80, 24)) as pilot:
                    app.push_screen(HelpScreen("commands"))
                    await pilot.pause()
                    menu = app.screen.query_one(SelectableMenu)
                    keys = [item.key for item in menu.items]
                    self.assertIn("command:erc", keys)
                    self.assertIn("command:symbols", keys)

                    for name, expected in (("erc", "--fail-on-warning"),
                                           ("symbols", "--json")):
                        menu.selected_index = keys.index(f"command:{name}")
                        menu.focus()
                        await pilot.press("enter")
                        await pilot.pause()
                        self.assertEqual(app.screen.topic, f"command:{name}")
                        body = str(app.screen.query_one(".help-body").render())
                        self.assertIn(expected, body)
                        self.assertIn("Exit:", body)
                        await pilot.press("escape")
                        await pilot.pause()
        asyncio.run(run())

    def test_no_color_environment_is_respected(self):
        async def run():
            with (patch.dict(os.environ, {"NO_COLOR": "1"}),
                  patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed"))):
                app = CircuitGenApp()
                async with app.run_test(size=(80, 24)):
                    self.assertTrue(app._plain_colors)
        asyncio.run(run())

    def test_all_help_topics_open_at_small_terminal_size(self):
        async def run():
            with patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed",
                                                                             terminal_colors="none")):
                app = CircuitGenApp()
                async with app.run_test(size=(80, 24)) as pilot:
                    for topic in ("start", "commands", "shortcuts", "examples", "trouble", "docs"):
                        app.push_screen(HelpScreen(topic))
                        await pilot.pause()
                        self.assertEqual(app.screen.topic, topic)
                        self.assertTrue(app.screen.query_one(SelectableMenu).items)
                        await pilot.press("escape")
                        await pilot.pause()
        asyncio.run(run())

    def test_example_copy_uses_plain_description(self):
        async def run():
            with patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed")):
                app = CircuitGenApp()
                async with app.run_test(size=(80, 24)) as pilot:
                    app.push_screen(HelpScreen("example:led"))
                    await pilot.pause()
                    with patch.object(app, "copy_to_clipboard") as copy:
                        menu = app.screen.query_one(SelectableMenu)
                        menu.selected_index = 1
                        menu.focus()
                        await pilot.press("enter")
                        await pilot.pause()
                        copy.assert_called_once_with(EXAMPLES["led"][1])
        asyncio.run(run())

    def test_ctrl_q_exits_help(self):
        async def run():
            with patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed")):
                app = CircuitGenApp()
                async with app.run_test(size=(80, 24)) as pilot:
                    await app.push_screen(HelpScreen("shortcuts"))
                    await pilot.pause()
                    self.assertIsInstance(app.screen, HelpScreen)
                    self.assertTrue(app.is_running)
                    # Pilot.press waits on the animator after dispatch, but quitting
                    # can stop it mid-animation. Observe the app lifecycle instead.
                    self.assertTrue(app.post_message(Key("ctrl+q", None)))
                    loop = asyncio.get_running_loop()
                    deadline = loop.time() + 3
                    while app.is_running and loop.time() < deadline:
                        await asyncio.sleep(0.01)
                    self.assertFalse(app.is_running)
        asyncio.run(run())

    def test_question_mark_stays_in_editor(self):
        async def run():
            with patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed")):
                app = CircuitGenApp()
                async with app.run_test(size=(80, 24)) as pilot:
                    app.push_screen(GenerateScreen())
                    await pilot.pause()
                    editor = app.screen.query_one(JsonEditor)
                    editor.focus()
                    await pilot.press("?")
                    await pilot.pause()
                    self.assertEqual(editor.text, "?")
                    self.assertIsInstance(app.screen, GenerateScreen)
        asyncio.run(run())

    def test_error_help_opens_matching_topic_and_returns(self):
        async def run():
            with patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed")):
                app = CircuitGenApp()
                async with app.run_test(size=(80, 24)) as pilot:
                    app.push_screen(GenerateScreen())
                    await pilot.pause()
                    page = app.screen
                    page.set_status("Selected model is unavailable.")
                    page.query_one(SelectableMenu).focus()
                    await pilot.press("?")
                    await pilot.pause()
                    self.assertEqual(app.screen.topic, "trouble:models")
                    await pilot.press("escape")
                    await pilot.pause()
                    self.assertIs(app.screen, page)
        asyncio.run(run())

    def test_topics_links_and_back_navigation(self):
        async def run():
            with patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed")):
                app = CircuitGenApp()
                async with app.run_test(size=(80, 24)) as pilot:
                    self.assertIsInstance(app.screen, HomeScreen)
                    menu = app.screen.query_one(SelectableMenu)
                    menu.selected_index = [item.key for item in menu.items].index("help")
                    menu.focus()
                    await pilot.press("enter")
                    await pilot.pause()
                    self.assertIsInstance(app.screen, HelpScreen)
                    self.assertEqual(len(app.screen.query_one(SelectableMenu).items), 6)
                    menu = app.screen.query_one(SelectableMenu)
                    menu.selected_index = 0
                    menu.focus()
                    await pilot.press("enter")
                    await pilot.pause()
                    self.assertEqual(app.screen.topic, "start")
                    menu = app.screen.query_one(SelectableMenu)
                    menu.selected_index = 0
                    menu.focus()
                    await pilot.press("enter")
                    await pilot.pause()
                    self.assertIsInstance(app.screen, GenerateScreen)
                    await pilot.press("escape")
                    await pilot.pause()
                    self.assertEqual(app.screen.topic, "start")
                    menu = app.screen.query_one(SelectableMenu)
                    menu.selected_index = 1
                    menu.focus()
                    await pilot.press("enter")
                    await pilot.pause()
                    self.assertIsInstance(app.screen, SettingsScreen)
                    await pilot.press("escape")
                    await pilot.pause()
                    self.assertEqual(app.screen.topic, "start")
        asyncio.run(run())

    def test_example_prefills_generate(self):
        async def run():
            with patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed")):
                app = CircuitGenApp()
                async with app.run_test(size=(80, 24)) as pilot:
                    app.push_screen(HelpScreen("example:led"))
                    await pilot.pause()
                    menu = app.screen.query_one(SelectableMenu)
                    menu.selected_index = 0
                    menu.focus()
                    await pilot.press("enter")
                    await pilot.pause()
                    self.assertIsInstance(app.screen, GenerateScreen)
                    self.assertEqual(app.screen.query_one(JsonEditor).text, EXAMPLES["led"][1])
                    await pilot.press("escape")
                    await pilot.pause()
                    self.assertEqual(app.screen.topic, "example:led")
        asyncio.run(run())

    def test_json_example_opens_render_editor(self):
        async def run():
            with patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed")):
                app = CircuitGenApp()
                async with app.run_test(size=(80, 24)) as pilot:
                    app.push_screen(HelpScreen("example:json"))
                    await pilot.pause()
                    menu = app.screen.query_one(SelectableMenu)
                    menu.selected_index = 0
                    menu.focus()
                    await pilot.press("enter")
                    await pilot.pause()
                    self.assertIsInstance(app.screen, RenderPasteScreen)
                    self.assertEqual(json.loads(app.screen.query_one(JsonEditor).text), LED_NETLIST)
                    await pilot.press("escape")
                    await pilot.pause()
                    self.assertEqual(app.screen.topic, "example:json")
        asyncio.run(run())


if __name__ == "__main__":
    unittest.main()
