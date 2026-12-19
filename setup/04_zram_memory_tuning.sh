#!/usr/bin/env bash
# Configure persistent zram-generator settings for CachyOS + Hyprland.
# This script changes configuration only. It NEVER resets, disables, or
# restarts the currently active zram device. Changes take effect at next boot.
set -Eeuo pipefail
umask 077

readonly SCRIPT_NAME="04_zram_memory_tuning.sh"
readonly CONFIG_DIR="/etc/systemd/zram-generator.conf.d"
readonly CONFIG_NAME="99-cachyos-desktop-zram.conf"
readonly CONFIG_FILE="$CONFIG_DIR/$CONFIG_NAME"
readonly GENERATOR="/usr/lib/systemd/system-generators/zram-generator"
readonly EXPECTED_CONFIG='# CachyOS + Hyprland desktop tuning, adapted from Omarchy 4.6.
# zram is intentionally capped at 8 GiB. No disk-swap overflow is configured
# by this project; therefore this will be the only configured swap device
# unless another swap device is added separately.
[zram0]
zram-size = min(ram / 2, 8192)
compression-algorithm = lzo-rle
swap-priority = 100
options = discard=pages'

if [[ ${EUID:-$(id -u)} -eq 0 ]]; then
    printf 'ERROR: Run this script as your regular user, not as root.\n' >&2
    exit 1
fi

if [[ -z ${HOME:-} || ! -d $HOME ]]; then
    printf 'ERROR: HOME is unavailable.\n' >&2
    exit 1
fi

readonly STATE_DIR="$HOME/.local/state/hypr-setup"
mkdir -p -- "$STATE_DIR"
chmod 700 -- "$STATE_DIR"
readonly LOG_FILE="$STATE_DIR/04_zram_memory_tuning.log"
readonly LOCK_FILE="$STATE_DIR/04_zram_memory_tuning.lock"
readonly DESKTOP_DIR="$(
    if command -v xdg-user-dir >/dev/null 2>&1; then
        xdg-user-dir DESKTOP 2>/dev/null || true
    fi
)"
readonly REPORT_DIR="${DESKTOP_DIR:-$HOME/Desktop}"
INSTALLED_BY_THIS_RUN=0
CONFIG_EXISTED_BEFORE=0
STAGED_CONFIG=""
DRY_RUN_ROOT=""
DRY_RUN_OUTPUT=""
LIVE_ZRAM_IDENTITY_BEFORE=""
LIVE_ZRAM_STATS_BEFORE=""

# Persistent transcript for setup logs and failure analysis.
exec > >(tee -a "$LOG_FILE") 2>&1

log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
die() { log "ERROR: $*"; exit 1; }

write_recovery_report() {
    local status=$1
    local report
    mkdir -p -- "$REPORT_DIR" 2>/dev/null || return 0
    report="$REPORT_DIR/04_zram_memory_tuning-recovery-$(date '+%Y%m%d-%H%M%S').md"
    {
        printf '# ZRAM tuning script — recovery report\n\n'
        printf -- '- Script: `%s`\n' "$SCRIPT_NAME"
        printf -- '- Exit status: `%s`\n' "$status"
        printf -- '- Date: `%s`\n' "$(date --iso-8601=seconds)"
        printf -- '- Configuration target: `%s`\n' "$CONFIG_FILE"
        printf -- '- Persistent log: `%s`\n\n' "$LOG_FILE"
        printf '## Intended configuration\n\n```ini\n%s\n```\n\n' "$EXPECTED_CONFIG"
        printf '## Live zram state observed before configuration\n\n'
        printf -- '- Stable identity: `%s`\n' "${LIVE_ZRAM_IDENTITY_BEFORE:-not captured}"
        printf -- '- Runtime statistics (informational; counters naturally change): `%s`\n\n' "${LIVE_ZRAM_STATS_BEFORE:-not captured}"
        printf 'This script does not reset, disable, or restart the live zram device. '
        printf 'The persistent configuration takes effect at the next boot.\n\n'
        if (( CONFIG_EXISTED_BEFORE == 1 )); then
            printf 'The expected configuration existed before this run. This script did not create or replace it. Do not remove it as an automatic rollback.\n'
        elif (( INSTALLED_BY_THIS_RUN == 1 )) && [[ -f $CONFIG_FILE ]]; then
            printf 'The configuration file was created by this run and could not be automatically removed.\n\n'
            printf '## Manual rollback\n\n'
            printf 'First verify that the file still contains exactly the configuration created by this script:\n\n'
            printf '```bash\n'
            printf 'printf %%s\\n %q | cmp - %q\n' "$EXPECTED_CONFIG" "$CONFIG_FILE"
            printf '```\n\n'
            printf 'If the comparison succeeds, remove only this file:\n\n'
            printf '```bash\n'
            printf 'pkexec /usr/bin/rm -- %q\n' "$CONFIG_FILE"
            printf '```\n'
        elif [[ -e $CONFIG_FILE || -L $CONFIG_FILE ]]; then
            printf 'A file exists at the target path, but this script cannot establish that it created it. Do not remove it automatically; inspect it manually.\n'
        else
            printf 'The configuration target does not currently exist. No persistent zram override was left by this script.\n'
        fi
        printf '\n## Important capacity note\n\n'
        printf 'No disk swapfile is created. With no additional swap device, the next boot will have at most 8 GiB of configured zram swap.\n'
    } > "$report"
    chmod 600 -- "$report" 2>/dev/null || true
    log "Recovery report written: $report"
}

