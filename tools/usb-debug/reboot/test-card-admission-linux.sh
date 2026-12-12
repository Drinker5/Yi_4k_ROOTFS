#!/bin/bash
# Sourced after the card-hold controls; changes only their disposable chroot.
[[ ${BASH_SOURCE[0]} != "$0" ]] || { echo 'Run test-early-linux.sh instead' >&2; exit 2; }

cat > "$root/model/card-ops" <<'SH'
. /model/card-gate || exit 70
boot=$(read_record </model/card-epoch) || exit 70
note() { printf '%s\n' "$1" >> /model/trace || exit 70; }
locked() (
    mode=$1
    shift
    # Open a separate descriptor in each caller, including the -n probe.
    /bin/busybox flock "$mode" 9 || exit 76
    "$@"
) 9>>/model/card-lock
live_boot() {
    local live
    # Called under card-lock. A later matching value cannot repair a gap
    # observed by this ledger; only the host's next case clears the latch.
    if [ -e /model/card-live-lost ]; then
        note boot:deny:latched
        return 75
    fi
    live=$(read_record 2>/dev/null </model/card-live) && [ "$live" = "$boot" ] && return 0
    printf '%s\n' "$boot" > /model/card-live-lost || return 70
    note boot:deny:lost-or-changed
    return 75
}
require_card() {
    local grant
    # Do not let the original gate's short-circuit lose this observation.
    # Check live once, then compare the grant with that pinned generation.
    live_boot || return $?
    if grant=$(read_record 2>/dev/null </model/card-admission) &&
       [ "$grant" = "$boot RELEASED LINUX" ]; then
        return 0
    fi
    note "hold:$1"
    return 75
}
set_work() {
    printf '%s %s\n' "$2" "$3" > "/model/card-work/$1" || return 70
    note "work:$1:$2:$3"
}
read_work() {
    IFS=' ' read -r op work extra < "/model/card-work/$1" && [ -z "$extra" ] || return 70
    case "$op" in sd0|dcim|bind-sd0|bind-dcim|umount) ;; *) return 70 ;; esac
    case "$work" in queued|active|done:ok|done:error) ;; *) return 70 ;; esac
}
accept_card() {
    local n status=0
    require_card "$1-request" || return $?
    if [ -e /model/card-closed ]; then
        note "admission:deny:closed:$1"
        return 75
    fi
    if [ "$CARD" = close-after ] && [ "$1" = sd0 ]; then
        locked -n close_card || status=$?
        [ "$status" = 76 ] || return 70
        note admission:close:contended
    fi
    n=$(read_record </model/card-count) || return 70
    # Allocate under the same lock as the gate and close. A missing ledger
    # entry below this high-water mark prevents freezing/draining the set.
    printf '%s\n' "$((n + 1))" > /model/card-count || return 70
    set_work "$((n + 1))" "$1" queued || return $?
    printf '%s\n' "$((n + 1))"
}
collect_work() {
    local n id=1 op work extra
    n=$(read_record </model/card-count) || return 70
    members=
    pending=
    while [ "$id" -le "$n" ]; do
        read_work "$id" || return $?
        # Canonical set: numeric allocation order, with the operation kind.
        members="${members}${members:+,}$id:$op"
        case "$work" in queued|active) pending="${pending}${pending:+,}$id:$work" ;; esac
        id=$((id + 1))
    done
    members=${members:--}
}
close_card() {
    local members pending
    # Idempotent: no reopening or replacing the frozen membership.
    [ ! -e /model/card-closed ] || return 0
    collect_work || return $?
    printf '%s %s\n' "$boot" "$members" > /model/card-closed || return 70
    note "admission:closed:$boot:$members"
}
start_card() {
    local op work extra
    live_boot || return $?
    case "$1" in ''|0*|*[!0-9]*) return 70 ;; esac
    read_work "$1" && [ "$work" = queued ] || return 70
    set_work "$1" "$op" active
}
finish_card() {
    local op work extra
    live_boot || return $?
    [ "$1" = "$boot" ] || { note "reply:deny:boot:$1"; return 75; }
    case "$2" in ''|0*|*[!0-9]*) return 75 ;; esac
    [ -f "/model/card-work/$2" ] || { note "reply:deny:unknown:$2"; return 75; }
    read_work "$2" || return $?
    [ "$3" = "$op" ] || { note "reply:deny:operation:$2:$3"; return 75; }
    [ "$work" = active ] || { note "reply:deny:$work:$2"; return 75; }
    case "$4" in ok|error) ;; *) return 75 ;; esac
    # Mock visibility for sd_script's mount-list check, not a mounted VFS.
    case "$op:$4" in
        sd0:ok) : > /model/mounted || return 70 ;;
        umount:ok) /bin/busybox rm -f /model/mounted || return 70 ;;
    esac
    set_work "$2" "$op" "done:$4"
}
# The following checks are always under the admission lock. A terminal local
# result (even for every member) is not a lower-layer acknowledgment.
drained_set() {
    local frozen pending
    live_boot || return $?
    if [ ! -e /model/card-closed ]; then
        note "$1:deny:open"
        return 75
    fi
    collect_work || return $?
    frozen=$(read_record </model/card-closed) || return 70
    [ "$frozen" = "$boot $members" ] || return 70
    [ -z "$pending" ] || { note "$1:deny:pending:$pending"; return 75; }
}
read_barrier() {
    IFS=' ' read -r sent_boot batch sent_members barrier_state extra </model/card-barrier &&
        [ "$sent_boot" = "$boot" ] && [ "$sent_members" = "$members" ] && [ -z "$extra" ] || return 70
}
issue_barrier() {
    local members sent_boot batch=0 sent_members barrier_state extra
    drained_set barrier || return $?
    if [ -e /model/card-barrier ]; then
        read_barrier || return $?
        [ "$barrier_state" = done:error ] || { note "barrier:deny:$barrier_state"; return 75; }
    fi
    batch=$((batch + 1))
    printf '%s %s %s sent\n' "$boot" "$batch" "$members" > /model/card-barrier || return 70
    note "barrier:sent:$boot:$batch:$members"
    printf '%s %s %s\n' "$boot" "$batch" "$members"
}
finish_barrier() {
    local members sent_boot batch sent_members barrier_state extra
    drained_set barrier:reply || return $?
    if [ ! -e /model/card-barrier ]; then
        note barrier:reply:deny:no-request
        return 75
    fi
    read_barrier || return $?
    [ "$1" = "$sent_boot" ] && [ "$2" = "$batch" ] && [ "$3" = "$sent_members" ] ||
        { note barrier:reply:deny:identity; return 75; }
    [ "$barrier_state" = sent ] || { note "barrier:reply:deny:$barrier_state"; return 75; }
    case "$4" in ok|error) ;; *) return 75 ;; esac
    printf '%s %s %s done:%s\n' "$sent_boot" "$batch" "$sent_members" "$4" > /model/card-barrier || return 70
    note "barrier:done:$sent_boot:$batch:$4"
}
release_card() {
    local members sent_boot batch sent_members barrier_state extra
    drained_set release || return $?
    if [ ! -e /model/card-barrier ]; then
        note release:deny:no-barrier
        return 75
    fi
    read_barrier || return $?
    [ "$barrier_state" = done:ok ] || { note "release:deny:$barrier_state"; return 75; }
    [ ! -e /model/card-released ] || return 0
    : > /model/card-released || return 70
    note release:RELEASED:model
}
expect_pending() {
    local status=0
    locked -x "$1" || status=$?
    [ "$status" = 75 ] || return 70
}
submit_card() {
    local request result=ok rc=0
    if [ "$CARD" = close-before ] && [ "$1" = sd0 ]; then
        locked -x close_card || return $?
    fi
    request=$(locked -x accept_card "$1") || return $?
    if [ "$CARD" = close-after ] && [ "$1" = sd0 ]; then
        locked -x close_card && expect_pending release_card && expect_pending issue_barrier || return $?
    fi
    # No real worker or syscall: returning 0 here is submission, not terminal.
    [ "$CARD" != defer ] || return 0
    locked -x start_card "$request" || return $?
    if [ "$CARD" = close-after ] && [ "$1" = sd0 ]; then
        expect_pending release_card && expect_pending issue_barrier || return $?
    fi
    case "$CARD" in
        no-reply) return 0 ;;
        fail) result=error; rc=1 ;;
    esac
    locked -x finish_card "$boot" "$request" "$1" "$result" || return $?
    return "$rc"
}
SH

