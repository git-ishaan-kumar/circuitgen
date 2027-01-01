# Changelog

All notable changes to CircuitGen are documented in this file.

## [Unreleased]

### Added

- Added a drag-and-drop visual circuit editor to the desktop application, with a component palette covering every built-in type, pin-to-pin wiring, undo and redo, live electrical rule checks, schematic preview, and JSON netlist open and save.
- Added a MicroPython simulator for ESP32 and Raspberry Pi Pico boards in the visual editor, with a code panel, upload and run, serial console, and live wired components such as LEDs, push buttons, potentiometers, buzzers, and servos. It is a functional MicroPython-level simulator, not cycle-accurate emulation.
- Added `raspberry_pi`, `raspberry_pi_pico`, and `esp32` board component types with logical GPIO and power pins, usable in netlists, the visual editor, rendering, electrical checks, and bills of materials. The pin lists are documented subsets of the Raspberry Pi 40-pin header, the Raspberry Pi Pico header, and common ESP32 DevKit boards. Also added `button`, `potentiometer`, `buzzer`, and `servo` component types.
- The desktop workspace now lets you edit JSON netlists, preview schematics, review structural and electrical checks, and save changes offline.

## [1.4.1] - 2026-12-26

### Added

- Added a Windows setup installer and Linux DEB and RPM packages alongside the portable standalone downloads.
- Added platform-specific setup instructions and clearer Python CLI installation choices to the Download page.
- Made the Linux DEB available in the ChromeOS Linux environment for a matching architecture.

## [1.4.0] - 2026-12-25

### Added

- Standalone CLI build recipes for Windows, macOS, and Linux, with build-only CI for x64 and ARM64.
- A Download page with platform and architecture selection, verified standalone downloads when available, and Python installation commands.

### Documentation

- Expanded Getting Started with installation, upgrade, and removal instructions.
- Archived the 1.3.0 guides in the documentation version selector.
- Clarified provider data handling, interactive editing, and offline bill of materials workflows in the existing CLI and Python guides.

## [1.3.0] - 2026-12-25

### Added

- AI-assisted netlist editing through Python and the direct and interactive CLI. Interactive review supports accepting, discarding, and undoing edits.
- Offline bills of materials in Python, the CLI, and the Playground, with CSV and JSON downloads, unknown and excluded parts, and optional preferred-value suggestions.
- Added ideal DC current sources and explicit SPICE device model and subcircuit bindings to Python and the direct CLI.

### Fixed

- Expanded editable KiCad export to support more built-in components and generate generic embedded symbols for custom parts, including Arduino Uno.

## [1.2.1] - 2026-12-25

Patch release with updated package documentation and versioned documentation navigation.

### Documentation

- Added a documentation version selector with archived guides for `1.0.0`, `1.0.1`, `1.1.0`, and `1.2.0`.
- Kept the current guides at the stable `/docs` routes and added instructions for archiving future documentation versions.
- Updated the README export guide with clearer descriptions of JSON, KiCad, and SPICE output.

## [1.2.0] - 2026-12-24

### Added

- JSON netlist import and export, editable KiCad schematic export, and SPICE netlist export with reference and AC phase options.
- `encode_netlist()`, `export_netlist()`, and `circuit export` with format checks, diagnostics, and component and net mappings.
- Six export formats in interactive Generate and Render, with a saved default and per-operation selection.
- Browser-based Playground with a JSON editor, built-in examples, schematic preview, appearance controls, and downloads. KiCad and SPICE downloads require a backend with the new exporter.
- Technical blog, export guide, and improved documentation discovery through search, sitemap, and LLM indexes.
- Cross-platform CI, wheel installation checks, and export regression tests including independent KiCad and ngspice checks when installed.

### Changed

- Updated the documentation and Playground branding and added site analytics.

### Fixed

- Isolated configuration write probes and simulated Windows registry access during installation checks.
- Bounded waits in terminal UI tests and CI to prevent stalled runs.
- Corrected Playground routing and asset paths and separated preview theme colors from exported image backgrounds.

## [1.1.0] - 2026-12-06

### Added

- Electrical rule checking with `circuit erc`, including JSON reports and strict warning handling.
- Built-in component symbol discovery with `circuit symbols`.
- CLI options for schematic colors, quiet output, and verified layout optimization.

### Changed

- Expanded `circuit validate --json` to include electrical validation results.
- Added general-routing fallback for valid circuits with unsupported compact layouts.
- Improved provider ordering and configuration handling.

### Fixed

- Corrected SVG recoloring, color-picker contrast, and file-picker navigation.
- Improved handling of invalid pin coordinates, malformed netlists, missing output filenames, and unknown providers.
- Corrected standard-input handling in the ERC module and expanded CLI and interactive help coverage.
- Fixed the custom documentation website 404 page after client-side loading.

### Documentation

- Expanded command-line guidance and improved website search discoverability.

### Contributors

