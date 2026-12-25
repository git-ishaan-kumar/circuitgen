import asyncio
import json
from pathlib import Path
from threading import Event
from unittest.mock import patch

import pytest
from textual.widgets import Select, Static

from circuitgen.ai import ProviderRequestError
from circuitgen._exports import ExportDiagnostic, ExportError
from circuitgen.tui.screens.edit import EditScreen
from circuitgen.tui.app import CircuitGenApp
from circuitgen.values import normalize_netlist_values
from circuitgen.tui.screens.confirm_dialog import OverwriteModal
from circuitgen.tui.screens.export import ExportScreen
from circuitgen.tui.screens.generate import GenerateScreen, GenerationProgress
from circuitgen.tui.screens.render import RenderFileScreen, RenderPasteScreen, RenderSuccessScreen
from circuitgen.tui.screens.settings import ProviderSettings
from circuitgen.tui.services.config import AppConfig, ConfigService
from circuitgen.tui.services.credentials import CredentialService
from circuitgen.tui.widgets import EnhancedInput, JsonEditor, SelectableMenu


PROMPT = "A 9V battery connected to a red LED through a 330Ω resistor."


def mock_netlist(*args, on_model=None, **kwargs):
    if on_model:
        on_model("mock-actual-model")
    return {
        "components": [
            {"id": "B1", "type": "battery", "value": "9V"},
            {"id": "R1", "type": "resistor", "value": "330Ω"},
            {"id": "D1", "type": "led", "value": "red"},
        ],
        "nets": [
            {"name": "VCC", "pins": ["B1.p", "R1.a"]},
            {"name": "SIGNAL", "pins": ["R1.b", "D1.a"]},
            {"name": "GND", "pins": ["D1.b", "B1.n"]},
        ],
    }


@pytest.fixture
def config(tmp_path):
    config = AppConfig(onboarding_status="completed", default_provider="gemini",
                       explicit_model="gemini-2.5-flash", default_output_dir=str(tmp_path),
                       save_netlist=True)
    with (
        patch.object(ConfigService, "load", return_value=config),
        patch.object(CredentialService, "resolve_key", return_value=("fake-key", "environment")),
        patch("circuitgen.tui.screens.generate.ModelService.discover_models",
              return_value=["gemini-2.5-flash"]),
    ):
        yield config


async def select(app, pilot, key):
    menu = app.screen.query_one(SelectableMenu)
    menu.selected_index = next(i for i, item in enumerate(menu.items) if item.key == key)
    menu.focus()
    await pilot.press("enter")
    await pilot.pause()


async def open_generate(app, pilot):
    await select(app, pilot, "generate")
    page = app.screen
    assert isinstance(page, GenerateScreen)
    page.query_one(JsonEditor).text = PROMPT
    page.query_one("#generate-filename", EnhancedInput).value = "led"
    return page