cleanup_dry_run_dirs() {
    if [[ -n ${DRY_RUN_ROOT:-} && -d $DRY_RUN_ROOT ]]; then
        rm -rf -- "$DRY_RUN_ROOT" 2>/dev/null || true
    fi
    if [[ -n ${DRY_RUN_OUTPUT:-} && -d $DRY_RUN_OUTPUT ]]; then
        rm -rf -- "$DRY_RUN_OUTPUT" 2>/dev/null || true
    fi
    DRY_RUN_ROOT=""
    DRY_RUN_OUTPUT=""
}

on_exit() {
    local status=$?
    cleanup_dry_run_dirs
    if [[ -n ${STAGED_CONFIG:-} && -f ${STAGED_CONFIG:-} ]]; then
        rm -f -- "$STAGED_CONFIG" 2>/dev/null || true
    fi
    if (( status != 0 )); then
        if (( INSTALLED_BY_THIS_RUN == 1 )) && [[ -f $CONFIG_FILE ]] && \
           printf '%s\n' "$EXPECTED_CONFIG" | cmp -s - "$CONFIG_FILE"; then
            log 'A post-install check failed. Attempting to remove only the exact configuration file created by this run.'
            if pkexec /usr/bin/rm -- "$CONFIG_FILE"; then
                if [[ ! -e $CONFIG_FILE && ! -L $CONFIG_FILE ]]; then
                    log 'Automatic rollback succeeded: the newly created zram override was removed.'
                    INSTALLED_BY_THIS_RUN=0
                else
                    log 'WARNING: rollback command returned success, but the target still exists.'
                fi
            else
                log 'WARNING: automatic rollback could not be completed. Use the recovery report before rebooting.'
            fi
        fi
        write_recovery_report "$status" || true
    fi
}
trap on_exit EXIT

log "Starting $SCRIPT_NAME"
log "Persistent zram configuration target: $CONFIG_FILE"
log 'This script will not touch the active zram device. A reboot is required.'

# Prevent two manual/autostart invocations from racing over the same config.
for cmd in pkexec systemd-analyze swapon zramctl awk grep cmp find cp install mktemp stat rm date tee mkdir chmod flock cat sed; do
    command -v "$cmd" >/dev/null 2>&1 || die "Required command not found: $cmd"
done
exec 9>"$LOCK_FILE"
if ! flock -n 9; then
    die 'Another instance of this script is already running.'
fi

# Explicitly report the capacity consequence: disk-swap overflow is out of scope.
if ! swapon --noheadings --raw --show=NAME 2>/dev/null | grep -qvE '^/dev/zram[0-9]+$'; then
    log 'NOTICE: No non-zram swap device is active.'
    log 'After the next boot, configured swap capacity will be limited to the zram device (8 GiB maximum).'
    log 'No disk swapfile is created by this script.'
fi

# Preconditions: inspect only; do not mutate the active zram device.
[[ -x $GENERATOR ]] || die "zram-generator binary not found or not executable: $GENERATOR"
[[ -b /dev/zram0 ]] || die '/dev/zram0 does not exist; refusing to configure an unexpected zram setup.'
grep -qE '^/dev/zram0[[:space:]]' /proc/swaps || die '/dev/zram0 is not currently active as swap.'
[[ -r /sys/block/zram0/comp_algorithm ]] || die 'Cannot read supported zram compression algorithms.'
grep -qw 'lzo-rle' /sys/block/zram0/comp_algorithm || die 'The currently running kernel does not advertise lzo-rle support.'
[[ -r /sys/block/zram0/disksize ]] || die 'Cannot read the active zram disk size.'

