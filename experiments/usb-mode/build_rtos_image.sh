#!/usr/bin/env bash
# RTOS-only offline build. Creates a fresh directory, never touches rootfs/SD.
set -euo pipefail
stage=/home/gleb/yi-build-stage2
packer="$stage/Xiaomi_Yi_4k_Camera/firmware_unpacker/amba_fwpak_yi.py"
section=${1:?raw section path required}
section_sha=${2:?expected raw section SHA-256 required}
test "$(git -C "$stage/Xiaomi_Yi_4k_Camera" rev-parse HEAD)" = e47664877c910b7b4039f4f425ae09397b3a3e4d
printf '%s  %s\n' 239d7831d8bfe9dd72a19f977c6e3c6317aafa22bbc99abdf14cff2caafd8fc2 "$packer" | sha256sum -c -
printf '%s  %s\n' d24ce6c53fa2811fe42a11290c23cffbf8f3a1e9b66789a3a04d30db19549c5b "$stage/base.bin" | sha256sum -c -
printf '%s  %s\n' "$section_sha" "$section" | sha256sum -c -
test "$(stat -c %s "$section")" = 7491432
build_dir=$(mktemp -d "$stage/webcam-stop.XXXXXX")
printf 'BUILD_DIR=%s\n' "$build_dir"
cd "$build_dir"
exec > >(tee build.log) 2>&1
set -x
cp "$stage/base.bin" base.bin
python3 "$packer" -vvv -x -f base.bin -d original > original-unpack.log 2>&1
cp -r original parts
python3 "$packer" -vvv -p -f control.bin -d parts > control-pack.log 2>&1
cmp base.bin control.bin
cp "$section" parts/_part_lrtos.a9s
python3 "$packer" -vvv -p -f webcam.bin -d parts > webcam-pack.log 2>&1
python3 "$packer" -vvv -x -f webcam.bin -d verify > webcam-unpack.log 2>&1
diff -qr parts verify -x '*.a9h'
diff -ru -I '^# Generated' --exclude='*.a9s' original verify
for partition in original/*.a9s; do
    name=$(basename "$partition")
    if test "$name" != _part_lrtos.a9s; then
        cmp "$partition" "verify/$name"
    fi
done
cmp "$section" verify/_part_lrtos.a9s
sha256sum base.bin control.bin webcam.bin "$packer" verify/*.a9s > SHA256SUMS
cat SHA256SUMS
printf 'PASS control repack, exact RTOS, other partitions and header fields\n'
