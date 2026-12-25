#!/bin/bash
# Makes dist/release/CharacterAnimator-macOS.dmg from dist/CharacterAnimator.app.
set -euo pipefail
cd "$(dirname "$0")/.."

app="dist/CharacterAnimator.app"
image="dist/release/CharacterAnimator-macOS.dmg"
inside="build/dmg"

codesign --verify --deep --strict "$app"
trap 'rm -rf "$inside"' EXIT
rm -rf "$inside"
mkdir -p "$inside" dist/release
ditto "$app" "$inside/CharacterAnimator.app" # keeps links and signatures
ln -s /Applications "$inside/Applications"

# macOS sometimes still reads the folder, and hdiutil then says that it is busy.
for attempt in 1 2 3 4 5; do
    if hdiutil create -volname CharacterAnimator -srcfolder "$inside" -fs HFS+ -format UDZO -ov "$image"; then
        exit 0
    fi
    echo "Attempt $attempt did not work"
    sleep 5
done
exit 1