cat > "$root/model/card-ctl" <<'SH'
. /model/card-ops || exit 70
command=$1
shift
case "$command:$#" in
    close:0) locked -x close_card ;;
    release:0) locked -x release_card ;;
    dispatch:1) locked -x start_card "$@" ;;
    reply:4) locked -x finish_card "$@" ;;
    barrier:0) locked -x issue_barrier ;;
    ack:4) locked -x finish_barrier "$@" ;;
    race:1)
        case "$1" in concurrent|after-producers) ;; *) exit 70 ;; esac
        # Two independent producers, with or without a competing close.
        ( rc=0; locked -x accept_card sd0 || rc=$?; echo "$rc" ) >/model/race-sd0 &
        ( rc=0; locked -x accept_card umount || rc=$?; echo "$rc" ) >/model/race-umount &
        [ "$1" != after-producers ] || wait
        locked -x close_card || exit $?
        wait
        ;;
    *) exit 70 ;;
esac
SH

mv "$root/bin/mount" "$root/bin/mount-hold"
cat > "$root/bin/mount" <<'SH'
#!/bin/sh
. /model/card-ops || exit 70
case "$#:$*" in
    0:)
        /bin/mount-hold || exit $?
        [ "$CARD" != close-on-list ] || locked -x close_card
        ;;
    '4:-t ambafs a: /tmp/FL0') exec /bin/mount-hold "$@" ;;
    '4:-t ambafs c: /tmp/SD0') submit_card sd0 ;;
    '4:-t ambafs c:/dcim /tmp/DCIM') submit_card dcim ;;
    '3:--bind /tmp/SD0 /tmp/fuse_d') submit_card bind-sd0 ;;
    '3:--bind /tmp/DCIM /var/www/DCIM') submit_card bind-dcim ;;
    *) note "mount:unexpected:$*"; exit 70 ;;