def test_generate_reviews_before_export_and_preserves_image_preferences(config, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    config.auto_open = True

    async def run():
        app = CircuitGenApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await open_generate(app, pilot)
            app.screen.query_one("#generate-directory", EnhancedInput).value = ""
            await select(app, pilot, "generate")
            await app.workers.wait_for_complete()
            await pilot.pause()
            review = app.screen
            assert isinstance(review, EditScreen)
            assert review.config.explicit_model == "mock-actual-model"
            assert json.loads(review.query_one(JsonEditor).text) == mock_netlist()
            assert not (tmp_path / "led.svg").exists()
            await select(app, pilot, "export")
            await save_export(app, pilot)
            await select(app, pilot, "back")
            assert app.screen is review

    with (
        patch("circuitgen.tui.screens.generate.generate_netlist", side_effect=mock_netlist) as request,
        patch.object(CircuitGenApp, "wait_for_refresh",
                     side_effect=AssertionError("App message pump has no task")),
        patch("circuitgen.tui.screens.render.open_file_in_system_viewer", return_value=(True, "")) as viewer,
    ):
        asyncio.run(run())
    assert request.call_args.args == (PROMPT,)
    assert (tmp_path / "led.svg").read_text(encoding="utf-8").startswith("<svg")
    assert json.loads((tmp_path / "led.json").read_text(encoding="utf-8")) == mock_netlist()
    viewer.assert_called_once_with(tmp_path / "led.svg")


def test_generate_keeps_review_when_render_fails(config, tmp_path):
    async def run():
        app = CircuitGenApp()
        async with app.run_test(size=(80, 24)) as pilot:
            await open_generate(app, pilot)
            await select(app, pilot, "generate")
            await app.workers.wait_for_complete()
            await pilot.pause()
            review = app.screen
            assert isinstance(review, EditScreen)
            await select(app, pilot, "export")
            await save_export(app, pilot)
            assert "route failed" in str(app.screen.query_one("#export-status", Static).content)
            assert not (tmp_path / "led.svg").exists()
            await select(app, pilot, "back")
            assert app.screen is review
            assert review.data == mock_netlist()

    with (
        patch("circuitgen.tui.screens.generate.generate_netlist", side_effect=mock_netlist),
        patch("circuitgen.tui.screens.export.encode_netlist",
              side_effect=ExportError(ExportDiagnostic("layout_error", "route failed"))),
    ):
        asyncio.run(run())


def test_fatal_traceback_omits_local_values():
    app = CircuitGenApp()

    def crash(api_key):
        with patch.object(app, "bell"), patch.object(app, "_close_messages_no_wait"):
            try:
                raise RuntimeError("Unexpected worker failure")
            except RuntimeError:
                app._fatal_error()

    api_key = "synthetic-local-credential"
    crash(api_key)

    report = "".join(segment.text for renderable in app._exit_renderables
                     for segment in app.console.render(renderable))
    assert "Unexpected worker failure" in report
    assert api_key not in report


def test_cancel_delayed_generation_preserves_draft(config, tmp_path):
    started, finish, returned = Event(), Event(), Event()

    def slow(*args, **kwargs):
        started.set()
        finish.wait(5)
        returned.set()
        return mock_netlist()

    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            page = await open_generate(app, pilot)
            directory = tmp_path / "new-output"
            page.query_one("#generate-directory", EnhancedInput).value = str(directory)
            await select(app, pilot, "generate")
            try:
                assert await asyncio.to_thread(started.wait, 2)
                assert isinstance(app.screen, GenerationProgress)
                checkpoint = app.screen.query_one(".generation-checkpoint.complete", Static)
                assert str(checkpoint.content) == "✓ Check model"
                assert checkpoint.styles.color.hex.upper() == "#4ADE80"
                segment = app.screen.query_one(".generation-segment.complete", Static)
                assert segment.styles.background.hex.upper() == "#4ADE80"
                assert str(app.screen.query_one(".generation-checkpoint.current", Static).content) == "Get netlist"
                assert "Waiting for the provider" in str(app.screen.query_one("#generation-stage", Static).content)
                await pilot.press("escape")
                assert "cancelled" in str(page.query_one("#generate-status", Static).content)
                assert not page.query_one(JsonEditor).disabled
                assert page.query_one(JsonEditor).text == PROMPT
                assert page.query_one("#generate-filename", EnhancedInput).value == "led"
            finally:
                finish.set()
            assert await asyncio.to_thread(returned.wait, 2)
            await pilot.pause()
            assert app.screen is page
            assert not directory.exists()

    with patch("circuitgen.tui.screens.generate.generate_netlist", side_effect=slow):
        asyncio.run(run())


def test_generate_changes_provider_and_retries(config, tmp_path):
    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            page = await open_generate(app, pilot)
            await select(app, pilot, "provider")
            assert isinstance(app.screen, ProviderSettings)
            app.screen.query_one("#default-provider", Select).value = "openai"
            await pilot.pause()
            app.screen.query_one("#default-model", EnhancedInput).value = "mock-custom-model"
            await select(app, pilot, "save")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert app.screen is page
            assert page.config.default_provider == "openai"
            assert page.config.explicit_model == "mock-custom-model"
            assert config.default_provider == "gemini"

            await select(app, pilot, "generate")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert "rejected the API key" in str(page.query_one("#generate-status", Static).content)
            assert page.query_one(JsonEditor).text == PROMPT
            assert not (tmp_path / "led.svg").exists()

            await select(app, pilot, "generate")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, EditScreen)

    with (
        patch("circuitgen.tui.screens.settings.ModelService.discover_models", return_value=["mock-custom-model"]),
        patch("circuitgen.tui.screens.generate.generate_netlist",
              side_effect=[ProviderRequestError("Denied", status=401), mock_netlist()]) as request,
    ):
        asyncio.run(run())
    assert request.call_count == 2
    assert request.call_args.kwargs["provider"] == "openai"
    assert request.call_args.kwargs["model"] == "mock-custom-model"


