"""Adapt a Vercel file-based Python function path to the shared FastAPI app."""
from __future__ import annotations

from typing import Any


class FixedPathASGI:
    """Forward a function invocation to one fixed route on the shared app."""

    def __init__(self, application: Any, path: str) -> None:
        self.application = application
        self.path = path

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            await self.application(scope, receive, send)
            return

        routed_scope = {
            **scope,
            "path": self.path,
            "raw_path": self.path.encode("ascii"),
            "root_path": "",
        }
        await self.application(routed_scope, receive, send)
