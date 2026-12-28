#!/bin/sh
set -eu
echo 'Chuanxu Community Desktop | Portal only'
umask 077
if [ "${1:-}" = --profile ]; then
    [ "$#" = 4 ] && [ -f "$2" ] && [ -n "$3" ] && [ -n "$4" ] || exit 2
    site=$(cat -- "$2")
    [ "$site" = "$3#sha256=$4" ] || { echo 'Check site and fingerprint.' >&2; exit 2; }
    set -- "$site"
fi
cd "$(dirname "$0")"
case "$(uname -m)" in
    x86_64) target=linux-x86_64 ;;
    aarch64|arm64) target=linux-arm64 ;;
    *) echo 'Unsupported CPU' >&2; exit 2 ;;
esac
[ "$(cat TARGET)" = "$target" ] || { echo 'Wrong Desktop package for this CPU' >&2; exit 2; }
sha256sum --quiet -c SHA256SUMS
: "${HOME:?Absolute HOME required}"
site=${1:-${CHUANXU_SITE:-}}
if [ "$#" -gt 1 ] || { [ -n "$site" ] && ! ./chuanxu-desktop --check-site "$site"; }; then
    echo 'Use one optional HTTPS origin, for example sh install.sh https://intranet.example:8443' >&2
    exit 2
fi
base="$HOME/.local/share/CXPortal"
entry="$HOME/.local/share/applications"
case "$HOME" in
    /*) ;;
    *) echo 'Absolute HOME required' >&2; exit 2 ;;
esac
case "$HOME" in
    *[!a-zA-Z0-9_./-]*) echo 'Unsupported desktop entry path' >&2; exit 2 ;;
esac
mkdir -p "$base" "$entry"
install -m 700 chuanxu-desktop "$base/chuanxu-desktop.new"
[ -e "$base/Desktop.profile" ] || { [ ! -f Desktop.profile ] || install -m 600 Desktop.profile "$base/Desktop.profile"; }
install -m 600 chuanxu-mark.svg "$base/chuanxu-mark.svg"
mv -f "$base/chuanxu-desktop.new" "$base/chuanxu-desktop"
cat > "$entry/CXPortal.desktop" <<ENTRY
[Desktop Entry]
Type=Application
Name=Chuanxu Community Desktop
Name[zh_CN]=川序社区版 Desktop
Exec="$base/chuanxu-desktop" "$site"
Icon=$base/chuanxu-mark.svg
Terminal=false
Categories=Office;Network;
ENTRY
echo "Installed $target. Launch Chuanxu Community Desktop from the application menu."
