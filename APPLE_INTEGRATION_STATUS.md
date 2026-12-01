# Apple App Review and Windows 1.7.1 integration (work in progress)

Work branch: codex/macos-app-review-fixes. Apple version remains 1.60 during development.
No new distributable or App Store submission is produced by the diagnostic workflow.

## App Review correction

Apple's 2.5.1 report identified numerical BLAS/LAPACK references in NumPy/SciPy
and a private notification in bundled Tk. Mac dependency installation selects
the official macOS 12-compatible OpenBLAS wheels rather than Accelerate wheels.
Tk and Qt WebEngine are excluded. The dependency analysis and future build gate
audit the exact symbols cited by Apple, including versioned aliases.
A clean audit is evidence for those reported names, not a guarantee of acceptance.

## Adaptive opening

Source pin: af4e91d5387cd02419d828dd70044ce3cb7fcebc.
New linear FITS images and new stacks use a fixed original-field, linked RGB
opening transfer with a 20% estimated sky target. Legacy retains the older bright
preview. Mode changes, Compare, reset, crop, history and project restoration use
the selected transfer. Existing projects lacking a transfer remain Legacy.
Original linear data, FITS headers and linear FITS exports remain unchanged.
Raster exports include display processing.

Shared .astro project format 2 is written when any current or history state
uses Adaptive. All-legacy histories remain format 1. This Apple reader accepts
both. Windows 1.7.1 understands the opening transfer; older Windows 1.7.0 readers
reject version 2. Apple retains its extra legacy sky slider and native file save
coordination; Windows readers may reject states containing unsupported controls.
Cross-platform file acceptance must be checked with the receiving version.
No object-reference image or cache is embedded in .astro projects.

## Object Reference on macOS

The optional dock shares the right side with Labels & Objects. It is a separate
guide and cannot enter processing, crop, labels, history, dirty state or exports.
Pointing is suggested from complete original-field WCS or local catalog aliases.
No survey request is made until consent and Load. Changing image/project,
hiding/switching the panel or starting busy work revokes permission and cancels.

Qt WebEngine is not used: Qt documents incompatibility with the Mac App Store.
The Mac panel uses WKWebView through PyObjC and a nonpersistent data store.
WKContentRuleList blocks direct HTTP(S)/WebSocket subresource requests.
The renderer's allowed survey fetches pass through a native broker limited to
HTTPS GET/HEAD/OPTIONS and fixed mirror paths; redirects are checked too.
Main-frame nonce, context epoch and per-renderer token checks reject stale or
unexpected messages. No native file API is exposed to the renderer.

Pinned unmodified Aladin Lite 3.8.2, matching source, licenses and captions are
prepared locally before build. The default color mirrors and NASA grayscale
fallback match the handoff. Native photo selection uses the existing sandbox
file access flow; images are read in memory. Up to five downloaded color
references may be saved in a separate atomic JSON cache inside app storage.
Clear only removes that cache. The reference browser's GPU selection is
independent from the existing Metal processing checkbox.

Public and embedded privacy documents in this branch have matching reference
disclosures. Publish the matching public policy before releasing the feature.

## Validation boundary

The diagnostic workflow runs Python regressions, Metal checks when a device is
present, source GUI/offline reference checks, and PyInstaller Analysis without
creating an executable/app/archive. Final signed App Sandbox validation and
default WebGL behavior on Ken's Apple Silicon Mac remain required. Windows test
results are provenance, not Mac validation. Packaging and release remain on hold.


## Mac validation completed December 1, 2026