# Capture only immutable/configuration identity. DATA, COMPR and TOTAL are live
# usage counters and can legitimately change while the desktop is running.
get_live_zram_identity() {
    local algorithm disksize priority
    algorithm=$(awk '{ for (i=1; i<=NF; i++) if ($i ~ /^\[.*\]$/) { token=$i; sub(/^\[/, "", token); sub(/\]$/, "", token); print token; exit } }' /sys/block/zram0/comp_algorithm)
    disksize=$(cat /sys/block/zram0/disksize)
    priority=$(awk '$1=="/dev/zram0" {print $5; exit}' /proc/swaps)
    [[ -n $algorithm && $disksize =~ ^[0-9]+$ && $priority =~ ^-?[0-9]+$ ]] || return 1
    printf '/dev/zram0|algorithm=%s|disksize_bytes=%s|swap_priority=%s' "$algorithm" "$disksize" "$priority"
}

get_live_zram_stats() {
    zramctl --noheadings --raw --output NAME,ALGORITHM,DISKSIZE,DATA,COMPR,TOTAL 2>/dev/null |
        awk '$1=="/dev/zram0" {print; exit}'
}

LIVE_ZRAM_IDENTITY_BEFORE=$(get_live_zram_identity) || die 'Could not capture stable identity of active /dev/zram0.'
LIVE_ZRAM_STATS_BEFORE=$(get_live_zram_stats) || die 'Could not capture informational zram statistics.'
log "Live zram identity before change: $LIVE_ZRAM_IDENTITY_BEFORE"
log "Live zram statistics before change (informational only): $LIVE_ZRAM_STATS_BEFORE"

ram_mib=$(awk '/^MemTotal:/ { printf "%d", $2 / 1024; exit }' /proc/meminfo)
[[ $ram_mib =~ ^[0-9]+$ ]] || die 'Could not determine physical RAM size.'
if (( ram_mib / 2 < 8192 )); then
    target_mib=$((ram_mib / 2))
else
    target_mib=8192
fi
log "Detected RAM: ${ram_mib} MiB; resulting zram capacity: ${target_mib} MiB."

# Never replace a pre-existing or symlinked target whose ownership is unknown.
if [[ -e $CONFIG_FILE || -L $CONFIG_FILE ]]; then
    [[ -f $CONFIG_FILE && ! -L $CONFIG_FILE ]] || die "Target exists but is not a regular file: $CONFIG_FILE"
    if ! printf '%s\n' "$EXPECTED_CONFIG" | cmp -s - "$CONFIG_FILE"; then
        die "A different file already exists at $CONFIG_FILE. It will not be overwritten; inspect it manually."
    fi
    log 'The owned configuration file already exists with the expected content; no installation is needed.'
    CONFIG_EXISTED_BEFORE=1
    NEED_INSTALL=0
else
    NEED_INSTALL=1
fi

