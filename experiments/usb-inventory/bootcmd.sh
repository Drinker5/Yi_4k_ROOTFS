#!/bin/sh
# One offline snapshot, on a dedicated card, with USB physically disconnected.
# Leave stock startup alone when the opt-in or snapshot fails.
PATH=/bin:/usr/bin
export PATH
umask 077
card=/tmp/SD0
request=$card/yi-usb-inventory.once
result=$request/result

awk '$1 == "c:" && $2 == "/tmp/SD0" && $3 == "ambafs" { found=1 }
     END { exit !found }' /proc/mounts || exit 0
awk '$2 == "/tmp" && $3 == "tmpfs" { found=1 } END { exit !found }' /proc/mounts || exit 0
[ -d "$request" ] && [ ! -L "$request" ] || exit 0
# An empty directory is the opt-in, not just a directory with a familiar name.
for entry in "$request"/* "$request"/.[!.]* "$request"/..?*; do
    if [ -e "$entry" ] || [ -L "$entry" ]; then exit 0; fi
done
# Never resume or overwrite a previous snapshot (including an incomplete one).
mkdir "$result" || exit 0

snapshot() {
    release=$(uname -r) || return 1
    printf 'kernel=%s\n' "$release" || return 1

    if [ -r /proc/config.gz ]; then
        # A truncated gzip must not produce an apparently valid config digest.
        gzip -dc /proc/config.gz > "$scratch" || return 1
        digest=$(sha256sum "$scratch") || return 1
        printf 'config_sha256=%s\n' "${digest%% *}" || return 1
    else
        printf 'config_sha256=unavailable\n' || return 1
    fi

    if [ -r /proc/modules ]; then
        printf 'usb_modules_begin\n' || return 1
        awk '$1 ~ /^(usb_common|udc_core|ambarella_udc|libcomposite|g_ether|g_mass_storage|g_acm_ms)$/ { print $1 }' /proc/modules || return 1
        printf 'usb_modules_end\n' || return 1
    else
        printf 'usb_modules=unavailable\n' || return 1
    fi
    for controller in /sys/class/udc/*; do
        [ -d "$controller" ] || continue
        printf 'udc=present\n' || return 1
        for attr in state current_speed maximum_speed; do
            [ -r "$controller/$attr" ] || continue
            value=$(cat "$controller/$attr") || return 1
            printf '%s=%s\n' "$attr" "$value" || return 1
        done
    done
    printf 'snapshot=complete\n'
}

# /tmp is the release's tmpfs. Only the complete report is renamed on the card.
scratch=$(mktemp /tmp/yi-usb-config.XXXXXX) || exit 0
trap 'rm -f "$scratch"' EXIT
trap 'exit 0' HUP INT TERM
if snapshot > "$result/incomplete.txt"; then
    /bin/mv "$result/incomplete.txt" "$result/snapshot.txt"
fi
exit 0
