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

    report_url=
    if [ -f "$bundle/report-to" ] && [ ! -L "$bundle/report-to" ]; then
        report_url=$(awk '
            NR == 1 && NF == 2 && length($2) == 16 && $2 ~ /^[a-f0-9]+$/ {
                if (split($1, ip, "[.]") != 4) next
                for (i = 1; i <= 4; i++)
                    if (ip[i] !~ /^(0|[1-9][0-9]?[0-9]?)$/ || ip[i] > 255) next
                if (ip[1] == 10 || (ip[1] == 172 && ip[2] >= 16 && ip[2] <= 31) ||
                    (ip[1] == 192 && ip[2] == 168))
                    print "http://" $1 ":22223/" $2
            }
            NR > 1 { exit 1 }
        ' "$bundle/report-to") || report_url=
    fi
    send_report() {
        [ -n "$report_url" ] || return 0
        attempt=0
        # Keep retrying for the full three-minute Station startup window.
        while [ "$attempt" -lt 90 ]; do
            wget -q -Y off -T 2 -O /dev/null "$report_url/$1" && return 0
            attempt=$((attempt + 1))
            sleep 2
        done
    }
    send_report bootcmd-entered &

    lock=
    runtime=
    stage=tmpfs-rejected
    finish() {
        if [ -n "$runtime" ]; then
            rm -f "$runtime/active" "$runtime/stop" "$runtime/listener.pid" \
                "$runtime/live.conf" "$runtime/live.stop" \
                "$runtime/authorized_keys" "$runtime/host-key" "$runtime/dropbear" \
                "$runtime/yi-wifi-session" "$runtime/yi-wifi-supervise"
            rmdir "$runtime"
        fi
        [ -z "$lock" ] || rmdir "$lock"
        send_report "$stage"
    }
    trap finish EXIT

    [ "$(id -u)" = 0 ] && [ ! -L /tmp ] &&
        awk '$2 == "/tmp" && $3 == "tmpfs" { found = 1 } END { exit !found }' /proc/mounts ||
        exit 1
    case "$(stat -c '%u:%a' /tmp)" in
        0:755|0:750|0:700|0:1777) ;;
        *) exit 1 ;;
    esac

    stage=lock-failed
    mkdir /tmp/yi-wifi-debug.lock || exit 1
    lock=/tmp/yi-wifi-debug.lock
    stage=runtime-failed
    runtime=$(mktemp -d /tmp/yi-wifi-debug.XXXXXXXX) || exit 1

    stage=bundle-invalid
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
    stage=copy-failed
    for file in host-key dropbear yi-wifi-session yi-wifi-supervise; do
        cp "$bundle/$file" "$runtime/$file" || exit 1
    done
    chmod 600 "$runtime/host-key" "$runtime/authorized_keys" &&
        chmod 700 "$runtime/dropbear" "$runtime/yi-wifi-session" "$runtime/yi-wifi-supervise" ||
        exit 1
    send_report invoking-supervisor &
    "$runtime/yi-wifi-supervise" "$runtime" "$address"
    result=$?
    case "$result" in
        64) stage=supervisor-config-rejected ;;
        69) stage=wifi-address-timeout ;;
        70) stage=supervisor-setup-failed ;;
        71) stage=dropbear-host-key-failed ;;
        72) stage=dropbear-interface-bind-failed ;;
        73) stage=dropbear-listen-failed ;;
        74) stage=dropbear-crypto-init-failed ;;
        75) stage=dropbear-startup-crash ;;
        127) stage=dropbear-exec-failed ;;
        *) stage=listener-exit-$result ;;
    esac
    exit "$result"
) </dev/null >/dev/null 2>&1 &
exit 0
