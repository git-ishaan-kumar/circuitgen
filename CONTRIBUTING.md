# Contributing to CircuitGen

Contributions are welcome! Whether you're fixing a bug, adding a feature, or improving the documentation, feel free to open an issue or pull request.

## Reporting Bugs

If something isn't working as expected, open an issue with:

- A description of the problem
- Steps to reproduce it
- Expected and actual behavior
- CircuitGen version, Python version, and operating system
- Relevant error messages or example netlists

## Suggesting Features

Have an idea for CircuitGen? Open an issue explaining what you'd like to see and why it would be useful.

For larger changes, it's best to discuss the idea before spending time implementing it.

## Development Setup

Fork and clone the repository. In an active Python 3.10+ virtual environment, run:

```sh
python -m pip install -e . pytest setuptools
python -m pytest -q tests
```

The package metadata test imports `setuptools` directly. For the optional simulation tests, add ngspice to PATH. On Windows, use the directory containing `ngspice_con.exe`.

## Development Guidelines

- Follow the existing code style and project structure.
- Avoid breaking existing functionality.
- Add tests for new features and bug fixes.
- Update the documentation if your changes affect how CircuitGen is used.
- Make sure changes to the schematic engine preserve circuit connectivity and correctness.
- Don't commit API keys, credentials, or generated build files.

## Pull Requests

Create a branch for your changes, run the tests, and open a pull request with a brief explanation of what you changed and why.

Try to keep each pull request focused on one feature or fix.

Short, lowercase conventional commit messages are preferred. For example:

- `feat: add component support`
- `fix: resolve wire routing issue`
- `docs: update installation guide`
- `test: add validation tests`
- `refactor: simplify layout logic`

## License

All contributions to CircuitGen are licensed under the [MIT License](https://github.com/ishaan-kumar0/circuitgen/blob/main/LICENSE).
## Desktop development

Install the Qt Widgets dependencies with `python -m pip install -e ".[desktop]" pytest` from the repository root, then run `circuitgen-desktop`.

- `circuitgen.desktop.app` initializes Qt and owns the application event loop. Use `circuitgen.desktop.theme` for the dark palette, spacing, primary buttons, and the packaged ICO derived from `assets/icon-dark.svg`.
- `MainWindow` owns the current `Document` and is the parent for future windows and dialogs. Keep widget updates and changes to the active document on the GUI thread.
- The welcome widget emits action requests to `MainWindow`. Operation dialogs use the shared engine and provider configuration. The recent circuit list is stored in `desktop.ini` alongside the existing config.
- Submit a bound callable to `TaskRunner` for blocking operations. Connect Qt slots to its result, error, and busy signals. Running work finishes before shutdown, so provider calls should use a bounded timeout.
- Use the existing `circuitgen.generate`, `edit`, `load_netlist`, `validate`, `render`, and `export_netlist` APIs directly. Capture the input before scheduling work and keep proposal acceptance in the GUI. `validate()` already returns the ERC report.

Run `python -m pytest -q tests/test_desktop.py` for headless desktop checks.
