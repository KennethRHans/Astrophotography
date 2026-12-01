#!/bin/bash
set -u
kit_dir="$(cd -- "$(dirname -- "$0")" && pwd)"
package_result=0
python3 "$kit_dir/scripts/prepare_app_store_upload.py" "$@" || package_result=$?
if [[ "$package_result" -eq 0 ]]; then
  printf '\nThe PKG and JSON report are on your Desktop. Add the PKG to Apple Transporter.\n'
else
  printf '\nPreparation stopped. Keep the error text above for troubleshooting.\n'
fi
printf '\nPress Return to close this window.\n'
read -r close_reply
exit "$package_result"
