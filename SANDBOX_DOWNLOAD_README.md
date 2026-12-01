# Easy Astro Studio — Apple Silicon sandbox test

This is the App Review fixes / Windows 1.7.1 feature test, with Apple version 1.60.
It is a direct-download development app, ad hoc signed with App Sandbox enabled.
It is not notarized or signed with a Developer ID distribution certificate.
The current candidate requires Apple Silicon and macOS 26.0 or later; the
selected Qt Python bindings have that actual native deployment target.

## Open it

1. Unzip the downloaded GitHub artifact, then unzip the app ZIP inside it.
2. Quit your older Easy Astro Studio before opening this copy.
3. Move the extracted EasyAstroStudio.app into a separate test folder and open it.
   If macOS blocks it, choose System Settings → Privacy & Security → Open Anyway
   for this app, then confirm Open. Keep your previous app until testing finishes.

Test copies of projects. Adaptive projects use .astro format 2; older readers
reject these files. Existing projects retain Legacy rendering.

## What to test

- Open a FITS: Adaptive should open with a darker sky. Try Legacy, sliders,
  Compare, reset, crop and Undo/Redo. Reopen an old project and confirm its look.
- Enable/disable GPU and compare the settled preview and raster export.
  Save/open a project copy and confirm the same rendering and history.
- Open Object Reference next to Labels & Objects. Its guide must stay separate
  from editing and exports. Neither opening the panel nor editing may fetch.
- Choose an object/field, check consent and Load. Try a local photo through the
  native chooser. Hide/switch the panel or open another image while loading.
- Save a color reference, quit, disconnect the network, reopen the same field
  and use Load saved reference (offline), without checking online consent.
- Check light/dark themes, window resizing, Retina layout and Dock restore.
- For the mirror/fallback check, try manual mirrors and NASA grayscale, and
  verify readable errors when offline.

The included validation JSON identifies the exact build and automatic checks.
The signed sandbox was checked for denial of an unselected file, native viewer
loading, local-photo handling, Metal, and a public M77 color request. This does
not replace testing your own captures on your Mac or establish App Store approval.
No certificates, private keys or App Store upload are included.