# Run the actual generator in its documented non-mutating test mode. The
# temporary root contains copies of current config, meminfo and cmdline.
# Explicit error handling is used throughout: errexit is suppressed when a
# function is invoked from an if/! condition, so every fallible step is checked.
run_generator_dry_run() {
    local label=$1
    local extra_config=${2:-}
    local prefix src out_capture swap_unit

    DRY_RUN_ROOT=$(mktemp -d "$STATE_DIR/zram-generator-test-root.XXXXXX") || return 1
    DRY_RUN_OUTPUT=$(mktemp -d "$STATE_DIR/zram-generator-test-output.XXXXXX") || {
        cleanup_dry_run_dirs
        return 1
    }

    if ! mkdir -p -- "$DRY_RUN_ROOT/proc" "$DRY_RUN_OUTPUT/normal" "$DRY_RUN_OUTPUT/early" "$DRY_RUN_OUTPUT/late"; then
        log 'Could not create isolated generator test directories.'
        cleanup_dry_run_dirs
        return 1
    fi
    if ! cp -- /proc/meminfo "$DRY_RUN_ROOT/proc/meminfo"; then
        log 'Could not copy /proc/meminfo into the isolated generator root.'
        cleanup_dry_run_dirs
        return 1
    fi
    if ! cp -- /proc/cmdline "$DRY_RUN_ROOT/proc/cmdline"; then
        log 'Could not copy /proc/cmdline into the isolated generator root.'
        cleanup_dry_run_dirs
        return 1
    fi

    for prefix in /usr/lib /usr/local/lib /etc /run; do
        src="$prefix/systemd/zram-generator.conf"
        if [[ -f $src ]]; then
            if ! mkdir -p -- "$DRY_RUN_ROOT$prefix/systemd" || ! cp -a -- "$src" "$DRY_RUN_ROOT$prefix/systemd/"; then
                log "Could not copy generator configuration: $src"
                cleanup_dry_run_dirs
                return 1
            fi
        fi

        src="$prefix/systemd/zram-generator.conf.d"
        if [[ -d $src ]]; then
            if ! mkdir -p -- "$DRY_RUN_ROOT$prefix/systemd" || ! cp -a -- "$src" "$DRY_RUN_ROOT$prefix/systemd/"; then
                log "Could not copy generator drop-in directory: $src"
                cleanup_dry_run_dirs
                return 1
            fi
        fi
    done

    if [[ -n $extra_config ]]; then
        if ! mkdir -p -- "$DRY_RUN_ROOT$CONFIG_DIR" || \
           ! install -m 0644 -- "$extra_config" "$DRY_RUN_ROOT$CONFIG_FILE"; then
            log 'Could not stage the proposed configuration in the isolated generator root.'
            cleanup_dry_run_dirs
            return 1
        fi
    fi

    log "Running non-mutating zram-generator test mode ($label)..."
    out_capture="$DRY_RUN_OUTPUT/generator-output.log"
    if ! ZRAM_GENERATOR_ROOT="$DRY_RUN_ROOT" "$GENERATOR" \
        "$DRY_RUN_OUTPUT/normal" "$DRY_RUN_OUTPUT/early" "$DRY_RUN_OUTPUT/late" \
        >"$out_capture" 2>&1; then
        cat -- "$out_capture"
        log 'zram-generator test mode returned a failure status.'
        cleanup_dry_run_dirs
        return 1
    fi
    cat -- "$out_capture"

    swap_unit=$(find "$DRY_RUN_OUTPUT" -type f -name 'dev-zram0.swap' -print -quit)
    if [[ -z $swap_unit || ! -f $swap_unit ]]; then
        log 'Dry-run did not generate dev-zram0.swap.'
        cleanup_dry_run_dirs
        return 1
    fi
    if ! grep -Fq 'Priority=100' "$swap_unit"; then
        log 'Generated swap unit does not contain Priority=100.'
        cat -- "$swap_unit"
        cleanup_dry_run_dirs
        return 1
    fi
    if ! grep -Fq 'Options=discard=pages' "$swap_unit"; then
        log 'Generated swap unit does not contain Options=discard=pages.'
        cat -- "$swap_unit"
        cleanup_dry_run_dirs
        return 1
    fi
    if ! grep -Fq "Creating unit file dev-zram0.swap (/dev/zram0 with ${target_mib}MB)" "$out_capture"; then
        log "Generator output did not confirm the expected ${target_mib}MB zram size."
        cleanup_dry_run_dirs
        return 1
    fi

    log "Dry-run generated dev-zram0.swap with ${target_mib}MB, Priority=100 and discard=pages."
    log 'Generator accepted the merged configuration without creating or resetting /dev/zram0.'
    cleanup_dry_run_dirs
    return 0
}

# Stage exact intended content in a private user-owned file.
STAGED_CONFIG=$(mktemp "$STATE_DIR/04-zram-config.XXXXXX") || die 'Could not create a temporary configuration file.'
chmod 600 -- "$STAGED_CONFIG" || die 'Could not secure the temporary configuration file.'
printf '%s\n' "$EXPECTED_CONFIG" > "$STAGED_CONFIG" || die 'Could not write the temporary configuration file.'

# Pre-install dry-run: validate proposed merged configuration before root writes.
if ! run_generator_dry_run 'pre-install' "$STAGED_CONFIG"; then
    die 'Pre-install generator dry-run failed. No system configuration was changed.'
fi

