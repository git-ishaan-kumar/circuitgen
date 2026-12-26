---
title: Installing CircuitGen without Python
description: Get CircuitGen from the Download page and run the CLI with its bundled Python runtime.
slug: installing-circuitgen
date: 2026-12-25
authors: [ishaan]
tags: [python]
draft: true
tldr:
  - label: Python projects
    text: 'Install CircuitGen in the environment that imports it.'
  - label: Isolated CLI
    text: 'Use pipx or uv to keep command line tools separate from project dependencies.'
  - label: Standalone CLI
    text: 'Choose a verified download for your system and launch the CLI without installing Python separately.'
---

import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

CircuitGen 1.4.0 adds standalone CLI downloads. The bundle includes the Python runtime, so a separate Python installation is unnecessary for running `circuit`. The [Download page](/download) lists the available files by operating system and architecture.

<!-- truncate -->

## Choose a download

Use an installer for a standard installation or a portable archive to run CircuitGen from an extracted folder. Check the Download page for the verified formats, system requirements, and checksums for each target.

<Tabs groupId="circuitgen-install-platform">
<TabItem value="windows" label="Windows">

Choose x64 or ARM64. With the setup wizard, select the PATH option to run `circuit` by name in a new terminal. With the portable ZIP, extract the whole folder and keep `circuit.exe` beside `_internal`.

</TabItem>
<TabItem value="macos" label="macOS">

Choose Intel or Apple Silicon. Open the PKG in Installer, or extract the portable archive and run `./circuit` from the extracted folder.

</TabItem>
<TabItem value="linux" label="Linux">

Choose a package that matches the distribution and architecture. DEB packages target compatible Debian and Ubuntu systems, and RPM packages target compatible Fedora and RHEL-family systems. A portable archive can run from an extracted folder on a compatible system.

</TabItem>
<TabItem value="chromeos" label="ChromeOS">

Enable the Linux development environment first. Use a DEB verified for the container’s Debian release and architecture, and run `circuit` in the Linux terminal after installation.

</TabItem>
</Tabs>

## Python projects

When code uses `import circuitgen`, install the package in the same virtual environment as the project:

```sh
python -m pip install circuitgen
```

This installation also provides the `circuit` command. Activate the environment before running it, or call the command with `python -m circuitgen`.

## An isolated CLI

Use pipx or uv when the CLI needs to be available independently of a project:

```sh
pipx install circuitgen
```

```sh
uv tool install circuitgen
```

These tools create a separate environment for the command and its dependencies. A project that imports CircuitGen still needs its own installation.

## Check which command runs

Open a new terminal and run `circuit --version`. If more than one CircuitGen installation is present, use `where.exe circuit` on Windows or `command -v circuit` on macOS and Linux to find the command chosen by the shell. The [Getting Started guide](/docs/getting-started#install) covers upgrades, removal, and installation verification.
