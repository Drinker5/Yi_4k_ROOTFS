#!/bin/sh
set -eu

test "$(arm-linux-gnueabi-gcc -dumpfullversion -dumpversion)" = "12.2.0"
test "$(dpkg-query -W -f='${Version}' gcc-12-arm-linux-gnueabi)" = "12.2.0-14cross1"
test -r /src/manual-mode.c
test -r /src/manual-mode.h
test -r /src/usb-choice.c
test -r /src/usb-choice.h
test -d /out

mkdir -p /tmp/build
cd /tmp/build
arm-linux-gnueabi-gcc -I/src -c -std=c11 -ffreestanding -Wall -Wextra -Werror \
    -mcpu=cortex-a9 -marm -mfloat-abi=soft -mabi=aapcs-linux \
    -fno-common -fno-pic /src/manual-mode.c /src/usb-choice.c
arm-linux-gnueabi-ld -r -o /out/manual-mode-armv7.o manual-mode.o usb-choice.o

object=/out/manual-mode-armv7.o
header=$(arm-linux-gnueabi-readelf -h "$object")
attributes=$(arm-linux-gnueabi-readelf -A "$object")
printf '%s\n' "$header"
printf '%s\n' "$attributes"
printf '%s\n' "$header" | grep -q 'Class:.*ELF32'
printf '%s\n' "$header" | grep -q 'little endian'
printf '%s\n' "$header" | grep -q 'Type:.*REL (Relocatable file)'
printf '%s\n' "$header" | grep -q 'Machine:.*ARM'
printf '%s\n' "$header" | grep -q 'Version5 EABI'
printf '%s\n' "$attributes" | grep -q 'Tag_CPU_arch: v7'
printf '%s\n' "$attributes" | grep -q 'Tag_CPU_arch_profile: Application'
if printf '%s\n' "$attributes" | grep -q 'Tag_ABI_VFP_args'; then
    echo "Unexpected VFP argument ABI (expected soft/base AAPCS)" >&2
    exit 1
fi
arm-linux-gnueabi-readelf -rW "$object"
test -z "$(arm-linux-gnueabi-nm -u "$object")"
echo "UNDEFINED_IMPORTS: none"
sizes=$(arm-linux-gnueabi-size -A "$object")
printf '%s\n' "$sizes"
printf '%s\n' "$sizes" | awk '
    $1 == ".text" { text = $2 }
    $1 == ".data" { data = $2 }
    $1 == ".bss"  { bss = $2 }
    END { if (text == "" || data == "" || bss == "") exit 1 }
'
sha256sum "$object"
