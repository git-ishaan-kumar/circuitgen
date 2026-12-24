# Engineering export regression fixtures

The directory version identifies the test data. It does not add a version field to CircuitGen JSON. Keep `v1` stable when adding new fixture revisions.

`v1/loaded_filter.json` contains an AC source, a series resistor and inductor, and a parallel capacitor and load. The IDs `R1` and `r1` must remain distinct. The shared return connects three pins. The resistor values exercise UTF-8 text and unit scaling.

Run from the repository root with the development environment activated.

```bash
python -m pytest -q -rs tests/test_export_compatibility.py tests/test_kicad.py tests/test_spice.py
```

For independent checks, put KiCad 10's `kicad-cli` and ngspice on PATH. The Windows reference environment uses Python 3.14.11, KiCad 10.0.9 and ngspice 47 with `ngspice_con.exe`. On Linux and macOS use the `ngspice` console executable. Check the skip report. Missing tools leave the corresponding external checks unverified.

- JSON round trips preserve component identifiers, values, terminal groups and field order. The tests compare repeated serialized output after reloading.
- KiCad reads the generated schematic and exports XML. The test compares native terminal groups and component values using the exported name maps and independent pin numbering.
- SPICE tests reconstruct terminal groups from device lines, check polarity, compare SI values and verify the source phase. The ngspice integration tests separately check the DC operating point and AC cutoff on trusted examples.

To reproduce the exports manually in a fresh output directory, run the following commands from the repository root.

```bash
circuit export tests/fixtures/exports/v1/loaded_filter.json -o sandbox/output/filter.json
circuit export tests/fixtures/exports/v1/loaded_filter.json -o sandbox/output/filter.kicad_sch
circuit export tests/fixtures/exports/v1/loaded_filter.json -o sandbox/output/filter.cir --reference-net RETURN --ac-phase source=-45
```
