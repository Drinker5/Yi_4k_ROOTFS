#!/bin/sh
# S99postboot executes a RAM copy. Keep even the SD reads off its boot path.
(
    PATH=/bin:/sbin:/usr/bin:/usr/sbin
    export PATH
    umask 077
    bundle=/tmp/SD0/yi-wifi-debug
    marker=$bundle/enable
    [ -d "$bundle" ] && [ ! -L "$bundle" ] &&
        [ -f "$marker" ] && [ ! -L "$marker" ] && [ ! -s "$marker" ] || exit 0
    [ "$(id -u)" = 0 ] && [ ! -L /tmp ] &&
        awk '$2 == "/tmp" && $3 == "tmpfs" { found = 1 } END { exit !found }' /proc/mounts ||
        exit 1
    case "$(stat -c '%u:%a' /tmp)" in
        0:755|0:750|0:700|0:1777) ;;
        *) exit 1 ;;
    esac

    lock=/tmp/yi-wifi-debug.lock
    mkdir "$lock" || exit 1
    runtime=
    cleanup() {
        if [ -n "$runtime" ]; then
            rm -f "$runtime/active" "$runtime/stop" "$runtime/listener.pid" \
                "$runtime/authorized_keys" "$runtime/host-key" "$runtime/dropbear" \
                "$runtime/yi-wifi-session" "$runtime/yi-wifi-supervise"
            rmdir "$runtime"
        fi
        rmdir "$lock"
    }
    trap cleanup EXIT
    runtime=$(mktemp -d /tmp/yi-wifi-debug.XXXXXXXX) || exit 1

    for file in listen-ip client.pub host-key dropbear yi-wifi-session yi-wifi-supervise; do
        [ -f "$bundle/$file" ] && [ ! -L "$bundle/$file" ] && [ -s "$bundle/$file" ] ||
            exit 1
    done
    # Accept one plain OpenSSH Ed25519 public key. Only its algorithm and blob
    # enter the RAM file; neither comments nor user-provided options do.
    awk '
        NR == 1 && $1 == "ssh-ed25519" && length($2) == 68 && $2 ~ /^[A-Za-z0-9+\/]+$/ {
            key = $2
        }
        END {
            if (NR != 1 || key == "") exit 1
            print "restrict ssh-ed25519 " key
        }
    ' "$bundle/client.pub" > "$runtime/authorized_keys" || exit 1
    # Allow exactly one short line; no CR, empty/wildcard addresses or options.
    address=$(awk '
        NR == 1 && length($0) <= 15 && $0 ~ /^[0-9.]+$/ { address = $0 }
        END { if (NR != 1 || address == "") exit 1; print address }
    ' "$bundle/listen-ip") || exit 1
    for file in host-key dropbear yi-wifi-session yi-wifi-supervise; do
        cp "$bundle/$file" "$runtime/$file" || exit 1
    done
    chmod 600 "$runtime/host-key" "$runtime/authorized_keys" &&
        chmod 700 "$runtime/dropbear" "$runtime/yi-wifi-session" "$runtime/yi-wifi-supervise" ||
        exit 1
    "$runtime/yi-wifi-supervise" "$runtime" "$address"
) </dev/null >/dev/null 2>&1 &
exit 0
