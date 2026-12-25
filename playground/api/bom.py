"""Vercel entrypoint for POST /api/bom."""
from fastapi import FastAPI

from api.index import app as fastapi_app
from _vercel_adapter import FixedPathASGI

app = FastAPI()
app.mount("/", FixedPathASGI(fastapi_app, "/api/bom"))
