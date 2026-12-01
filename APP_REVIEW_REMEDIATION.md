# Mac App Review 2.5.1 dependency remediation (work in progress)

Branch: codex/macos-app-review-fixes. Release packaging is held until the two
additional user-requested changes are supplied and incorporated.

The diagnostic workflow inspects the original sandbox artifact from run
42947156461, including native-library bindings and symbols cited by Apple.
It also inspects official PyPI NumPy 2.5.5 and SciPy 1.18.1 wheels selected for
macOS 12/Apple Silicon. These use an alternative OpenBLAS backend. The first
scan found 44 unversioned flagged-symbol references in the original dependency
set and zero in those wheels. The audit now also checks Apple's dollar-suffixed
symbol variants; the original count may increase accordingly.

New build changes:
- Exclude tkinter, _tkinter, Tkinter and PIL.ImageTk; the GUI uses PySide6.
- Install the explicitly selected numerical wheels and constrain later installs.
- Audit the actual frozen dependency collection for all reported API symbols.
- Gate future full app builds on the same native-symbol audit.

Validation uses the macOS runner: numerical-library imports, application regression
suite, Metal bridge/numerical tests, source-app smoke, PyInstaller Analysis-only
dependency collection and native-symbol scans. The analysis does not generate an
EXE, app bundle, installer or release archive. Only diagnostic reports are uploaded.
No Apple account messages, submissions or uploads are automated.

App Review acceptance remains unverified until a future full build is tested,
signed, uploaded, and reviewed. No app features are being removed to work around
the rejection. Standard public library names alone do not establish a private
Apple API call; the diagnostic report retains definition/import and library-binding
details for investigation or reviewer clarification.
