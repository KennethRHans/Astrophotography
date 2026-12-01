# Draft App Review notes — version 1.60, build 5

Please review this replacement for rejected build 4 under guideline 2.5.1.

The numerical dependencies now use audited NumPy/SciPy builds linked to bundled
OpenBLAS. Tk is excluded. Our audit found no references to the API symbols listed
in the rejection in the collected native code. The external tipping control and
payment destination are removed from the macOS app.

This app performs FITS opening, stacking, editing and export locally. No app
account or login is required. Linear FITS data is retained when saving linear
FITS; display/raster exports include the chosen adjustments.

Object Reference is a separate optional guide implemented with public WKWebView
APIs. Opening its panel does not fetch a reference. A user must allow online
access and click Load. Reference requests contain selected public sky coordinates
and field width, not the user's working image, filenames or full FITS header.
Local reference photos and offline saved references are also supported.

To exercise the online guide without an astronomy file, open Object Reference,
select M77 (or enter RA 40.6696, Dec -0.0133 and field width 0.5 degrees), enable
consent and click Load online reference. A survey/provider caption identifies
the downloaded reference. It is not a processed copy of the user's working image.

This build targets Apple Silicon and macOS 26.0 or later. The included third-party
notices and matching Aladin Lite source/licenses remain bundled.

Privacy policy:
https://github.com/KennethRHans/Astrophotography/blob/codex/macos-app-review-fixes/PRIVACY.md

These are draft notes for Ken to review and paste into App Store Connect.
Nothing has been sent to App Review by this kit.
