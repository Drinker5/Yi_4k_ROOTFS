#!/bin/bash
# Sourced after the card-hold controls; changes only their disposable chroot.
[[ ${BASH_SOURCE[0]} != "$0" ]] || { echo 'Run test-early-linux.sh instead' >&2; exit 2; }

cat > "$root/model/card-ops" <<'SH'
. /model/card-gate || exit 70
note() { printf '%s\n' "$1" >> /model/trace || exit 70; }
locked() (
    mode=$1
    shift
    # Each call opens the same inode, including the nested nonblocking probe.
    /bin/busybox flock "$mode" 9 || exit 76
    "$@"
) 9>>/model/card-lock
read_work() { IFS=' ' read -r work slot_id </model/card-work || return 70; }
set_work() {
    printf '%s %s\n' "$1" "$2" > /model/card-work || return 70
    note "work:$1:$2"
}
accept_card() {
    if [ -e /model/card-closed ]; then
        note admission:deny:closed
        return 75
    fi
    card_gate c:-request || return $?
    read_work || return $?
    case "$work" in idle|done:ok|done:error) ;; *) return 75 ;; esac
    if [ "$CARD" = close-after ]; then
        # Try to close after the checks but before registering queued work.
        status=0
        locked -n close_card || status=$?
        [ "$status" = 76 ] || return 70
        note admission:close:contended
    fi
    # Keep the last number even after completion. Allocate and return a new
    # one only at admission, not when a reply happens to arrive.
    next_id=$((slot_id + 1))
    [ "$next_id" -gt "$slot_id" ] || return 70
    set_work queued "$next_id" || return $?
    printf '%s\n' "$next_id"
}
close_card() {
    : > /model/card-closed || return 70
    note admission:closed
}
start_card() {
    read_work && [ "$work" = queued ] && [ "$1" = "$slot_id" ] || return 70
    set_work active "$slot_id"
}
finish_card() {
    read_work || return $?
    if [ "$work" != active ]; then
        note "reply:deny:not-active:$1"
        return 75
    fi
    if [ "$1" != "$slot_id" ]; then
        note "reply:deny:stale:$1:$slot_id"
        return 75
    fi
    case "$2" in ok|error) ;; *) return 70 ;; esac
    note "work:return:$2:$1"
    set_work "done:$2" "$slot_id"
}
release_card() {
    if [ ! -e /model/card-closed ]; then
        note release:deny:open
        return 75
    fi
    read_work || return $?
    case "$work" in
        queued|active) note "release:deny:$work:$slot_id"; return 75 ;;
        idle|done:ok|done:error) note release:RELEASED:model ;;
        *) return 70 ;;
    esac
}
expect_busy_release() {
    status=0
    locked -x release_card || status=$?
    [ "$status" = 75 ] || return 70
}
SH

cat > "$root/model/card-ctl" <<'SH'
. /model/card-ops
case "$1" in
    close) locked -x close_card ;;
    release) locked -x release_card ;;
    reply) locked -x finish_card "$2" "$3" ;;
    *) exit 70 ;;
esac
SH

mv "$root/bin/mount" "$root/bin/mount-hold"
cat > "$root/bin/mount" <<'SH'
#!/bin/sh
. /model/card-ops
if [ "$#" = 0 ] && [ "$CARD" = close-on-list ]; then
    /bin/mount-hold || exit $?
    locked -x close_card
    exit $?
fi
if [ "$#" != 4 ] || [ "$1:$2:$3:$4" != '-t:ambafs:c::/tmp/SD0' ]; then
    exec /bin/mount-hold "$@"
fi
[ "$CARD" != close-before ] || locked -x close_card || exit $?
request=$(locked -x accept_card) || exit $?
# The critical section has ended. Closing now must not wait for the worker,
# but must see its slot even before dispatch, and still see it during work.
if [ "$CARD" = close-after ]; then
    locked -x close_card && expect_busy_release || exit $?
fi
locked -x start_card "$request" || exit $?
[ "$CARD" != close-after ] || expect_busy_release || exit $?
# In no-reply mode only the submission returns; the work stays active for
# later delivery via card-ctl. Nothing calls a real mount.
case "$CARD" in
    no-reply) note "work:waiting:$request"; exit 0 ;;
    fail) result=error; rc=1 ;;
    *) result=ok; rc=0 ;;
