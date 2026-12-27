---
title: New Ways to Install CircuitGen
description: Choose a Python installation or a standalone installer for your system.
slug: installing-circuitgen
date: 2026-12-26
authors: [ishaan]
tags: [python]
tldr:
  - label: Python library
    text: 'Install CircuitGen with pip in the Python environment used by your project.'
  - label: Isolated CLI
    text: 'Use pipx or uv to give the command its own Python environment.'
  - label: Native installers
    text: 'Choose a Windows installer, a Linux package, or a portable download from the Download page.'
---

import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

CircuitGen 1.4.1 adds more ways to install the standalone CLI. Windows has a setup installer and a portable ZIP. Linux has DEB and RPM packages plus a portable archive. macOS has a portable archive, with Homebrew instructions when the public tap is available. Each standalone build includes its Python runtime, so you do not need to install Python separately to run `circuit`.

The [Download page](/download) shows the files available for each operating system and architecture, with setup instructions and checksums. It is the best place to start if you are unsure which file to choose.

<!-- truncate -->

## Choose a native download

Use a standalone download when you want the CLI without setting up Python. Choose your system below, then follow the current instructions on the [Download page](/download).

<Tabs groupId="circuitgen-install-platform">
<TabItem value="windows" label="Windows">

Choose the setup `.exe` to install CircuitGen, or the portable `.zip` to extract and run from a folder. The installer can add CircuitGen to your user PATH. With the portable download, run `circuit.exe` from the extracted folder. Windows may warn about or block a download; if that happens, try the other Windows download or use a Python installation below.

</TabItem>
<TabItem value="macos" label="macOS">

Choose the Homebrew Cask if the public tap is available, or download the portable `.tar.gz` archive. The Cask installs the `circuit` command through Homebrew. For the archive, extract it and run `./circuit` from the extracted folder. macOS may warn about or block the archive; the Download page lists Python installation options too.

</TabItem>
<TabItem value="linux" label="Linux">

Choose the `.deb` package for Debian or Ubuntu, the `.rpm` package for Fedora or RHEL-family distributions, or the portable `.tar.gz` archive. Match the download to your system's x64 or ARM64 architecture. The Download page has the package install commands and the portable setup steps.

</TabItem>
<TabItem value="chromeos" label="ChromeOS">

Use the same Linux `.deb` package in the ChromeOS Linux development environment. Choose x64 or ARM64 to match the container, then follow the install command on the Download page.

</TabItem>
</Tabs>

## Install with Python

Choose a Python install when your project imports `circuitgen`, or if an operating system blocks a standalone download. Install CircuitGen in the Python environment that will run your project.

### Python project or active environment

Use `pip` to install the library and CLI into your current Python environment:

```sh
python -m pip install circuitgen
```

### Standalone CLI environment

Use `pipx` or `uv` when you want the `circuit` command separate from your project's dependencies. These tools manage a dedicated Python environment for CircuitGen:

```sh
pipx install circuitgen
```

```sh
uv tool install circuitgen
```

## Check the installation

Open a new terminal and run `circuit --version`. If more than one CircuitGen installation is present, run `where.exe circuit` on Windows or `command -v circuit` on macOS and Linux to see which command your terminal selected. The [Getting Started guide](/docs/getting-started#install) covers upgrades, removal, and installation checks.
