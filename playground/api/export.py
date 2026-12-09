"""Vercel's file-based FastAPI entrypoint for POST /api/export."""
from fastapi import FastAPI

from api.index import app as fastapi_app
from _vercel_adapter import FixedPathASGI

app = FastAPI()
app.mount("/", FixedPathASGI(fastapi_app, "/api/export"))
