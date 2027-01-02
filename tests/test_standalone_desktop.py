"""Regression checks for desktop candidate packaging alongside the CLI."""
from __future__ import annotations

import importlib.util
import json
import struct
import sys
from pathlib import Path
from types import SimpleNamespace
from zipfile import ZipFile

import pytest


HERE = Path(__file__).resolve().parents[1] / "packaging" / "standalone"


def load_script(name):
    spec = importlib.util.spec_from_file_location(f"standalone_{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_pe(path, subsystem=3, machine=0x8664):
    path.parent.mkdir(parents=True, exist_ok=True)
    data = bytearray(256)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x40)
    data[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<H", data, 0x44, machine)
    struct.pack_into("<H", data, 0x40 + 24 + 68, subsystem)
    path.write_bytes(data)


@pytest.mark.parametrize("desktop", [False, True])
def test_windows_candidate_keeps_separate_runtimes(tmp_path, monkeypatch, desktop):
    windows = load_script("windows")
    arch = "x64" if desktop else "arm64"
    machine = windows.MACHINES[arch]
    bundle = tmp_path / f"circuitgen-1.4.1-windows-{arch}"
    make_pe(bundle / "circuit.exe", machine=machine)
    make_pe(bundle / "_internal/python313.dll", machine=machine)
    if desktop:
        make_pe(bundle / "desktop/circuitgen-desktop.exe", subsystem=2)
        make_pe(bundle / "desktop/_internal/python313.dll")
    output = tmp_path / "output"
    variant = "-desktop" if desktop else ""
    compiler = tmp_path / "ISCC.exe"
    compiler.touch()

    def compile_installer(command, *, check):
        assert check
        definitions = [arg for arg in command if arg.startswith("/DHasDesktop")]
        assert definitions == (["/DHasDesktop=1"] if desktop else [])
        (output / f"{bundle.name}{variant}-setup.exe").touch()

    monkeypatch.setattr(windows.subprocess, "run", compile_installer)
    monkeypatch.setattr(sys, "argv", ["windows.py", str(bundle), str(output), "--iscc", str(compiler)])
    windows.main()
    with ZipFile(output / f"{bundle.name}{variant}-portable.zip") as archive:
        names = archive.namelist()
    assert f"{bundle.name}/circuit.exe" in names
    assert (f"{bundle.name}/desktop/circuitgen-desktop.exe" in names) is desktop


@pytest.mark.parametrize("system,plugin", [("windows", "windows"), ("macos", "cocoa"), ("linux", "xcb")])
def test_candidate_smoke_checks_the_native_plugin(tmp_path, monkeypatch, system, plugin):
    ci = load_script("ci_artifacts")
    bundle = tmp_path / "bundle"

    def fake_run(command, *, cwd, env, **kwargs):
        assert env["QT_QPA_PLATFORM"] == plugin
        assert "QT_PLUGIN_PATH" not in env
        assert "PYTHONPATH" not in env
        if system == "linux":
            assert command[:2] == ["xvfb-run", "-a"]
        assert command[-3] == "--bundle-smoke"
        Path(command[-2]).write_text(json.dumps({
            "version": ci.__version__, "platform": plugin, "qt": "6",
        }), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setenv("QT_PLUGIN_PATH", "unrelated")
    monkeypatch.setenv("PYTHONPATH", "unrelated")
    monkeypatch.setattr(ci.subprocess, "run", fake_run)
    assert ci.smoke_desktop(bundle, tmp_path, system)["platform"] == plugin


def test_linux_staging_registers_a_graphical_launcher(tmp_path, monkeypatch):
    unix = load_script("unix")
    bundle = tmp_path / "bundle"
    assets = bundle / "_internal/circuitgen/assets"
    assets.mkdir(parents=True)
    (assets / "icon-dark.svg").write_text("<svg/>")
    (assets.parent / "LICENSE").write_text("license")
    (bundle / "desktop").mkdir()
    links = {}
    monkeypatch.setattr(Path, "symlink_to", lambda path, target: links.update({path.name: target}))
    payload = tmp_path / "payload"
    unix.stage(payload, bundle, "/usr")
    assert links["circuit"] == Path("../lib/circuitgen/circuit")
    assert links["circuitgen-desktop"] == Path("../lib/circuitgen/desktop/circuitgen-desktop")
    shortcut = (payload / "usr/share/applications/circuitgen-gui.desktop").read_text()
    assert "Exec=/usr/bin/circuitgen-desktop\n" in shortcut
    assert "Terminal=false\n" in shortcut


def test_windows_rejects_console_desktop_launcher(tmp_path, monkeypatch, capsys):
    windows = load_script("windows")
    bundle = tmp_path / "circuitgen-1.4.1-windows-x64"
    make_pe(bundle / "circuit.exe")
    make_pe(bundle / "_internal/python313.dll")
    make_pe(bundle / "desktop/circuitgen-desktop.exe")
    output = tmp_path / "output"
    monkeypatch.setattr(sys, "argv", ["windows.py", str(bundle), str(output)])
    with pytest.raises(SystemExit, match="2"):
        windows.main()
    assert "Windows GUI subsystem" in capsys.readouterr().err
    assert not output.exists()


def test_macos_stages_app_separately_from_cli(tmp_path, monkeypatch):
    unix = load_script("unix")
    bundle = tmp_path / "bundle"
    executable = bundle / "CircuitGen.app/Contents/MacOS/CircuitGen"
    executable.parent.mkdir(parents=True)
    executable.write_bytes(b"desktop")
    (bundle / "circuit").write_bytes(b"cli")
    monkeypatch.setattr(Path, "symlink_to", lambda path, target: None)
    payload = tmp_path / "payload"
    unix.stage(payload, bundle, "/usr/local")
    assert (payload / "Applications/CircuitGen.app/Contents/MacOS/CircuitGen").read_bytes() == b"desktop"
    assert (payload / "usr/local/lib/circuitgen/circuit").read_bytes() == b"cli"
    assert not (payload / "usr/local/lib/circuitgen/CircuitGen.app").exists()

def test_freezer_runs_the_desktop_as_a_separate_windowed_build(tmp_path, monkeypatch):
    build = load_script("build")
    root = tmp_path / "repo"
    root.mkdir()
    (root / "LICENSE").write_text("license", encoding="utf-8")
    out = tmp_path / "build"
    bundle = out / "dist/versioned"
    bundle.mkdir(parents=True)
    (bundle / "circuit.exe").write_bytes(b"cli")
    requested = []

    def fake_run(command, *, cwd, check):
        requested.extend(command)
        output = Path(command[command.index("--distpath") + 1]) / "circuitgen-desktop"
        output.mkdir(parents=True)
        (output / "circuitgen-desktop.exe").write_bytes(b"gui")

    monkeypatch.setattr(build.subprocess, "run", fake_run)
    monkeypatch.setattr(build.metadata, "distribution", lambda name: SimpleNamespace(
        version="test-version", metadata={}, files=[],
    ))
    build.build_desktop(root, HERE, out, bundle, "windows")
    assert "--windowed" in requested and "--console" not in requested
    assert requested[requested.index("--collect-data") + 1] == "circuitgen.desktop"
    assert requested[-1].endswith("desktop_launcher.py")
    assert (bundle / "circuit.exe").read_bytes() == b"cli"
    assert (bundle / "desktop/circuitgen-desktop.exe").read_bytes() == b"gui"
    assert (bundle / "desktop-notices/build-dependencies.json").is_file()