esac
locked -x finish_card "$request" "$result" || exit $?
exit "$rc"
SH
chmod +x "$root/bin/mount"
# Keep the guarded S50 prefix through its first c: request only. Don't model
# c:/dcim, bind, or later init here. Return this one request's status directly.
sed -i '/^mount -t ambafs c: \/tmp\/SD0$/q' "$init/S50service"

admission_case() {
    card_case "$1"
    rm -f "$root/model/card-closed"
    printf 'idle 0\n' > "$root/model/card-work"
    card_publish_linux
}
admission_s50() { card_guest "$1" "$2" /etc/init.d/S50service start; }
admission_ctl() {
    local expected=$1
    shift
    card_guest "$expected" nomod /model/card-ctl "$@"
}
admission_s50_prefix=$'insmod:mock\nambafs:a::/tmp/FL0'
admission_prefix=$'decision:LINUX:model\n'"$admission_s50_prefix"
admission_ok=$'work:queued:1\nwork:active:1\nwork:return:ok:1\nwork:done:ok:1'
admission_error=$'work:queued:1\nwork:active:1\nwork:return:error:1\nwork:done:error:1'

admission_case close-before-request
admission_s50 75 close-before
[[ $(<"$root/model/card-work") == 'idle 0' ]]
admission_ctl 0 release
expect "$admission_prefix"$'\nadmission:closed\nadmission:deny:closed\nrelease:RELEASED:model'
grep -E '^(admission|work|release):' "$root/model/trace"

admission_case close-after-accept
admission_s50 0 close-after
[[ $(<"$root/model/card-work") == 'done:ok 1' ]]
admission_ctl 0 release
expect "$admission_prefix"$'\nadmission:close:contended\nwork:queued:1\nadmission:closed\nrelease:deny:queued:1\nwork:active:1\nrelease:deny:active:1\nwork:return:ok:1\nwork:done:ok:1\nrelease:RELEASED:model'
grep -E '^(admission|work|release):' "$root/model/trace"

admission_case terminal-error-and-explicit-retry
admission_s50 1 fail
[[ $(<"$root/model/card-work") == 'done:error 1' ]]
expect "$admission_prefix"$'\n'"$admission_error"
admission_s50 0 nomod
admission_ctl 75 release  # Even a completed request isn't enough while open.
admission_ctl 0 close
admission_ctl 0 release
expect "$admission_prefix"$'\n'"$admission_error"$'\n'"$admission_s50_prefix"$'\nwork:queued:2\nwork:active:2\nwork:return:ok:2\nwork:done:ok:2\nrelease:deny:open\nadmission:closed\nrelease:RELEASED:model'

admission_case independent-insert
card_insert 0 nomod
# The original callback ignores the failed mount's status. Check the trace,
# not rc=0, for whether the second callback passed the request boundary.
card_insert 0 close-on-list
[[ $(<"$root/model/card-work") == 'done:ok 1' && ! -e $root/model/mounted ]]
expect $'decision:LINUX:model\nmount:list\n'"$admission_ok"$'\nmount:list\nadmission:closed\nadmission:deny:closed'

admission_case no-reply-and-late-completion
admission_s50 1 fail
admission_s50 0 no-reply  # Explicit retry in the same generation, no completion.
[[ $(<"$root/model/card-work") == 'active 2' ]]
admission_ctl 0 close
admission_ctl 75 release
admission_ctl 75 reply 1 error  # Late duplicate of request 1, not a reply to 2.
[[ $(<"$root/model/card-work") == 'active 2' ]]
admission_ctl 75 release
admission_ctl 0 reply 2 ok
admission_ctl 0 release
admission_ctl 75 reply 2 ok
[[ $(<"$root/model/card-work") == 'done:ok 2' ]]
expect "$admission_prefix"$'\n'"$admission_error"$'\n'"$admission_s50_prefix"$'\nwork:queued:2\nwork:active:2\nwork:waiting:2\nadmission:closed\nrelease:deny:active:2\nreply:deny:stale:1:2\nrelease:deny:active:2\nwork:return:ok:2\nwork:done:ok:2\nrelease:RELEASED:model\nreply:deny:not-active:2'
grep -E '^(admission|work|reply|release):' "$root/model/trace"
echo 'PASS: 5 card-admission groups (close before/after accept, terminal error/retry, independent insert, no/stale/duplicate reply)'
