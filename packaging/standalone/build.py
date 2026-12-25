"""Build a native, one-directory CircuitGen runtime."""
from __future__ import annotations

import argparse
import platform
import subprocess
import sys
from pathlib import Path

from circuitgen import __version__


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New output directory for this build.")
    args = parser.parse_args()
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x64", "aarch64": "arm64", "arm64": "arm64"}.get(machine)
    system = {"win32": "windows", "linux": "linux", "darwin": "macos"}.get(sys.platform)
    if not system or not arch or sys.maxsize <= 2**32:
        parser.error(f"Unsupported build interpreter: {sys.platform}/{machine}")
    if system == "windows":
        # platform.machine() can report the OS architecture under emulation.
        import sysconfig

        arch = {"win-amd64": "x64", "win-arm64": "arm64"}.get(sysconfig.get_platform())
        if arch is None:
            parser.error("Use a Windows x64 or ARM64 Python interpreter.")
    out = args.output.resolve()
    out.mkdir(parents=True, exist_ok=False)
    folder = Path(__file__).resolve().parent
    root = folder.parents[1]
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--console",
        "--noupx", "--name", "circuit", "--distpath", str(out / "dist"),
        "--workpath", str(out / "work"), "--specpath", str(out),
        "--paths", str(root / "src"),
        "--add-data", f"{root / 'src/circuitgen/tui/theme.tcss'}:circuitgen/tui",
        "--add-data", f"{root / 'assets/icon.svg'}:circuitgen/assets",
        "--add-data", f"{root / 'LICENSE'}:circuitgen",
        "--collect-submodules", "keyring.backends",
    ]
    for distribution in ("circuitgen", "textual", "rich", "keyring", "platformdirs", "resvg-py", "Pillow"):
        command.extend(("--copy-metadata", distribution))
    subprocess.run([*command, str(folder / "launcher.py")], cwd=out, check=True)
    bundle = out / "dist" / f"circuitgen-{__version__}-{system}-{arch}"
    (out / "dist" / "circuit").rename(bundle)
    print(bundle)


if __name__ == "__main__":
    main()
