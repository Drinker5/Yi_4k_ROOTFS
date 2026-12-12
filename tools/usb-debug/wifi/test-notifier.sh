#!/bin/sh
# Run the unmodified ARM notifier and event library with a local IPC test double.
set -eu
base=${1:?usage: test-notifier.sh BASE_ROOTFS}
qemu=${QEMU:-qemu-arm-static}
zig=${ZIG:-zig}
cli=$base/usr/bin/SendToRTOS
lib=$base/usr/lib/libambaeventnotifier.so
printf '%s  %s\n' \
    dc1251141cd9a3c919ae564a78c0b50151759532b73b4a5ed4394093463cff44 "$cli" \
    566e877c3853a004bf110b16a10ea4b2555b48aa9015ff54bccdafd0c6f36e96 "$lib" |
    sha256sum -c -
work=$(mktemp -d "$HOME/yi-notifier.XXXXXX")
trap 'rm -rf "$work"' EXIT

for event in 1 7; do
    for ipc in 0 1; do
        "$zig" cc -target arm-linux-gnueabihf -mcpu=cortex_a9 -O2 -nostdlib -shared \
            -DEXPECTED="$event" -DIPC_RESULT="$ipc" -o "$work/libambaipc.so" -x c - <<'C'
int ambaipc_clnt_create(void) { return 1; }
int ambaipc_clnt_destroy(void) { return 0; }
int ambaipc_clnt_call(int client, unsigned op, const unsigned *message, unsigned size,
                     unsigned *reply, unsigned reply_size, unsigned timeout)
{
    (void)timeout;
    if (client != 1 || op != 1 || size != 520 || reply_size != 4 ||
        message[0] != 0x100000fa || message[1] != 4 || message[2] != EXPECTED)
        __builtin_trap();
    *reply = 0;
    return IPC_RESULT;
}
C
        python3 - "$ipc" "$qemu" -cpu cortex-a9 -r 3.10.71 -L "$base" \
            -E "LD_LIBRARY_PATH=$work:/usr/lib" "$cli" rtmp "$event" <<'PY'
import socket
import subprocess
import sys

# Init also needs a loopback listener even when Send uses the IPC library.
with socket.socket() as listener:
    listener.bind(("127.0.0.1", 9888))
    listener.listen(1)
    rc = subprocess.run(sys.argv[2:], timeout=5).returncode
    print(f"rtmp {sys.argv[-1]}: simulated IPC={sys.argv[1]}, SendToRTOS={rc}")
    if rc != (4 if sys.argv[1] == "0" else 255):
        sys.exit("unexpected notifier exit status")
PY
    done
done
