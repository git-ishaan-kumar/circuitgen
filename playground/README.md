# CircuitGen Playground API

This folder contains the same-origin Python API for the browser playground. It calls the released CircuitGen engine directly. It does not generate netlists with AI, read provider credentials, execute commands, or save submitted circuits on the server.

## Frontend workspace

The React, TypeScript, Vite, and Monaco app lives in `src/`. From this directory:

```powershell
npm install
npm run typecheck
npm run dev
npm run build
```

The development server serves the frontend below `/playground/` and proxies `/api` to `http://127.0.0.1:8000`. The editor loads the eight checked-in examples, supports editing, formatting, importing, and JSON downloads, and sends explicit render requests to the local Python API. The preview shows the deterministic CircuitGen render for the current netlist and customization settings. SVG, PNG, and PDF downloads are enabled only for the current successfully rendered snapshot. Example JSON and gallery thumbnails are copied from canonical repository sources by `npm run copy-assets`; generated copies are ignored by Git.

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

For an end-to-end local session, keep Uvicorn running in one terminal and start `npm run dev` in another. Open the Vite URL under `/playground/`; rendering and schematic export use the proxied API. No provider keys are needed, and the render/export API does not call AI providers.

Vercel project configuration should use this folder as the project root. Install the Python runtime from `requirements.txt`; `vercel.json` limits API functions to 30 seconds. Enable Fluid Compute in the Vercel project before preview testing.

## API contract

Both routes accept `application/json` and the render settings shown in `PLAYGROUND_PLAN.md`.

- `POST /api/render` returns SVG, structured ERC findings, engine version, and measured duration.
- `POST /api/export` also requires `format` set to `svg`, `png`, or `pdf`; it returns a downloadable file.

The service currently caps requests at 64 KiB, netlists at 24 components, 30 nets, 512 declared pins and 512 net pin references, render JSON responses at 3 MiB, and exports at 4 MiB. These conservative values must pass boundary/performance tests before public launch. Invalid JSON returns 400; invalid netlists/settings return 422; unsupported media types return 415; exceeded input size/count returns 413. Vercel Firewall rate limiting is a required deployment setting and cannot be configured by these function files alone.
