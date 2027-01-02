# CircuitGen Desktop candidate bundles

The desktop executable uses a separate one-directory runtime with dynamically
loaded Qt libraries. Keep the runtime together with its executable or macOS
application. The CLI has its own runtime and does not require Qt.

The accompanying build dependency record identifies the Qt for Python wheels
used by the build. The notices directory includes the license files supplied
by those wheels and PyInstaller. CircuitGen and the bundled icon notices are
also included.

This is a build candidate, not a public release. Before distributing it,
review the actual collected Qt modules, their third-party notices, and the
license terms for the exact build. For an LGPL distribution, prepare the
applicable license texts and corresponding source for the exact Qt, PySide6
and Shiboken versions, including any patches, and verify that users can replace
the relevant shared libraries. Carry the required notices and source
availability information with the published distribution. The wheel metadata
and this file are not a substitute for those release materials.

Reference: https://www.qt.io/development/open-source-lgpl-obligations
