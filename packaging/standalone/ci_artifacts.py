"""Package and smoke-test a standalone CI bundle, then write artifact metadata."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from zipfile import ZipFile

from circuitgen import __version__

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def find_inno_compiler() -> str:
    compiler = shutil.which("ISCC.exe")
    if compiler:
        return compiler
    roots = [os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")]
    if os.environ.get("LOCALAPPDATA"):
        roots.append(str(Path(os.environ["LOCALAPPDATA"]) / "Programs"))
    compilers = [path for root in roots if root
                 for path in Path(root).glob("Inno Setup */ISCC.exe")]
    if compilers:
        return str(sorted(compilers, reverse=True)[0])
    raise RuntimeError("Inno Setup is required to produce the Windows installer artifact.")


def smoke(bundle: Path, work: Path, system: str) -> None:
    executable = bundle / ("circuit.exe" if system == "windows" else "circuit")
    env = os.environ.copy()
    for name in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "CONDA_PREFIX"):
        env.pop(name, None)
    env["CIRCUITGEN_CONFIG_DIR"] = str(work / "config")
    env["PATH"] = str(bundle) + os.pathsep + os.defpath
    env["PYTHONIOENCODING"] = "utf-8"
    source = str(ROOT / "examples/led.json")
    for args, expected in [
        (["--version"], f"CircuitGen {__version__}"),
        (["--help"], "usage: circuit"),
        (["validate", source], "Netlist structure is valid"),
        (["render", source, "-o", "led.png"], "Saved"),
        (["export", source, "-o", "led.kicad_sch"], "Saved"),
        (["bom", source], "ambiguous_source"),
    ]:
        result = subprocess.run(
            [str(executable), *args], cwd=work, env=env, timeout=60,
            capture_output=True, text=True, encoding="utf-8",
        )
        if result.returncode or expected not in result.stdout:
            raise RuntimeError(f"{args[0]} failed:\n{result.stdout}\n{result.stderr}")
    if (work / "led.png").read_bytes()[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("Expected a PNG image.")
    if not (work / "led.kicad_sch").read_text(encoding="utf-8").startswith("(kicad_sch"):
        raise ValueError("Expected a KiCad schematic.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundles", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    system, arch = os.environ["TARGET_SYSTEM"], os.environ["TARGET_ARCH"]
    name = f"circuitgen-{__version__}-{system}-{arch}"
    bundle = args.bundles.resolve() / name
    output = args.output.resolve()
    packager = "windows.py" if system == "windows" else "unix.py"
    options = ["--package", "pkg"] if system == "macos" else []
    if system == "linux":
        options = [
            "--package", "deb", "--package", "rpm",
            "--deb-depends", "libc6 (>= 2.39), libgcc-s1, libstdc++6, zlib1g",
        ]
    elif system == "windows":
        options = ["--iscc", find_inno_compiler()]
    subprocess.run([sys.executable, str(HERE / packager), str(bundle), str(output), *options], check=True)
    with tempfile.TemporaryDirectory(prefix="circuitgen-artifact-") as temp:
        work = Path(temp)
        if system == "windows":
            with ZipFile(output / f"{name}-portable.zip") as archive:
                archive.extractall(work)
        else:
            with tarfile.open(output / f"{name}-portable.tar.gz") as archive:
                archive.extractall(work, filter="data")
        smoke(work / name, work, system)

    if system == "linux":
        for image, format_name in (
            ("ubuntu:24.04", "deb"), ("debian:13", "deb"), ("fedora:43", "rpm"),
        ):
            print(f"Testing {format_name} lifecycle on {image}", flush=True)
            subprocess.run([
                "docker", "run", "--rm",
                "--mount", f"type=bind,source={output},target=/packages,readonly",
                "--mount", f"type=bind,source={HERE},target=/checks,readonly",
                "--mount", f"type=bind,source={ROOT / 'examples'},target=/examples,readonly",
                image, "sh", "/checks/test_linux_package.sh", format_name,
                f"/packages/{name}.{format_name}", __version__,
            ], check=True, timeout=600)

    shutil.copyfile(ROOT / "LICENSE", output / "LICENSE")
    files = []
    for path in sorted(output.iterdir()):
        if path.name == "LICENSE":
            continue
        with path.open("rb") as artifact:
            checksum = hashlib.file_digest(artifact, "sha256").hexdigest()
        suffix = "tar.gz" if path.name.endswith(".tar.gz") else path.suffix[1:]
        signing = "unsigned" if suffix in {"exe", "pkg"} else "no distribution signature"
        files.append({"filename": path.name, "format": suffix, "sha256": checksum,
                      "size": path.stat().st_size, "signing": signing})
    (output / "manifest.json").write_text(json.dumps({
        "version": __version__, "os": system, "architecture": arch,
        "source_commit": os.environ.get("GITHUB_SHA"),
        "compatibility": {"runner": os.environ.get("ImageOS"), "status": "runner smoke test only"},
        "files": files,
    }, indent=2) + "\n", encoding="utf-8")
    (output / "SHA256SUMS").write_text(
        "".join(f"{item['sha256']}  {item['filename']}\n" for item in files), encoding="ascii",
    )


if __name__ == "__main__":
    main()
