# CircuitGen Development Guide

CircuitGen is a Python library, CLI, and terminal UI for generating circuit schematics from text descriptions or JSON netlists. AI providers generate draft netlists, while validation, electrical checks, component placement, wire routing, rendering, and export are handled locally by deterministic code.

This guide covers the repository's architecture, development workflow, testing requirements, and workspace conventions. For contribution and pull request guidelines, see [CONTRIBUTING.md](https://github.com/git-ishaan-kumar/circuitgen/blob/main/CONTRIBUTING.md).

## Repository Structure

- `src/circuitgen/api.py`: public Python API and result objects.
- `src/circuitgen/ai.py`: provider selection, requests, response parsing, and netlist generation and repair. Provider calls require credentials and network access.
- `src/circuitgen/engine.py`: netlist structure checks, legacy compact layout, and layout and rendering orchestration.
- `src/circuitgen/placement.py`, `routing.py`: deterministic symbol placement and general orthogonal wire routing with geometry and connectivity verification.
- `src/circuitgen/motifs.py`: exact recognition and rendering of supported traditional circuit motifs.
- `src/circuitgen/symbols.py`: registered component symbols, pin geometry, transforms, and symbol SVG.
- `src/circuitgen/erc.py`, `electrical_design.py`, `values.py`: electrical rule checks, description-based design checks, and component-aware value parsing and normalization.
- `src/circuitgen/optimization.py`: opt-in layout candidate scoring and re-routing.
- `src/circuitgen/colors.py`, `export.py`: SVG paint recoloring and image export.
- `src/circuitgen/cli.py`: command parser and direct CLI commands.
- `src/circuitgen/tui/`: Textual app, screens, widgets, services, and stylesheet.
- `tests/`: unit, regression, CLI/TUI, and integration tests.
- `examples/`: representative JSON netlists.
- `website/`: Docusaurus documentation site.
- `pyproject.toml`: Python package configuration.
- `src/circuitgen/_version.py`: single package version source.

## Architecture and Invariants

- AI produces a draft netlist, not a schematic. Route AI-generated and user-supplied netlists through the same structural validation and deterministic rendering pipeline. Manual netlist workflows must work offline and without credentials.
- Keep structural validation authoritative and perform it before rendering. Invalid connections, unknown pins, malformed data, and other validation failures must not be treated as layout limitations.
- `engine.py` may use the compact legacy layout for supported circuits. Fall back to the general router only for the explicit compact-layout-unavailable exception. Do not broaden this to `Exception`, `ValueError`, or unrelated errors.
- The general router must preserve the netlist's component, pin, and net mapping. Routed wires are continuous orthogonal paths. Geometry verification must reject disconnected paths, unintended contacts, collisions with component bodies, and invalid wire intersections. Never invent connections to make a circuit render.
- Motif renderers apply only to recognized circuit structures. Keep matching specific enough that unrelated circuits continue through the general renderer. Preserve established compact and motif output unless a change is intentional and covered by regression tests.
- Layout optimization is opt-in. Candidate layouts must be re-routed and verified. A failed candidate must not replace a valid baseline.
- Keep electrical rule checks distinct from structural validity. ERC findings may be warnings or errors without changing the underlying netlist structure. Preserve CLI and API exit and result semantics.
- Custom symbol pin names and positions describe logical symbol geometry. Do not claim unverified physical package pinouts. Reject invalid or non-finite coordinates.
- SVG recoloring must affect paint properties only, never user labels or arbitrary text. Escape user-provided SVG text and labels.
- Treat existing public Python signatures, defaults, result types, and exceptions as compatibility contracts. Check callers and tests before changing them, and document intentional public behavior changes.

## Development and Testing

Use Python 3.10 or newer. Create a virtual environment from the repository root if one is not already available:

```bash
python -m venv .venv
```

Activate it using the command for your shell.

Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

Windows Git Bash:

```bash
source .venv/Scripts/activate
```

macOS/Linux:

```bash
source .venv/bin/activate
```

Install the package and test dependencies, then run the tests:

```bash
python -m pip install --upgrade pip
python -m pip install -e . pytest setuptools
python -m pytest -q tests
git diff --check
```

Run focused tests while iterating. For example:

```bash
python -m pytest -q tests/test_engine.py tests/test_routing.py
```

For a diagnostic full run when needed:

```bash
python -m pytest -vv -s --tb=long -o faulthandler_timeout=120 -o faulthandler_exit_on_timeout=true -p no:cacheprovider tests
```

Verify that imports come from the local `src/circuitgen` tree when testing a checkout. Report test failures, skipped tests, and verification limitations accurately.

### Documentation Website

The website requires Node.js 20 or newer (CI uses Node 22). From `website/`:

```bash
npm ci
npm run typecheck
npm run build
```

The production build copies examples and assets before Docusaurus builds. Do not hand-edit generated copies when the source is under `examples/` or `assets/`.

## Development Guidelines

- Follow existing module boundaries, typing and style patterns, and narrow exception handling.
- Raise established domain errors for expected invalid input. Do not hide programming errors behind broad exception handlers or silently return partial schematics.
- Prefer existing dependencies and utilities. Introduce new dependencies only when they provide a clear benefit.
- Add focused regression tests for bug fixes and behavior changes. Rendering and routing tests should check structural validity and actual connectivity, not just the presence of SVG text.
- Keep provider tests mocked. Live provider calls are not part of the offline test suite.
- Update the README or relevant `website/docs/` pages when commands, options, public API behavior, supported formats, or user-visible limits change. Keep examples executable and terminology consistent.
- Follow `CONTRIBUTING.md` for contribution and pull request guidelines.
- Prefer short, lowercase conventional commit subjects, such as `fix: preserve net connectivity` or `docs: clarify render options`.

## Credentials and Offline Testing

- Never inspect, expose, copy, or commit credential values. Use supported authentication mechanisms without displaying raw secrets.
- Do not inspect `.env` files, API token files, credential stores, or secret-bearing environment values.
- Never include credentials in logs, tests, examples, documentation, source code, or development notes.
- Offline tests and render, validate, ERC, and symbols workflows must not make provider requests. Mock network and provider calls in tests.
- When running tests, isolate provider-key environment variables and use a temporary configuration directory where practical. Limit environment changes to the test process rather than modifying persistent user settings.
- Keep API credentials in the supported environment and keyring flows.

## Workspace Guidelines

- Check `git status --short` before starting and after completing a task. Preserve unrelated user changes and existing work.
- Keep the repository root clean. Use operating-system temporary directories for disposable verification artifacts.
- Store intentional experiments in `sandbox/experiments/`, development notes in `sandbox/notes/`, historical plans in `sandbox/archive/`, and generated local schematics in `sandbox/output/` when practical.
- Review `.gitignore` before introducing generated files or local development artifacts.
- Do not create phase-specific temporary directories in the repository root. Clean up temporary files and environments created during a task once they are no longer needed.
- Modify files within the scope of the requested task. Do not delete or overwrite unrelated files or pre-existing user work without approval.
- Do not discard existing changes or perform destructive Git operations without explicit approval.

## Releases

- Read the current `CHANGELOG.md` and release notes before preparing a release.
- The only package version source is `src/circuitgen/_version.py`; `pyproject.toml` obtains package metadata from it.
- Before distribution, run appropriate tests, build fresh wheel and source distributions, inspect package contents and metadata, check artifacts with Twine, and test-install the wheel outside the source checkout.
- Follow the repository's release notes and CI configuration for exact publication steps.
- Do not commit, push, bump versions, create tags, or publish releases without explicit user approval. Do not upload to PyPI or create a GitHub release as part of routine verification.
