#!/bin/sh
# Run from a trusted copy, before extracting an archive.
set -eu
umask 077
[ "$#" = 2 ] || { echo 'Usage: verify.sh ARCHIVE PINNED_CERT_SHA256' >&2; exit 2; }
script_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
archive=$(realpath -- "$1")
archive_name=$(basename -- "$archive")
case "$archive_name" in
    *-linux-x86_64.tar.gz|*-linux-arm64.tar.gz|*-windows-x86_64.zip|*-linux-x86_64.zip|*-linux-arm64.zip) ;;
    *) exit 2 ;;
esac
case "$archive_name" in *[!a-zA-Z0-9._-]*) exit 2 ;; esac
cert=$script_dir/Chuanxu-Desktop.cer
for file in "$archive" "$archive.sha256" "$archive.sig" "$cert"; do
    [ -f "$file" ] && [ ! -L "$file" ] || exit 1
done
[ "$(sha256sum "$cert")" = "$2  $cert" ] || { echo 'Untrusted certificate' >&2; exit 1; }
(cd "$(dirname -- "$archive")" && sha256sum "$archive_name") | cmp - "$archive.sha256"
openssl x509 -inform der -in "$cert" -pubkey -noout > "$script_dir/.verify-key.pem"
trap 'rm -f -- "$script_dir/.verify-key.pem"' EXIT HUP INT TERM
openssl dgst -sha256 -verify "$script_dir/.verify-key.pem" -signature "$archive.sig" \
        -sigopt rsa_padding_mode:pss -sigopt rsa_pss_saltlen:32 "$archive.sha256"
case "$archive" in
    *-linux-*.tar.gz)
        if [ -e chuanxu-desktop ] || [ -L chuanxu-desktop ]; then
            cd "$script_dir"
            [ -f chuanxu-desktop ] && [ ! -L chuanxu-desktop ] || exit 1
            target=linux-${archive##*-linux-}
            tar -xOzf "$archive" "${target%.tar.gz}/chuanxu-desktop" | cmp - chuanxu-desktop
        fi ;;
    *-linux-*.zip)
        if [ -e chuanxu-desktop ] || [ -L chuanxu-desktop ]; then
            cd "$script_dir"
            [ -f chuanxu-desktop ] && [ ! -L chuanxu-desktop ] || exit 1
            unzip -p "$archive" chuanxu-desktop | cmp - chuanxu-desktop
        fi ;;
esac
