# Easy Astro Studio 1.60 — App Store upload kit, build 5

Bundle: com.astrivanta.easyastrostudio  
Team: XHRHMQ4A9G  
App Store Connect Apple ID: 6832157430

This kit contains the exact sandbox app Ken accepted, including the removal of
the coffee button and payment destination. The app ZIP is verified by SHA-256;
the application is not rebuilt. It requires Apple Silicon and macOS 26+.

## Create the upload package on your Mac

Use your existing distribution certificates and provisioning profile. You do
not need to create or revoke certificates again.

1. Unzip the GitHub download, then unzip the upload-kit ZIP inside it.
2. Open the extracted kit folder and double-click **Prepare-App-Store.command**.
   If macOS prevents opening that command file, open Terminal in the kit folder
   and run the command below instead.
3. Allow Keychain access if macOS prompts while signing.

The Terminal command, with no edits required for your existing setup, is:

    python3 scripts/prepare_app_store_upload.py

It creates these files on your Desktop:

- EasyAstroStudio-1.60-build5.pkg
- EasyAstroStudio-1.60-build5.json

The script uses the certificate fingerprints that worked previously, the login
Keychain and this existing profile:
~/Documents/comastrivantaeasyastrostudio.provisionprofile

It checks the tested app, runs the API-symbol audit, signs a temporary copy with
the App Store profile and creates the distribution-signed installer. Download
attributes are cleared on the staged copy before signing to prevent error 91109.
Your original sandbox app, profile, certificates and previous packages stay intact.
Private keys remain in Keychain; no password or private key is included in this kit.

Build 4 was the reviewed build. Build 5 is the next upload. If you have already
uploaded build 5 for processing, use the next unused build number, for example:

    python3 scripts/prepare_app_store_upload.py --build-number 6

If you moved the existing profile, add its actual path:

    python3 scripts/prepare_app_store_upload.py --profile "/actual/path/profile.provisionprofile"

Existing PKG/JSON output files are never replaced. If certificate/profile
validation fails, keep the exact error; do not delete or revoke keys to resolve it.

## Upload using Transporter

1. Open Apple Transporter on the Mac and sign in.
2. Add the new Desktop PKG, validate it, then choose **Deliver**.
3. Wait for processing in App Store Connect and select build 5 for version 1.60.
4. Update screenshots if needed, use the matching public privacy-policy URL below,
   and copy/adapt APP_REVIEW_NOTES.md when resubmitting the rejected version.

Privacy-policy URL matching the bundled policy:
https://github.com/KennethRHans/Astrophotography/blob/codex/macos-app-review-fixes/PRIVACY.md

The kit performs no upload or review submission. The PKG must receive Apple's
Transporter/processing validation; local signature success is not App Review approval.

## Manual signing command, if needed

The wrapper above fills these arguments for you. The underlying signing tool is
also included for an app you already extracted:

    python3 scripts/package_app_store.py --help

Use version 1.60 and build 5 (or a later unused build number). The actual native
libraries require macOS 26.0; do not lower that minimum in Info.plist without
replacing and validating the incompatible library builds.
