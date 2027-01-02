"""Package a native macOS or Linux CircuitGen runtime."""
from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

PACKAGE_ID = "io.github.ishaan-kumar0.circuitgen"

# Qt xcb runtime packages for the candidate distributions tested by CI.
DEB_DESKTOP_DEPENDS = (
    "libegl1, libgl1, libdbus-1-3, libfontconfig1, libfreetype6, libx11-xcb1, libxext6, "
    "libxcb-cursor0, libxcb-icccm4, libxcb-image0, libxcb-keysyms1, libxcb-randr0, "
    "libxcb-render-util0, libxcb-shape0, libxcb-shm0, libxcb-sync1, libxcb-xfixes0, "
    "libxcb-xkb1, libxcb-glx0, libxkbcommon-x11-0, fonts-dejavu-core"
)
RPM_DESKTOP_DEPENDS = (
    "libglvnd-egl, libglvnd-glx, dbus-libs, fontconfig, freetype, libX11-xcb, "
    "libXext, libxcb, xcb-util-cursor, xcb-util-image, xcb-util-keysyms, "
    "xcb-util-renderutil, xcb-util-wm, libxkbcommon-x11, dejavu-sans-fonts"
)



def verify_launcher(path: Path, system: str, arch: str) -> None:
    if system == "macos":
        slices = subprocess.check_output(["lipo", "-archs", str(path)], text=True).split()
        if slices != [{"x64": "x86_64", "arm64": "arm64"}[arch]]:
            raise ValueError(f"Unexpected Mach-O architectures: {', '.join(slices)}.")
    else:
        with path.open("rb") as binary:
            header = binary.read(20)
        expected = {"x64": 62, "arm64": 183}[arch]
        if (len(header) != 20 or header[:6] != b"\x7fELF\x02\x01"
                or struct.unpack_from("<H", header, 18)[0] != expected):
            raise ValueError("The launcher must be a matching 64-bit Linux ELF binary.")
    if not os.access(path, os.X_OK):
        raise ValueError("The launcher is missing its executable permission.")


def stage(root: Path, bundle: Path, prefix: str) -> None:
    private = root / Path(prefix).relative_to("/") / "lib/circuitgen"
    shutil.copytree(bundle, private, symlinks=True)
    launcher = root / Path(prefix).relative_to("/") / "bin/circuit"
    launcher.parent.mkdir(parents=True, exist_ok=True)
    launcher.symlink_to(Path("..") / "lib/circuitgen/circuit")
    if (private / "CircuitGen.app").is_dir():
        applications = root / "Applications"
        applications.mkdir()
        (private / "CircuitGen.app").rename(applications / "CircuitGen.app")
    if prefix == "/usr":
        share = root / "usr/share"
        doc = share / "doc/circuitgen/copyright"
        doc.parent.mkdir(parents=True)
        shutil.copyfile(bundle / "_internal/circuitgen/LICENSE", doc)
        icon = share / "icons/hicolor/scalable/apps/circuitgen.svg"
        icon.parent.mkdir(parents=True)
        shutil.copyfile(bundle / "_internal/circuitgen/assets/icon-dark.svg", icon)
        desktop = share / "applications/circuitgen.desktop"
        desktop.parent.mkdir(parents=True)
        desktop.write_text(
            "[Desktop Entry]\nType=Application\nName=CircuitGen\n"
            "Exec=/usr/bin/circuit\nIcon=circuitgen\nTerminal=true\n"
            "Categories=Development;Electronics;\n",
            encoding="utf-8",
        )

        if (private / "desktop").is_dir():
            gui = launcher.with_name("circuitgen-desktop")
            gui.symlink_to(Path("..") / "lib/circuitgen/desktop/circuitgen-desktop")
            desktop.with_name("circuitgen-gui.desktop").write_text(
                "[Desktop Entry]\nType=Application\nName=CircuitGen Desktop\n"
                "Exec=/usr/bin/circuitgen-desktop\nIcon=circuitgen\nTerminal=false\n"
                "Categories=Development;Electronics;\n",
                encoding="utf-8",
            )


def build_deb(root: Path, output: Path, version: str, arch: str, depends: str) -> None:
    desktop = (root / "usr/bin/circuitgen-desktop").is_symlink()
    if desktop:
        depends += ", " + DEB_DESKTOP_DEPENDS
    description = "CircuitGen desktop and CLI" if desktop else "CircuitGen standalone schematic CLI"
    control = root / "DEBIAN/control"
    control.parent.mkdir()
    deb_arch = {"x64": "amd64", "arm64": "arm64"}[arch]
    control.write_text(
        f"Package: circuitgen\nVersion: {version}\nArchitecture: {deb_arch}\n"
        f"Maintainer: CircuitGen maintainers\nSection: electronics\nPriority: optional\n"
        f"Depends: {depends}\nDescription: CircuitGen standalone schematic CLI\n",
        encoding="utf-8",
    )
    subprocess.run(["dpkg-deb", "--root-owner-group", "--build", str(root), str(output)], check=True)