Tested runtime commit: f07166f5570a8bd1182285b2c7aad083de4ebd1c.
[Diagnostic run](https://github.com/KennethRHans/Astrophotography/actions/runs/46712162310)
completed successfully on macOS 26 arm64, Python 3.12.

- Python suite: **188 passed, 14 skipped**. Platform/OpenCL cases remain skipped;
  the existing and adaptive Metal comparisons executed successfully.
- Source GUI smoke: passed, including Metal, Dock restore, ordinary image/project
  operations, independent reference state, offline saved-reference loading and a
  local photo through the native chooser integration.
- Default WebKit graphics: real public M77 loaded a color reference from MAST,
  17 color tiles, nonblank variance 596.64, center RA 40.6696 / Dec -0.0133.
  No unsafe browser or software-renderer flags were used.
- Original rejected dependency set: 392 native files / 192 reported-name
  references. Selected OpenBLAS wheels: 130 native files / zero.
- Final PyInstaller **Analysis-only** collection: 392 native files /
  **zero references to the API names in Apple's report**. Tk and Qt WebEngine
  were absent. No EXE, app bundle, installer, provisioning or Store upload was
  created.

The source port also handles NaN/Inf coverage while computing the opening
statistics and rendering: invalid coverage stays black and the original array
is unchanged. This is an additional robustness change for Windows maintainers
to consider alongside the shared handoff.

Still unverified: a frozen/signed App Sandbox build on Ken's Mac, real private
captures, Retina/layout interaction, forced mirror failures/NASA fallback on
macOS, and a full offline app restart. These remain release acceptance work;
the source and runner results do not establish App Store approval or completion
of the handoff's entire packaged-Mac checklist.


## Authorized sandbox download — December 1, 2026

Ken requested the sandbox download after the source validation. The development
bundle was built at a73370ea5aaea43834630cf702e0f052dae78e29 and passed its
frozen App Sandbox smoke test, including denial of an unselected external file,
Metal, ordinary project/image operations, native local references and a real M77
color request (MAST, 17 tiles). The archived copy was extracted and its complete
code signature verified again. It is ad hoc signed, not Developer ID notarized.
No App Store or TestFlight upload was performed.

[Sandbox build run](https://github.com/KennethRHans/Astrophotography/actions/runs/46716815796)
and [download artifact](https://github.com/KennethRHans/Astrophotography/actions/runs/46716815796/artifacts/15526092569).

App ZIP SHA-256:
b0516932268477b51c40e1e509e887a3509440a008f9354bcb278b8338f9ebcd

**This candidate requires Apple Silicon and macOS 26.0 or later.** Native
inspection found that the installed PySide6 6.12.1 / shiboken6 Python bindings
have a macOS 26.0 deployment target even though their wheel filenames advertise
macOS 14. The Qt frameworks themselves require 14.4; the Metal bridge targets
12.0. Setting MACOSX_DEPLOYMENT_TARGET cannot change the deployment targets of
prebuilt wheels. Do not lower Info.plist below the actual shipped native code.
An earlier-macOS candidate needs a compatible Qt binding wheel set or rebuilt
bindings and the same frozen sandbox validation. Ken's macOS version has been
requested and is not yet known.

Physical-Mac acceptance with Ken's own captures, cold offline restart, mirror
failures/NASA fallback, Retina/layout and App Store distribution signing remain
pending.


## Apple footer correction — December 1, 2026

Removed the tipping control and its Cash App payment destination entirely from
the Apple branch. The previous Store-specific marker already hid the control
in Store builds; the sandbox had still exposed it. Both Apple variants now
omit it. Feedback and planner links remain, and the Windows branch is unchanged.
Public and embedded policy wording identifies donations as a Windows feature.

Validated runtime commit: 83f57b55fe6c4353e99f70f236a31fe78b17bb07.
[Successful sandbox build](https://github.com/KennethRHans/Astrophotography/actions/runs/46734149593)
and [replacement download](https://github.com/KennethRHans/Astrophotography/actions/runs/46734149593/artifacts/15536215204).
Targeted feedback/distribution tests and the frozen sandbox smoke passed.
The frozen check asserts that neither the coffee control nor its payment
destination exists, then exercises the usual app, Metal and reference checks.
The archived app's extracted code signature was verified. This remains an
Apple Silicon / macOS 26+ ad hoc development build; no Store upload occurred.
