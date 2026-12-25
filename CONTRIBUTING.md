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

All contributions to CircuitGen are licensed under the [MIT License](https://github.com/git-ishaan-kumar/circuitgen/blob/main/LICENSE).