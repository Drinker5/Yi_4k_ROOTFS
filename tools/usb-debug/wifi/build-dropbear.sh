#!/usr/bin/env bash
# Build in a disposable Linux filesystem directory, never in the firmware tree.
set -euo pipefail
version=2026.95
sha=931b8ed5e8f5493951af656bf0e52164e7cc49a073f8942fabb580472680ad36
url="https://matt.ucc.asn.au/dropbear/releases/dropbear-${version}.tar.bz2"
mode=${1:?usage: build-dropbear.sh arm|native EMPTY_BUILD_DIRECTORY}
dir=${2:?usage: build-dropbear.sh arm|native EMPTY_BUILD_DIRECTORY}
[[ $# == 2 && ( $mode == arm || $mode == native ) ]] || exit 2
repo=$(git -C "$(dirname "$0")" rev-parse --show-toplevel)
dir=$(realpath -m -- "$dir")
case "$dir/" in
    "$repo/"*|/mnt/*|//) echo "Build in a separate WSL Linux directory, not $dir" >&2; exit 2 ;;
esac
mkdir -p "$dir"
[[ -z $(ls -A "$dir") ]] || { echo "Build directory must be empty: $dir" >&2; exit 2; }
cd "$dir"
curl --fail --location --retry 3 -o source.tar.bz2 "$url"
echo "$sha  source.tar.bz2" | sha256sum -c -
tar -xf source.tar.bz2
cd "dropbear-$version"
# Fail closed if interface binding fails.
python3 - <<'PY'
from pathlib import Path
p = Path("src/netio.c")
s = p.read_text()
old = '''			dropbear_log(LOG_WARNING, "Couldn't set SO_BINDTODEVICE");
			TRACE(("Failed setsockopt with errno failure, %d %s", errno, strerror(errno)))
'''
new = '''			err = errno;
			dropbear_log(LOG_WARNING, "Couldn't set SO_BINDTODEVICE");
			TRACE(("Failed setsockopt with errno failure, %d %s", err, strerror(err)))
			close(sock);
			continue;
'''
assert s.count(old) == 1
p.write_text(s.replace(old, new))

p = Path("src/sysoptions.h")
s = p.read_text()
old = "#define AUTH_TIMEOUT 300 /* we choose 5 minutes */"
assert s.count(old) == 1
p.write_text(s.replace(old, "#define AUTH_TIMEOUT 20"))
PY
cat > localoptions.h <<'EOF'
#define DROPBEAR_SVR_PASSWORD_AUTH 0
#define DROPBEAR_SVR_PAM_AUTH 0
#define DROPBEAR_SVR_PUBKEY_AUTH 1
#define DROPBEAR_SVR_PUBKEY_OPTIONS 1
#define DROPBEAR_SVR_LOCALTCPFWD 0
#define DROPBEAR_SVR_REMOTETCPFWD 0
#define DROPBEAR_SVR_LOCALSTREAMFWD 0
#define DROPBEAR_SVR_REMOTESTREAMFWD 0
#define DROPBEAR_SVR_AGENTFWD 0
#define DROPBEAR_X11FWD 0
#define DROPBEAR_SFTPSERVER 0
#define DROPBEAR_RSA_SHA1 0
#define DROPBEAR_DSS 0
EOF
flags=(--enable-static --disable-zlib --disable-shadow
       --disable-lastlog --disable-utmp --disable-utmpx --disable-wtmp --disable-wtmpx)
if [[ $mode == arm ]]; then
    zig=${ZIG:-zig}
    [[ $("$zig" version) == 0.13.0 ]] || { echo "Zig 0.13.0 required" >&2; exit 2; }
    export CC="$zig cc -target arm-linux.3.10-musleabi -mcpu=cortex_a9"
    export AR="$zig ar" RANLIB="$zig ranlib"
    flags+=(--host=arm-linux-musleabi)
fi
./configure "${flags[@]}"
make -j "${JOBS:-2}" PROGRAMS="dropbear dropbearkey"
mkdir "$dir/out"
for binary in dropbear dropbearkey; do
    if [[ $mode == arm ]]; then
        "$zig" objcopy --strip-all "$binary" "$dir/out/$binary"
        chmod +x "$dir/out/$binary"
    else
        strip -o "$dir/out/$binary" "$binary"
    fi
done
cp LICENSE "$dir/out/LICENSE.dropbear"
cp libtomcrypt/LICENSE "$dir/out/LICENSE.libtomcrypt"
cp libtommath/LICENSE "$dir/out/LICENSE.libtommath"
sha256sum "$dir/out/dropbear" "$dir/out/dropbearkey"
file "$dir/out/dropbear" "$dir/out/dropbearkey"
