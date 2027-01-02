"""Package a Windows standalone bundle as a ZIP and optionally an Inno Setup EXE."""
from __future__ import annotations

import argparse
import re
import struct
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

MACHINES = {"x64": 0x8664, "arm64": 0xAA64}


def executable_header(path: Path) -> tuple[int, int]:
    with path.open("rb") as executable:
        if executable.read(2) != b"MZ":
            raise ValueError("Expected a Windows executable.")
        executable.seek(0x3C)
        offset, = struct.unpack("<I", executable.read(4))
        executable.seek(offset)
        if executable.read(4) != b"PE\0\0":
            raise ValueError("Invalid PE header.")
        machine, = struct.unpack("<H", executable.read(2))
        executable.seek(offset + 24 + 68)
        subsystem, = struct.unpack("<H", executable.read(2))
        return machine, subsystem


def executable_machine(path: Path) -> int:
    return executable_header(path)[0]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path, help="New output directory.")
    parser.add_argument("--iscc", type=Path, help="Path to Inno Setup's ISCC.exe.")
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    match = re.fullmatch(r"circuitgen-(\d+\.\d+\.\d+)-windows-(x64|arm64)", bundle.name)
    if not match:
        parser.error("Expected a versioned Windows bundle from build.py.")
    version, arch = match.groups()
    desktop = bundle / "desktop"
    has_desktop = desktop.exists()
    try:
        machine = executable_machine(bundle / "circuit.exe")
        runtime = list((bundle / "_internal").glob("python3*.dll"))
        if machine != MACHINES[arch] or not runtime or any(
            executable_machine(path) != machine for path in runtime
        ):
            parser.error("Launcher and Python runtime must match the declared architecture.")
        if has_desktop:
            if executable_header(desktop / "circuitgen-desktop.exe") != (machine, 2):
                parser.error("Desktop launcher must match the architecture and use the Windows GUI subsystem.")
            desktop_runtime = list((desktop / "_internal").glob("python3*.dll"))
            if not desktop_runtime or any(executable_machine(path) != machine for path in desktop_runtime):
                parser.error("Desktop Python runtime must match the desktop launcher architecture.")
    except (OSError, ValueError, struct.error) as exc:
        parser.error(str(exc))
    compiler = args.iscc.resolve() if args.iscc else None
    if compiler and not compiler.is_file():
        parser.error("ISCC.exe was not found.")
    output = args.output.resolve()
    if output.is_relative_to(bundle):
        parser.error("Choose an output directory outside the bundle.")
    output.mkdir(parents=True, exist_ok=False)
    artifact_name = bundle.name + ("-desktop" if has_desktop else "")
    archive = output / f"{artifact_name}-portable.zip"
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as zip_file:
        for path in sorted(bundle.rglob("*")):
            if path.is_file():
                zip_file.write(path, path.relative_to(bundle.parent))
    print(archive, flush=True)
    if compiler:
        script = Path(__file__).resolve().with_name("windows.iss")
        command = [
            str(compiler), f"/DAppVersion={version}", f"/DAppArch={arch}",
            f"/DBundleDir={bundle}", f"/O{output}",
        ]
        if has_desktop:
            command.append("/DHasDesktop=1")
        subprocess.run([*command, str(script)], check=True)
        installer = output / f"{artifact_name}-setup.exe"
        if not installer.is_file():
            parser.exit(1, f"Installer compiler did not produce {installer.name}.\n")
        print(installer)


if __name__ == "__main__":
    main()
