#!/bin/bash
# Makes dist/release/CharacterAnimator-Linux.AppImage from dist/CharacterAnimator.
# Downloads the tool that packs it and the small starter that goes in front, and checks both.
set -euo pipefail
cd "$(dirname "$0")/.."

tools="build/appimage"
folder="build/CharacterAnimator.AppDir"
github="https://github.com/AppImage"
tool="$tools/appimagetool-x86_64.AppImage"
starter="$tools/runtime-x86_64"

fetch() { # address, file, sha256
    curl --fail --location --silent --show-error --retry 3 --output "$2" "$1"
    echo "$3  $2" | sha256sum --check
}

trap 'rm -rf "$tools" "$folder"' EXIT
mkdir -p "$tools" dist/release
fetch "$github/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage" "$tool" \
    ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
fetch "$github/type2-runtime/releases/download/20251108/runtime-x86_64" "$starter" \
    2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d
chmod +x "$tool"

rm -rf "$folder"
mkdir -p "$folder/usr/lib"
cp -a dist/CharacterAnimator "$folder/usr/lib/characteranimator"
cp packaging/characteranimator.desktop "$folder/"
python packaging/icons.py "$folder/characteranimator.png"
ln -s characteranimator.png "$folder/.DirIcon"
cat > "$folder/AppRun" <<'RUN'
#!/bin/sh
here="$(dirname "$(readlink -f "$0")")"
exec "$here/usr/lib/characteranimator/CharacterAnimator" "$@"
RUN
chmod +x "$folder/AppRun"

# The tool is an AppImage too. Unpacking itself first lets it run where FUSE is missing.
ARCH=x86_64 "$tool" --appimage-extract-and-run --no-appstream --runtime-file "$starter" \
    "$folder" dist/release/CharacterAnimator-Linux.AppImage
