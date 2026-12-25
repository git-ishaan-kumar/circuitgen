# Standalone CLI development build

This recipe builds a native folder containing the CLI and its private Python
runtime. Build separately on each target OS with a Python interpreter and
dependencies matching the target architecture. Keep the executable and its
`_internal` folder together.

From an activated, dedicated build virtual environment at the repository root:

```sh
python -m pip install -e . -r packaging/standalone/requirements.txt
python packaging/standalone/build.py /path/to/new-build-directory
```

The script prints the bundle path under the build directory's `dist` folder.
On Windows, open a separate terminal outside the source tree, copy
`examples/led.json` into that working directory, and run the following using
the path printed by the builder:

```powershell
$circuit = 'C:\path\to\bundle\circuit.exe'
$env:CIRCUITGEN_CONFIG_DIR = Join-Path $env:TEMP ('circuitgen-smoke-' + [guid]::NewGuid())
& $circuit --version
& $circuit --help
& $circuit doctor
& $circuit render led.json -o led.svg
& $circuit export led.json -o led.kicad_sch
& $circuit bom led.json
& $circuit
```

Verify the same bundle on a clean target without Python before preparing an
installer. The runtime reports the package version defined by the checkout.

## Windows packaging

Pass the completed Windows bundle to `windows.py`. It checks the PE machine
type of the launcher and bundled Python DLL before writing the portable ZIP.
To also compile the graphical EXE, supply Inno Setup 6's compiler:

```powershell
python packaging/standalone/windows.py C:\path\to\versioned-bundle C:\path\to\new-output --iscc "C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
```

The unsigned setup installs per user. The Start menu shortcut and user PATH
are selectable tasks. For silent installation use `/VERYSILENT /SUPPRESSMSGBOXES`
and select tasks explicitly with `/TASKS=startmenu,userpath` if desired. Open a
new terminal to pick up PATH changes. Use `where.exe circuit` to check whether
another installation takes precedence.

Before releasing, verify clean install, reinstall, upgrade, and uninstall on
native hardware for each architecture. Check both PATH choices, a preexisting
PATH entry, a custom path with spaces, and preservation of user configuration.
