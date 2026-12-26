---
title: Installing CircuitGen without Python
description: Get CircuitGen from the Download page and run the CLI with its bundled Python runtime.
slug: installing-circuitgen
date: 2026-12-26
authors: [ishaan]
tags: [python]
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

This release provides portable archives for Windows, macOS, and Linux. Extract the archive and keep the files together. The Download page lists the tested targets and checksums.

<Tabs groupId="circuitgen-install-platform">
<TabItem value="windows" label="Windows">

Choose x64 or ARM64. Extract the ZIP and run `circuit.exe` from the extracted folder. Keep it beside `_internal`.

</TabItem>
<TabItem value="macos" label="macOS">

Choose Intel or Apple Silicon. Extract the portable archive and run `./circuit` from the extracted folder.

</TabItem>
<TabItem value="linux" label="Linux">

Choose x64 or ARM64. Extract the portable archive and run `./circuit`. The Linux builds were smoke-tested on Ubuntu 24.04.

</TabItem>
<TabItem value="chromeos" label="ChromeOS">

Use the Python installation below from the Linux development environment. A standalone download for ChromeOS is pending verification.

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
