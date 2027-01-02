"""Automated Textual Pilot tests for the CircuitGen Home screen, navigation, and modals."""
from __future__ import annotations

import asyncio
import os
from unittest.mock import patch

from textual.widgets._header import HeaderIcon

from circuitgen.tui.app import CircuitGenApp
from circuitgen.tui.screens.color_picker import ColorPicker
from circuitgen.tui.screens.confirm_dialog import QuitModal
from circuitgen.tui.screens.home import HomeScreen
from circuitgen.tui.screens.generate import GenerateScreen
from circuitgen.tui.screens.help import HelpScreen
from circuitgen.tui.screens.settings import SettingsScreen
from circuitgen.tui.services.config import AppConfig, ConfigService
from circuitgen.tui.services.credentials import CredentialService
from circuitgen.tui.widgets.selectable_menu import SelectableMenu
import pytest


@pytest.fixture(autouse=True)
def bypass_onboarding_for_home_tests():
    """Ensure HomeScreen is mounted directly during home screen tests."""
    ConfigService.reset_cache()
    with (
        patch.object(ConfigService, "load", return_value=AppConfig(onboarding_status="completed")),
        patch.object(CredentialService, "is_secure_backend_available", return_value=False),
    ):
        yield
    ConfigService.reset_cache()



def test_home_screen_renders_menu_and_offline_status():
    async def _run():
        with patch.dict(os.environ, {}, clear=True):
            app = CircuitGenApp()
            assert app.ENABLE_COMMAND_PALETTE is False
            async with app.run_test(size=(100, 30)) as pilot:
                assert isinstance(app.screen, HomeScreen)

                # Ensure HeaderIcon (the top-left oval button) is visually removed
                header_icon = app.screen.query_one(HeaderIcon)
                assert header_icon.styles.display == "none"

                menu = app.screen.query_one(SelectableMenu)
                assert menu is not None
                assert len(menu.items) == 6
                assert [item.key for item in menu.items] == [
                    "generate",
                    "edit",
                    "render",
                    "validate",
                    "settings",
                    "help",
                ]
                # Check tagline with "text descriptions"
                tagline = app.screen.query(".tagline").first().render()
                assert "text descriptions or netlists" in str(tagline)

                # Check offline status message
                status_text = app.screen.query(".status-left").first().render()
                assert "AI: Not configured" in str(status_text)

                notice = str(app.screen.query_one("#tui-maintenance-notice").render())
                assert "Maintenance mode" in notice
                assert "CircuitGen Desktop" in notice

                # Verify "render and validate work offline" is removed
                all_text = " ".join(str(w.render()) for w in app.screen.query("Static"))
                assert "work offline" not in all_text

                # Check keys reminder
                reminder = app.screen.query(".keys-reminder").first().render()
                assert "Navigate" in str(reminder)
                assert "Enter Select" in str(reminder)
                assert "Quit" in str(reminder)

    asyncio.run(_run())


def test_home_status_with_env_key():
    async def _run():
        with patch.dict(os.environ, {"GEMINI_API_KEY": "test-key-abc"}, clear=True):
            with patch.object(ConfigService, "load", return_value=AppConfig(
                onboarding_status="completed", default_provider="gemini",
                explicit_model="selected-model",
            )):
                app = CircuitGenApp()
                async with app.run_test(size=(100, 30)) as pilot:
                    assert isinstance(app.screen, HomeScreen)
                    status_left = app.screen.query(".status-left").first().render()
                    status_right = app.screen.query(".status-right").first().render()
                    assert "Provider: Gemini" in str(status_left)
                    assert "Model: selected-model" in str(status_right)

    asyncio.run(_run())


def test_menu_arrow_navigation_and_wrapping():
    async def _run():
        app = CircuitGenApp()
        async with app.run_test(size=(100, 30)) as pilot:
            menu = app.screen.query_one(SelectableMenu)
            assert menu.cursor_index == 0  # "generate"

            # Down arrow moves to next item
            await pilot.press("down")
            assert menu.cursor_index == 1  # "edit"
            await pilot.press("down")
            assert menu.cursor_index == 2  # "render"

            # Move to last item
            await pilot.press("down")
            assert menu.cursor_index == 3  # "validate"
            await pilot.press("down")
            assert menu.cursor_index == 4  # "settings"
            await pilot.press("down")
            assert menu.cursor_index == 5  # "help"

            # Down arrow from last item wraps to top
            await pilot.press("down")
            assert menu.cursor_index == 0  # "generate"

            # Up arrow from top wraps to bottom
            await pilot.press("up")
            assert menu.cursor_index == 5  # "help"

            # Up arrow moves up
            await pilot.press("up")
            assert menu.cursor_index == 4  # "settings"

    asyncio.run(_run())


