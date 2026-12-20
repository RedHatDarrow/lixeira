#!/usr/bin/env bash
#
# 03_btrfs_swapfile.sh
# Create a dedicated Btrfs @swap subvolume, mount it at /swap, create an
# 8-GiB Btrfs-native swapfile, persist both entries in /etc/fstab, and
# activate the swapfile at priority 0.
#
# This script intentionally does NOT configure hibernation/resume and does
# NOT disable, resize, or otherwise modify the existing zram device.
#
# Safety model:
#   * Strict preflight checks before each persistent operation.
#   * Use a real dry-run only where the tool genuinely implements one:
#       - mount --fake for mount command validation
#       - findmnt --verify against a staged /etc/fstab
#   * btrfs subvolume create does NOT implement --dry-run: its command
#     handler calls the subvolume-creation API directly. Do not pass a
#     speculative global --dry-run flag; it could still create the subvolume.
#     Instead, use strict parent/target preconditions, then post-verify.
#   * btrfs filesystem mkswapfile and swapon have no non-mutating dry-run
#     path in the relevant tools; use extensive preflight and independent
#     post-operation verification. The current mkswapfile implementation
#     opens the target with O_CREAT|O_EXCL, sets NOCOW, fallocates and writes
#     the swap signature; some internal failure paths still return status 0,
#     so independent post-checks, not its exit status alone, are authoritative.
#     Never fake a dry-run for these actions.
#   * Atomic /etc/fstab update with a metadata-preserving backup.
#   * A detailed transaction/rollback log is written to the user's Desktop.
#   * An interactive, explicit typed acknowledgement is required before Polkit.
#   * On failure, stop immediately and print only rollback actions that
#     correspond to changes this invocation actually made.
#   * Idempotent: never reformat or overwrite an existing unexpected file,
#     subvolume, mount, or fstab entry.
#
# Intended location:
#   ~/.config/hypr/setup/src/dangerous/03_btrfs_swapfile.sh

set -Eeuo pipefail
umask 077
export SYSTEMD_PAGER=cat
export SYSTEMD_COLORS=0
export LC_ALL=C

readonly SCRIPT_NAME='03_btrfs_swapfile.sh'
readonly SWAP_MOUNT='/swap'
readonly SWAP_SUBVOL='@swap'
readonly SWAP_FILE='/swap/swapfile'
readonly SWAP_SIZE_BYTES=$((8 * 1024 * 1024 * 1024))
readonly MIN_REMAINING_BYTES=$((20 * 1024 * 1024 * 1024))
readonly REQUIRED_FREE_BYTES=$((SWAP_SIZE_BYTES + MIN_REMAINING_BYTES))
readonly EXPECTED_SWAP_SIZE_TEXT='8 GiB'
readonly CONSENT_TOKEN='EU_ACEITO'