def test_generate_guards_existing_output(config, tmp_path):
    target = tmp_path / "led.svg"
    target.write_text("existing", encoding="utf-8")

    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            await open_generate(app, pilot)
            await select(app, pilot, "generate")
            await app.workers.wait_for_complete()
            await pilot.pause()
            await select(app, pilot, "export")
            page = app.screen
            await select(app, pilot, "save")
            assert isinstance(app.screen, OverwriteModal)
            await pilot.press("escape")
            assert app.screen is page
            assert target.read_text(encoding="utf-8") == "existing"

    with patch("circuitgen.tui.screens.generate.generate_netlist", side_effect=mock_netlist) as request:
        asyncio.run(run())
    request.assert_called_once()


def test_quit_does_not_wait_for_provider_or_save(config, tmp_path):
    started, finish, returned = Event(), Event(), Event()

    def slow(*args, **kwargs):
        started.set()
        finish.wait(5)
        returned.set()
        return mock_netlist()

    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            await open_generate(app, pilot)
            await select(app, pilot, "generate")
            assert await asyncio.to_thread(started.wait, 2)
            assert not returned.is_set()
            # Measure Ctrl+Q through teardown, excluding startup and navigation.
            loop = asyncio.get_running_loop()
            quit_started = loop.time()
            await pilot.press("ctrl+q")
            assert not app.is_running
        assert loop.time() - quit_started < 3

    with patch("circuitgen.tui.screens.generate.generate_netlist", side_effect=slow):
        try:
            asyncio.run(asyncio.wait_for(run(), 30))
            assert not returned.is_set()
        finally:
            finish.set()
    assert list(tmp_path.iterdir()) == []


def test_generate_requires_key_without_discarding_draft(config):
    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            page = await open_generate(app, pilot)
            await select(app, pilot, "generate")
            assert app.screen is page and page.query_one(JsonEditor).text == PROMPT
            assert "Add an API key" in str(page.query_one("#generate-status", Static).content)

    with (
        patch.object(CredentialService, "resolve_key", return_value=(None, "none")),
        patch("circuitgen.tui.screens.generate.generate_netlist") as request,
    ):
        asyncio.run(run())
    request.assert_not_called()


def test_generate_blocks_model_missing_from_key_catalog(config):
    config.model_mode = "manual"
    config.explicit_model = "not-listed"

    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            page = await open_generate(app, pilot)
            await select(app, pilot, "generate")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert app.screen is page
            assert "not listed for this API key" in str(page.query_one("#generate-status", Static).content)

    with patch("circuitgen.tui.screens.generate.generate_netlist") as request:
        asyncio.run(run())
    request.assert_not_called()


def test_output_folder_blocked_by_file_is_reported_before_request(config, tmp_path):
    blocking_file = tmp_path / "existing-file"
    blocking_file.write_text("original", encoding="utf-8")

    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            page = await open_generate(app, pilot)
            page.query_one("#generate-directory", EnhancedInput).value = str(blocking_file / "output")
            await select(app, pilot, "generate")
            assert app.screen is page
            assert "blocking the output folder" in str(page.query_one("#generate-status", Static).content)

    with patch("circuitgen.tui.screens.generate.generate_netlist") as request:
        asyncio.run(run())
    request.assert_not_called()
    assert blocking_file.read_text(encoding="utf-8") == "original"


async def save_export(app, pilot):
    await select(app, pilot, "save")
    await app.workers.wait_for_complete()
    await pilot.pause()