def build_rpm(root: Path, work: Path, output: Path, version: str, arch: str) -> None:
    rpm_arch = {"x64": "x86_64", "arm64": "aarch64"}[arch]
    desktop = (root / "usr/bin/circuitgen-desktop").is_symlink()
    desktop_requires = f"Requires: {RPM_DESKTOP_DEPENDS}" if desktop else ""
    desktop_files = (
        "/usr/bin/circuitgen-desktop\n/usr/share/applications/circuitgen-gui.desktop" if desktop else ""
    )
    description = "CircuitGen desktop and CLI" if desktop else "CircuitGen standalone schematic CLI"
    spec = work / "circuitgen.spec"
    spec.write_text(
        f"""%global debug_package %{{nil}}
%global _build_id_links none
%global __strip /bin/true
%global __requires_exclude_from ^/usr/lib/circuitgen/.*$
%global __provides_exclude_from ^/usr/lib/circuitgen/.*$
Name: circuitgen
Version: {version}
Release: 1
Summary: {description}
License: MIT
Requires: glibc >= 2.39, libgcc, libstdc++, zlib, bzip2-libs, xz-libs, ncurses-libs, readline
{desktop_requires}

%description
{description} with its private Python runtime.

%install
mkdir -p "%{{buildroot}}"
cp -a "%{{circuitgen_payload}}/." "%{{buildroot}}/"

%files
/usr/bin/circuit
{desktop_files}
/usr/lib/circuitgen
/usr/share/applications/circuitgen.desktop
/usr/share/icons/hicolor/scalable/apps/circuitgen.svg
%license /usr/share/doc/circuitgen/copyright
""",
        encoding="utf-8",
    )
    subprocess.run([
        "rpmbuild", "-bb", "--target", rpm_arch,
        "--define", f"_topdir {work}", "--define", f"circuitgen_payload {root}", str(spec),
    ], check=True)
    [built] = (work / "RPMS" / rpm_arch).glob("circuitgen-*.rpm")
    shutil.copy2(built, output)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("output", type=Path, help="New output directory.")
    parser.add_argument("--package", action="append", default=[], choices=("pkg", "deb", "rpm"),
                        help="Also build a native package. Repeat for multiple formats.")
    parser.add_argument("--deb-depends", help="Verified Debian runtime dependencies for this bundle.")
    args = parser.parse_args()
    bundle = args.bundle.resolve()
    match = re.fullmatch(r"circuitgen-(\d+\.\d+\.\d+)-(macos|linux)-(x64|arm64)", bundle.name)
    if not match:
        parser.error("Expected a versioned macOS or Linux bundle from build.py.")
    version, system, arch = match.groups()
    local_system = {"darwin": "macos", "linux": "linux"}.get(sys.platform)
    local_arch = {"x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(platform.machine())
    if (system, arch) != (local_system, local_arch):
        parser.error("Package the bundle on a matching OS and architecture.")
    formats = list(dict.fromkeys(args.package))
    if set(formats) - ({"pkg"} if system == "macos" else {"deb", "rpm"}):
        parser.error("The package format does not match the target OS.")
    if "deb" in formats and (not args.deb_depends or not re.fullmatch(
        r"[a-zA-Z0-9.+,()~:<>=| -]+", args.deb_depends
    )):
        parser.error("Provide verified --deb-depends for the target distribution.")
    try:
        verify_launcher(bundle / "circuit", system, arch)
        gui = (bundle / "CircuitGen.app/Contents/MacOS/CircuitGen" if system == "macos"
               else bundle / "desktop/circuitgen-desktop")
        if (bundle / "desktop-notices").is_dir():
            verify_launcher(gui, system, arch)
        if not (bundle / "_internal").is_dir():
            parser.error("The bundle is missing its private runtime.")
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    output = args.output.resolve()
    if output.is_relative_to(bundle):
        parser.error("Choose an output directory outside the bundle.")
    output.mkdir(parents=True, exist_ok=False)
    artifact_name = bundle.name + ("-desktop" if (bundle / "desktop-notices").is_dir() else "")
    archive = output / f"{artifact_name}-portable.tar.gz"
    with tarfile.open(archive, "x:gz") as tar:
        tar.add(bundle, arcname=bundle.name)
    print(archive, flush=True)
    if not formats:
        return
    with tempfile.TemporaryDirectory(prefix="circuitgen-package-") as temporary:
        work = Path(temporary)
        root = work / "payload"
        stage(root, bundle, "/usr/local" if system == "macos" else "/usr")
        for package in formats:
            artifact = output / f"{artifact_name}.{package}"
            if package == "pkg":
                subprocess.run([
                    "pkgbuild", "--root", str(root), "--identifier", PACKAGE_ID,
                    "--version", version, "--install-location", "/", "--ownership",
                    "recommended", str(artifact),
                ], check=True)
            elif package == "deb":
                build_deb(root, artifact, version, arch, args.deb_depends)
                shutil.rmtree(root / "DEBIAN")
            else:
                build_rpm(root, work, artifact, version, arch)
            print(artifact, flush=True)


if __name__ == "__main__":
    main()