log() { printf '[%s] %s\n' "$SCRIPT_NAME" "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

# ---------------------------------------------------------------------------
# Desktop log setup (unprivileged user context)
# ---------------------------------------------------------------------------

if [[ -z "${HOME:-}" || ! -d "$HOME" ]]; then
    printf '[%s] ERROR: HOME is unset or unavailable.\n' "$SCRIPT_NAME" >&2
    exit 1
fi

command -v tee >/dev/null 2>&1 || {
    printf '[%s] ERROR: tee is required to create the Desktop log.\n' "$SCRIPT_NAME" >&2
    exit 1
}

DESKTOP_DIR=''
if command -v xdg-user-dir >/dev/null 2>&1; then
    DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
fi

# Fallback for systems where xdg-user-dir is unavailable or has no result.
if [[ -z "$DESKTOP_DIR" && -r "$HOME/.config/user-dirs.dirs" ]]; then
    DESKTOP_RAW="$(sed -n 's/^XDG_DESKTOP_DIR="\(.*\)"$/\1/p' "$HOME/.config/user-dirs.dirs" | head -n 1)"
    if [[ -n "$DESKTOP_RAW" ]]; then
        DESKTOP_RAW="${DESKTOP_RAW//\$HOME/$HOME}"
        DESKTOP_DIR="$DESKTOP_RAW"
    fi
fi
[[ -n "$DESKTOP_DIR" ]] || DESKTOP_DIR="$HOME/Desktop"

# Reject suspicious values rather than creating directories at arbitrary paths.
if [[ "$DESKTOP_DIR" != /* || "$DESKTOP_DIR" == *$'\n'* ]]; then
    DESKTOP_DIR="$HOME/Desktop"
fi
if ! mkdir -p -- "$DESKTOP_DIR" 2>/dev/null || [[ ! -d "$DESKTOP_DIR" || ! -w "$DESKTOP_DIR" ]]; then
    DESKTOP_DIR="$HOME"
fi

TIMESTAMP="$(date '+%Y%m%d-%H%M%S')"
LOG_FILE="$(umask 077; mktemp "$DESKTOP_DIR/03_btrfs_swapfile-${TIMESTAMP}-$$.XXXXXX.log")" || {
    printf '[%s] ERROR: Could not create a log on Desktop or in HOME.\n' "$SCRIPT_NAME" >&2
    exit 1
}
readonly LOG_FILE
chmod 0600 "$LOG_FILE" || {
    printf '[%s] ERROR: Could not secure the Desktop log permissions.\n' "$SCRIPT_NAME" >&2
    exit 1
}

# All subsequent stdout/stderr (including pkexec's helper) is recorded.
exec > >(tee -a -- "$LOG_FILE") 2>&1

PARENT_EXIT_STATUS=0
parent_exit() {
    PARENT_EXIT_STATUS=$?
    trap - EXIT
    if (( PARENT_EXIT_STATUS != 0 )); then
        log "FAILED (exit status ${PARENT_EXIT_STATUS})."
        log "Full diagnostic and rollback record: $LOG_FILE"
        log 'If the privileged phase was not started, no privileged filesystem changes were made.'
    else
        log "Completed. Full transaction and rollback record: $LOG_FILE"
    fi
    exit "$PARENT_EXIT_STATUS"
}
trap parent_exit EXIT

log 'Starting guarded Btrfs swapfile setup.'
log "Log file: $LOG_FILE"
log "Requested swapfile: $SWAP_FILE ($EXPECTED_SWAP_SIZE_TEXT), priority 0."
log 'The current zram will remain untouched; hibernation/resume will not be configured.'
log "Space policy: require at least $((REQUIRED_FREE_BYTES / 1024 / 1024 / 1024)) GiB free before allocating 8 GiB, preserving at least 20 GiB afterward."
log 'fstab entries will use nofail so a missing optional swap layer does not make the boot depend on successful swap activation.'

for command_name in id findmnt swapon stat blkid awk sed head date pkexec mountpoint tee chmod mkdir mktemp systemd-escape systemctl cat; do
    command -v "$command_name" >/dev/null 2>&1 || die "Required command is unavailable: $command_name"
done

ROOT_FSTYPE="$(findmnt --noheadings --raw --output FSTYPE --target / 2>/dev/null || true)"
ROOT_UUID="$(findmnt --noheadings --raw --output UUID --target / 2>/dev/null || true)"
[[ "$ROOT_FSTYPE" == 'btrfs' ]] || die "Root filesystem is '$ROOT_FSTYPE', not Btrfs. No changes made."
[[ "$ROOT_UUID" =~ ^[[:xdigit:]-]{36}$ ]] || die 'Could not obtain a valid UUID for the root Btrfs filesystem. No changes made.'
log "Detected root Btrfs UUID: $ROOT_UUID"

# User-context no-op check: avoids asking for Polkit authorization when the
# complete desired state is already present and active.
user_fstab_ok=0
if [[ -f /etc/fstab && ! -L /etc/fstab ]]; then
    if awk -v uuid="UUID=$ROOT_UUID" '
        /^[[:space:]]*#/ || NF == 0 { next }
        $2 == "/swap" {
            mc++
            if (NF != 6 || $1 != uuid || $3 != "btrfs" || $4 != "noatime,subvol=@swap,nofail" || $5 != "0" || $6 != "0") bad=1
        }
        $1 == "/swap/swapfile" {
            sc++
            if (NF != 6 || $2 != "none" || $3 != "swap" || $4 != "defaults,pri=0,nofail" || $5 != "0" || $6 != "0") bad=1
        }
        END { exit !(mc == 1 && sc == 1 && !bad) }
    ' /etc/fstab; then
        user_fstab_ok=1
    fi
fi

user_mount_ok=0
if mountpoint -q "$SWAP_MOUNT" 2>/dev/null; then
    user_mount_uuid="$(findmnt --noheadings --raw --output UUID --mountpoint "$SWAP_MOUNT" 2>/dev/null || true)"
    user_mount_fsroot="$(findmnt --noheadings --raw --output FSROOT --mountpoint "$SWAP_MOUNT" 2>/dev/null || true)"
    user_mount_type="$(findmnt --noheadings --raw --output FSTYPE --mountpoint "$SWAP_MOUNT" 2>/dev/null || true)"
    if [[ "$user_mount_uuid" == "$ROOT_UUID" && "$user_mount_type" == 'btrfs' && ( "$user_mount_fsroot" == "/$SWAP_SUBVOL" || "$user_mount_fsroot" == "$SWAP_SUBVOL" ) ]]; then
        user_mount_ok=1
    fi
fi

user_file_ok=0
if [[ -f "$SWAP_FILE" && ! -L "$SWAP_FILE" ]]; then
    user_file_size="$(stat -c '%s' "$SWAP_FILE" 2>/dev/null || true)"
    user_file_owner_mode="$(stat -c '%u:%g:%a' "$SWAP_FILE" 2>/dev/null || true)"
    if [[ "$user_file_size" == "$SWAP_SIZE_BYTES" && "$user_file_owner_mode" == '0:0:600' ]]; then
        user_swap_row="$(swapon --noheadings --raw --bytes --show=NAME,TYPE,SIZE,PRIO 2>/dev/null | awk -v f="$SWAP_FILE" '$1 == f {print $1, $2, $3, $4; exit}')"
        if [[ -n "$user_swap_row" ]]; then
            read -r _ user_swap_type user_swap_size user_swap_prio <<< "$user_swap_row"
            if [[ "$user_swap_type" == 'file' && "$user_swap_size" == "$SWAP_SIZE_BYTES" && "$user_swap_prio" == '0' ]]; then
                if command -v btrfs >/dev/null 2>&1 && btrfs inspect-internal map-swapfile "$SWAP_FILE" >/dev/null 2>&1; then
                    SWAP_UNIT_USER="$(systemd-escape --path --suffix=swap "$SWAP_FILE" 2>/dev/null || true)"
                    USER_UNIT_STATE=''
                    if [[ -n "$SWAP_UNIT_USER" ]]; then
                        USER_UNIT_STATE="$(systemctl --no-pager show "$SWAP_UNIT_USER" -p ActiveState --value 2>/dev/null || true)"
                    fi
                    [[ "$USER_UNIT_STATE" == 'active' ]] && user_file_ok=1
                fi
            fi
        fi
    fi
fi

if (( user_fstab_ok && user_mount_ok && user_file_ok )); then
    log 'All persistent entries, the /swap mount, the 8-GiB file, and active systemd-managed swap unit already match.'
    log 'No administrative authorization or changes are needed.'
    log 'WARNING: do not snapshot @swap while the swapfile is active. Btrfs balance/scrub skip affected block groups, which may also contain unrelated files; the impact can exceed swapfile extents. Btrfs documentation particularly cautions against swapfiles on the root filesystem.'
    exit 0
fi

# Require an interactive, deliberate acknowledgement before requesting any
# administrative authorization. The typed token is not persisted and never
# bypasses Polkit. pkexec is then invoked normally; whether Polkit asks for a
# password or reuses an existing valid authorization remains governed by the
# machine's own policy, as explicitly accepted by the user here.
if [[ ! -r /dev/tty || ! -w /dev/tty ]]; then
    die 'Interactive terminal required for consent. No privileged operation was attempted; rerun this script from a terminal.'
fi

exec 3<>/dev/tty || die 'Could not open the controlling terminal for consent. No privileged operation was attempted.'

log 'The desired state is incomplete. Before requesting Polkit authorization, explicit consent is required.'
{
    cat <<'CONSENT_NOTICE'

========================================================================
                    IMPORTANT BTRFS SWAPFILE NOTICE
========================================================================

This operation will make persistent system changes:

  * Create a dedicated Btrfs subvolume named @swap at the top level of
    the existing Btrfs filesystem that contains your root installation.
  * Mount that subvolume at /swap.
  * Create /swap/swapfile with a size of exactly 8 GiB, using the native
    Btrfs swapfile creation command (preallocated and NOCOW).
  * Add persistent /swap and swapfile entries to /etc/fstab.
  * Activate the swapfile with priority 0. The existing zram will not be
    resized, disabled, or otherwise changed by this script.

HIBERNATION IS NOT BEING CONFIGURED. This script does not add resume
parameters, resume hooks, initramfs changes, or hibernation settings.

IMPORTANT BTRFS LIMITATIONS:

  1. The @swap subvolume containing an active swapfile cannot be
     snapshotted while that swapfile is active. Do not include @swap in
     snapshots or snapshot-management jobs while swap is enabled.

  2. Btrfs balance/relocation operations cannot relocate block groups
     containing extents of an active swapfile. Those block groups can
     also contain unrelated files, so the impact may extend beyond the
     swapfile itself. Some filesystem maintenance operations may be
     restricted or behave differently while the swapfile is active.
     Review the Btrfs swapfile documentation before balance, device
     replacement, or other storage maintenance.

  3. The subvolume is separate from @ and will be mounted at /swap, but
     it is still on the SAME physical Btrfs filesystem as the operating
     system. A separate subvolume does not remove filesystem-level
     swapfile restrictions.

  4. The swapfile consumes 8 GiB of filesystem capacity. This script
     requires at least 20 GiB of free Btrfs space to remain after its
     creation. Your available space is checked again immediately before
     allocation and after creation.

  5. If the transaction fails partway through, some earlier steps may
     already have completed. A recovery report will be saved on the
     Desktop (or in your home directory if Desktop is unavailable).
     Follow only the rollback actions that the report says were made.

This operation is intended only to add a conventional 8-GiB swapfile.
It does not implement dynamic swapfile growth and does not install the
BigLinux swap manager.

POLKIT AUTHORIZATION:

  * After you type EU_ACEITO, the script invokes pkexec normally.
  * This script does not install or modify Polkit rules and does not
    revoke existing Polkit authorizations.
  * Depending on your current Polkit policy and authorization cache,
    Polkit may ask you to authenticate or may reuse an authorization
    that is already valid. The script deliberately leaves that behavior
    to your system policy; typing EU_ACEITO confirms your consent to the
    operation, while Polkit independently decides whether authorization
    is required.
  * If you cancel Polkit or authorization is denied, the privileged
    transaction does not begin.

Documentation:
https://btrfs.readthedocs.io/en/stable/Swapfile.html

To continue, type exactly: EU_ACEITO
Any other input cancels the operation before Polkit is invoked.
========================================================================
CONSENT_NOTICE
} | tee -a -- "$LOG_FILE" >&3

printf 'Consent: ' | tee -a -- "$LOG_FILE" >&3
CONSENT_INPUT=''
if ! IFS= read -r CONSENT_INPUT <&3; then
    exec 3<&- 3>&-
    die 'Could not read consent from the terminal. No privileged operation was attempted.'
fi
exec 3<&- 3>&-

if [[ "$CONSENT_INPUT" != "$CONSENT_TOKEN" ]]; then
    log "Consent not granted (expected exact token '$CONSENT_TOKEN'). No privileged operation was attempted."
    exit 2
fi

log 'Interactive consent confirmed by exact token EU_ACEITO. This consent is not persisted.'
log 'Starting privileged, transaction-logged checks. Polkit will now be invoked normally.'
log 'Polkit may request authentication or may use an existing valid authorization according to the system policy.'

set -o pipefail
if pkexec /usr/bin/bash -s -- "$ROOT_UUID" "$SWAP_SIZE_BYTES" "$MIN_REMAINING_BYTES" <<'ROOT_SCRIPT'
set -Eeuo pipefail
umask 077
export SYSTEMD_PAGER=cat
export SYSTEMD_COLORS=0
export LC_ALL=C
export PATH='/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin'

log() { printf '[03_btrfs_swapfile][root] %s\n' "$*"; }
die() { log "ERROR: $*" >&2; exit 1; }

[[ "$(id -u)" == 0 ]] || die 'Privileged phase did not run as root.'
ROOT_UUID="${1:-}"
SWAP_SIZE_BYTES="${2:-}"
MIN_REMAINING_BYTES="${3:-}"
[[ "$ROOT_UUID" =~ ^[[:xdigit:]-]{36}$ ]] || die 'Invalid root Btrfs UUID.'
[[ "$SWAP_SIZE_BYTES" =~ ^[0-9]+$ && "$MIN_REMAINING_BYTES" =~ ^[0-9]+$ ]] || die 'Invalid size parameters.'

readonly SWAP_MOUNT='/swap'
readonly SWAP_SUBVOL='@swap'
readonly SWAP_FILE='/swap/swapfile'
readonly REQUIRED_FREE_BYTES=$((SWAP_SIZE_BYTES + MIN_REMAINING_BYTES))

CURRENT_OPERATION='initialization'
TOP_MOUNT=''
TOP_MOUNT_ACTIVE=0
CREATED_SUBVOL=0
SUBVOL_CREATION_ATTEMPTED=0
CREATED_MOUNTPOINT=0
MOUNTPOINT_CREATION_ATTEMPTED=0
MOUNT_ATTEMPTED=0
MOUNTED_SWAP_BY_SCRIPT=0
SWAPFILE_CREATION_ATTEMPTED=0
SWAPFILE_CREATED=0
FSTAB_BACKUP=''
FSTAB_BACKUP_VALIDATED=0
FSTAB_MODIFIED=0
SWAPON_ATTEMPTED=0
SWAPON_ACTIVATED_BY_SCRIPT=0
SWAP_UNIT=''
SWAP_MOUNT_UNIT=''
FSTAB_TMP=''
ZRAM_BEFORE=''

required_commands=(
    id btrfs mount umount mountpoint findmnt df stat blkid swapon awk sed head
    cp mv mktemp diff sha256sum sync flock cmp find tail od tr rm mkdir rmdir cat
    systemd-escape systemctl
)
for command_name in "${required_commands[@]}"; do
    command -v "$command_name" >/dev/null 2>&1 || die "Required command is unavailable: $command_name"
done

CURRENT_OPERATION='verify Btrfs native swapfile tool capability'
log 'PRE-CHECK: verify that installed btrfs-progs exposes the native mkswapfile command.'
btrfs filesystem mkswapfile --help >/dev/null 2>&1 || die 'Installed btrfs-progs does not expose btrfs filesystem mkswapfile --help. No Btrfs subvolume, mount, swapfile, or fstab changes have been made.'
log "Detected Btrfs tool: $(btrfs version 2>&1 | head -n 1)"

exec 9>/run/lock/hypr-btrfs-swapfile-setup.lock
flock -n 9 || die 'Another 03_btrfs_swapfile.sh transaction is already running.'

print_rollback() {
    local status="$1"
    log '---------------- TRANSACTION / RECOVERY REPORT ----------------'
    log "Status: $status"
    log "Last operation: $CURRENT_OPERATION"
    log "Root Btrfs UUID: $ROOT_UUID"
    log "Swap mount: $SWAP_MOUNT"
    log "Swap subvolume: $SWAP_SUBVOL"
    log "Swapfile: $SWAP_FILE (${SWAP_SIZE_BYTES} bytes)"
    log "Created @swap subvolume in this run: $CREATED_SUBVOL"
    log "Attempted @swap subvolume creation in this run: $SUBVOL_CREATION_ATTEMPTED"
    log "Attempted /swap directory creation in this run: $MOUNTPOINT_CREATION_ATTEMPTED"
    log "Created /swap directory in this run: $CREATED_MOUNTPOINT"
    log "Attempted /swap mount in this run: $MOUNT_ATTEMPTED"
    log "Mounted /swap in this run: $MOUNTED_SWAP_BY_SCRIPT"
    log "Attempted swapfile creation in this run: $SWAPFILE_CREATION_ATTEMPTED"
    log "Validated swapfile created in this run: $SWAPFILE_CREATED"
    log "Modified /etc/fstab in this run: $FSTAB_MODIFIED"
    log "Activated swapfile in this run: $SWAPON_ACTIVATED_BY_SCRIPT"
    log "fstab backup: ${FSTAB_BACKUP:-none}"
    log "fstab backup content validated: $FSTAB_BACKUP_VALIDATED"
    log "Original fstab SHA256: ${FSTAB_INITIAL_HASH:-not-captured}"
    log "Original fstab stat: ${FSTAB_INITIAL_STAT:-not-captured}"
    log 'The current zram device was not intentionally changed.'
    log 'No hibernation/resume settings were intentionally changed.'
    log 'Btrfs maintenance warning: do not snapshot @swap while active. Balance/scrub skip affected block groups, which may contain unrelated files; deactivate swap before such maintenance and review current Btrfs documentation.'

    if [[ "$status" == 'SUCCESS' ]]; then
        log 'Rollback instructions (only if you deliberately want to remove this setup):'
    else
        log 'Recovery instructions for the partial transaction (perform only the steps marked as created/changed):'
    fi

    if (( SWAPON_ACTIVATED_BY_SCRIPT )); then
        log '1. Inspect use first: swapon --show. Stopping swap moves pages back into RAM; do not proceed if RAM headroom is insufficient.'
        if [[ -n "$SWAP_UNIT" ]]; then
            log "   Preferred systemd-managed stop: sudo systemctl --no-pager stop '$SWAP_UNIT'"
        fi
        log '   Then verify: swapon --show'
        log '   If still active and RAM headroom is sufficient: sudo swapoff /swap/swapfile'
    elif (( SWAPON_ATTEMPTED )); then
        log '1. Activation was attempted. Inspect swapon --show and systemctl --no-pager status before acting; if active, ensure RAM headroom.'
        if [[ -n "$SWAP_UNIT" ]]; then
            log "   Preferred systemd-managed stop: sudo systemctl --no-pager stop '$SWAP_UNIT'"
        fi
        log '   If still active and safe: sudo swapoff /swap/swapfile'
    fi

    if (( SWAPFILE_CREATED )); then
        log '2. After the swapfile is inactive: sudo rm -- /swap/swapfile'
    elif (( SWAPFILE_CREATION_ATTEMPTED )); then
        log '2. Swapfile creation was attempted but not fully validated. Inspect /swap/swapfile; remove it only if this transaction created it and it is not active: sudo rm -- /swap/swapfile'
    fi

    if (( FSTAB_MODIFIED )); then
        if (( FSTAB_BACKUP_VALIDATED )) && [[ -n "$FSTAB_BACKUP" ]]; then
            log "3. Restore the original fstab backup (only if no later legitimate edits have been made): sudo cp -a -- '$FSTAB_BACKUP' /etc/fstab"
            log '   Then reload systemd: sudo systemctl --no-pager daemon-reload'
        else
            log '3. fstab commit was attempted, but no verified backup is available. Do NOT overwrite /etc/fstab from an unverified backup; use the recorded original SHA256 and recover /etc/fstab manually.'
        fi
    elif [[ -n "$FSTAB_BACKUP" ]]; then
        if (( FSTAB_BACKUP_VALIDATED )); then
            log "3. /etc/fstab was not changed. The verified backup is redundant; after confirming the original file still matches SHA256=$FSTAB_INITIAL_HASH, it may be removed with: sudo cmp -s /etc/fstab '$FSTAB_BACKUP' && sudo rm -- '$FSTAB_BACKUP'"
        else
            log "3. /etc/fstab was not committed. An incomplete backup may remain at '$FSTAB_BACKUP'; leave it in place until checked, or remove it only after confirming /etc/fstab remains unchanged."
        fi
    fi

    if (( MOUNTED_SWAP_BY_SCRIPT )); then
        log '4. After deactivating swap and removing the swapfile: sudo umount /swap'
    elif (( MOUNT_ATTEMPTED )); then
        log '4. Mount was attempted. Inspect findmnt --mountpoint /swap; unmount only if it is mounted from this UUID and @swap: sudo umount /swap'
    fi

    if (( CREATED_SUBVOL )); then
        log '5. Only if @swap contains no data you wish to keep, mount Btrfs top-level and delete the subvolume:'
        log '   sudo mkdir -p /mnt/hypr-swap-rollback'
        log "   sudo mount -t btrfs -o subvolid=5 'UUID=$ROOT_UUID' /mnt/hypr-swap-rollback"
        log '   sudo btrfs subvolume delete /mnt/hypr-swap-rollback/@swap'
        log '   sudo umount /mnt/hypr-swap-rollback && sudo rmdir /mnt/hypr-swap-rollback'
    elif (( SUBVOL_CREATION_ATTEMPTED )); then
        log '5. Subvolume creation was attempted but not confirmed. Inspect @swap from a top-level mount; do not delete it unless you confirm this run created it and it is empty.'
    fi

    if (( CREATED_MOUNTPOINT )); then
        log '6. If /swap is empty and no longer mounted: sudo rmdir /swap'
    elif (( MOUNTPOINT_CREATION_ATTEMPTED )); then
        log '6. /swap directory creation was attempted but not confirmed. Inspect /swap; remove it only if this run created it, it is empty, and it is not mounted: sudo rmdir /swap'
    fi

    log 'Never delete a pre-existing subvolume, swapfile, mount, or fstab backup that this run did not create.'
    log '---------------------------------------------------------------'
}

on_exit() {
    local status=$?
    trap - EXIT

    if [[ -n "$TOP_MOUNT" ]] && mountpoint -q "$TOP_MOUNT"; then
        if umount -- "$TOP_MOUNT"; then
            TOP_MOUNT_ACTIVE=0
            log 'Temporary Btrfs top-level inspection mount was removed.'
        else
            TOP_MOUNT_ACTIVE=1
            log "WARNING: failed to unmount temporary inspection mount $TOP_MOUNT; inspect it manually."
        fi
    else
        TOP_MOUNT_ACTIVE=0
    fi
    if [[ -n "$TOP_MOUNT" && -d "$TOP_MOUNT" ]] && (( ! TOP_MOUNT_ACTIVE )); then
        rmdir -- "$TOP_MOUNT" 2>/dev/null || log "WARNING: temporary mount directory remains: $TOP_MOUNT"
    fi
    if [[ -n "$FSTAB_TMP" && -e "$FSTAB_TMP" ]]; then
        rm -f -- "$FSTAB_TMP" || log "WARNING: temporary fstab file remains: $FSTAB_TMP"
    fi

    if (( status == 0 )); then
        print_rollback 'SUCCESS'
    else
        print_rollback 'FAILED / PARTIAL'
    fi
    exit "$status"
}
trap on_exit EXIT

# Verify the target root hasn't changed between unprivileged and privileged phases.
CURRENT_OPERATION='verify root filesystem identity and mount state'
ROOT_TYPE="$(findmnt --noheadings --raw --output FSTYPE --target /)"
ROOT_UUID_NOW="$(findmnt --noheadings --raw --output UUID --target /)"
ROOT_OPTIONS="$(findmnt --noheadings --raw --output OPTIONS --target /)"
[[ "$ROOT_TYPE" == 'btrfs' ]] || die "Root filesystem type changed: $ROOT_TYPE."
[[ "$ROOT_UUID_NOW" == "$ROOT_UUID" ]] || die 'Root Btrfs UUID changed between preflight and privileged phase.'
case ",$ROOT_OPTIONS," in
    *,rw,*) ;;
    *) die "Root Btrfs filesystem is not mounted read-write: $ROOT_OPTIONS" ;;
esac
[[ -f /etc/fstab && ! -L /etc/fstab ]] || die '/etc/fstab is missing, not a regular file, or is a symlink.'
FSTAB_LINKS="$(stat -c '%h' /etc/fstab)"
[[ "$FSTAB_LINKS" == '1' ]] || die "/etc/fstab has $FSTAB_LINKS hard links; refusing atomic replacement."
FSTAB_OWNER="$(stat -c '%u:%g' /etc/fstab)"
[[ "$FSTAB_OWNER" == '0:0' ]] || die "/etc/fstab is not owned by root:root (found $FSTAB_OWNER)."
FSTAB_MODE="$(stat -c '%a' /etc/fstab)"
[[ "$FSTAB_MODE" =~ ^[0-7]+$ ]] || die 'Could not determine /etc/fstab permissions.'
(( (8#$FSTAB_MODE & 0022) == 0 )) || die '/etc/fstab is group- or world-writable; refusing to modify it.'
FSTAB_INITIAL_HASH="$(sha256sum /etc/fstab | awk '{print $1}')"
FSTAB_INITIAL_STAT="$(stat -c '%d:%i:%u:%g:%a:%s:%y:%z' /etc/fstab)"
FSTAB_INITIAL_META="$(stat -c '%u:%g:%a' /etc/fstab)"
log "Original /etc/fstab SHA256: $FSTAB_INITIAL_HASH"
log "Original /etc/fstab stat: $FSTAB_INITIAL_STAT"
ZRAM_BEFORE="$(swapon --noheadings --raw --bytes --show=NAME,TYPE,SIZE,PRIO | awk '$1 == "/dev/zram0" {print $1, $2, $3, $4; exit}')"
[[ -n "$ZRAM_BEFORE" ]] || die 'Expected /dev/zram0 is not active. Refusing to proceed without confirming the existing zram baseline.'
log "Root filesystem verified: UUID=$ROOT_UUID, options=$ROOT_OPTIONS"
log "Existing zram baseline: $ZRAM_BEFORE"

# Parse only the two entries owned by this script; all variants or duplicates
# are conflicts and are never automatically rewritten.
fstab_state() {
    local fstab_path="$1"
    awk -v uuid="UUID=$ROOT_UUID" '
        /^[[:space:]]*#/ || NF == 0 { next }
        $2 == "/swap" {
            mount_count++
            if (NF != 6 || $1 != uuid || $3 != "btrfs" || $4 != "noatime,subvol=@swap,nofail" || $5 != "0" || $6 != "0") bad=1
        }
        $1 == "/swap/swapfile" {
            swap_count++
            if (NF != 6 || $2 != "none" || $3 != "swap" || $4 != "defaults,pri=0,nofail" || $5 != "0" || $6 != "0") bad=1
        }
        END {
            if (bad || mount_count > 1 || swap_count > 1) exit 2
            printf "%d %d\n", mount_count, swap_count
        }
    ' "$fstab_path"
}

verify_swapfile_allocation() {
    local path="$1"
    local size blocks allocated
    size="$(stat -c '%s' -- "$path")" || return 1
    blocks="$(stat -c '%b' -- "$path")" || return 1
    [[ "$size" =~ ^[0-9]+$ && "$blocks" =~ ^[0-9]+$ ]] || return 1
    allocated=$((blocks * 512))
    # A swapfile must be preallocated and hole-free. map-swapfile below is
    # the Btrfs-specific authoritative extent/mapping check; this is an
    # independent generic allocation sanity check.
    (( allocated >= size ))
}

CURRENT_OPERATION='inspect existing fstab entries'
FSTAB_STATE="$(fstab_state /etc/fstab)" || die 'Existing /etc/fstab contains conflicting or duplicate /swap entries. No fstab changes made.'
read -r FSTAB_MOUNT_COUNT FSTAB_SWAP_COUNT <<< "$FSTAB_STATE"
log "Existing fstab state: /swap mount entries=$FSTAB_MOUNT_COUNT; swapfile entries=$FSTAB_SWAP_COUNT."

# ---------------------------------------------------------------------------
# Operation 1: temporary top-level Btrfs mount and filesystem preflight
# ---------------------------------------------------------------------------
CURRENT_OPERATION='preflight and inspect Btrfs top-level'
TOP_MOUNT="$(mktemp -d /run/hypr-btrfs-swap-top.XXXXXX)" || die 'Could not create a temporary inspection mountpoint under /run.'
TOP_OPTIONS='rw,noatime,subvolid=5'
log '[1/7] DRY-RUN: validate temporary Btrfs top-level mount command.'
mount --fake --no-mtab --verbose -t btrfs -o "$TOP_OPTIONS" "UUID=$ROOT_UUID" "$TOP_MOUNT"
mountpoint -q "$TOP_MOUNT" && die 'mount --fake unexpectedly created a real mount; stopping.'
log '[1/7] Dry-run passed; performing temporary top-level mount for inspection.'
TOP_MOUNT_ACTIVE=1
mount --no-mtab -t btrfs -o "$TOP_OPTIONS" "UUID=$ROOT_UUID" "$TOP_MOUNT"
mountpoint -q "$TOP_MOUNT" || die 'Temporary Btrfs top-level mount is not visible after mount.'
TOP_UUID="$(findmnt --noheadings --raw --output UUID --mountpoint "$TOP_MOUNT")"
TOP_TYPE="$(findmnt --noheadings --raw --output FSTYPE --mountpoint "$TOP_MOUNT")"
TOP_FSROOT="$(findmnt --noheadings --raw --output FSROOT --mountpoint "$TOP_MOUNT")"
TOP_MOUNT_OPTIONS="$(findmnt --noheadings --raw --output OPTIONS --mountpoint "$TOP_MOUNT")"
[[ "$TOP_UUID" == "$ROOT_UUID" && "$TOP_TYPE" == 'btrfs' ]] || die 'Temporary top-level mount identity verification failed.'
[[ "$TOP_FSROOT" == '/' ]] || die "Temporary inspection mount is not the Btrfs top-level tree (FSROOT='$TOP_FSROOT')."
case ",$TOP_MOUNT_OPTIONS," in
    *,rw,*) ;;
    *) die "Temporary top-level Btrfs mount is not read-write: $TOP_MOUNT_OPTIONS" ;;
esac
log "Verified top-level inspection mount: UUID=$TOP_UUID, FSROOT=$TOP_FSROOT, options=$TOP_MOUNT_OPTIONS."

FS_SHOW="$(btrfs filesystem show --raw "$TOP_MOUNT")" || die 'Could not inspect Btrfs device layout.'
DEVICE_COUNT="$(awk '/Total devices/ {for (i=1; i<NF; i++) if ($i == "devices") {print $(i+1); exit}}' <<< "$FS_SHOW")"
[[ "$DEVICE_COUNT" == '1' ]] || die "Btrfs swapfile requires a single-device filesystem; detected ${DEVICE_COUNT:-unknown} devices."

DATA_DF_OUTPUT="$(btrfs filesystem df --raw "$TOP_MOUNT")" || die 'Could not inspect Btrfs data allocation profiles.'
mapfile -t DATA_PROFILES < <(sed -n 's/^Data, \([^:]*\):.*/\1/p' <<< "$DATA_DF_OUTPUT")
[[ "${#DATA_PROFILES[@]}" -eq 1 && "${DATA_PROFILES[0]}" == 'single' ]] || die "Btrfs swapfile requires exactly one Data profile 'single'; detected: ${DATA_PROFILES[*]:-none}."

AVAILABLE_BEFORE="$(df --block-size=1 --output=avail "$TOP_MOUNT" | awk 'NR == 2 {print $1}')"
[[ "$AVAILABLE_BEFORE" =~ ^[0-9]+$ ]] || die 'Could not obtain Btrfs available-space figure.'
(( AVAILABLE_BEFORE >= REQUIRED_FREE_BYTES )) || die "Only $AVAILABLE_BEFORE bytes are available; require at least $REQUIRED_FREE_BYTES bytes (8 GiB swapfile plus 20 GiB reserve). No swapfile was created."
log "Btrfs prerequisites passed: one device, Data profile single, available bytes=$AVAILABLE_BEFORE."
log 'Btrfs filesystem layout:'
printf '%s\n' "$FS_SHOW"
log 'Btrfs data allocation:'
printf '%s\n' "$DATA_DF_OUTPUT"

# ---------------------------------------------------------------------------
# Operation 2: create or validate top-level @swap subvolume
# ---------------------------------------------------------------------------
CURRENT_OPERATION='create or validate top-level @swap subvolume'
SUBVOL_PATH="$TOP_MOUNT/$SWAP_SUBVOL"
if [[ -L "$SUBVOL_PATH" ]]; then
    die "Top-level path $SWAP_SUBVOL is a symlink; refusing to follow it."
elif [[ -e "$SUBVOL_PATH" ]]; then
    [[ -d "$SUBVOL_PATH" ]] || die "Top-level path $SWAP_SUBVOL exists but is not a directory."
    SUBVOL_INFO="$(btrfs subvolume show "$SUBVOL_PATH" 2>/dev/null)" || die "Existing $SWAP_SUBVOL is not a Btrfs subvolume."
    TOP_LEVEL_ID="$(awk -F: '/^[[:space:]]*Top level ID:/ {gsub(/[[:space:]]/, "", $2); print $2; exit}' <<< "$SUBVOL_INFO")"
    [[ "$TOP_LEVEL_ID" == '5' ]] || die "Existing $SWAP_SUBVOL is not a direct child of Btrfs top-level ID 5 (found '${TOP_LEVEL_ID:-unknown}')."
    SUBVOL_RO="$(btrfs property get -ts "$SUBVOL_PATH" ro 2>/dev/null || true)"
    [[ "$SUBVOL_RO" == 'ro=false' ]] || die "Existing @swap is not confirmed read-write (property: '${SUBVOL_RO:-unavailable}')."
    log "Existing top-level @swap subvolume validated (Top level ID 5, read-write)."
else
    log '[2/7] PRE-CHECK: btrfs subvolume create has no implemented non-mutating --dry-run.'
    log '[2/7] Safety basis: top-level Btrfs mount identity/FSROOT/read-write state were verified; target path must be absent immediately before creation.'
    [[ "$TOP_FSROOT" == '/' ]] || die 'Refusing subvolume creation: inspection mount is not the Btrfs top-level tree.'
    case ",$TOP_MOUNT_OPTIONS," in
        *,rw,*) ;;
        *) die 'Refusing subvolume creation: top-level inspection mount is not read-write.' ;;
    esac
    [[ ! -e "$SUBVOL_PATH" && ! -L "$SUBVOL_PATH" ]] || die 'The @swap target appeared after preflight; refusing to create or alter it.'
    log '[2/7] Pre-check passed. Performing the actual subvolume create; immediate post-checks follow.'
    SUBVOL_CREATION_ATTEMPTED=1
    btrfs subvolume create "$SUBVOL_PATH"
    CREATED_SUBVOL=1
    [[ -d "$SUBVOL_PATH" && ! -L "$SUBVOL_PATH" ]] || die 'Post-check failed: @swap path was not created as a directory.'
    SUBVOL_INFO="$(btrfs subvolume show "$SUBVOL_PATH")" || die 'Post-check failed: @swap is not a valid Btrfs subvolume.'
    TOP_LEVEL_ID="$(awk -F: '/^[[:space:]]*Top level ID:/ {gsub(/[[:space:]]/, "", $2); print $2; exit}' <<< "$SUBVOL_INFO")"
    [[ "$TOP_LEVEL_ID" == '5' ]] || die "Post-check failed: new @swap Top level ID is '${TOP_LEVEL_ID:-unknown}', expected 5."
    SUBVOL_RO="$(btrfs property get -ts "$SUBVOL_PATH" ro 2>/dev/null || true)"
    [[ "$SUBVOL_RO" == 'ro=false' ]] || die "Post-check failed: @swap is not confirmed read-write (property: '${SUBVOL_RO:-unavailable}')."
    log 'Post-check passed: @swap is a new read-write direct child of top-level ID 5.'
fi

SUBVOL_OWNER="$(stat -c '%u:%g' "$SUBVOL_PATH")"
SUBVOL_MODE="$(stat -c '%a' "$SUBVOL_PATH")"
[[ "$SUBVOL_OWNER" == '0:0' ]] || die "@swap must be owned by root:root (found $SUBVOL_OWNER)."
[[ "$SUBVOL_MODE" =~ ^[0-7]+$ ]] || die 'Could not determine @swap permissions.'
(( (8#$SUBVOL_MODE & 0022) == 0 )) || die "@swap is group/world-writable (mode $SUBVOL_MODE); refusing to use it."
log "@swap directory ownership/mode verified: $SUBVOL_OWNER / $SUBVOL_MODE."

# The dedicated swap subvolume may contain only the intended swapfile.
UNKNOWN_SUBVOL_ENTRY="$(find "$SUBVOL_PATH" -mindepth 1 -maxdepth 1 ! -name 'swapfile' -print -quit)"
[[ -z "$UNKNOWN_SUBVOL_ENTRY" ]] || die "@swap contains an unexpected entry: $UNKNOWN_SUBVOL_ENTRY. Refusing to hide or alter it."

# Release the temporary top-level mount before mounting @swap at /swap.
CURRENT_OPERATION='unmount temporary Btrfs top-level inspection mount'
umount -- "$TOP_MOUNT"
TOP_MOUNT_ACTIVE=0
! mountpoint -q "$TOP_MOUNT" || die 'Post-check failed: temporary top-level mount is still mounted.'
rmdir -- "$TOP_MOUNT"
TOP_MOUNT=''
log 'Post-check passed: temporary top-level mount removed.'

# ---------------------------------------------------------------------------
# Operation 3: validate/create the /swap mountpoint, then mount @swap
# ---------------------------------------------------------------------------
CURRENT_OPERATION='validate or create /swap mountpoint'
if [[ -L "$SWAP_MOUNT" ]]; then
    die '/swap is a symlink; refusing to use it.'
elif [[ -e "$SWAP_MOUNT" ]]; then
    [[ -d "$SWAP_MOUNT" ]] || die '/swap exists but is not a directory.'
else
    log '[3/7] PRE-CHECK: /swap does not exist; mkdir has no supported dry-run mode.'
    MOUNTPOINT_CREATION_ATTEMPTED=1
    mkdir -m 0755 -- "$SWAP_MOUNT"
    CREATED_MOUNTPOINT=1
    [[ -d "$SWAP_MOUNT" && ! -L "$SWAP_MOUNT" ]] || die 'Post-check failed: /swap directory was not created safely.'
    log 'Post-check passed: /swap directory created.'
fi

if ! mountpoint -q "$SWAP_MOUNT"; then
    SWAP_DIR_OWNER="$(stat -c '%u:%g' "$SWAP_MOUNT")"
    SWAP_DIR_MODE="$(stat -c '%a' "$SWAP_MOUNT")"
    [[ "$SWAP_DIR_MODE" =~ ^[0-7]+$ ]] || die 'Could not determine /swap directory permissions.'
    [[ "$SWAP_DIR_OWNER" == '0:0' ]] || die "UnMounted /swap directory must be owned by root:root (found $SWAP_DIR_OWNER)."
    (( (8#$SWAP_DIR_MODE & 0022) == 0 )) || die "UnMounted /swap directory is group/world-writable (mode $SWAP_DIR_MODE)."
fi

if mountpoint -q "$SWAP_MOUNT"; then
    MOUNT_UUID="$(findmnt --noheadings --raw --output UUID --mountpoint "$SWAP_MOUNT")"
    MOUNT_FSROOT="$(findmnt --noheadings --raw --output FSROOT --mountpoint "$SWAP_MOUNT")"
    MOUNT_TYPE="$(findmnt --noheadings --raw --output FSTYPE --mountpoint "$SWAP_MOUNT")"
    [[ "$MOUNT_UUID" == "$ROOT_UUID" && "$MOUNT_TYPE" == 'btrfs' ]] || die '/swap is already mounted from an unexpected filesystem.'
    [[ "$MOUNT_FSROOT" == "/$SWAP_SUBVOL" || "$MOUNT_FSROOT" == "$SWAP_SUBVOL" ]] || die '/swap is mounted from a Btrfs subvolume other than @swap.'
    log '/swap is already mounted from the expected @swap subvolume.'
else
    EXISTING_MOUNT_CONTENT="$(find "$SWAP_MOUNT" -mindepth 1 -maxdepth 1 -print -quit)"
    [[ -z "$EXISTING_MOUNT_CONTENT" ]] || die "/swap is not mounted and contains existing data ($EXISTING_MOUNT_CONTENT); refusing to hide it."
    log '[3/7] DRY-RUN: validate the intended Btrfs mount using mount --fake.'
    mount --fake --no-mtab --verbose -t btrfs -o 'noatime,subvol=@swap' "UUID=$ROOT_UUID" "$SWAP_MOUNT"
    ! mountpoint -q "$SWAP_MOUNT" || die 'mount --fake unexpectedly created a real /swap mount; stopping.'
    log '[3/7] Dry-run passed; mounting @swap at /swap.'
    MOUNT_ATTEMPTED=1
    mount --no-mtab -t btrfs -o 'noatime,subvol=@swap' "UUID=$ROOT_UUID" "$SWAP_MOUNT"
    MOUNTED_SWAP_BY_SCRIPT=1
    mountpoint -q "$SWAP_MOUNT" || die 'Post-check failed: /swap is not mounted.'
    MOUNT_UUID="$(findmnt --noheadings --raw --output UUID --mountpoint "$SWAP_MOUNT")"
    MOUNT_FSROOT="$(findmnt --noheadings --raw --output FSROOT --mountpoint "$SWAP_MOUNT")"
    MOUNT_TYPE="$(findmnt --noheadings --raw --output FSTYPE --mountpoint "$SWAP_MOUNT")"
    [[ "$MOUNT_UUID" == "$ROOT_UUID" && "$MOUNT_TYPE" == 'btrfs' ]] || die 'Post-check failed: /swap filesystem identity is incorrect.'
    [[ "$MOUNT_FSROOT" == "/$SWAP_SUBVOL" || "$MOUNT_FSROOT" == "$SWAP_SUBVOL" ]] || die 'Post-check failed: /swap is not mounted from @swap.'
    log 'Post-check passed: /swap is mounted from the expected Btrfs UUID and @swap subvolume.'
fi
MOUNT_OPTIONS="$(findmnt --noheadings --raw --output OPTIONS --mountpoint "$SWAP_MOUNT")"
case ",$MOUNT_OPTIONS," in
    *,rw,*) ;;
    *) die "/swap is not mounted read-write (options: $MOUNT_OPTIONS)." ;;
esac
log "/swap mount options verified read-write: $MOUNT_OPTIONS"

# ---------------------------------------------------------------------------
# Operation 4: create or validate the 8-GiB Btrfs-native swapfile
# ---------------------------------------------------------------------------
CURRENT_OPERATION='create or validate /swap/swapfile'
if [[ -L "$SWAP_FILE" ]]; then
    die "$SWAP_FILE is a symlink; refusing to follow or overwrite it."
elif [[ -e "$SWAP_FILE" ]]; then
    [[ -f "$SWAP_FILE" ]] || die 'Existing swapfile path is not a regular file.'
    FILE_SIZE="$(stat -c '%s' "$SWAP_FILE")"
    [[ "$FILE_SIZE" == "$SWAP_SIZE_BYTES" ]] || die "Existing swapfile has size $FILE_SIZE bytes, expected $SWAP_SIZE_BYTES; refusing to overwrite it."
    FILE_TYPE="$(blkid -p -s TYPE -o value "$SWAP_FILE" 2>/dev/null || true)"
    [[ "$FILE_TYPE" == 'swap' ]] || die 'Existing file does not have a valid swap signature; refusing to reformat it.'
    verify_swapfile_allocation "$SWAP_FILE" || die 'Existing swapfile appears sparse or not fully allocated; refusing to activate it.'
    btrfs inspect-internal map-swapfile "$SWAP_FILE"
    FILE_OWNER="$(stat -c '%u:%g' "$SWAP_FILE")"
    FILE_MODE="$(stat -c '%a' "$SWAP_FILE")"
    [[ "$FILE_OWNER" == '0:0' && "$FILE_MODE" == '600' ]] || die "Existing swapfile permissions/owner are not root:root 0600 (found $FILE_OWNER mode $FILE_MODE); refusing to change it."
    log 'Existing 8-GiB swapfile passed independent Btrfs mapping, signature, size, and permission checks.'
else
    AVAILABLE_BEFORE_FILE="$(df --block-size=1 --output=avail "$SWAP_MOUNT" | awk 'NR == 2 {print $1}')"
    [[ "$AVAILABLE_BEFORE_FILE" =~ ^[0-9]+$ ]] || die 'Could not determine free space before allocating the swapfile.'
    (( AVAILABLE_BEFORE_FILE >= REQUIRED_FREE_BYTES )) || die "Available space fell to $AVAILABLE_BEFORE_FILE bytes; require $REQUIRED_FREE_BYTES bytes before allocating."
    [[ ! -e "$SWAP_FILE" && ! -L "$SWAP_FILE" ]] || die 'Swapfile path appeared after preflight; refusing to overwrite it.'
    log "[4/7] PRE-CHECK: $SWAP_FILE is absent; available bytes=$AVAILABLE_BEFORE_FILE; minimum required=$REQUIRED_FREE_BYTES."
    log '[4/7] btrfs filesystem mkswapfile has no implemented non-mutating dry-run; no speculative --dry-run flag will be used.'
    log '[4/7] PRE-CHECK passed: single-device/single-Data-profile filesystem, exact absent target path, expected mount, and free-space reserve.'
    log '[4/7] mkswapfile creates with O_EXCL, sets NOCOW, fallocates and writes the swap signature. Its exit status alone is not treated as proof of success; independent post-checks are authoritative.'
    SWAPFILE_CREATION_ATTEMPTED=1
    btrfs filesystem mkswapfile --size 8g "$SWAP_FILE"
    [[ -f "$SWAP_FILE" && ! -L "$SWAP_FILE" ]] || die 'Post-check failed: mkswapfile did not create a regular file.'
    SWAPFILE_CREATED=1
    FILE_SIZE="$(stat -c '%s' "$SWAP_FILE")"
    [[ "$FILE_SIZE" == "$SWAP_SIZE_BYTES" ]] || die "Post-check failed: file size is $FILE_SIZE, expected $SWAP_SIZE_BYTES."
    FILE_TYPE="$(blkid -p -s TYPE -o value "$SWAP_FILE" 2>/dev/null || true)"
    [[ "$FILE_TYPE" == 'swap' ]] || die 'Post-check failed: swap signature is missing.'
    verify_swapfile_allocation "$SWAP_FILE" || die 'Post-check failed: swapfile appears sparse or not fully allocated.'
    FILE_OWNER="$(stat -c '%u:%g' "$SWAP_FILE")"
    FILE_MODE="$(stat -c '%a' "$SWAP_FILE")"
    [[ "$FILE_OWNER" == '0:0' && "$FILE_MODE" == '600' ]] || die "Post-check failed: mkswapfile produced owner/mode $FILE_OWNER/$FILE_MODE, expected root:root/0600. No automatic chmod/chown repair was attempted."
    log '[4/7] Post-check: validating Btrfs swapfile mapping (checks extent mapping and Btrfs swapfile constraints).'
    btrfs inspect-internal map-swapfile "$SWAP_FILE"
    AVAILABLE_AFTER_FILE="$(df --block-size=1 --output=avail "$SWAP_MOUNT" | awk 'NR == 2 {print $1}')"
    [[ "$AVAILABLE_AFTER_FILE" =~ ^[0-9]+$ ]] || die 'Post-check failed: could not determine Btrfs free space after swapfile allocation.'
    (( AVAILABLE_AFTER_FILE >= MIN_REMAINING_BYTES )) || die "Post-check failed: only $AVAILABLE_AFTER_FILE bytes remain, below the required $MIN_REMAINING_BYTES-byte safety reserve."
    log "Post-allocation free bytes: $AVAILABLE_AFTER_FILE (required reserve: $MIN_REMAINING_BYTES)."
    log 'Post-check passed: exact 8-GiB swapfile, valid swap signature, root:root 0600, Btrfs mapping accepted, and free-space reserve preserved.'
fi

# ---------------------------------------------------------------------------
# Operation 5: stage, dry-run validate, back up, and atomically update fstab
# ---------------------------------------------------------------------------
CURRENT_OPERATION='stage and validate /etc/fstab update'
FSTAB_STATE="$(fstab_state /etc/fstab)" || die 'fstab acquired conflicting/duplicate swap entries during setup.'
read -r FSTAB_MOUNT_COUNT FSTAB_SWAP_COUNT <<< "$FSTAB_STATE"
if (( FSTAB_MOUNT_COUNT == 0 || FSTAB_SWAP_COUNT == 0 )); then
    [[ -f /etc/fstab && ! -L /etc/fstab ]] || die '/etc/fstab changed type during setup.'
    [[ "$(sha256sum /etc/fstab | awk '{print $1}')" == "$FSTAB_INITIAL_HASH" ]] || die '/etc/fstab changed concurrently during setup; refusing to overwrite newer changes.'

    FSTAB_TMP="$(mktemp --tmpdir=/etc .fstab.hypr-swapfile.XXXXXX)" || die 'Could not create a staged /etc/fstab file in /etc.'
    cp --archive -- /etc/fstab "$FSTAB_TMP"
    STAGED_ORIGINAL_META="$(stat -c '%u:%g:%a' "$FSTAB_TMP")"
    [[ "$STAGED_ORIGINAL_META" == "$FSTAB_INITIAL_META" ]] || die "Staged fstab metadata differs from original (original=$FSTAB_INITIAL_META, staged=$STAGED_ORIGINAL_META)."

    # Append a separator newline only if the original lacked one.
    if [[ -s "$FSTAB_TMP" ]]; then
        LAST_BYTE="$(tail -c 1 "$FSTAB_TMP" | od -An -tu1 | tr -d '[:space:]')"
        [[ "$LAST_BYTE" == '10' ]] || printf '\n' >> "$FSTAB_TMP"
    fi

    if (( FSTAB_MOUNT_COUNT == 0 )); then
        printf 'UUID=%s /swap btrfs noatime,subvol=@swap,nofail 0 0\n' "$ROOT_UUID" >> "$FSTAB_TMP"
    fi
    if (( FSTAB_SWAP_COUNT == 0 )); then
        printf '/swap/swapfile none swap defaults,pri=0,nofail 0 0\n' >> "$FSTAB_TMP"
    fi

    STAGED_STATE="$(fstab_state "$FSTAB_TMP")" || die 'Staged fstab failed exact-entry/duplicate checks.'
    read -r STAGED_MOUNT_COUNT STAGED_SWAP_COUNT <<< "$STAGED_STATE"
    [[ "$STAGED_MOUNT_COUNT" == '1' && "$STAGED_SWAP_COUNT" == '1' ]] || die 'Staged fstab does not contain exactly one expected mount and swap entry.'

    log '[5/7] DRY-RUN: parse and verify staged fstab with findmnt --verify --tab-file.'
    findmnt --verify --verbose --tab-file "$FSTAB_TMP"
    log '[5/7] Dry-run passed. Proposed /etc/fstab diff follows:'
    if diff -u -- /etc/fstab "$FSTAB_TMP"; then
        log 'No fstab differences were produced despite a missing-entry state; stopping.'
        die 'Unexpected empty fstab diff.'
    else
        DIFF_STATUS=$?
        (( DIFF_STATUS == 1 )) || die "diff failed with exit code $DIFF_STATUS."
    fi

    # Create an exact, metadata-preserving backup before committing.
    FSTAB_BACKUP="$(mktemp --tmpdir=/etc fstab.pre-hypr-swapfile.XXXXXX.bak)" || die 'Could not allocate a unique /etc/fstab backup path.'
    cp --archive -- /etc/fstab "$FSTAB_BACKUP"
    cmp -s -- /etc/fstab "$FSTAB_BACKUP" || die 'fstab backup verification failed; original /etc/fstab remains untouched.'
    FSTAB_BACKUP_VALIDATED=1
    FSTAB_BACKUP_HASH="$(sha256sum "$FSTAB_BACKUP" | awk '{print $1}')"
    log "Created and verified fstab backup: $FSTAB_BACKUP (SHA256=$FSTAB_BACKUP_HASH)"

    [[ "$(sha256sum /etc/fstab | awk '{print $1}')" == "$FSTAB_INITIAL_HASH" ]] || die '/etc/fstab content changed immediately before commit; refusing atomic replacement.'
    [[ "$(stat -c '%d:%i:%u:%g:%a:%s:%y:%z' /etc/fstab)" == "$FSTAB_INITIAL_STAT" ]] || die '/etc/fstab identity or metadata changed immediately before commit; refusing atomic replacement.'
    STAGED_HASH="$(sha256sum "$FSTAB_TMP" | awk '{print $1}')"
    sync -f "$FSTAB_TMP"
    log '[5/7] Committing staged fstab atomically with rename in /etc.'
    FSTAB_MODIFIED=1  # Set before rename so even an interrupted/ambiguous commit is reported for recovery.
    mv -fT -- "$FSTAB_TMP" /etc/fstab
    FSTAB_TMP=''
    sync -f /etc/fstab

    [[ "$(sha256sum /etc/fstab | awk '{print $1}')" == "$STAGED_HASH" ]] || die 'Post-check failed: committed /etc/fstab hash does not match staged file.'
    FSTAB_STATE="$(fstab_state /etc/fstab)" || die 'Post-check failed: committed /etc/fstab entries are invalid or duplicated.'
    read -r POST_MOUNT_COUNT POST_SWAP_COUNT <<< "$FSTAB_STATE"
    [[ "$POST_MOUNT_COUNT" == '1' && "$POST_SWAP_COUNT" == '1' ]] || die 'Post-check failed: expected fstab entries are missing.'
    findmnt --verify --verbose --tab-file /etc/fstab
    log 'Post-check passed: /etc/fstab committed atomically, hash verified, parser verification passed.'
else
    log '/etc/fstab already contains both exact expected entries; no edit or backup is necessary.'
fi

# ---------------------------------------------------------------------------
# Operation 6: reload systemd and verify the fstab-generated swap unit
# ---------------------------------------------------------------------------
CURRENT_OPERATION='reload systemd and validate generated swap unit'
log '[6/7] PRE-CHECK: exact fstab entries, /swap mount, and verified Btrfs swapfile are present.'
log '[6/7] systemctl daemon-reload has no non-mutating dry-run; generated mount/swap unit properties will be checked immediately afterward.'
systemctl --no-pager daemon-reload
SWAP_MOUNT_UNIT="$(systemd-escape --path --suffix=mount "$SWAP_MOUNT")"
MOUNT_UNIT_INFO="$(systemctl --no-pager show "$SWAP_MOUNT_UNIT" -p LoadState -p ActiveState -p Where -p What -p FragmentPath)" \
    || die "systemd could not inspect the expected mount unit $SWAP_MOUNT_UNIT."
printf '%s\n' "$MOUNT_UNIT_INFO"
MOUNT_UNIT_LOAD_STATE="$(awk -F= '$1 == "LoadState" {print $2}' <<< "$MOUNT_UNIT_INFO")"
MOUNT_UNIT_ACTIVE_STATE="$(awk -F= '$1 == "ActiveState" {print $2}' <<< "$MOUNT_UNIT_INFO")"
MOUNT_UNIT_WHERE="$(awk -F= '$1 == "Where" {print $2}' <<< "$MOUNT_UNIT_INFO")"
[[ "$MOUNT_UNIT_LOAD_STATE" == 'loaded' ]] || die "systemd mount unit $SWAP_MOUNT_UNIT has LoadState='$MOUNT_UNIT_LOAD_STATE', expected loaded."
[[ "$MOUNT_UNIT_ACTIVE_STATE" == 'active' ]] || die "systemd does not report the already-mounted $SWAP_MOUNT as active ($SWAP_MOUNT_UNIT state='$MOUNT_UNIT_ACTIVE_STATE'); refusing to activate swap with an unmanaged mount."
[[ "$MOUNT_UNIT_WHERE" == "$SWAP_MOUNT" ]] || die "systemd mount unit target is '$MOUNT_UNIT_WHERE', expected $SWAP_MOUNT."
log "Post-check passed: systemd recognizes $SWAP_MOUNT as active mount unit $SWAP_MOUNT_UNIT."

SWAP_UNIT="$(systemd-escape --path --suffix=swap "$SWAP_FILE")"
SWAP_UNIT_INFO="$(systemctl --no-pager show "$SWAP_UNIT" -p LoadState -p ActiveState -p FragmentPath -p What -p Priority -p Options)" \
    || die "systemd could not inspect the expected fstab-generated swap unit $SWAP_UNIT."
printf '%s\n' "$SWAP_UNIT_INFO"
UNIT_LOAD_STATE="$(awk -F= '$1 == "LoadState" {print $2}' <<< "$SWAP_UNIT_INFO")"
UNIT_ACTIVE_STATE="$(awk -F= '$1 == "ActiveState" {print $2}' <<< "$SWAP_UNIT_INFO")"
UNIT_FRAGMENT="$(awk -F= '$1 == "FragmentPath" {print $2}' <<< "$SWAP_UNIT_INFO")"
UNIT_WHAT="$(awk -F= '$1 == "What" {print $2}' <<< "$SWAP_UNIT_INFO")"
UNIT_PRIORITY="$(awk -F= '$1 == "Priority" {print $2}' <<< "$SWAP_UNIT_INFO")"
UNIT_OPTIONS="$(awk -F= '$1 == "Options" {print $2}' <<< "$SWAP_UNIT_INFO")"
[[ "$UNIT_LOAD_STATE" == 'loaded' ]] || die "Generated swap unit $SWAP_UNIT has LoadState='$UNIT_LOAD_STATE', expected loaded."
[[ "$UNIT_WHAT" == "$SWAP_FILE" ]] || die "Generated swap unit points to '$UNIT_WHAT', expected $SWAP_FILE."
case "$UNIT_FRAGMENT" in
    /run/systemd/generator/*|/run/systemd/generator.early/*|/run/systemd/generator.late/*) ;;
    *) die "Swap unit FragmentPath='$UNIT_FRAGMENT' is not an fstab-generated unit. A local unit may override /etc/fstab; refusing to activate it." ;;
esac
if [[ "$UNIT_PRIORITY" != '0' ]]; then
    case ",$UNIT_OPTIONS," in
        *,pri=0,*) ;;
        *) die "Generated swap unit priority is not demonstrably 0 (Priority='${UNIT_PRIORITY:-unset}', Options='${UNIT_OPTIONS:-unset}')." ;;
    esac
fi
log "Post-check passed: $SWAP_UNIT is fstab-generated, What=$UNIT_WHAT, priority=0."

# ---------------------------------------------------------------------------
# Operation 7: activate swapfile through systemd's generated unit
# ---------------------------------------------------------------------------
CURRENT_OPERATION='activate swapfile through systemd-generated swap unit'
FILE_SIZE="$(stat -c '%s' "$SWAP_FILE")"
[[ "$FILE_SIZE" == "$SWAP_SIZE_BYTES" ]] || die 'Swapfile size changed before activation.'
[[ "$(blkid -p -s TYPE -o value "$SWAP_FILE" 2>/dev/null || true)" == 'swap' ]] || die 'Swap signature check failed before activation.'
verify_swapfile_allocation "$SWAP_FILE" || die 'Swapfile is sparse or not fully allocated before activation.'
btrfs inspect-internal map-swapfile "$SWAP_FILE"

ACTIVE_ROW="$(swapon --noheadings --raw --bytes --show=NAME,TYPE,SIZE,PRIO | awk -v f="$SWAP_FILE" '$1 == f {print $1, $2, $3, $4; exit}')"
if [[ -n "$ACTIVE_ROW" ]]; then
    read -r _ ACTIVE_TYPE ACTIVE_SIZE ACTIVE_PRIORITY <<< "$ACTIVE_ROW"
    [[ "$ACTIVE_TYPE" == 'file' && "$ACTIVE_SIZE" == "$SWAP_SIZE_BYTES" && "$ACTIVE_PRIORITY" == '0' ]] || die "Swapfile is already active with unexpected properties: $ACTIVE_ROW. It will not be deactivated or altered."
    log 'Swapfile is already active with correct size and priority 0; no activation command is needed.'
    if [[ "$UNIT_ACTIVE_STATE" != 'active' ]]; then
        log "WARNING: kernel reports the swapfile active, but systemd reports $SWAP_UNIT ActiveState='$UNIT_ACTIVE_STATE'. The running swap was not stopped or altered; inspect systemd unit ownership manually."
    fi
else
    [[ "$UNIT_ACTIVE_STATE" != 'active' ]] || die "systemd reports $SWAP_UNIT active but swapon does not list $SWAP_FILE; refusing to restart an inconsistent swap unit."
    log '[7/7] PRE-CHECK passed. systemctl start has no safe dry-run; activation will be followed by unit-state and kernel swap-table checks.'
    SWAPON_ATTEMPTED=1
    systemctl --no-pager start "$SWAP_UNIT"
    UNIT_ACTIVE_STATE="$(systemctl --no-pager show "$SWAP_UNIT" -p ActiveState --value)"
    [[ "$UNIT_ACTIVE_STATE" == 'active' ]] || die "Post-check failed: systemd swap unit state is '$UNIT_ACTIVE_STATE', expected active."
    ACTIVE_ROW="$(swapon --noheadings --raw --bytes --show=NAME,TYPE,SIZE,PRIO | awk -v f="$SWAP_FILE" '$1 == f {print $1, $2, $3, $4; exit}')"
    [[ -n "$ACTIVE_ROW" ]] || die 'Post-check failed: swapfile is not listed as active after systemd start.'
    read -r _ ACTIVE_TYPE ACTIVE_SIZE ACTIVE_PRIORITY <<< "$ACTIVE_ROW"
    [[ "$ACTIVE_TYPE" == 'file' && "$ACTIVE_SIZE" == "$SWAP_SIZE_BYTES" && "$ACTIVE_PRIORITY" == '0' ]] || die "Post-check failed: active swap properties are incorrect: $ACTIVE_ROW."
    SWAPON_ACTIVATED_BY_SCRIPT=1
    log 'Post-check passed: systemd swap unit active and swapfile active at exact size and priority 0.'
fi

# ---------------------------------------------------------------------------
# Final end-to-end verification
# ---------------------------------------------------------------------------
CURRENT_OPERATION='final end-to-end verification'
log '========== FINAL VERIFICATION =========='

FINAL_FSTAB_STATE="$(fstab_state /etc/fstab)" || die 'Final check: /etc/fstab is conflicting or duplicated.'
read -r FINAL_MOUNT_COUNT FINAL_SWAP_COUNT <<< "$FINAL_FSTAB_STATE"
[[ "$FINAL_MOUNT_COUNT" == '1' && "$FINAL_SWAP_COUNT" == '1' ]] || die 'Final check: expected fstab entries are not present exactly once.'

mountpoint -q "$SWAP_MOUNT" || die 'Final check: /swap is not a mountpoint.'
FINAL_UUID="$(findmnt --noheadings --raw --output UUID --mountpoint "$SWAP_MOUNT")"
FINAL_FSROOT="$(findmnt --noheadings --raw --output FSROOT --mountpoint "$SWAP_MOUNT")"
FINAL_TYPE="$(findmnt --noheadings --raw --output FSTYPE --mountpoint "$SWAP_MOUNT")"
[[ "$FINAL_UUID" == "$ROOT_UUID" && "$FINAL_TYPE" == 'btrfs' ]] || die 'Final check: /swap filesystem UUID/type mismatch.'
[[ "$FINAL_FSROOT" == "/$SWAP_SUBVOL" || "$FINAL_FSROOT" == "$SWAP_SUBVOL" ]] || die 'Final check: /swap is not mounted from @swap.'

FINAL_SUBVOL_INFO="$(btrfs subvolume show "$SWAP_MOUNT")" || die 'Final check: cannot inspect @swap subvolume.'
FINAL_TOP_LEVEL_ID="$(awk -F: '/^[[:space:]]*Top level ID:/ {gsub(/[[:space:]]/, "", $2); print $2; exit}' <<< "$FINAL_SUBVOL_INFO")"
[[ "$FINAL_TOP_LEVEL_ID" == '5' ]] || die "Final check: @swap is not a direct child of top-level ID 5 (found '${FINAL_TOP_LEVEL_ID:-unknown}')."

[[ -f "$SWAP_FILE" && ! -L "$SWAP_FILE" ]] || die 'Final check: swapfile is missing or is not a regular file.'
[[ "$(stat -c '%s' "$SWAP_FILE")" == "$SWAP_SIZE_BYTES" ]] || die 'Final check: swapfile size mismatch.'
[[ "$(stat -c '%u:%g:%a' "$SWAP_FILE")" == '0:0:600' ]] || die 'Final check: swapfile ownership/permissions are not root:root 0600.'
[[ "$(blkid -p -s TYPE -o value "$SWAP_FILE" 2>/dev/null || true)" == 'swap' ]] || die 'Final check: swap signature is invalid.'
verify_swapfile_allocation "$SWAP_FILE" || die 'Final check: swapfile appears sparse or not fully allocated.'
btrfs inspect-internal map-swapfile "$SWAP_FILE"

FINAL_SWAP_ROW="$(swapon --noheadings --raw --bytes --show=NAME,TYPE,SIZE,PRIO | awk -v f="$SWAP_FILE" '$1 == f {print $1, $2, $3, $4; exit}')"
[[ -n "$FINAL_SWAP_ROW" ]] || die 'Final check: swapfile is not active.'
read -r _ FINAL_SWAP_TYPE FINAL_SWAP_SIZE FINAL_SWAP_PRIORITY <<< "$FINAL_SWAP_ROW"
[[ "$FINAL_SWAP_TYPE" == 'file' && "$FINAL_SWAP_SIZE" == "$SWAP_SIZE_BYTES" && "$FINAL_SWAP_PRIORITY" == '0' ]] || die "Final check: active swap properties mismatch: $FINAL_SWAP_ROW."
FINAL_MOUNT_UNIT_STATE="$(systemctl --no-pager show "$SWAP_MOUNT_UNIT" -p ActiveState --value)"
[[ "$FINAL_MOUNT_UNIT_STATE" == 'active' ]] || die "Final check: systemd mount unit $SWAP_MOUNT_UNIT state is '$FINAL_MOUNT_UNIT_STATE', expected active."
FINAL_UNIT_STATE="$(systemctl --no-pager show "$SWAP_UNIT" -p ActiveState --value)"
if (( SWAPON_ACTIVATED_BY_SCRIPT )); then
    [[ "$FINAL_UNIT_STATE" == 'active' ]] || die "Final check: systemd swap unit state is '$FINAL_UNIT_STATE', expected active."
fi

ZRAM_AFTER="$(swapon --noheadings --raw --bytes --show=NAME,TYPE,SIZE,PRIO | awk '$1 == "/dev/zram0" {print $1, $2, $3, $4; exit}')"
[[ "$ZRAM_AFTER" == "$ZRAM_BEFORE" ]] || die "Final check: zram changed unexpectedly. Before='$ZRAM_BEFORE'; after='$ZRAM_AFTER'."
FINAL_AVAILABLE="$(df --block-size=1 --output=avail /swap | awk 'NR == 2 {print $1}')"
[[ "$FINAL_AVAILABLE" =~ ^[0-9]+$ ]] || die 'Final check: could not read available space on /swap.'
(( FINAL_AVAILABLE >= MIN_REMAINING_BYTES )) || die "Final check: Btrfs free space $FINAL_AVAILABLE is below the required $MIN_REMAINING_BYTES-byte safety reserve."
log "Final Btrfs available bytes: $FINAL_AVAILABLE (minimum reserve enforced)."

findmnt --verify --verbose --tab-file /etc/fstab
log "Final /swap mount: UUID=$FINAL_UUID, FSROOT=$FINAL_FSROOT, FSTYPE=$FINAL_TYPE"
log "Final swap row: $FINAL_SWAP_ROW"
log "Final systemd mount unit state: $FINAL_MOUNT_UNIT_STATE ($SWAP_MOUNT_UNIT)"
log "Final systemd swap unit state: $FINAL_UNIT_STATE ($SWAP_UNIT)"
log "Existing zram unchanged: $ZRAM_AFTER"
log 'SUCCESS: @swap subvolume, /swap mount, 8-GiB Btrfs swapfile, fstab persistence, and priority 0 all verified.'
log 'No hibernation/resume/kernel-command-line/initramfs settings were created or modified.'
log 'IMPORTANT: Do not snapshot @swap while this swapfile is active. Btrfs balance/scrub skip affected block groups; those groups may also contain unrelated files, so the impact can exceed the swapfile extents. Btrfs docs particularly discourage swapfiles on the root filesystem.'
ROOT_SCRIPT
then
    log 'Privileged transaction reported success.'
else
    ROOT_STATUS=$?
    log "Privileged transaction failed or was cancelled (exit status $ROOT_STATUS)."
    log 'Inspect the transaction report above and follow only the rollback/recovery steps matching operations actually completed.'
    exit "$ROOT_STATUS"
fi

log 'User-side completion. The active zram device was not resized or disabled.'
log "Keep this recovery report: $LOG_FILE"