esac
SH
cat > "$root/bin/umount" <<'SH'
#!/bin/sh
. /model/card-ops || exit 70
[ "$#" = 1 ] && [ "$1" = /tmp/SD0 ] || exit 70
submit_card umount
SH
chmod +x "$root/bin/"{mount,umount}
# Keep all four stock card mount commands, but not the unrelated later init.
sed -i '/^mount --bind \/tmp\/DCIM \/var\/www\/DCIM$/q' "$init/S50service"
# The preliminary guards in the copies may also be the first observers.
# They still do not admit work; the operation boundary checks again.
sed -i -e 's|^\. /model/card-gate |. /model/card-ops |' \
       -e 's/^card_gate /locked -x require_card /' "$init/S50service" "$root$card_sd"

admission_case() {
    card_case "$1"
    rm -rf "$root/model/card-work"
    mkdir "$root/model/card-work"
    rm -f "$root"/model/{card-closed,card-barrier,card-released,card-live-lost}
    printf '0\n' > "$root/model/card-count"
    cp "$root/model/card-live" "$root/model/card-epoch"
    card_publish_linux
}
admission_s50() { card_guest "$1" "$2" /etc/init.d/S50service start; }
admission_umount() { card_guest "$1" "$2" "$card_sd" umount /tmp/SD0; }
admission_ctl() {
    local expected=$1
    shift
    card_guest "$expected" nomod /model/card-ctl "$@"
}
admission_assert() {
    local actual
    actual=$(cat "$root/model/$1")
    [[ $actual == "$2" ]] || {
        cat "$root/model/trace"
        printf '%s: expected <%s>, got <%s>\n' "$1" "$2" "$actual" >&2
        exit 1
    }
}
admission_barrier() {
    admission_ctl 0 barrier
    admission_assert output "42 $1 $2"
    admission_assert card-barrier "42 $1 $2 sent"
}
admission_released() {
    [[ ! -e $root/model/card-released ]]
    admission_ctl 0 release
    admission_ctl 0 release
    [[ $(grep -cFx release:RELEASED:model "$root/model/trace") == 1 ]]
}

admission_case all-target-operations
printf '42 PENDING LINUX\n' > "$root/model/card-admission"
card_guest 75 nomod /bin/mount -t ambafs c: /tmp/SD0
admission_assert card-count 0
[[ ! -e $root/model/card-live-lost ]] # Missing grant isn't a generation gap.
printf '42 RELEASED LINUX\n' > "$root/model/card-admission"
admission_s50 0 nomod
[[ -f $root/model/mounted ]]
card_insert 0 nomod # The mount-list mock sees the marker, no new request.
admission_umount 0 nomod
[[ ! -e $root/model/mounted ]]
admission_ctl 75 barrier
admission_ctl 75 release
admission_ctl 0 close
all_set=1:sd0,2:dcim,3:bind-sd0,4:bind-dcim,5:umount
admission_assert card-closed "42 $all_set"
admission_assert card-work/1 'sd0 done:ok'
admission_assert card-work/2 'dcim done:ok'
admission_assert card-work/3 'bind-sd0 done:ok'
admission_assert card-work/4 'bind-dcim done:ok'
admission_assert card-work/5 'umount done:ok'
admission_ctl 75 release
admission_barrier 1 "$all_set"
admission_ctl 75 barrier # No second in-flight barrier.
admission_ctl 75 release
admission_ctl 0 ack 42 1 "$all_set" ok
admission_released
admission_ctl 75 ack 42 1 "$all_set" ok

