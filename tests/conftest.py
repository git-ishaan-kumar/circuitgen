"""Shared helpers for Textual workflow tests."""
import asyncio

import pytest


@pytest.fixture
def submit_render():
    async def submit(pilot):
        await pilot.press("enter")
        await pilot.pause()
        # Validation can start a separate render worker. Textual waits only
        # for workers present at the start of each wait_for_complete call.
        while pilot.app.workers:
            await pilot.app.workers.wait_for_complete()
            await pilot.pause()

    async def submit_with_timeout(pilot):
        await asyncio.wait_for(submit(pilot), timeout=30)

    return submit_with_timeout
