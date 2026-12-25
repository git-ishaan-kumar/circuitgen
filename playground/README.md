# CircuitGen Playground API

This folder contains the same-origin Python API for the browser playground. It calls the released CircuitGen engine directly. It does not generate netlists with AI, read provider credentials, execute commands, or save submitted circuits on the server.

## Frontend workspace

The React, TypeScript, Vite, and Monaco app lives in `src/`. From this directory:

```powershell
npm ci
npm test
npm run typecheck
npm run dev
npm run build
```

The development server serves the frontend below `/playground/` and proxies `/api` to `http://127.0.0.1:8000`. The editor loads the eight checked-in examples, supports editing, formatting, importing, and JSON downloads, and sends explicit render requests to the local Python API. The preview shows the deterministic CircuitGen render for the current netlist and customization settings. All downloads require a current successful render. Editing the circuit or starting a new request invalidates pending downloads. Import accepts UTF-8 JSON files up to 64 KiB. KiCad and SPICE are download-only formats. Example JSON and gallery thumbnails are copied from canonical repository sources by `npm run copy-assets`; generated copies are ignored by Git.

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

Both routes accept `application/json` with a `netlist` object. Only previews and image exports use the optional `settings` object.

- `POST /api/render` returns SVG, ERC findings, engine version, duration and a `netlist_exports` capability flag. A successful preview does not guarantee that the target format supports every component.
- `POST /api/export` requires `format`. Image formats are `svg`, `png` and `pdf`. With the new exporter, `json` returns a UTF-8 netlist, `kicad` returns a self-contained `.kicad_sch` file and `spice` returns a `.cir` deck. Engineering files are binary attachments (`application/octet-stream`). All downloads use the filename `netlist` with the corresponding extension.
- For `spice` only, pass a top-level `spice` object. For the RC low-pass example use `{"reference_net":"RETURN","ac_phase_degrees":{"V1":0}}`. A connected ground symbol can supply node 0. Provide a finite small-signal phase in degrees for each AC source. The API rejects simulation directives and never runs a simulator.
- Invalid export options and unsupported parts return HTTP 422 with `error.code` and `error.message`. Successful downloads can include a JSON list of nonfatal diagnostics in `X-CircuitGen-Warnings`.

The service currently caps requests at 64 KiB, netlists at 24 components, 30 nets, 512 declared pins and 512 net pin references, render JSON responses at 3 MiB, and exports at 4 MiB. These conservative values must pass boundary/performance tests before public launch. Invalid JSON returns 400; invalid netlists/settings return 422; unsupported media types return 415; exceeded input size/count returns 413. Vercel Firewall rate limiting is a required deployment setting and cannot be configured by these function files alone.

## Release and verification

Keep the production pin in `requirements.txt` at 1.1.0 until the approved 1.2.0 distribution is available on PyPI. On the older engine, JSON downloads use the validated editor snapshot and the menu hides KiCad and SPICE. Direct requests for unavailable exporters return 503. To test all formats locally, set `PYTHONPATH` to the checkout as shown above before starting the API.

After publication, update the exact pin to `circuitgen==1.2.0` in a separate release change. Install the development requirements in a clean environment without the checkout on `PYTHONPATH`. Run the API tests and confirm that the preview response reports the released version and `netlist_exports: true` before promoting a Vercel preview.

### Browser checks

1. Open the RC Low-Pass Filter example. After rendering, download SVG, PNG, PDF, JSON and KiCad. Confirm the file extensions and open the schematic in KiCad.
2. Select SPICE. Enter 0 degrees for V1 and leave the reference unset to check the error. Select RETURN and retry. Check the downloaded deck for the source, resistor and capacitor.
3. Import the JSON download and render it. Change a component value and confirm that downloads stay disabled until the new render succeeds. Repeat while an export is pending and verify that the stale response produces no file.
4. Try SPICE with the LED example. Check the missing-model diagnostic and confirm the preview stays available. Try importing a non-JSON file and a file over 64 KiB.
5. Repeat at mobile width and in both themes. Check keyboard navigation, scrolling and the SPICE dialog. Repeat on the hosted site after an authorized deployment.

### Bill of materials

Render a netlist, then open **Download** and choose **CSV** or **JSON** under
**Bill of materials (BOM)**. Review the parts, unknown components, and exclusions,
choose an optional preferred-value series, and download the selected format.
After editing the netlist, render again to refresh the BOM.

The Playground enables this feature when its backend runs a CircuitGen build
with the BOM API. For local development, point PYTHONPATH at the checkout src
directory. The hosted dependency pin is updated during release preparation.