admission_case close-before-first-request
admission_s50 75 close-before
card_insert 0 nomod # The target callback ignores mount's failure.
admission_umount 75 nomod
admission_assert card-count 0
admission_assert card-closed '42 -'
expect $'decision:LINUX:model\ninsmod:mock\nambafs:a::/tmp/FL0\nadmission:closed:42:-\nadmission:deny:closed:sd0\nadmission:deny:closed:dcim\nadmission:deny:closed:bind-sd0\nadmission:deny:closed:bind-dcim\nmount:list\nadmission:deny:closed:sd0\nadmission:deny:closed:umount'
admission_ctl 75 ack 42 1 - ok # Unsolicited ack, even with exact empty set.
admission_ctl 75 release
admission_barrier 1 -
admission_ctl 0 ack 42 1 - ok
admission_released

admission_case close-between-check-and-queue
admission_s50 75 close-after
expect $'decision:LINUX:model\ninsmod:mock\nambafs:a::/tmp/FL0\nadmission:close:contended\nwork:1:sd0:queued\nadmission:closed:42:1:sd0\nrelease:deny:pending:1:queued\nbarrier:deny:pending:1:queued\nwork:1:sd0:active\nrelease:deny:pending:1:active\nbarrier:deny:pending:1:active\nwork:1:sd0:done:ok\nadmission:deny:closed:dcim\nadmission:deny:closed:bind-sd0\nadmission:deny:closed:bind-dcim'
admission_ctl 0 close # Must leave the frozen set intact.
admission_assert card-closed '42 1:sd0'
admission_barrier 1 1:sd0
admission_ctl 0 ack 42 1 1:sd0 ok
admission_released

admission_case deferred-and-out-of-order
admission_s50 0 defer
admission_ctl 0 dispatch 1
admission_ctl 0 dispatch 3
admission_umount 0 no-reply
card_insert 0 defer
admission_ctl 0 close
mixed_set=$all_set,6:sd0
admission_assert card-closed "42 $mixed_set"
admission_ctl 75 release
admission_ctl 75 barrier
admission_ctl 75 ack 42 1 "$mixed_set" ok
admission_ctl 75 reply 42 2 dcim ok # Not dispatched.
admission_assert card-work/2 'dcim queued'
admission_ctl 75 reply 41 1 sd0 ok
admission_ctl 75 reply 42 7 sd0 ok
admission_ctl 75 reply 42 1 dcim ok
admission_ctl 75 reply 42 1 sd0 unknown
admission_assert card-work/1 'sd0 active'
admission_ctl 0 reply 42 5 umount error
admission_ctl 0 reply 42 3 bind-sd0 ok
admission_ctl 0 dispatch 2
admission_ctl 0 reply 42 2 dcim ok
admission_ctl 0 reply 42 1 sd0 ok
admission_ctl 0 dispatch 4
admission_ctl 0 reply 42 4 bind-dcim ok
admission_ctl 75 barrier # Only 6, queued, remains.
admission_ctl 0 dispatch 6
admission_ctl 75 reply 42 1 sd0 error # Late duplicate of 1, same kind as 6.
admission_assert card-work/6 'sd0 active'
admission_ctl 75 release
admission_ctl 75 barrier # All dispatched, but 6 hasn't returned.
admission_ctl 0 reply 42 6 sd0 ok
admission_assert card-work/5 'umount done:error'
admission_barrier 1 "$mixed_set"
admission_ctl 0 ack 42 1 "$mixed_set" ok
admission_released

admission_case terminal-failure-and-explicit-retry
card_insert 0 fail
admission_assert card-work/1 'sd0 done:error'
[[ ! -e $root/model/mounted ]]
card_insert 0 nomod
admission_umount 1 fail
admission_assert card-work/3 'umount done:error'
[[ -f $root/model/mounted ]]
admission_umount 0 nomod
[[ ! -e $root/model/mounted ]]
admission_ctl 0 close
retry_set=1:sd0,2:sd0,3:umount,4:umount
admission_assert card-closed "42 $retry_set"
admission_barrier 1 "$retry_set"
admission_ctl 0 ack 42 1 "$retry_set" error
admission_ctl 75 release
admission_barrier 2 "$retry_set"
admission_ctl 75 ack 42 1 "$retry_set" ok # Previous barrier in this boot.
admission_ctl 75 ack 41 2 "$retry_set" ok # Current number in a previous boot.
admission_ctl 75 ack 42 2 '1:sd0,2:sd0,3:umount' ok # Subset.
admission_ctl 75 ack 42 2 "$retry_set,5:umount" ok # Superset.
admission_ctl 75 ack 42 2 '1:sd0,2:sd0,3:umount,4:dcim' ok # Different member, same size.
admission_ctl 75 ack 42 2 "$retry_set" unknown
admission_assert card-barrier "42 2 $retry_set sent"
admission_ctl 75 release
admission_ctl 0 ack 42 2 "$retry_set" ok
admission_released