def test_menu_enter_activates_subpage_and_esc_returns():
    async def _run():
        app = CircuitGenApp()
        async with app.run_test(size=(100, 30)) as pilot:
            menu = app.screen.query_one(SelectableMenu)
            assert menu.cursor_index == 0  # "generate"

            # Press Enter on Generate
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, GenerateScreen)

            # Press Esc to return Home
            await pilot.press("escape")
            await pilot.pause()
            assert isinstance(app.screen, HomeScreen)
            assert app.screen.query_one(SelectableMenu).has_focus

    asyncio.run(_run())


def test_esc_on_home_does_nothing():
    """Ensure pressing Esc on the home screen does not trigger an unexpected exit modal."""
    async def _run():
        app = CircuitGenApp()
        async with app.run_test(size=(100, 30)) as pilot:
            assert isinstance(app.screen, HomeScreen)

            # Press Esc on Home
            await pilot.press("escape")
            await pilot.pause()

            # Still on HomeScreen; no modal opened
            assert isinstance(app.screen, HomeScreen)
            assert app.is_running

    asyncio.run(_run())


def test_ctrl_q_on_home_exits():
    """Ensure Ctrl+Q on the home screen immediately quits."""
    async def _run():
        app = CircuitGenApp()
        async with app.run_test(size=(100, 30)) as pilot:
            assert isinstance(app.screen, HomeScreen)
            await pilot.press("ctrl+q")
            await pilot.pause()
            assert not app.is_running

    asyncio.run(_run())


def test_q_key_on_home_exits():
    """Ensure pressing 'q' on the home screen also quits."""
    async def _run():
        app = CircuitGenApp()
        async with app.run_test(size=(100, 30)) as pilot:
            assert isinstance(app.screen, HomeScreen)
            await pilot.press("q")
            await pilot.pause()
            assert not app.is_running

    asyncio.run(_run())


@pytest.mark.parametrize("screen_factory", [SettingsScreen, lambda: ColorPicker("Wire color", None), QuitModal])
def test_ctrl_q_exits_from_subpages_and_modals(screen_factory):
    async def _run():
        app = CircuitGenApp()
        async with app.run_test(size=(80, 24)) as pilot:
            page = screen_factory()
            await app.push_screen(page)
            await pilot.wait_for_scheduled_animations()
            assert app.screen is page
            # Do not schedule another Pilot refresh on widgets during shutdown.
            await asyncio.wait_for(pilot.press("ctrl+q"), timeout=30)
            assert not app.is_running

    asyncio.run(_run())


def test_quit_modal_keep_working_selection():
    async def _run():
        app = CircuitGenApp()
        async with app.run_test(size=(100, 30)) as pilot:
            await pilot.press("up", "enter")
            await pilot.pause()
            assert isinstance(app.screen, HelpScreen)

            await pilot.press("q")
            await pilot.pause()
            assert isinstance(app.screen, QuitModal)

            quit_menu = app.screen.query_one(SelectableMenu)
            assert quit_menu.cursor_index == 0
            assert quit_menu.selected_item.key == "keep"
            assert app.screen.query_one(".keys-reminder").region.y >= quit_menu.region.bottom

            # Press Enter on Keep Working -> dismiss modal, remain in subpage
            await pilot.press("enter")
            await pilot.pause()
            assert isinstance(app.screen, HelpScreen)
            assert app.is_running

    asyncio.run(_run())


def test_responsive_layout_down_to_80x24():
    async def _run():
        app = CircuitGenApp()
        async with app.run_test(size=(80, 24)) as pilot:
            assert isinstance(app.screen, HomeScreen)
            menu = app.screen.query_one(SelectableMenu)
            assert menu.visible
            await pilot.press("down", "down", "up")
            assert menu.cursor_index == 1

    asyncio.run(_run())

def test_home_edit_opens_pasted_netlist():
    from pathlib import Path

    from circuitgen.tui.screens.edit import EditScreen
    from circuitgen.tui.screens.render import RenderPasteScreen
    from circuitgen.tui.widgets import JsonEditor

    async def run():
        app = CircuitGenApp()
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.press("down", "enter", "down", "enter")
            assert isinstance(app.screen, RenderPasteScreen)
            editor = app.screen.query_one(JsonEditor)
            editor.text = Path("examples/led.json").read_text(encoding="utf-8")
            app.screen.query_one(SelectableMenu).focus()
            await pilot.press("enter")
            await app.workers.wait_for_complete()
            assert isinstance(app.screen, EditScreen)
            assert app.screen.data["components"]

    asyncio.run(run())
