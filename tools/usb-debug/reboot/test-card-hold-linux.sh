#!/bin/bash
# Sourced by test-early-linux.sh after the stock controls. Not a rootfs overlay.
[[ ${BASH_SOURCE[0]} != "$0" ]] || { echo 'Run test-early-linux.sh instead' >&2; exit 2; }

card_sd=/usr/local/share/script/sd_script.sh
cp "$base/etc/init.d/rcS" "$init/"
rm "$init/S49decision" "$root/usr/bin/"{ipcbind,util_svc}

cat > "$root/model/card-gate" <<'SH'
# Test inputs supplied outside the guest. Accept one complete line per file.
read_record() {
    local value extra
    IFS= read -r value || return 1
    if IFS= read -r extra || [ -n "$extra" ]; then return 1; fi
    printf '%s\n' "$value"
}
card_gate() {
    local live record
    if live=$(read_record 2>/dev/null </model/card-live); then
        case "$live" in
            ''|0*|*[!0-9]*) ;;
            *)
                if record=$(read_record 2>/dev/null </model/card-admission) &&
                   [ "$record" = "$live RELEASED LINUX" ]; then
                    return 0
                fi
                ;;
        esac
    fi
    printf 'hold:%s\n' "$1" >> /model/trace
    return 75
}
SH

guard_copy() {
    local script=$1
    sed -i "1a\\. /model/card-gate || exit 75\\ncard_gate ${script##*/} || exit \$?" "$root$script"
}
guard_copy /etc/init.d/S50service
guard_copy "$card_sd"
# Stock rcS ignores child errors. Stop this invocation on a failed S50;
# don't fall through to boot_done or the bootcmd check in S99postboot.
sed -i '/^[[:space:]]*\$i start$/c\
                if [ "$i" = /etc/init.d/S50service ]; then\
                    "$i" start || exit $?\
                else\
                    "$i" start\
                fi' "$init/rcS"

cat > "$root/bin/umount" <<'SH'
#!/bin/sh
echo "umount:$1" >> /model/trace
[ "$1" = /tmp/SD0 ] || exit 2
if [ "$CARD" = fail ]; then echo 'umount: simulated failure' >&2; exit 1; fi
/bin/busybox rm -f /model/mounted
SH
chmod +x "$root/bin/umount"

card_case() {
    echo "CASE card hold: $1"
    rm -f "$root"/model/{mounted,card-admission} "$root"/tmp/{bootcmd.sh,SD0/bootcmd.sh}
    : > "$root/model/trace"
    printf '42\n' > "$root/model/card-live"
}
card_guest() {
    local expected=$1 card=$2 rc=0
    shift 2
    timeout 15s env -i PATH=/bin:/usr/bin QEMU_SET_ENV=LD_LIBRARY_PATH=/lib:/usr/lib \
        CARD="$card" CONNECT=none /usr/sbin/chroot "$root" /bin/sh "$@" \
        > "$root/model/output" 2>&1 || rc=$?
    if [[ $rc != "$expected" ]]; then
        cat "$root/model/trace" "$root/model/output"
        echo "$*: expected rc=$expected, got $rc" >&2
        exit 1
    fi
}
card_insert() {
    card_guest "$1" "$2" "$card_sd" mount /tmp/SD0 c: ambafs
}
card_publish_linux() {
    printf '42 RELEASED LINUX\n' > "$root/model/card-admission"
    echo decision:LINUX:model >> "$root/model/trace"
}

card_hold_insert='hold:sd_script.sh'
card_hold_s50='hold:S50service'
for state in pending grant-only released-only files stale no-live malformed; do
    card_case "$state"
    record="$root/model/card-admission"
    case "$state" in
        pending) ;;
        grant-only) printf '42 PENDING LINUX\n' > "$record" ;;
        released-only) printf '42 RELEASED PENDING\n' > "$record" ;;
        files)
            printf '42 RELEASED FILES\n' > "$record"
            echo decision:FILES:model >> "$root/model/trace"
            ;;
        stale) printf '41 RELEASED LINUX\n' > "$record" ;;
        no-live)
            printf '42 RELEASED LINUX\n' > "$record"
            rm "$root/model/card-live"
            ;;
        malformed) printf '42 RELEASED LINUX\nextra\n' > "$record" ;;
    esac
    before=$(cat "$root/model/trace")
    # Model a visible file to also detect unwanted fall-through to S99postboot.
    cp "$root/model/card-boot" "$root/tmp/SD0/bootcmd.sh"
    card_insert 75 fail
    card_guest 75 nomod /etc/init.d/rcS
    card_guest 75 nomod /etc/init.d/S50service start
    card_insert 75 nomod
    card_guest 75 nomod "$card_sd" umount /tmp/SD0
    expect "${before:+$before$'\n'}$card_hold_insert"$'\n'"$card_hold_s50"$'\n'"$card_hold_s50"$'\n'"$card_hold_insert"$'\n'"$card_hold_insert"
    [[ ! -e $root/model/mounted && ! -e $root/tmp/bootcmd.sh ]]