admission_case callback-close-on-list
card_insert 0 close-on-list
expect $'decision:LINUX:model\nmount:list\nadmission:closed:42:-\nadmission:deny:closed:sd0'
admission_assert card-count 0

admission_case callback-continuity-loss
: > "$root/model/lose-live-on-list"
card_insert 0 nomod
printf '42\n' > "$root/model/card-live"
# Bypass the preliminary script guard: the operation must still be denied.
card_guest 75 nomod /bin/mount -t ambafs c: /tmp/SD0
card_insert 75 nomod
expect $'decision:LINUX:model\nmount:list\nlive:lost:model\nboot:deny:lost-or-changed\nboot:deny:latched\nboot:deny:latched'
admission_assert card-count 0
admission_assert card-live-lost 42
[[ ! -e $root/model/card-closed && ! -e $root/model/mounted ]]

admission_case changed-live-before-entry
card_insert 0 defer
admission_umount 0 no-reply
# A matching grant for 43 cannot repurpose the old ledger. Here the
# preliminary guard, rather than the operation wrapper, sees the change.
printf '43\n' > "$root/model/card-live"
printf '43 RELEASED LINUX\n' > "$root/model/card-admission"
card_insert 75 nomod
printf '42\n' > "$root/model/card-live"
printf '42 RELEASED LINUX\n' > "$root/model/card-admission"
admission_ctl 75 dispatch 1
admission_ctl 75 reply 42 2 umount ok
admission_assert card-work/1 'sd0 queued'
admission_assert card-work/2 'umount active'
admission_assert card-live-lost 42

admission_barrier_loss() {
    local state=$1
    local -a probe
    admission_case "barrier-continuity-loss-$state"
    admission_ctl 0 close
    admission_barrier 1 -
    case "$state" in
        sent)       probe=(ack 42 1 - ok) ;;
        done:ok)    admission_ctl 0 ack 42 1 - ok; probe=(release) ;;
        done:error) admission_ctl 0 ack 42 1 - error; probe=(barrier) ;;
    esac
    rm "$root/model/card-live"
    admission_ctl 75 "${probe[@]}"
    printf '42\n' > "$root/model/card-live"
    # Without a latch this very command would now succeed.
    admission_ctl 75 "${probe[@]}"
    admission_assert card-barrier "42 1 - $state"
    admission_assert card-live-lost 42
    [[ ! -e $root/model/card-released ]]
}
admission_barrier_loss sent
admission_barrier_loss done:ok
admission_barrier_loss done:error

admission_race() {
    local mode=$1 race_count=0 race_set= op id
    local -a reply
    admission_case "two-producers-close-$mode"
    admission_ctl 0 race "$mode"
    for op in sd0 umount; do
        mapfile -t reply < "$root/model/race-$op"
        case "${reply[*]}" in
            [12]\ 0)
                id=${reply[0]}
                admission_assert "card-work/$id" "$op queued"
                race_set="$race_set$id:$op"$'\n'
                race_count=$((race_count + 1))
                ;;
            75) ;;
            *) printf 'unexpected race result for %s: %s\n' "$op" "${reply[*]}" >&2; exit 1 ;;
        esac
    done
    [[ $mode != after-producers || $race_count == 2 ]]
    admission_assert card-count "$race_count"
    race_set=$(printf '%s' "$race_set" | sort | paste -sd, -)
    admission_assert card-closed "42 ${race_set:--}"
    admission_ctl 75 release
    if [[ $race_count != 0 ]]; then
        admission_ctl 75 barrier
        for ((id = 1; id <= race_count; id++)); do
            read -r op _ < "$root/model/card-work/$id"
            admission_ctl 0 dispatch "$id"
            admission_ctl 0 reply 42 "$id" "$op" ok
        done
    fi
    admission_barrier 1 "${race_set:--}"
    admission_ctl 0 ack 42 1 "${race_set:--}" ok
    admission_released
    printf 'race: %s accepted=%s frozen=%s\n' "$mode" "$race_count" "${race_set:--}"
}
admission_race concurrent
admission_race after-producers

echo 'PASS: 13 card-admission cases (all operations, close before/during admission, deferred work, retries/acks, sticky continuity loss, callback races, concurrent producers)'