if (( NEED_INSTALL == 1 )); then
    log 'Installing the validated configuration through Polkit.'
    if ! pkexec /usr/bin/install -D -o root -g root -m 0644 -- "$STAGED_CONFIG" "$CONFIG_FILE"; then
        if [[ -f $CONFIG_FILE ]] && printf '%s\n' "$EXPECTED_CONFIG" | cmp -s - "$CONFIG_FILE"; then
            INSTALLED_BY_THIS_RUN=1
        fi
        die 'Polkit authorization or privileged installation failed. No zram runtime change was attempted.'
    fi
    INSTALLED_BY_THIS_RUN=1
    log 'Configuration file installed.'
else
    log 'Skipping privileged installation; expected configuration is already present.'
fi

# Verify file content, type, owner and mode before testing the real config tree.
[[ -f $CONFIG_FILE && ! -L $CONFIG_FILE ]] || die 'Installed configuration is missing or is not a regular file.'
printf '%s\n' "$EXPECTED_CONFIG" | cmp -s - "$CONFIG_FILE" || die 'Installed configuration content differs from the expected content.'
[[ $(stat -c '%U:%G:%a' "$CONFIG_FILE") == 'root:root:644' ]] || die 'Configuration ownership or permissions are incorrect.'

EFFECTIVE_CONFIG=$(systemd-analyze --no-pager cat-config systemd/zram-generator.conf) \
    || die 'systemd-analyze could not read the merged zram-generator configuration.'

get_final_value() {
    local key=$1
    printf '%s\n' "$EFFECTIVE_CONFIG" | awk -v key="$key" '
        /^\[zram0\][[:space:]]*$/ { in_zram=1; next }
        /^\[[^]]+\][[:space:]]*$/ { in_zram=0 }
        in_zram {
            line=$0
            sub(/^[[:space:]]*/, "", line)
            if (line ~ ("^" key "[[:space:]]*=")) {
                sub(/^[^=]*=[[:space:]]*/, "", line)
                sub(/[[:space:]]+$/, "", line)
                value=line
            }
        }
        END { if (value == "") exit 1; print value }
    '
}

[[ $(get_final_value 'zram-size') == 'min(ram / 2, 8192)' ]] || die 'Effective zram-size is not the requested 8-GiB-capped expression.'
[[ $(get_final_value 'compression-algorithm') == 'lzo-rle' ]] || die 'Effective compression algorithm is not lzo-rle.'
[[ $(get_final_value 'swap-priority') == '100' ]] || die 'Effective zram priority is not 100.'
[[ $(get_final_value 'options') == 'discard=pages' ]] || die 'Effective zram options are not discard=pages.'

# Post-install dry-run validates the actual merged configuration tree.
if ! run_generator_dry_run 'post-install'; then
    die 'Post-install generator dry-run failed. Inspect the recovery report before rebooting.'
fi

# Confirm the live device was not altered. Dynamic DATA/COMPR/TOTAL counters
# are deliberately excluded because they naturally fluctuate during normal use.
LIVE_ZRAM_IDENTITY_AFTER=$(get_live_zram_identity) || die 'Could not recapture stable identity of active /dev/zram0.'
LIVE_ZRAM_STATS_AFTER=$(get_live_zram_stats) || die 'Could not capture final informational zram statistics.'
log "Live zram identity after change: $LIVE_ZRAM_IDENTITY_AFTER"
log "Live zram statistics after change (informational only): $LIVE_ZRAM_STATS_AFTER"
[[ $LIVE_ZRAM_IDENTITY_AFTER == "$LIVE_ZRAM_IDENTITY_BEFORE" ]] || \
    die 'The live zram identity (algorithm, disk size or swap priority) changed during configuration; inspect immediately.'

log '========== FINAL VERIFICATION =========='
log "Effective zram-size: $(get_final_value 'zram-size')"
log "Effective compression-algorithm: $(get_final_value 'compression-algorithm')"
log "Effective swap-priority: $(get_final_value 'swap-priority')"
log "Effective options: $(get_final_value 'options')"
log "Live zram stable identity unchanged: $LIVE_ZRAM_IDENTITY_AFTER"
log 'SUCCESS: Persistent zram configuration is installed and both generator dry-runs passed.'
log 'REBOOT REQUIRED: The 8-GiB cap and LZO-RLE algorithm will take effect only at the next boot.'
log 'No swapfile was created. With no additional swap device, the next boot will have at most 8 GiB of configured swap.'

rm -f -- "$STAGED_CONFIG"
STAGED_CONFIG=""
trap - EXIT
cleanup_dry_run_dirs
exit 0
