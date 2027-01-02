"""Build a native, one-directory CircuitGen runtime."""
from __future__ import annotations

import argparse
from importlib import metadata
import json
import shutil
from io import BytesIO
import platform
import subprocess
import sys
from pathlib import Path

from circuitgen import __version__


def make_windows_icon(source: Path, destination: Path) -> None:
    import resvg_py
    from PIL import Image

    png = resvg_py.svg_to_bytes(svg_string=source.read_text(encoding="utf-8"))
    with Image.open(BytesIO(png)) as image:
        image.save(destination, sizes=[(size, size) for size in (16, 24, 32, 48, 64, 128, 256)])



def build_desktop(root: Path, folder: Path, out: Path, bundle: Path, system: str) -> None:
    """Freeze Qt separately so its dependencies never change the CLI runtime."""
    name = "CircuitGen" if system == "macos" else "circuitgen-desktop"
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--onedir", "--noupx",
        "--windowed", "--name", name, "--distpath", str(out / "desktop-dist"),
        "--workpath", str(out / "desktop-work"), "--specpath", str(out),
        "--paths", str(root / "src"), "--collect-data", "circuitgen.desktop",
        "--collect-submodules", "keyring.backends",
    ]
    for distribution in ("circuitgen", "keyring", "platformdirs", "resvg-py", "Pillow",
                         "PySide6-Essentials", "shiboken6"):
        command.extend(("--copy-metadata", distribution))
    if system == "windows":
        command.extend(("--icon", str(root / "src/circuitgen/desktop/circuitgen.ico")))
    elif system == "macos":
        import resvg_py
        from PIL import Image

        icon = out / "CircuitGen.icns"
        svg = (root / "assets/icon-dark.svg").read_text(encoding="utf-8")
        png = resvg_py.svg_to_bytes(svg_string=svg, zoom=4)
        with Image.open(BytesIO(png)) as image:
            image.resize((1024, 1024), Image.Resampling.LANCZOS).save(icon)
        command.extend(("--icon", str(icon), "--osx-bundle-identifier", "io.github.ishaan-kumar0.circuitgen"))
    subprocess.run([*command, str(folder / "desktop_launcher.py")], cwd=out, check=True)
    if system == "macos":
        (out / "desktop-dist" / "CircuitGen.app").rename(bundle / "CircuitGen.app")
    else:
        (out / "desktop-dist" / name).rename(bundle / "desktop")

    notices = bundle / "desktop-notices"
    notices.mkdir()
    dependencies = {}
    for distribution in ("PySide6-Essentials", "shiboken6", "pyinstaller"):
        installed = metadata.distribution(distribution)
        dependencies[distribution] = {
            "version": installed.version,
            "license_expression": installed.metadata.get("License-Expression"),
        }
        target = notices / distribution
        for entry in installed.files or ():
            if "licenses" in entry.parts and ".dist-info" in entry.parts[0]:
                relative = Path(*entry.parts[entry.parts.index("licenses") + 1:])
                destination = target / relative
                destination.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(installed.locate_file(entry), destination)
    shutil.copyfile(root / "LICENSE", notices / "CircuitGen-LICENSE")
    shutil.copyfile(folder / "DESKTOP-DISTRIBUTION.md", notices / "DISTRIBUTION.md")
    (notices / "build-dependencies.json").write_text(
        json.dumps(dependencies, indent=2) + "\n", encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New output directory for this build.")
    parser.add_argument("--desktop", action="store_true", help="Also bundle the GUI and Qt runtime.")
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
        "--add-data", f"{root / 'assets/icon-dark.svg'}:circuitgen/assets",
        "--add-data", f"{root / 'LICENSE'}:circuitgen",
        "--collect-submodules", "keyring.backends",
    ]
    for distribution in ("circuitgen", "textual", "rich", "keyring", "platformdirs", "resvg-py", "Pillow"):
        command.extend(("--copy-metadata", distribution))
    if system == "windows":
        icon = out / "circuit.ico"
        make_windows_icon(root / "assets/icon-dark.svg", icon)
        command.extend(("--icon", str(icon), "--add-data", f"{icon}:circuitgen/assets"))
    subprocess.run([*command, str(folder / "launcher.py")], cwd=out, check=True)
    bundle = out / "dist" / f"circuitgen-{__version__}-{system}-{arch}"
    (out / "dist" / "circuit").rename(bundle)
    if args.desktop:
        build_desktop(root, folder, out, bundle, system)
    print(bundle)


if __name__ == "__main__":
    main()
