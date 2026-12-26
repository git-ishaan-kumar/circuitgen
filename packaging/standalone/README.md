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
are selected by default on a fresh install. The desktop shortcut is optional.
Setup remembers your task choices for upgrades. For silent installation use `/VERYSILENT /SUPPRESSMSGBOXES`
and select tasks explicitly with `/TASKS=startmenu,userpath` if desired. Open a
new terminal to pick up PATH changes. Use `where.exe circuit` to check whether
another installation takes precedence.

Before releasing, verify clean install, reinstall, upgrade, and uninstall on
native hardware for each architecture. Check both PATH choices, a preexisting
PATH entry, a custom path with spaces, and preservation of user configuration.

## macOS, Linux, and ChromeOS packaging

Build each runtime with a native interpreter and dependencies for x64 or
ARM64. Run the packaging command on a matching host. Each command writes
a portable archive, plus the selected native package:

```sh
python packaging/standalone/unix.py "$bundle" "$output" --package pkg
python packaging/standalone/unix.py "$bundle" "$output" --package deb --package rpm --deb-depends "$verified_deb_dependencies"
```

Use a new output directory for each invocation. Omit `--package` for a
portable archive alone. For Debian, supply the package dependencies verified
against the bundle and its target distro. Build Fedora/RHEL artifacts on the
appropriate family baseline and review the RPM's generated requirements.
Record the tested distro versions and glibc floor before distributing a Linux
archive. Test minimum macOS versions separately for Intel and Apple Silicon.

### Test a native package

- **macOS:** Open the PKG in Installer. It puts the runtime in
  `/usr/local/lib/circuitgen` and links `/usr/local/bin/circuit`. Use
  `pkgutil --files io.github.git-ishaan-kumar.circuitgen` to check the receipt.
  Test upgrades by installing a newer package over an earlier package. For
  manual removal, verify ownership against the receipt, remove that launcher
  and runtime tree, then forget the receipt with
  `sudo pkgutil --forget io.github.git-ishaan-kumar.circuitgen`. The development
  PKG is unsigned and has no notarization.
- **Debian/Ubuntu:** Run `sudo apt install ./PACKAGE.deb`. Test a newer
  package with the same command and remove with `sudo apt remove circuitgen`.
- **Fedora/RHEL family:** Run `sudo dnf install ./PACKAGE.rpm`. Test upgrades with
  `sudo dnf upgrade ./PACKAGE.rpm` and remove with `sudo dnf remove circuitgen`.
- **ChromeOS:** Enable the Linux development environment and check the
  container's architecture with `dpkg --print-architecture`. Use the matching
  DEB only if it was verified for that container's Debian release. Open it
  using **Install with Linux** in Files if offered, or move it to **Linux files**
  and run `sudo apt install ./PACKAGE.deb` in the Linux terminal. Verify on an
  actual Chromebook before advertising support.

Linux packages place the runtime at `/usr/lib/circuitgen` and the launcher
at `/usr/bin/circuit`. Use `command -v circuit` to check which CLI is active.
For portable use, extract the TAR.GZ and run `./circuit` from the extracted
folder, or add that folder to PATH. Keep the launcher and its private runtime
together.

The bundle carries the canonical `assets/icon.svg`. Windows builds convert
it to an ICO for the executable and installer. Linux system packages register
the SVG with a terminal launcher for desktop menus that support it. ChromeOS
uses the Linux launcher where its app integration supports it. The macOS PKG
installs a terminal executable, with the SVG available in the runtime assets.

Run `circuit` after installing if its launcher directory is on PATH. On Windows,
select the PATH task and reopen the terminal. macOS installs to
`/usr/local/bin`, and Linux and ChromeOS use `/usr/bin` inside Linux. Portable
downloads can be run by path or added to PATH after extraction.

## Homebrew Cask

`packaging/homebrew/Casks/circuitgen.rb` describes the macOS Cask for the
architecture-specific portable release archives. It links the bundled
`circuit` executable into Homebrew's bin directory and records the release
SHA-256 values. Update its version, URLs, and checksums for each release. It
does not remove CircuitGen user configuration when uninstalled.

The Cask is tested on both native macOS runners with `brew audit`, installation,
and `circuit --version`. It remains in this repository until a separate public
Homebrew tap repository is created. The archive is not signed or notarized.

## CI artifacts and release channels

Run **Standalone builds** from GitHub Actions to build on six native runners.
Each successful job uploads its distribution files, license, manifest,
and SHA-256 checksums. Windows jobs include both the unsigned Inno Setup EXE
and portable ZIP; the installer test runs the exact EXE from the upload bundle.
Linux jobs also build DEB and RPM candidates and use
native-architecture Ubuntu 24.04, Debian 13, and Fedora 43 containers to
check install, launcher resolution, offline rendering, reinstall, and
removal. These checks do not cover cross-version upgrades or Chromebooks.
macOS jobs also build an unsigned development PKG. A separate job
installs the checkout's wheel through pip, pipx, and uv and runs each launcher.
The workflow requires no publishing credentials.

The runner smoke checks establish that the extracted archive works on the
build runner. Record clean-machine compatibility separately before publishing.
Do not advertise Linux distributions or ChromeOS environments based solely on
the packaging runner's version. The generated manifest records each artifact's
filename, size, SHA-256 checksum, and signing status. Artifacts remain temporary
CI outputs until they are explicitly selected for a release.

Prepare WinGet manifests from a published Windows installer with its verified
URL and checksum and Scoop entries from the verified portable ZIP. Confirm
package identifiers, silent install and upgrade behavior, and registry
requirements before submission. Build artifacts expire, so use durable
release asset URLs for accepted package definitions. Signed installers and
macOS notarization require separately authorized signing infrastructure.