- [@TheElephantCoder](https://github.com/TheElephantCoder) contributed 17 merged pull requests.

## [1.0.1] - 2026-11-29

### Fixed

- Fixed missing README images on PyPI while preserving light and dark theme support on GitHub.
- Improved package description handling during builds.

## [1.0.0] - 2026-11-29

First stable release of CircuitGen.

### Added

- Explicit API key configuration for Python generation calls.
- Electrical target checks and preferred standard component-value selection.
- Direct command-line usage alongside the interactive CLI, including system diagnostics with `circuit doctor`.

### Changed

- Made provider and model configuration explicit in the Python API and removed implicit model defaults.
- Improved electrical reasoning and standardized component-value formatting.
- Improved component placement, wire routing, and schematic rendering.
- Improved validation, error handling, and overall release stability.

### Documentation

- Launched a dedicated Docusaurus documentation website hosted on GitHub Pages.
- Added getting-started, Python, command-line, AI provider, netlist, component, and customization guides.
- Published a complete Python API reference.
- Added downloadable circuit examples and troubleshooting resources.
- Redesigned the README with theme-aware branding, improved examples, and documentation navigation.
- Added documentation links to CLI help and a custom website 404 page.

### Testing

- Expanded automated coverage of help navigation, credential setup, and other core functionality.
- Resolved pre-release bugs and improved packaging reliability.

## [0.2.0] - 2026-11-26

Introduced a complete interactive terminal application and substantially expanded schematic generation and customization capabilities.

### Added

#### Interactive CLI

- Interactive terminal application accessible through the `circuit` command.
- Home screen and navigation for generation, rendering, validation, settings, and help.
- First-run setup for configuring AI providers and models.
- Secure API key storage and credential verification.
- Configurable AI provider and model selection.
- Interactive AI schematic generation from natural-language prompts.
- Offline schematic rendering from JSON files or pasted netlists.
- Offline netlist validation without an API key.
- Reusable text editors and file-path pickers with safe output handling.
- Bullet and numbered list support in the prompt editor.
- Persistent settings and configurable interface themes.
- Integrated help pages and commands.
- Cross-platform installation support and diagnostics.

#### AI generation

- Essential clarification questions for ambiguous circuit requests.
- Assumption handling for underspecified circuit descriptions.
- Safe-refusal handling and improved provider error guidance.

#### Customization and export

- PNG and PDF export alongside existing SVG support.
- Configurable schematic colors and backgrounds.
- Configurable component-label visibility.

### Changed

- Replaced automatic power and ground symbols with continuous wiring.
- Improved schematic spacing, component placement, and wire routing.
- Improved routing recovery for dense and complex circuits.
- Improved input navigation and file-handling workflows.
- Renamed the CLI entry point from `circuitgen` to `circuit`.

### Fixed

- Corrected CLI version and help output.

## [0.1.0] - 2026-11-22 (prerelease)

Initial public prerelease of CircuitGen, originally developed as SchemAI.

### Added

#### Schematic engine

- Automatic circuit schematic generation from structured netlists.
- Generalized circuit model supporting reusable component symbols.
- General graph-based component placement and automatic wire routing.
- Conventional layouts for recognized circuit patterns, including bridge circuits.
- Verified layout optimization.
- Electrical rule checking and connectivity validation.
- Support for custom component symbols.
- Customizable schematic colors and SVG export.

#### AI generation and Python API

- Natural-language circuit generation through AI-generated netlists.
- Gemini integration and subsequent multi-provider AI support.
- Offline rendering of netlists without an API key.
- Public Python API for circuit generation and rendering.
- Python package configuration and editable installation support.

### Changed

- Improved SVG rendering and introduced transparent masks for text outlines.
- Improved component placement, routing, and connectivity validation throughout initial development.

### Testing

- Established automated engine tests and expanded validation coverage.

[Unreleased]: https://github.com/ishaan-kumar0/circuitgen/compare/v1.4.1...HEAD
[1.4.1]: https://github.com/ishaan-kumar0/circuitgen/compare/v1.4.0...v1.4.1
[1.4.0]: https://github.com/ishaan-kumar0/circuitgen/compare/v1.3.0...v1.4.0
[1.3.0]: https://github.com/ishaan-kumar0/circuitgen/compare/v1.2.1...v1.3.0
[1.2.1]: https://github.com/ishaan-kumar0/circuitgen/compare/v1.2.0...v1.2.1
[1.2.0]: https://github.com/ishaan-kumar0/circuitgen/compare/v1.1.0...v1.2.0
[1.1.0]: https://github.com/ishaan-kumar0/circuitgen/compare/v1.0.1...v1.1.0
[1.0.1]: https://github.com/ishaan-kumar0/circuitgen/compare/v1.0.0...v1.0.1
[1.0.0]: https://github.com/ishaan-kumar0/circuitgen/compare/v0.2.0...v1.0.0
[0.2.0]: https://github.com/ishaan-kumar0/circuitgen/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/ishaan-kumar0/circuitgen/releases/tag/v0.1.0