def test_review_accept_discard_undo_and_export(config, tmp_path, monkeypatch):
    from circuitgen import EditChange, EditResult
    from circuitgen.erc import check_electrical_rules

    original = mock_netlist()

    def propose(netlist, instruction, **kwargs):
        if instruction == "fail":
            raise ProviderRequestError("timeout", kind="timeout")
        candidate = json.loads(json.dumps(netlist))
        before = dict(candidate["components"][1])
        candidate["components"][1]["value"] = instruction
        change = EditChange("component", "R1", before, candidate["components"][1])
        return EditResult(candidate, (change,), check_electrical_rules(candidate))

    monkeypatch.setattr("circuitgen.tui.screens.edit.edit", propose)

    async def run():
        app = CircuitGenApp()
        async with app.run_test(size=(80, 24)) as pilot:
            source = tmp_path / "source.json"
            source.write_text(json.dumps(original), encoding="utf-8")
            loaded = RenderFileScreen()
            await app.push_screen(loaded)
            loaded.query_one("#render-input-file", EnhancedInput).value = str(source)
            loaded.query_one("#render-filename", EnhancedInput).value = "refined"
            await select(app, pilot, "edit")
            await app.workers.wait_for_complete()
            await pilot.pause()
            review = app.screen
            assert isinstance(review, EditScreen)
            assert review.source == source
            field = review.query_one("#edit-instruction", EnhancedInput)
            for value, action in (("220 ohms", "accept"), ("470 ohms", "accept"),
                                  ("2 kohms", "discard"), ("fail", None)):
                field.value = value
                await select(app, pilot, "edit")
                await app.workers.wait_for_complete()
                await pilot.pause()
                if action:
                    diff = review.query_one("#edit-diff", Static).content
                    assert value in diff.plain
                    assert any(span.style == app.theme_variables["success"] for span in diff.spans)
                    assert any(span.style == app.theme_variables["error"] for span in diff.spans)
                    await select(app, pilot, action)
                else:
                    assert "timed out" in str(review.query_one("#edit-status", Static).content)
            assert review.data["components"][1]["value"] == "470 ohms"
            await select(app, pilot, "undo")
            assert review.data["components"][1]["value"] == "220 ohms"
            await select(app, pilot, "export")
            app.screen.query_one(Select).value = "json"
            await pilot.pause()
            await save_export(app, pilot)
            assert json.loads(source.read_text(encoding="utf-8")) == original
            saved = json.loads((tmp_path / "refined.json").read_text(encoding="utf-8"))
            assert saved["components"][1]["value"] == "220 ohms"

    asyncio.run(run())


def test_review_cancel_ignores_late_proposal(config, tmp_path, monkeypatch):
    started, release = Event(), Event()
    original = mock_netlist()

    def slow(*args, **kwargs):
        started.set()
        release.wait(3)
        raise ProviderRequestError("late timeout", kind="timeout")

    monkeypatch.setattr("circuitgen.tui.screens.edit.edit", slow)

    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            page = EditScreen(original, str(tmp_path), "edited", selected="json")
            await app.push_screen(page)
            page.query_one("#edit-instruction", EnhancedInput).value = "Change R1"
            try:
                await select(app, pilot, "edit")
                assert await asyncio.to_thread(started.wait, 2)
                await pilot.press("escape")
                await app.workers.wait_for_complete()
            finally:
                release.set()
            await pilot.pause()
            assert app.screen is page
            assert page.data == original and page.pending is None
            assert "cancelled" in str(page.query_one("#edit-status", Static).content)
            assert not page.query_one("#edit-instruction", EnhancedInput).disabled

    asyncio.run(run())


def test_generate_export_recover_from_unsupported_component(config, tmp_path):
    async def run():
        app = CircuitGenApp()
        async with app.run_test(size=(80, 24)) as pilot:
            page = await open_generate(app, pilot)
            assert "export" not in [item.key for item in page.query_one(SelectableMenu).items]
            page.query_one(Select).value = "spice"
            await pilot.pause()
            assert page.query_one("#generate-filename", EnhancedInput).value == "led.cir"
            await select(app, pilot, "generate")
            await app.workers.wait_for_complete()
            await pilot.pause()
            review = app.screen
            assert isinstance(review, EditScreen)
            await select(app, pilot, "export")
            assert isinstance(app.screen, ExportScreen)
            fmt = app.screen.query_one(Select)
            assert fmt.value == "spice"
            await pilot.pause()
            app.screen.query_one("#reference-net", EnhancedInput).value = "GND"
            await save_export(app, pilot)
            assert "missing_model: D1" in str(app.screen.query_one("#export-status", Static).render())
            assert not (tmp_path / "led.cir").exists()
            fmt.value = "json"
            await pilot.pause()
            assert not app.screen.query_one("#spice-options").display
            await save_export(app, pilot)
            assert json.loads((tmp_path / "led.json").read_text(encoding="utf8")) == mock_netlist()
            assert not (tmp_path / "led.svg").exists()
            await select(app, pilot, "back")
            assert app.screen is review
            await select(app, pilot, "back")
            assert app.screen is page
            assert page.query_one(JsonEditor).text == PROMPT

    with patch("circuitgen.tui.screens.generate.generate_netlist", side_effect=mock_netlist) as request:
        asyncio.run(run())
    request.assert_called_once()


