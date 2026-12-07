# CircuitGen Playground API

This folder contains the same-origin Python API for the browser playground. It calls the released CircuitGen engine directly. It does not generate netlists with AI, read provider credentials, execute commands, or save submitted circuits on the server.

## Local development

From this directory, install the API and test dependencies:

```powershell
$venv = Join-Path $env:TEMP ('circuitgen-playground-' + [guid]::NewGuid().ToString('N'))
py -3.12 -m venv $venv
& (Join-Path $venv 'Scripts\python.exe') -m pip install -r requirements-dev.txt
$env:PYTHONPATH = (Resolve-Path ..\src).Path
& (Join-Path $venv 'Scripts\python.exe') -m pytest -q tests
& (Join-Path $venv 'Scripts\python.exe') -m uvicorn api.index:app --reload
```

The API is available at `http://127.0.0.1:8000/api/render` and `/api/export`. `PYTHONPATH` points at the repository's `src` directory so tests exercise the checked-out engine. Remove the temporary environment after local verification is finished.

Vercel project configuration should use this folder as the project root. Install the Python runtime from `requirements.txt`; `vercel.json` limits API functions to 30 seconds. Enable Fluid Compute in the Vercel project before preview testing.

## API contract

Both routes accept `application/json` and the render settings shown in `PLAYGROUND_PLAN.md`.

- `POST /api/render` returns SVG, structured ERC findings, engine version, and measured duration.
- `POST /api/export` also requires `format` set to `svg`, `png`, or `pdf`; it returns a downloadable file.

The service currently caps requests at 64 KiB, netlists at 24 components, 30 nets, 512 declared pins and 512 net pin references, render JSON responses at 3 MiB, and exports at 4 MiB. These conservative values must pass boundary/performance tests before public launch. Invalid JSON returns 400; invalid netlists/settings return 422; unsupported media types return 415; exceeded input size/count returns 413. Vercel Firewall rate limiting is a required deployment setting and cannot be configured by these function files alone.
