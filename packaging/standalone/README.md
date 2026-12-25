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