def test_export_loaded_netlist(config, tmp_path):
    source = tmp_path / "filter.json"
    source.write_bytes((Path(__file__).parents[1] / "examples/rc_low_pass.json").read_bytes())

    async def run():
        app = CircuitGenApp()
        async with app.run_test(size=(100, 36)) as pilot:
            await app.push_screen(RenderFileScreen())
            app.screen.query_one("#render-input-file", EnhancedInput).value = str(source)
            app.screen.query_one("#render-filename", EnhancedInput).value = "filter.svg"
            app.screen.query_one(Select).value = "json"
            await pilot.pause()
            await select(app, pilot, "render")
            await app.workers.wait_for_complete()
            await pilot.pause()
            page = app.screen
            assert isinstance(page, ExportScreen)
            await save_export(app, pilot)
            status = page.query_one("#export-status", Static)
            assert "source netlist" in str(status.render())
            filename = page.query_one("#export-filename", EnhancedInput)
            filename.value = "filter.bad"
            await save_export(app, pilot)
            assert "Unknown extension" in str(status.render())
            filename.value = "filter.json"
            fmt = page.query_one(Select)
            fmt.value = "spice"
            await pilot.pause()
            assert page.query_one("#spice-options").display
            page.query_one("#reference-net", EnhancedInput).value = "RETURN"
            await save_export(app, pilot)
            assert "phase" in str(status.render())
            page.phases["V1"].value = "-45"
            await save_export(app, pilot)
            assert "AC " in (tmp_path / "filter.cir").read_text()
            assert "-45" in (tmp_path / "filter.cir").read_text()
            fmt.value = "kicad"
            await pilot.pause()
            await save_export(app, pilot)
            assert "(kicad_sch" in (tmp_path / "filter.kicad_sch").read_text(encoding="utf8")
            fmt.value = "svg"
            await pilot.pause()
            await save_export(app, pilot)
            assert "<svg" in (tmp_path / "filter.svg").read_text(encoding="utf8")

    asyncio.run(run())


def test_paste_cancel_export(config, tmp_path):
    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            page = RenderPasteScreen(initial_json=json.dumps(mock_netlist()))
            await app.push_screen(page)
            page.query_one("#render-paste-filename", EnhancedInput).value = "existing"
            app.screen.query_one(Select).value = "json"
            await pilot.pause()
            await select(app, pilot, "render")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert isinstance(app.screen, ExportScreen)
            await select(app, pilot, "save")
            assert isinstance(app.screen, OverwriteModal)
            await pilot.press("escape")
            await pilot.pause()
            assert isinstance(app.screen, ExportScreen)
            await pilot.press("escape")
            await pilot.pause()
            assert app.screen is page
            assert json.loads(page.query_one(JsonEditor).text) == mock_netlist()

    existing = tmp_path / "existing.json"
    existing.write_text("unchanged")
    asyncio.run(run())
    assert existing.read_text() == "unchanged"


def test_cancel_export_during_encoding(config, tmp_path):
    config.output_format = "json"
    from circuitgen._exports import encode_netlist

    started, release, finished = Event(), Event(), Event()

    def slow_encoder(*args, **kwargs):
        started.set()
        try:
            assert release.wait(10)
            return encode_netlist(*args, **kwargs)
        finally:
            finished.set()

    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            await app.push_screen(ExportScreen(mock_netlist(), str(tmp_path), "cancelled"))
            await pilot.pause()
            try:
                await select(app, pilot, "save")
                assert started.is_set()
                await pilot.press("escape")
                await pilot.pause()
                assert not isinstance(app.screen, ExportScreen)
            finally:
                release.set()
            assert await asyncio.to_thread(finished.wait, 5)
            await app.workers.wait_for_complete()
            await pilot.pause()

    with patch("circuitgen.tui.screens.export.encode_netlist", side_effect=slow_encoder):
        asyncio.run(run())
    assert not (tmp_path / "cancelled.json").exists()