done

card_s50_begin=$'insmod:mock\nambafs:a::/tmp/FL0\nambafs:c::/tmp/SD0\nmount:SD0'
card_s50_end=$'ambafs:c:/dcim:/tmp/DCIM\n'"$stock_binds"$'\n'"$stock_debugfs"$'\nmount:list\npostservice\nboot_done:mock'

card_case linux-after-hold
cp "$root/model/card-boot" "$root/tmp/SD0/bootcmd.sh"
card_guest 75 nomod /etc/init.d/rcS
card_insert 75 nomod
card_publish_linux
# Deliberate second invocation; the hold did not schedule an init retry.
card_guest 0 nomod /etc/init.d/rcS
expect "$card_hold_s50"$'\n'"$card_hold_insert"$'\ndecision:LINUX:model\n'"$card_s50_begin"$'\nmount:ok\n'"$card_s50_end"$'\nbootcmd:entered'
[[ -f $root/model/mounted && -f $root/tmp/bootcmd.sh ]]

card_case s50-error-retry
card_publish_linux
card_guest 0 fail /etc/init.d/rcS
diag 'mount: simulated I/O error'
expect $'decision:LINUX:model\n'"$card_s50_begin"$'\nmount:error\n'"$card_s50_end"
[[ ! -e $root/model/mounted ]]
card_guest 0 nomod /etc/init.d/rcS
expect $'decision:LINUX:model\n'"$card_s50_begin"$'\nmount:error\n'"$card_s50_end"$'\n'"$card_s50_begin"$'\nmount:ok\n'"$card_s50_end"
[[ -f $root/model/mounted ]]

card_case independent-error-retry-and-loss
card_publish_linux
card_insert 0 fail
diag 'mount: simulated I/O error'
expect $'decision:LINUX:model\n'"$attempt"$'\nmount:error'
[[ ! -e $root/model/mounted ]]
card_insert 0 nomod
card_insert 0 nomod
trace=$'decision:LINUX:model\n'"$attempt"$'\nmount:error\n'"$attempt"$'\nmount:ok\nmount:list'
expect "$trace"
[[ -f $root/model/mounted ]]
card_guest 1 fail "$card_sd" umount /tmp/SD0
diag 'umount: simulated failure'
expect "$trace"$'\numount:/tmp/SD0'
[[ -f $root/model/mounted ]]
card_guest 0 nomod "$card_sd" umount /tmp/SD0
expect "$trace"$'\numount:/tmp/SD0\numount:/tmp/SD0'
[[ ! -e $root/model/mounted ]]
card_insert 0 nomod
rm "$root/model/card-live"
card_insert 75 nomod
card_guest 75 nomod "$card_sd" umount /tmp/SD0
expect "$trace"$'\numount:/tmp/SD0\numount:/tmp/SD0\n'"$attempt"$'\nmount:ok\n'"$card_hold_insert"$'\n'"$card_hold_insert"
[[ -f $root/model/mounted ]] # No new requests; this does not undo an old mount.
echo 'PASS: 10 card-hold groups (both entry points, error, retry, duplicate, continuity loss)'

card_case check-use-counterexample
card_publish_linux
: > "$root/model/lose-live-on-list"
card_insert 0 nomod
# The callback already passed the gate when the mock invalidated live in
# "mount | grep", so the old invocation still issued its card request.
expect $'decision:LINUX:model\nmount:list\nlive:lost:model\nambafs:c::/tmp/SD0\nmount:SD0\nmount:ok'
card_insert 75 nomod
card_guest 75 nomod /etc/init.d/rcS
expect $'decision:LINUX:model\nmount:list\nlive:lost:model\nambafs:c::/tmp/SD0\nmount:SD0\nmount:ok\n'"$card_hold_insert"$'\n'"$card_hold_s50"
[[ ! -e $root/model/card-live && -f $root/model/mounted ]]
echo 'PASS: counterexample observed (check/use gap, old callback continues)'