def test_export_again_after_save_failure(config, tmp_path):
    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            await app.push_screen(RenderSuccessScreen(
                tmp_path / "led.svg", "", 3, 3, normalize_netlist_values(mock_netlist()),
                export_data=mock_netlist(),
            ))
            await select(app, pilot, "export")
            page = app.screen
            assert isinstance(page, ExportScreen)
            assert page.query_one(Select).value == "svg"
            page.query_one(Select).value = "json"
            await pilot.pause()
            with patch("circuitgen.tui.screens.render.FileIOService.save_output",
                       return_value=(False, "Permission denied")):
                await save_export(app, pilot)
            assert "Permission denied" in str(page.query_one("#export-status", Static).render())
            assert not (tmp_path / "led.json").exists()
            await save_export(app, pilot)
            assert json.loads((tmp_path / "led.json").read_text(encoding="utf8")) == mock_netlist()
            for fmt, signature in (("png", b"\x89PNG"), ("pdf", b"%PDF")):
                page.query_one(Select).value = fmt
                await pilot.pause()
                await save_export(app, pilot)
                assert (tmp_path / f"led.{fmt}").read_bytes().startswith(signature)

    asyncio.run(run())


def test_generate_default_and_one_off_selection(config, tmp_path):
    config.output_format = "kicad"

    async def run():
        app = CircuitGenApp()
        async with app.run_test(size=(80, 24)) as pilot:
            page = await open_generate(app, pilot)
            selector = page.query_one(Select)
            assert selector.value == "kicad"
            selector.focus()
            await pilot.press("enter", "down", "escape")
            await pilot.pause()
            assert app.screen is page and selector.value == "kicad"
            await pilot.press("enter", "home", "enter")
            await select(app, pilot, "generate")
            await app.workers.wait_for_complete()
            await pilot.pause()
            await select(app, pilot, "export")
            assert isinstance(app.screen, ExportScreen)
            assert app.screen.query_one(Select).value == "kicad"
            await save_export(app, pilot)
            assert (tmp_path / "led.kicad_sch").is_file()
            assert not (tmp_path / "led.svg").exists()
            await select(app, pilot, "back")
            await select(app, pilot, "back")
            selector.value = "png"
            await pilot.pause()
            await select(app, pilot, "generate")
            await app.workers.wait_for_complete()
            await pilot.pause()
            await select(app, pilot, "export")
            await save_export(app, pilot)
            assert (tmp_path / "led.png").read_bytes().startswith(b"\x89PNG")
            assert config.output_format == "kicad"

    with patch("circuitgen.tui.screens.generate.generate_netlist", side_effect=mock_netlist):
        asyncio.run(run())


def test_render_default_and_conflict(config, tmp_path):
    config.output_format = "json"

    async def run():
        app = CircuitGenApp()
        async with app.run_test() as pilot:
            page = RenderPasteScreen(initial_json=json.dumps(mock_netlist()))
            await app.push_screen(page)
            await pilot.pause()
            field = page.query_one("#render-paste-filename", EnhancedInput)
            assert field.value == "circuit.json"
            field.focus()
            await pilot.press("tab")
            assert page.query_one(Select).has_focus
            field.value = "wrong.pdf"
            await select(app, pilot, "render")
            await app.workers.wait_for_complete()
            await pilot.pause()
            assert "conflicts" in str(page.query_one("#render-paste-status", Static).render())
            assert not (tmp_path / "wrong.pdf").exists()
            field.value = "copy"
            await select(app, pilot, "render")
            await app.workers.wait_for_complete()
            await pilot.pause()
            await save_export(app, pilot)
            assert json.loads((tmp_path / "copy.json").read_text(encoding="utf8")) == mock_netlist()
            assert config.output_format == "json"

    asyncio.run(run())
