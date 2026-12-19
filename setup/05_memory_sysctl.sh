#!/usr/bin/env bash
# 05_memory_sysctl.sh
# Install persistent memory/reclaim settings for CachyOS + Hyprland.
#
# install (default): install files for NEXT BOOT; never change live sysctls.
# --dry-run       : perform preflight only; no privileged/system changes.
# --status        : inspect managed files and the root-owned transaction record.
# --rollback      : remove only files this script originally created; restore
#                   captured runtime values only if they still equal the
#                   values managed by this script.

set -Eeuo pipefail
umask 077

readonly SCRIPT_NAME='05_memory_sysctl.sh'
readonly SYSCTL_DIR='/etc/sysctl.d'
readonly SYSCTL_NAME='zz-cachyos-hypr-memory.conf'
readonly SYSCTL_FILE="$SYSCTL_DIR/$SYSCTL_NAME"
readonly UDEV_DIR='/etc/udev/rules.d'
readonly UDEV_NAME='zz-cachyos-hypr-zram-swappiness.rules'
readonly UDEV_FILE="$UDEV_DIR/$UDEV_NAME"
readonly VENDOR_UDEV_RULE='/usr/lib/udev/rules.d/30-zram.rules'
readonly ZRAM_CONFIG='/etc/systemd/zram-generator.conf.d/99-cachyos-desktop-zram.conf'
readonly MANIFEST_DIR='/var/lib/cachyos-hypr-setup'
readonly MANIFEST_FILE="$MANIFEST_DIR/05-memory-sysctl.manifest"

readonly EXPECTED_SYSCTL='# CachyOS + Hyprland memory tuning adapted from Omarchy 4.6.
# Applied by systemd-sysctl at boot. The later zram udev rule reapplies
# vm.swappiness=1 after CachyOS 30-zram.rules sets it to 150.
# CachyOS already sets vm.vfs_cache_pressure=50; keep that value unchanged.
vm.swappiness=1
vm.page-cluster=0
vm.watermark_boost_factor=0
vm.watermark_scale_factor=125
vm.dirty_background_bytes=67108864
vm.dirty_bytes=268435456
vm.dirty_writeback_centisecs=1500'
readonly EXPECTED_UDEV='# Apply after CachyOS 30-zram.rules; only override its swappiness.
ACTION=="change", KERNEL=="zram0", ATTR{initstate}=="1", SYSCTL{vm.swappiness}="1"'

readonly -a MANAGED_KEYS=(
    vm.swappiness vm.page-cluster vm.watermark_boost_factor
    vm.watermark_scale_factor vm.dirty_background_bytes vm.dirty_bytes
    vm.dirty_writeback_centisecs
)
readonly -a TARGET_VALUES=(1 0 0 125 67108864 268435456 1500)

MODE=${1:-install}
[[ $# -le 1 ]] || { printf 'Usage: %s [--dry-run|--status|--rollback]\n' "$SCRIPT_NAME" >&2; exit 2; }
case "$MODE" in
    install|--dry-run|--status|--rollback) ;;
    *) printf 'Unknown option: %s\nUsage: %s [--dry-run|--status|--rollback]\n' "$MODE" "$SCRIPT_NAME" >&2; exit 2 ;;
esac

if [[ ${EUID:-$(id -u)} -eq 0 ]]; then
    printf 'ERROR: Run this script as your regular user, not as root.\n' >&2
    exit 1
fi
[[ -n ${HOME:-} && -d $HOME ]] || { echo 'ERROR: HOME is unavailable.' >&2; exit 1; }

readonly STATE_DIR="$HOME/.local/state/hypr-setup"
mkdir -p -- "$STATE_DIR"
chmod 700 -- "$STATE_DIR"
readonly LOG_FILE="$STATE_DIR/05_memory_sysctl.log"
readonly LOCK_FILE="$STATE_DIR/05_memory_sysctl.lock"
ROOT_HELPER=''
ROOT_OUTPUT=''
readonly DESKTOP_DIR="$(command -v xdg-user-dir >/dev/null 2>&1 && xdg-user-dir DESKTOP 2>/dev/null || true)"
readonly REPORT_DIR="${DESKTOP_DIR:-$HOME/Desktop}"

STAGE_DIR=''
SYSCTL_STAGE=''
UDEV_STAGE=''
RUNTIME_STAGE=''
ROOT_TRANSACTION_POSSIBLE=0
ROOT_HELPER_SUCCEEDED=0
ROLLBACK_SUCCEEDED=0
RUNTIME_BEFORE=''
RUNTIME_AFTER=''
LIVE_ZRAM_IDENTITY_BEFORE=''
LIVE_ZRAM_IDENTITY_AFTER=''
SYSCTL_SHA256=''
UDEV_SHA256=''

exec > >(tee -a "$LOG_FILE") 2>&1
log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
die() { log "ERROR: $*"; exit 1; }

write_recovery_report() {
    local status=${1:-1} report report_dir
    report_dir=$REPORT_DIR
    mkdir -p -- "$report_dir" 2>/dev/null || report_dir="$HOME"
    report="$report_dir/05_memory_sysctl-recovery-$(date '+%Y%m%d-%H%M%S').md"
    {
        printf '# Memory sysctl tuning — recovery report\n\n'
        printf -- '- Script: `%s`\n- Mode: `%s`\n- Exit status: `%s`\n- Date: `%s`\n' "$SCRIPT_NAME" "$MODE" "$status" "$(date --iso-8601=seconds)"
        printf -- '- Log: `%s`\n- Root-owned transaction manifest (format 2): `%s`\n\n' "$LOG_FILE" "$MANIFEST_FILE"
        printf '## Managed files\n\n- `%s`\n- `%s`\n' "$SYSCTL_FILE" "$UDEV_FILE"
        printf '\n## Intended sysctl configuration\n\n```ini\n%s\n```\n\n## Intended udev rule\n\n```udev\n%s\n```\n' "$EXPECTED_SYSCTL" "$EXPECTED_UDEV"
        printf '\n## Transaction status\n\n- Root transaction may have completed: `%s`\n- Root helper succeeded: `%s`\n- Automatic rollback succeeded: `%s`\n- Sysctl SHA-256: `%s`\n- Udev SHA-256: `%s`\n' \
            "$ROOT_TRANSACTION_POSSIBLE" "$ROOT_HELPER_SUCCEEDED" "$ROLLBACK_SUCCEEDED" \
            "${SYSCTL_SHA256:-not calculated}" "${UDEV_SHA256:-not calculated}"
        printf '\n## Runtime snapshots\n\n### Before\n\n```text\n%s\n```\n\n### After\n\n```text\n%s\n```\n\n- Active zram identity before: `%s`\n- Active zram identity after: `%s`\n' \
            "${RUNTIME_BEFORE:-not captured}" "${RUNTIME_AFTER:-not captured}" \
            "${LIVE_ZRAM_IDENTITY_BEFORE:-not captured}" "${LIVE_ZRAM_IDENTITY_AFTER:-not captured}"
        if [[ -n ${ROOT_OUTPUT:-} ]]; then printf '\n## Privileged helper output\n\n```text\n%s\n```\n' "$ROOT_OUTPUT"; fi
        printf '\n## Recovery\n\n'
        printf -- '1. Inspect `%s`.\n' "$LOG_FILE"
        printf -- '2. To undo only files recorded as created by this script, run `bash %s --rollback`.\n' "${BASH_SOURCE[0]}"
        printf -- '3. Rollback uses the root-owned manifest `%s` and verifies file hashes before deleting anything.\n' "$MANIFEST_FILE"
        printf '4. If the manifest is in PREPARED state after a power loss or forced termination, run `--rollback` first; do not delete partial files manually.\n'
        printf '\n## Scope and limitations\n\nInstallation does not change live sysctls, run `sysctl --system`, trigger udev events, or modify the active zram device. Explicit rollback restores a saved runtime sysctl value only when the current value still equals the value managed by this script; values changed independently are left alone.\n'
    } > "$report"
    chmod 600 -- "$report" 2>/dev/null || true
    log "Recovery report written: $report"
}

cleanup_temp() {
    if [[ -n ${STAGE_DIR:-} && -d $STAGE_DIR ]]; then rm -rf -- "$STAGE_DIR" || true; fi
}

run_root_rollback() {
    [[ -f ${ROOT_HELPER:-} && ! -L ${ROOT_HELPER:-} ]] || { log 'WARNING: rollback helper is unavailable.'; return 1; }
    log 'Attempting rollback of only files recorded as created by this script.'
    if pkexec /usr/bin/bash "$ROOT_HELPER" rollback "$STAGE_DIR" "$SYSCTL_STAGE" "$UDEV_STAGE" "$RUNTIME_STAGE" "$SYSCTL_FILE" "$UDEV_FILE" "$MANIFEST_DIR" "$MANIFEST_FILE" "$(id -u)"; then
        log 'Privileged rollback completed.'
        ROLLBACK_SUCCEEDED=1
        return 0
    fi
    log 'WARNING: privileged rollback failed or was cancelled.'
    return 1
}

on_exit() {
    local status=$?
    trap - EXIT
    trap '' HUP INT TERM
    if (( status != 0 )); then
        if [[ $MODE == install ]] && (( ROOT_TRANSACTION_POSSIBLE == 1 )); then run_root_rollback || true; fi
        write_recovery_report "$status" || true
    fi
    cleanup_temp
    exit "$status"
}
trap on_exit EXIT
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM

log "Starting $SCRIPT_NAME (mode=$MODE)"
log "Sysctl target: $SYSCTL_FILE"
log "Udev target: $UDEV_FILE"
log "Root manifest: $MANIFEST_FILE"

for cmd in pkexec udevadm systemd-analyze sysctl awk grep cmp stat sha256sum mktemp install ln rm mkdir chmod flock find tee date tr cat cp readlink mv rmdir sync xdg-user-dir; do
    command -v "$cmd" >/dev/null 2>&1 || [[ $cmd == xdg-user-dir ]] || die "Required command not found: $cmd"
done
[[ -d $SYSCTL_DIR && -d $UDEV_DIR ]] || die 'Expected /etc sysctl.d or udev rules directory is missing.'
[[ -x /usr/bin/bash && -x /usr/bin/pkexec ]] || die 'Required absolute-path executables are unavailable.'

exec 9>"$LOCK_FILE"
flock -n 9 || die 'Another instance of this script is already running.'

SYSCTL_SHA256=$(printf '%s\n' "$EXPECTED_SYSCTL" | sha256sum | awk '{print $1}')
UDEV_SHA256=$(printf '%s\n' "$EXPECTED_UDEV" | sha256sum | awk '{print $1}')

runtime_snapshot() {
    local key value
    for key in "${MANAGED_KEYS[@]}"; do
        value=$(sysctl -n "$key") || return 1
        [[ $value =~ ^[0-9]+$ ]] || return 1
        printf '%s=%s\n' "$key" "$value"
    done
}

get_live_zram_identity() {
    local algorithm disksize priority
    [[ -b /dev/zram0 && -r /sys/block/zram0/comp_algorithm && -r /sys/block/zram0/disksize ]] || return 1
    grep -qE '^/dev/zram0[[:space:]]' /proc/swaps || return 1
    algorithm=$(awk '{for(i=1;i<=NF;i++) if($i ~ /^\[.*\]$/){v=$i;sub(/^\[/,"",v);sub(/\]$/,"",v);print v;exit}}' /sys/block/zram0/comp_algorithm)
    disksize=$(cat /sys/block/zram0/disksize)
    priority=$(awk '$1=="/dev/zram0" {print $5;exit}' /proc/swaps)
    [[ -n $algorithm && $disksize =~ ^[0-9]+$ && $priority =~ ^-?[0-9]+$ ]] || return 1
    printf '/dev/zram0|algorithm=%s|disksize_bytes=%s|swap_priority=%s' "$algorithm" "$disksize" "$priority"
}

validate_preconditions() {
    local file dir base
    local sysctl_re='^[[:space:]]*(-?)(vm[./](swappiness|page-cluster|watermark_boost_factor|watermark_scale_factor|dirty_background_bytes|dirty_bytes|dirty_writeback_centisecs))[[:space:]]*='

    [[ -f $ZRAM_CONFIG && ! -L $ZRAM_CONFIG ]] || die 'Step 04 zram-generator configuration is not installed; refusing to tune sysctls for an unconfigured zram setup.'
    grep -Fq 'compression-algorithm = lzo-rle' "$ZRAM_CONFIG" || die 'Step 04 config does not specify lzo-rle.'
    grep -Fq 'zram-size = min(ram / 2, 8192)' "$ZRAM_CONFIG" || die 'Step 04 config does not specify the expected zram cap.'

    [[ -f $VENDOR_UDEV_RULE && ! -L $VENDOR_UDEV_RULE ]] || die "Expected CachyOS vendor rule not found: $VENDOR_UDEV_RULE"
    grep -Fq 'KERNEL=="zram0"' "$VENDOR_UDEV_RULE" || die 'CachyOS zram rule no longer matches zram0; inspect vendor changes.'
    grep -Fq 'ATTR{initstate}=="1"' "$VENDOR_UDEV_RULE" || die 'CachyOS zram rule no longer checks initstate; inspect vendor changes.'
    grep -Fq 'SYSCTL{vm.swappiness}="150"' "$VENDOR_UDEV_RULE" || die 'CachyOS vendor rule no longer sets swappiness=150; inspect vendor changes.'
    grep -Fq '/sys/module/zswap/parameters/enabled' "$VENDOR_UDEV_RULE" || die 'CachyOS vendor rule no longer disables zswap; inspect vendor changes.'

    for dir in /etc/sysctl.d /run/sysctl.d /usr/local/lib/sysctl.d /usr/lib/sysctl.d /lib/sysctl.d; do
        [[ -d $dir ]] || continue
        for file in "$dir"/*.conf; do
            [[ -f $file ]] || continue
            base=${file##*/}
            if [[ $base > "$SYSCTL_NAME" ]] && grep -Eq "$sysctl_re" "$file"; then
                die "A later sysctl drop-in may override managed values: $file"
            fi
        done
    done
    if [[ -f /etc/sysctl.conf ]] && grep -Eq "$sysctl_re" /etc/sysctl.conf; then
        die '/etc/sysctl.conf contains a managed key; inspect ordering before continuing.'
    fi

    while IFS= read -r -d '' file; do
        base=${file##*/}
        if [[ $base > "$UDEV_NAME" ]] && grep -Eq 'KERNEL=="zram[^" ]*"' "$file" && grep -Fq 'SYSCTL{vm.swappiness}' "$file"; then
            die "A later udev rule may override swappiness: $file"
        fi
    done < <(find /etc/udev/rules.d /run/udev/rules.d /usr/local/lib/udev/rules.d /usr/lib/udev/rules.d -maxdepth 1 \( -type f -o -type l \) -name '*.rules' -print0 2>/dev/null)

    for dir in /run/sysctl.d /usr/local/lib/sysctl.d /usr/lib/sysctl.d /lib/sysctl.d; do
        [[ ! -e $dir/$SYSCTL_NAME && ! -L $dir/$SYSCTL_NAME ]] || die "Sysctl filename collision: $dir/$SYSCTL_NAME"
    done
    for dir in /run/udev/rules.d /usr/local/lib/udev/rules.d /usr/lib/udev/rules.d; do
        [[ ! -e $dir/$UDEV_NAME && ! -L $dir/$UDEV_NAME ]] || die "Udev filename collision: $dir/$UDEV_NAME"
    done
}

make_staging_files() {
    STAGE_DIR=$(mktemp -d "$STATE_DIR/05-memory-sysctl-stage.XXXXXX") || die 'Could not create private staging directory.'
    chmod 700 -- "$STAGE_DIR"
    ROOT_HELPER="$STAGE_DIR/root-helper.sh"
    SYSCTL_STAGE="$STAGE_DIR/$SYSCTL_NAME"
    UDEV_STAGE="$STAGE_DIR/$UDEV_NAME"
    RUNTIME_STAGE="$STAGE_DIR/runtime-before.txt"
    printf '%s\n' "$EXPECTED_SYSCTL" > "$SYSCTL_STAGE"
    printf '%s\n' "$EXPECTED_UDEV" > "$UDEV_STAGE"
    printf '%s\n' "${RUNTIME_BEFORE:-}" > "$RUNTIME_STAGE"
    chmod 600 -- "$SYSCTL_STAGE" "$UDEV_STAGE" "$RUNTIME_STAGE"

    awk -F= '
        /^[[:space:]]*#/ || /^[[:space:]]*$/ {next}
        NF != 2 {bad=1; next}
        {key=$1; val=$2; gsub(/[[:space:]]/,"",key); gsub(/[[:space:]]/,"",val); if(key !~ /^vm\./ || val !~ /^[0-9]+$/) bad=1; seen[key]=val}
        END {if(bad || length(seen)!=7 || seen["vm.swappiness"]!=1 || seen["vm.page-cluster"]!=0 || seen["vm.watermark_boost_factor"]!=0 || seen["vm.watermark_scale_factor"]!=125 || seen["vm.dirty_background_bytes"]!=67108864 || seen["vm.dirty_bytes"]!=268435456 || seen["vm.dirty_writeback_centisecs"]!=1500) exit 1}
    ' "$SYSCTL_STAGE" || die 'Staged sysctl content failed static validation.'
    udevadm verify "$UDEV_STAGE" || die 'udevadm verify rejected the staged udev rule.'
}

write_root_helper() {
    [[ ! -e $ROOT_HELPER && ! -L $ROOT_HELPER ]] || die 'Unexpected root-helper path collision in private staging directory.'
    cat > "$ROOT_HELPER" <<'ROOT_HELPER_EOF'
#!/usr/bin/env bash
set -Eeuo pipefail
umask 077
[[ $EUID -eq 0 ]] || { echo 'Root helper must run as root.' >&2; exit 1; }
trap 'exit 129' HUP
trap 'exit 130' INT
trap 'exit 143' TERM
mode=${1:?mode required}; shift
stage_dir=${1:?}; sysctl_stage=${2:?}; udev_stage=${3:?}; runtime_stage=${4:?}
sysctl_target=${5:?}; udev_target=${6:?}; manifest_dir=${7:?}; manifest_file=${8:?}; invoker_uid=${9:?}
readonly -a KEYS=(vm.swappiness vm.page-cluster vm.watermark_boost_factor vm.watermark_scale_factor vm.dirty_background_bytes vm.dirty_bytes vm.dirty_writeback_centisecs)
readonly -a TARGETS=(1 0 0 125 67108864 268435456 1500)

[[ -d /run/lock && ! -L /run/lock ]] || { echo '/run/lock is unavailable.' >&2; exit 1; }
[[ -x /usr/bin/sync ]] || { echo '/usr/bin/sync is unavailable.' >&2; exit 1; }
exec 8>/run/lock/05-memory-sysctl-transaction.lock
/usr/bin/flock -n 8 || { echo 'Another 05_memory_sysctl privileged transaction is running.' >&2; exit 1; }

sha() { /usr/bin/sha256sum -- "$1" | /usr/bin/awk '{print $1}'; }
same_file() { [[ -f $1 && ! -L $1 ]] && /usr/bin/cmp -s -- "$2" "$1"; }
file_hash_is() { [[ -f $1 && ! -L $1 ]] && [[ $(sha "$1") == "$2" ]]; }
managed_file_exact() { same_file "$1" "$2" && [[ $(/usr/bin/stat -c '%U:%G:%a' "$1") == root:root:644 ]]; }

[[ $sysctl_target == /etc/sysctl.d/zz-cachyos-hypr-memory.conf ]] || { echo 'Unexpected sysctl target.' >&2; exit 1; }
[[ $udev_target == /etc/udev/rules.d/zz-cachyos-hypr-zram-swappiness.rules ]] || { echo 'Unexpected udev target.' >&2; exit 1; }
[[ $manifest_dir == /var/lib/cachyos-hypr-setup && $manifest_file == "$manifest_dir/05-memory-sysctl.manifest" ]] || { echo 'Unexpected manifest path.' >&2; exit 1; }
[[ $stage_dir == /* && -d $stage_dir && ! -L $stage_dir ]] || { echo 'Invalid staging directory.' >&2; exit 1; }
[[ $(/usr/bin/stat -c '%u:%a' "$stage_dir") == "$invoker_uid:700" ]] || { echo 'Staging directory owner/mode mismatch.' >&2; exit 1; }
for f in "$sysctl_stage" "$udev_stage" "$runtime_stage"; do
    [[ -f $f && ! -L $f && $(/usr/bin/stat -c '%u' "$f") == "$invoker_uid" ]] || { echo "Invalid staged file: $f" >&2; exit 1; }
done
readonly SYSCTL_HASH="$(sha "$sysctl_stage")"
readonly UDEV_HASH="$(sha "$udev_stage")"

# Re-validate staged content inside the privileged helper. The outer process
# is not trusted to be the only validator, and staged files live in a user-owned
# directory. Fixed digests prevent a modified staging file from being installed
# after the user has approved the Polkit request.
readonly EXPECTED_SYSCTL_SHA256='0f6324262f4d3fd770e1630802d56ecf5f4b55cf788b3998665e269631d0c24a'
readonly EXPECTED_UDEV_SHA256='762470a8fc3dbf75580a18ade484f051cd7afbb553cefd4a1b323d82a079ce8b'
[[ $SYSCTL_HASH == "$EXPECTED_SYSCTL_SHA256" ]] || { echo 'Staged sysctl file is not the reviewed configuration.' >&2; exit 1; }
[[ $UDEV_HASH == "$EXPECTED_UDEV_SHA256" ]] || { echo 'Staged udev rule is not the reviewed configuration.' >&2; exit 1; }
/usr/bin/udevadm verify "$udev_stage" || { echo 'Privileged helper rejected staged udev rule syntax.' >&2; exit 1; }

MAN_SYSCTL_CREATED=0
MAN_UDEV_CREATED=0
MAN_STATE=''
MAN_SYSCTL_HASH=''
MAN_UDEV_HASH=''
MANIFEST_VALIDATED_HASH=''
declare -A MAN_BEFORE=()
declare -A MAN_TARGET=()
validate_manifest() {
    [[ -f $manifest_file && ! -L $manifest_file ]] || { echo 'Transaction manifest is missing or unsafe.' >&2; return 1; }
    [[ $(/usr/bin/stat -c '%U:%G:%a' "$manifest_file") == 'root:root:644' ]] || { echo 'Transaction manifest ownership/mode mismatch.' >&2; return 1; }
    local key value
    declare -A seen=()
    while IFS='=' read -r key value; do
        [[ -n $key && -n $value && -z ${seen[$key]+present} ]] || { echo 'Malformed or duplicate manifest entry.' >&2; return 1; }
        case "$key" in
            FORMAT) [[ $value == 2 ]] || { echo 'Unsupported manifest format.' >&2; return 1; } ;;
            STATE) [[ $value == PREPARED || $value == COMMITTED ]] || { echo 'Invalid manifest transaction state.' >&2; return 1; } ;;
            SYSCTL_CREATED|UDEV_CREATED) [[ $value =~ ^[01]$ ]] || { echo "Invalid manifest flag: $key" >&2; return 1; } ;;
            SYSCTL_SHA256|UDEV_SHA256) [[ $value =~ ^[0-9a-f]{64}$ ]] || { echo "Invalid recorded hash: $key" >&2; return 1; } ;;
            BEFORE_vm.swappiness|BEFORE_vm.page-cluster|BEFORE_vm.watermark_boost_factor|BEFORE_vm.watermark_scale_factor|BEFORE_vm.dirty_background_bytes|BEFORE_vm.dirty_bytes|BEFORE_vm.dirty_writeback_centisecs|TARGET_vm.swappiness|TARGET_vm.page-cluster|TARGET_vm.watermark_boost_factor|TARGET_vm.watermark_scale_factor|TARGET_vm.dirty_background_bytes|TARGET_vm.dirty_bytes|TARGET_vm.dirty_writeback_centisecs)
                [[ $value =~ ^[0-9]+$ ]] || { echo "Invalid recorded sysctl value: $key" >&2; return 1; } ;;
            *) echo "Unknown manifest entry: $key" >&2; return 1 ;;
        esac
        seen[$key]=$value
    done < "$manifest_file"
    [[ ${#seen[@]} -eq 20 ]] || { echo 'Manifest has missing or extra entries.' >&2; return 1; }
    [[ ${seen[FORMAT]:-} == 2 && ${seen[STATE]:-} && ${seen[SYSCTL_CREATED]:-} && ${seen[UDEV_CREATED]:-} ]] || { echo 'Manifest is incomplete.' >&2; return 1; }
    MAN_STATE=${seen[STATE]}
    MAN_SYSCTL_CREATED=${seen[SYSCTL_CREATED]}
    MAN_UDEV_CREATED=${seen[UDEV_CREATED]}
    MAN_SYSCTL_HASH=${seen[SYSCTL_SHA256]}
    MAN_UDEV_HASH=${seen[UDEV_SHA256]}
    if [[ $mode == install ]]; then
        [[ $MAN_SYSCTL_HASH == "$SYSCTL_HASH" && $MAN_UDEV_HASH == "$UDEV_HASH" ]] || { echo 'Manifest belongs to a different configuration version; use --rollback to remove only its recorded files.' >&2; return 1; }
    fi
    local k
    for k in "${KEYS[@]}"; do
        [[ ${seen[BEFORE_$k]:-} =~ ^[0-9]+$ ]] || { echo "Missing saved runtime value for $k." >&2; return 1; }
        [[ ${seen[TARGET_$k]:-} =~ ^[0-9]+$ ]] || { echo "Missing recorded target value for $k." >&2; return 1; }
        MAN_BEFORE[$k]=${seen[BEFORE_$k]}
        MAN_TARGET[$k]=${seen[TARGET_$k]}
    done
    MANIFEST_VALIDATED_HASH=$(sha "$manifest_file") || { echo 'Could not fingerprint validated transaction manifest.' >&2; return 1; }
}

MANIFEST_DIR_CREATED=0
ensure_manifest_dir() {
    if [[ -e $manifest_dir || -L $manifest_dir ]]; then
        [[ -d $manifest_dir && ! -L $manifest_dir ]] || { echo 'Manifest directory exists but is not a real directory.' >&2; return 1; }
        [[ $(/usr/bin/stat -c '%U:%G' "$manifest_dir") == root:root ]] || { echo 'Manifest directory is not root-owned.' >&2; return 1; }
        local modebits
        modebits=$(/usr/bin/stat -c '%a' "$manifest_dir")
        [[ $modebits == 755 ]] || { echo 'Manifest directory must be root:root mode 0755 so the invoking user can inspect its non-secret manifest.' >&2; return 1; }
    else
        /usr/bin/install -d -o root -g root -m 0755 -- "$manifest_dir"
        MANIFEST_DIR_CREATED=1
    fi
}

ATOMIC_CREATED=0
CURRENT_ATOMIC_TARGET=''
CURRENT_ATOMIC_TMP=''
atomic_install() {
    local stage=$1 target=$2 tmp dir
    dir=${target%/*}
    [[ -d $dir && ! -L $dir ]] || { echo "Unsafe or missing target directory: $dir" >&2; return 1; }
    if [[ -e $target || -L $target ]]; then
        echo "Target appeared after preflight; refusing to adopt or overwrite it: $target" >&2
        return 1
    fi
    ATOMIC_CREATED=0
    tmp=$(/usr/bin/mktemp "$dir/.${target##*/}.tmp.XXXXXX")
    CURRENT_ATOMIC_TARGET=$target
    CURRENT_ATOMIC_TMP=$tmp
    if ! /usr/bin/install -o root -g root -m 0644 -- "$stage" "$tmp"; then /usr/bin/rm -f -- "$tmp"; CURRENT_ATOMIC_TARGET=''; CURRENT_ATOMIC_TMP=''; return 1; fi
    /usr/bin/sync -f "$tmp"
    if ! /usr/bin/ln -- "$tmp" "$target"; then /usr/bin/rm -f -- "$tmp"; CURRENT_ATOMIC_TARGET=''; CURRENT_ATOMIC_TMP=''; echo "Could not atomically create target: $target" >&2; return 1; fi
    ATOMIC_CREATED=1
    if [[ $target == "$sysctl_target" ]]; then INSTALL_CREATED_SYSCTL=1; elif [[ $target == "$udev_target" ]]; then INSTALL_CREATED_UDEV=1; fi
    /usr/bin/sync -f "$dir"
    /usr/bin/rm -f -- "$tmp" || echo "Warning: temporary hard-link name remains: $tmp" >&2
    CURRENT_ATOMIC_TARGET=''
    CURRENT_ATOMIC_TMP=''
}

verify_target() {
    local target=$1 stage=$2
    same_file "$target" "$stage" || { echo "Content verification failed: $target" >&2; return 1; }
    [[ $(/usr/bin/stat -c '%U:%G:%a' "$target") == root:root:644 ]] || { echo "Ownership/mode verification failed: $target" >&2; return 1; }
}

read_runtime_values() {
    local key value
    declare -A runtime=()
    while IFS='=' read -r key value; do
        [[ -n $key && -n $value && -z ${runtime[$key]+present} && $value =~ ^[0-9]+$ ]] || { echo 'Invalid runtime snapshot.' >&2; return 1; }
        runtime[$key]=$value
    done < "$runtime_stage"
    [[ ${#runtime[@]} -eq 7 ]] || { echo 'Runtime snapshot is incomplete.' >&2; return 1; }
    for key in "${KEYS[@]}"; do
        [[ ${runtime[$key]+present} ]] || { echo "Runtime snapshot missing $key." >&2; return 1; }
        local current
        current=$(/usr/bin/sysctl -n "$key") || { echo "Could not read current runtime value for $key." >&2; return 1; }
        [[ $current == "${runtime[$key]}" ]] || {
            echo "Runtime value for $key changed after the user-side snapshot (snapshot=${runtime[$key]}, current=$current); refusing a stale transaction." >&2
            return 1
        }
    done
    BEFORE_RUNTIME=()
    for key in "${KEYS[@]}"; do BEFORE_RUNTIME[$key]=${runtime[$key]}; done
}
declare -A BEFORE_RUNTIME=()

write_manifest_new() {
    local state=$1 sysctl_created=$2 udev_created=$3 tmp key i
    ensure_manifest_dir
    tmp=$(/usr/bin/mktemp "$manifest_dir/.05-memory-sysctl.manifest.XXXXXX")
    {
        printf 'FORMAT=2\nSTATE=%s\nSYSCTL_CREATED=%s\nUDEV_CREATED=%s\nSYSCTL_SHA256=%s\nUDEV_SHA256=%s\n' "$state" "$sysctl_created" "$udev_created" "$SYSCTL_HASH" "$UDEV_HASH"
        for i in "${!KEYS[@]}"; do key=${KEYS[$i]}; printf 'BEFORE_%s=%s\n' "$key" "${BEFORE_RUNTIME[$key]}"; printf 'TARGET_%s=%s\n' "$key" "${TARGETS[$i]}"; done
    } > "$tmp"
    /usr/bin/chown root:root "$tmp"
    /usr/bin/chmod 0644 "$tmp"
    /usr/bin/sync -f "$tmp"
    if ! /usr/bin/ln -- "$tmp" "$manifest_file"; then /usr/bin/rm -f -- "$tmp"; echo 'Could not create transaction manifest without overwriting.' >&2; return 1; fi
    /usr/bin/rm -f -- "$tmp"
    /usr/bin/sync -f "$manifest_dir"
}

update_manifest_committed() {
    local tmp key
    tmp=$(/usr/bin/mktemp "$manifest_dir/.05-memory-sysctl.manifest.XXXXXX")
    {
        printf 'FORMAT=2\nSTATE=COMMITTED\nSYSCTL_CREATED=%s\nUDEV_CREATED=%s\nSYSCTL_SHA256=%s\nUDEV_SHA256=%s\n' "$MAN_SYSCTL_CREATED" "$MAN_UDEV_CREATED" "$SYSCTL_HASH" "$UDEV_HASH"
        for key in "${KEYS[@]}"; do printf 'BEFORE_%s=%s\n' "$key" "${MAN_BEFORE[$key]}"; printf 'TARGET_%s=%s\n' "$key" "${MAN_TARGET[$key]}"; done
    } > "$tmp"
    /usr/bin/chown root:root "$tmp"
    /usr/bin/chmod 0644 "$tmp"
    /usr/bin/sync -f "$tmp"
    /usr/bin/mv -fT -- "$tmp" "$manifest_file"
    /usr/bin/sync -f "$manifest_dir"
}

INSTALL_COMMITTED=0
INSTALL_CREATED_SYSCTL=0
INSTALL_CREATED_UDEV=0
INSTALL_MANIFEST_CREATED=0
install_failure_cleanup() {
    local status=$? cleanup_ok=1
    trap - EXIT
    trap '' HUP INT TERM
    if [[ -n ${CURRENT_ATOMIC_TARGET:-} && -n ${CURRENT_ATOMIC_TMP:-} && -e ${CURRENT_ATOMIC_TARGET:-} && -e ${CURRENT_ATOMIC_TMP:-} ]]; then
        if [[ $(/usr/bin/stat -c '%d:%i' -- "$CURRENT_ATOMIC_TARGET" 2>/dev/null || true) == $(/usr/bin/stat -c '%d:%i' -- "$CURRENT_ATOMIC_TMP" 2>/dev/null || true) ]]; then
            if [[ $CURRENT_ATOMIC_TARGET == "$sysctl_target" ]]; then INSTALL_CREATED_SYSCTL=1; elif [[ $CURRENT_ATOMIC_TARGET == "$udev_target" ]]; then INSTALL_CREATED_UDEV=1; fi
        fi
    fi
    if (( status != 0 && INSTALL_COMMITTED == 0 )); then
        echo 'Install failed; rolling back only files created during this transaction.' >&2
        if (( INSTALL_CREATED_UDEV == 1 )) && [[ -e $udev_target || -L $udev_target ]]; then
            if managed_file_exact "$udev_target" "$udev_stage"; then
                /usr/bin/rm -f -- "$udev_target" || cleanup_ok=0
            else
                echo "Refusing internal cleanup: udev file changed after creation: $udev_target" >&2
                cleanup_ok=0
            fi
        fi
        if (( INSTALL_CREATED_SYSCTL == 1 )) && [[ -e $sysctl_target || -L $sysctl_target ]]; then
            if managed_file_exact "$sysctl_target" "$sysctl_stage"; then
                /usr/bin/rm -f -- "$sysctl_target" || cleanup_ok=0
            else
                echo "Refusing internal cleanup: sysctl file changed after creation: $sysctl_target" >&2
                cleanup_ok=0
            fi
        fi
        /usr/bin/udevadm control --reload >/dev/null 2>&1 || cleanup_ok=0
        /usr/bin/sync -f "${sysctl_target%/*}" || cleanup_ok=0
        /usr/bin/sync -f "${udev_target%/*}" || cleanup_ok=0
        if (( cleanup_ok == 1 && INSTALL_MANIFEST_CREATED == 1 )) && [[ -f $manifest_file && ! -L $manifest_file ]]; then
            /usr/bin/rm -f -- "$manifest_file" || cleanup_ok=0
            /usr/bin/sync -f "$manifest_dir" || cleanup_ok=0
        fi
        if (( cleanup_ok == 1 )); then
            if (( MANIFEST_DIR_CREATED == 1 )); then /usr/bin/rmdir "$manifest_dir" 2>/dev/null || true; fi
            echo 'Internal rollback completed.' >&2
        else
            echo "WARNING: internal rollback was incomplete. The transaction manifest was retained when possible: $manifest_file" >&2
        fi
    fi
    exit "$status"
}

rollback_failure_restore() {
    local status=$? key target restore_ok=1
    trap - EXIT
    trap '' HUP INT TERM
    if (( status != 0 && ROLLBACK_COMMITTED == 0 )); then
        echo 'Rollback failed; restoring removed config files and reapplying managed runtime values where possible.' >&2
        if [[ -n ${BACKUP_DIR:-} && -d ${BACKUP_DIR:-} ]]; then
            # Restore/verify the journal. Never overwrite a path that appeared
            # or changed independently during rollback; preserve backups if it
            # conflicts so an administrator can resolve it manually.
            if [[ -f $BACKUP_DIR/manifest ]]; then
                if ! file_hash_is "$BACKUP_DIR/manifest" "$MANIFEST_BACKUP_HASH"; then
                    echo 'WARNING: rollback journal backup is corrupt.' >&2
                    restore_ok=0
                elif [[ ! -e $manifest_file && ! -L $manifest_file ]]; then
                    /usr/bin/cp -a -- "$BACKUP_DIR/manifest" "$manifest_file" || restore_ok=0
                fi
            fi
            if ! file_hash_is "$manifest_file" "$MANIFEST_BACKUP_HASH" || [[ $(/usr/bin/stat -c '%U:%G:%a' "$manifest_file" 2>/dev/null || true) != root:root:644 ]]; then
                echo "WARNING: transaction manifest is not restored to its pre-rollback state: $manifest_file" >&2
                restore_ok=0
            elif ! /usr/bin/sync -f "$manifest_dir"; then
                echo "WARNING: could not sync restored transaction manifest directory: $manifest_dir" >&2
                restore_ok=0
            fi

            if [[ -f $BACKUP_DIR/sysctl.conf ]]; then
                if ! file_hash_is "$BACKUP_DIR/sysctl.conf" "$MAN_SYSCTL_HASH"; then
                    echo 'WARNING: rollback sysctl backup is corrupt.' >&2
                    restore_ok=0
                elif [[ ! -e $sysctl_target && ! -L $sysctl_target ]]; then
                    /usr/bin/cp -a -- "$BACKUP_DIR/sysctl.conf" "$sysctl_target" || restore_ok=0
                fi
                if ! file_hash_is "$sysctl_target" "$MAN_SYSCTL_HASH" || [[ $(/usr/bin/stat -c '%U:%G:%a' "$sysctl_target" 2>/dev/null || true) != root:root:644 ]]; then
                    echo "WARNING: previous sysctl file is not restored: $sysctl_target" >&2
                    restore_ok=0
                elif ! /usr/bin/sync -f "${sysctl_target%/*}"; then
                    echo "WARNING: could not sync restored sysctl directory: ${sysctl_target%/*}" >&2
                    restore_ok=0
                fi
            fi

            if [[ -f $BACKUP_DIR/udev.rules ]]; then
                if ! file_hash_is "$BACKUP_DIR/udev.rules" "$MAN_UDEV_HASH"; then
                    echo 'WARNING: rollback udev backup is corrupt.' >&2
                    restore_ok=0
                elif [[ ! -e $udev_target && ! -L $udev_target ]]; then
                    /usr/bin/cp -a -- "$BACKUP_DIR/udev.rules" "$udev_target" || restore_ok=0
                fi
                if ! file_hash_is "$udev_target" "$MAN_UDEV_HASH" || [[ $(/usr/bin/stat -c '%U:%G:%a' "$udev_target" 2>/dev/null || true) != root:root:644 ]]; then
                    echo "WARNING: previous udev file is not restored: $udev_target" >&2
                    restore_ok=0
                elif ! /usr/bin/sync -f "${udev_target%/*}"; then
                    echo "WARNING: could not sync restored udev directory: ${udev_target%/*}" >&2
                    restore_ok=0
                fi
            fi
        else
            echo 'WARNING: rollback backup directory is unavailable.' >&2
            restore_ok=0
        fi
        for key in ${RESTORED_RUNTIME_KEYS:-} ${RESTORING_RUNTIME_KEY:-}; do
            [[ -n $key ]] || continue
            target=${MAN_TARGET[$key]:-}
            if [[ -n $target ]] && ! /usr/bin/sysctl -w "$key=$target" >/dev/null 2>&1; then
                echo "WARNING: could not reapply managed runtime value $key=$target" >&2
                restore_ok=0
            fi
        done
        if ! /usr/bin/udevadm control --reload; then
            echo 'WARNING: udev rule reload failed while restoring the previous state.' >&2
            restore_ok=0
        fi
        if (( restore_ok == 1 )); then
            [[ -z ${BACKUP_DIR:-} ]] || /usr/bin/rm -rf -- "$BACKUP_DIR" || true
            echo 'Rollback recovery completed; previous managed files and runtime values were restored.' >&2
        else
            echo "CRITICAL: restoration was incomplete. Preserve and inspect backup directory: ${BACKUP_DIR:-unknown}" >&2
        fi
    else
        [[ -z ${BACKUP_DIR:-} ]] || /usr/bin/rm -rf -- "$BACKUP_DIR" || true
    fi
    exit "$status"
}

case "$mode" in
    install)
        if [[ -e $manifest_file || -L $manifest_file ]]; then
            validate_manifest
            if [[ $MAN_STATE == COMMITTED ]]; then
                verify_target "$sysctl_target" "$sysctl_stage"
                verify_target "$udev_target" "$udev_stage"
                /usr/bin/udevadm verify "$udev_target"
                echo 'Existing committed installation is valid; no changes made.'
                exit 0
            fi
            echo 'An interrupted PREPARED transaction exists. Run --rollback before retrying installation.' >&2
            exit 1
        fi

        local_sysctl_created=0
        local_udev_created=0
        if [[ -e $sysctl_target || -L $sysctl_target ]]; then same_file "$sysctl_target" "$sysctl_stage" || { echo "Conflicting target: $sysctl_target" >&2; exit 1; }; else local_sysctl_created=1; fi
        if [[ -e $udev_target || -L $udev_target ]]; then same_file "$udev_target" "$udev_stage" || { echo "Conflicting target: $udev_target" >&2; exit 1; }; else local_udev_created=1; fi
        read_runtime_values

        trap install_failure_cleanup EXIT
        write_manifest_new PREPARED "$local_sysctl_created" "$local_udev_created"
        INSTALL_MANIFEST_CREATED=1
        if (( local_sysctl_created == 1 )); then atomic_install "$sysctl_stage" "$sysctl_target"; fi
        if (( local_udev_created == 1 )); then atomic_install "$udev_stage" "$udev_target"; fi
        verify_target "$sysctl_target" "$sysctl_stage"
        verify_target "$udev_target" "$udev_stage"
        /usr/bin/udevadm verify "$udev_target"
        /usr/bin/udevadm control --reload

        # Load the just-written PREPARED journal and atomically mark it committed.
        validate_manifest
        MAN_SYSCTL_CREATED=$local_sysctl_created
        MAN_UDEV_CREATED=$local_udev_created
        for idx in "${!KEYS[@]}"; do key=${KEYS[$idx]}; MAN_BEFORE[$key]=${BEFORE_RUNTIME[$key]}; MAN_TARGET[$key]=${TARGETS[$idx]}; done
        update_manifest_committed
        validate_manifest
        [[ $MAN_STATE == COMMITTED ]] || { echo 'Transaction manifest did not reach COMMITTED state.' >&2; exit 1; }
        INSTALL_COMMITTED=1
        trap - EXIT
        echo "Install transaction committed. Manifest: $manifest_file"
        printf 'SYSCTL_CREATED=%s\nUDEV_CREATED=%s\n' "$local_sysctl_created" "$local_udev_created"
        ;;

    rollback)
        if [[ ! -e $manifest_file && ! -L $manifest_file ]]; then echo 'No transaction manifest: nothing owned by this script can be rolled back.'; exit 0; fi
        validate_manifest
        if (( MAN_SYSCTL_CREATED == 1 )) && [[ -e $sysctl_target || -L $sysctl_target ]]; then
            file_hash_is "$sysctl_target" "$MAN_SYSCTL_HASH" && [[ $(/usr/bin/stat -c '%U:%G:%a' "$sysctl_target") == root:root:644 ]] || { echo "Refusing rollback: sysctl file was modified, replaced, or had its metadata changed: $sysctl_target" >&2; exit 1; }
        fi
        if (( MAN_UDEV_CREATED == 1 )) && [[ -e $udev_target || -L $udev_target ]]; then
            file_hash_is "$udev_target" "$MAN_UDEV_HASH" && [[ $(/usr/bin/stat -c '%U:%G:%a' "$udev_target") == root:root:644 ]] || { echo "Refusing rollback: udev file was modified, replaced, or had its metadata changed: $udev_target" >&2; exit 1; }
        fi

        BACKUP_DIR=$(/usr/bin/mktemp -d "$manifest_dir/.rollback.XXXXXX")
        /usr/bin/chmod 0700 "$BACKUP_DIR"
        RESTORED_RUNTIME_KEYS=''
        RESTORING_RUNTIME_KEY=''
        MANIFEST_BACKUP_HASH=''
        ROLLBACK_COMMITTED=0
        trap rollback_failure_restore EXIT
        # Keep copies of the journal and owned files. If rollback aborts after
        # removing any one of them, the EXIT handler can reconstruct the prior
        # committed state rather than leave a half-rolled-back installation.
        MANIFEST_BACKUP_HASH=$MANIFEST_VALIDATED_HASH
        /usr/bin/cp -a -- "$manifest_file" "$BACKUP_DIR/manifest"
        file_hash_is "$BACKUP_DIR/manifest" "$MANIFEST_BACKUP_HASH" || { echo 'Could not verify rollback backup of transaction manifest.' >&2; exit 1; }
        file_hash_is "$manifest_file" "$MANIFEST_BACKUP_HASH" || { echo 'Transaction manifest changed after validation; refusing rollback.' >&2; exit 1; }
        [[ $(/usr/bin/stat -c '%U:%G:%a' "$BACKUP_DIR/manifest") == root:root:644 ]] || { echo 'Rollback manifest backup metadata is incorrect.' >&2; exit 1; }
        if (( MAN_SYSCTL_CREATED == 1 )) && [[ -f $sysctl_target ]]; then
            /usr/bin/cp -a -- "$sysctl_target" "$BACKUP_DIR/sysctl.conf"
            file_hash_is "$BACKUP_DIR/sysctl.conf" "$MAN_SYSCTL_HASH" || { echo 'Could not verify rollback backup of sysctl file.' >&2; exit 1; }
            [[ $(/usr/bin/stat -c '%U:%G:%a' "$BACKUP_DIR/sysctl.conf") == root:root:644 ]] || { echo 'Rollback sysctl backup metadata is incorrect.' >&2; exit 1; }
        fi
        if (( MAN_UDEV_CREATED == 1 )) && [[ -f $udev_target ]]; then
            /usr/bin/cp -a -- "$udev_target" "$BACKUP_DIR/udev.rules"
            file_hash_is "$BACKUP_DIR/udev.rules" "$MAN_UDEV_HASH" || { echo 'Could not verify rollback backup of udev rule.' >&2; exit 1; }
            [[ $(/usr/bin/stat -c '%U:%G:%a' "$BACKUP_DIR/udev.rules") == root:root:644 ]] || { echo 'Rollback udev backup metadata is incorrect.' >&2; exit 1; }
        fi
        /usr/bin/sync -f "$BACKUP_DIR"
        # Detect runtime changes made between the unprivileged confirmation
        # prompt and Polkit elevation; do not roll back from a stale snapshot.
        read_runtime_values
        declare -A ROLLBACK_EXPECTED_RUNTIME=()
        for idx in "${!KEYS[@]}"; do
            key=${KEYS[$idx]}
            current_runtime=${BEFORE_RUNTIME[$key]}
            target=${MAN_TARGET[$key]}
            before=${MAN_BEFORE[$key]}
            should_restore=0
            if [[ $key == vm.swappiness ]]; then
                (( MAN_SYSCTL_CREATED == 1 && MAN_UDEV_CREATED == 1 )) && should_restore=1
            elif (( MAN_SYSCTL_CREATED == 1 )); then
                should_restore=1
            fi
            if (( should_restore == 1 )) && [[ $current_runtime == "$target" ]]; then
                ROLLBACK_EXPECTED_RUNTIME[$key]=$before
            else
                ROLLBACK_EXPECTED_RUNTIME[$key]=$current_runtime
            fi
        done

        if (( MAN_UDEV_CREATED == 1 )) && [[ -e $udev_target ]]; then
            file_hash_is "$udev_target" "$MAN_UDEV_HASH" && [[ $(/usr/bin/stat -c '%U:%G:%a' "$udev_target") == root:root:644 ]] || { echo "Udev file changed during rollback preflight: $udev_target" >&2; exit 1; }
            /usr/bin/rm -f -- "$udev_target"
            echo "Removed owned udev rule: $udev_target"
        fi
        if (( MAN_SYSCTL_CREATED == 1 )) && [[ -e $sysctl_target ]]; then
            file_hash_is "$sysctl_target" "$MAN_SYSCTL_HASH" && [[ $(/usr/bin/stat -c '%U:%G:%a' "$sysctl_target") == root:root:644 ]] || { echo "Sysctl file changed during rollback preflight: $sysctl_target" >&2; exit 1; }
            /usr/bin/rm -f -- "$sysctl_target"
            echo "Removed owned sysctl file: $sysctl_target"
        fi
        /usr/bin/udevadm control --reload
        /usr/bin/sync -f "${sysctl_target%/*}"
        /usr/bin/sync -f "${udev_target%/*}"

        for idx in "${!KEYS[@]}"; do
            key=${KEYS[$idx]}; target=${MAN_TARGET[$key]}; before=${MAN_BEFORE[$key]}; should_restore=0
            if [[ $key == vm.swappiness ]]; then
                (( MAN_SYSCTL_CREATED == 1 && MAN_UDEV_CREATED == 1 )) && should_restore=1
            elif (( MAN_SYSCTL_CREATED == 1 )); then
                should_restore=1
            fi
            (( should_restore == 1 )) || continue
            current=$(/usr/bin/sysctl -n "$key")
            if [[ $current == "$target" ]]; then
                RESTORING_RUNTIME_KEY=$key
                /usr/bin/sysctl -w "$key=$before" >/dev/null
                actual=$(/usr/bin/sysctl -n "$key")
                [[ $actual == "$before" ]] || { echo "Runtime restore verification failed for $key: expected $before, got $actual" >&2; exit 1; }
                RESTORED_RUNTIME_KEYS+=" $key"
                RESTORING_RUNTIME_KEY=''
                echo "Restored runtime $key=$before."
            else
                echo "Left runtime $key unchanged ($current); it differs from the managed value $target."
            fi
        done

        for key in "${KEYS[@]}"; do
            expected_runtime=${ROLLBACK_EXPECTED_RUNTIME[$key]}
            current_runtime=$(/usr/bin/sysctl -n "$key")
            [[ $current_runtime == "$expected_runtime" ]] || { echo "Final runtime verification failed for $key: expected $expected_runtime, got $current_runtime" >&2; exit 1; }
        done
        if (( MAN_UDEV_CREATED == 1 )) && [[ -e $udev_target || -L $udev_target ]]; then
            echo "Rollback verification failed: owned udev rule still exists: $udev_target" >&2
            exit 1
        fi
        if (( MAN_SYSCTL_CREATED == 1 )) && [[ -e $sysctl_target || -L $sysctl_target ]]; then
            echo "Rollback verification failed: owned sysctl file still exists: $sysctl_target" >&2
            exit 1
        fi
        /usr/bin/rm -f -- "$manifest_file"
        [[ ! -e $manifest_file && ! -L $manifest_file ]] || { echo 'Rollback verification failed: transaction manifest still exists.' >&2; exit 1; }
        /usr/bin/sync -f "$manifest_dir"
        ROLLBACK_COMMITTED=1
        trap - EXIT
        /usr/bin/rm -rf -- "$BACKUP_DIR" || echo "Warning: could not remove rollback backup directory: $BACKUP_DIR" >&2
        echo 'Rollback completed. Only files recorded as created by this script were removed.'
        ;;

    *) echo "Unknown helper mode: $mode" >&2; exit 2 ;;
esac
ROOT_HELPER_EOF
    chmod 700 -- "$ROOT_HELPER"
}

validate_effective_files() {
    local merged key expected actual i
    [[ -f $SYSCTL_FILE && ! -L $SYSCTL_FILE ]] || die 'Managed sysctl file is missing or unsafe.'
    printf '%s\n' "$EXPECTED_SYSCTL" | cmp -s - "$SYSCTL_FILE" || die 'Managed sysctl content differs from expected.'
    [[ $(stat -c '%U:%G:%a' "$SYSCTL_FILE") == 'root:root:644' ]] || die 'Managed sysctl ownership/mode is incorrect.'
    [[ -f $UDEV_FILE && ! -L $UDEV_FILE ]] || die 'Managed udev file is missing or unsafe.'
    printf '%s\n' "$EXPECTED_UDEV" | cmp -s - "$UDEV_FILE" || die 'Managed udev content differs from expected.'
    [[ $(stat -c '%U:%G:%a' "$UDEV_FILE") == 'root:root:644' ]] || die 'Managed udev ownership/mode is incorrect.'
    udevadm verify "$UDEV_FILE" || die 'Installed udev rule failed udevadm verify.'
    merged=$(systemd-analyze --no-pager cat-config sysctl.d) || die 'Could not inspect merged sysctl.d configuration.'
    for i in "${!MANAGED_KEYS[@]}"; do
        key=${MANAGED_KEYS[$i]}; expected=${TARGET_VALUES[$i]}
        actual=$(printf '%s\n' "$merged" | awk -v wanted="$key" '
            /^[[:space:]]*#/ || /^[[:space:]]*$/ {next}
            {line=$0; sub(/[[:space:]]+#.*/, "", line); pos=index(line,"="); if(!pos) next; k=substr(line,1,pos-1); v=substr(line,pos+1); gsub(/[[:space:]]/,"",k); sub(/^[[:space:]]+/,"",v); sub(/[[:space:]]+$/,"",v); if(k==wanted) final=v}
            END {if(final=="") exit 1; print final}
        ') || die "Merged sysctl.d does not define $key."
        [[ $actual == "$expected" ]] || die "Merged $key=$actual, expected $expected; another config overrides it."
        log "Merged $key=$actual"
    done
    [[ $UDEV_NAME > '30-zram.rules' ]] || die 'Udev override does not sort after CachyOS 30-zram.rules.'
    local file base
    while IFS= read -r -d '' file; do
        base=${file##*/}
        if [[ $base > "$UDEV_NAME" ]] && grep -Eq 'KERNEL=="zram[^" ]*"' "$file" && grep -Fq 'SYSCTL{vm.swappiness}' "$file"; then
            die "A later udev rule may override swappiness: $file"
        fi
    done < <(find /etc/udev/rules.d /run/udev/rules.d /usr/local/lib/udev/rules.d /usr/lib/udev/rules.d -maxdepth 1 \( -type f -o -type l \) -name '*.rules' -print0 2>/dev/null)
}

validate_manifest_unprivileged() {
    [[ -f $MANIFEST_FILE && ! -L $MANIFEST_FILE ]] || return 1
    [[ $(stat -c '%U:%G:%a' "$MANIFEST_FILE" 2>/dev/null || true) == 'root:root:644' ]] || return 1
    awk -F= '
        NF != 2 {bad=1; next}
        $1 in seen {bad=1; next}
        {
            if ($1=="FORMAT") {if($2!="2") bad=1}
            else if ($1=="STATE") {if($2!="COMMITTED") bad=1}
            else if ($1=="SYSCTL_CREATED" || $1=="UDEV_CREATED") {if($2 !~ /^[01]$/) bad=1}
            else if ($1=="SYSCTL_SHA256" || $1=="UDEV_SHA256") {if(length($2)!=64 || $2 ~ /[^0-9a-f]/) bad=1}
            else if ($1 ~ /^BEFORE_vm\.(swappiness|page-cluster|watermark_boost_factor|watermark_scale_factor|dirty_background_bytes|dirty_bytes|dirty_writeback_centisecs)$/) {if($2 !~ /^[0-9]+$/) bad=1}
            else if ($1=="TARGET_vm.swappiness") {if($2!="1") bad=1}
            else if ($1=="TARGET_vm.page-cluster" || $1=="TARGET_vm.watermark_boost_factor") {if($2!="0") bad=1}
            else if ($1=="TARGET_vm.watermark_scale_factor") {if($2!="125") bad=1}
            else if ($1=="TARGET_vm.dirty_background_bytes") {if($2!="67108864") bad=1}
            else if ($1=="TARGET_vm.dirty_bytes") {if($2!="268435456") bad=1}
            else if ($1=="TARGET_vm.dirty_writeback_centisecs") {if($2!="1500") bad=1}
            else bad=1
            seen[$1]=1
        }
        END {if(bad || length(seen)!=20) exit 1}
    ' "$MANIFEST_FILE" || return 1
    grep -Fxq "SYSCTL_SHA256=$SYSCTL_SHA256" "$MANIFEST_FILE" || return 1
    grep -Fxq "UDEV_SHA256=$UDEV_SHA256" "$MANIFEST_FILE" || return 1
    return 0
}

preflight_targets() {
    local pair target expected kind
    for pair in "$SYSCTL_FILE|$EXPECTED_SYSCTL|sysctl" "$UDEV_FILE|$EXPECTED_UDEV|udev"; do
        IFS='|' read -r target expected kind <<< "$pair"
        if [[ -e $target || -L $target ]]; then
            [[ -f $target && ! -L $target ]] || die "$kind target exists but is not a regular file: $target"
            printf '%s\n' "$expected" | cmp -s - "$target" || die "$kind target exists with different content; refusing to overwrite: $target"
            log "$kind target already exists with exact content; it will be treated as pre-existing."
        else
            log "$kind target is absent and can be installed without overwriting an existing path."
        fi
    done
}

if [[ $MODE == --status ]]; then
    log 'Status inspection only; no changes will be made.'
    if validate_manifest_unprivileged; then
        validate_effective_files
        log 'SUCCESS: committed transaction manifest and both managed files are valid.'
        exit 0
    fi
    if [[ -f $MANIFEST_FILE ]]; then
        log 'A manifest exists but is not a valid COMMITTED record. Inspect it; if STATE=PREPARED, use --rollback.'
    else
        log 'No committed transaction manifest found.'
    fi
    [[ ! -e $SYSCTL_FILE ]] || log "Sysctl file exists: $SYSCTL_FILE"
    [[ ! -e $UDEV_FILE ]] || log "Udev file exists: $UDEV_FILE"
    exit 1
fi

if [[ $MODE == --rollback ]]; then
    [[ -f $MANIFEST_FILE && ! -L $MANIFEST_FILE ]] || { log 'No transaction manifest exists; nothing can be safely rolled back.'; exit 0; }
    [[ -t 0 ]] || die '--rollback requires an interactive terminal for explicit confirmation.'
    printf '\nThis removes only files recorded as created by this script.\n'
    printf 'It restores a saved runtime sysctl only if its current value still equals the managed value.\n'
    printf 'Pre-existing or modified files are never removed.\n\n'
    read -r -p 'Type DESFAZER to continue: ' answer
    [[ $answer == DESFAZER ]] || { log 'Rollback cancelled; no privileged action was performed.'; exit 0; }
    RUNTIME_BEFORE=$(runtime_snapshot 2>/dev/null || true)
    LIVE_ZRAM_IDENTITY_BEFORE=$(get_live_zram_identity 2>/dev/null || true)
else
    validate_preconditions
    RUNTIME_BEFORE=$(runtime_snapshot) || die 'Could not capture current runtime sysctl values.'
    LIVE_ZRAM_IDENTITY_BEFORE=$(get_live_zram_identity) || die 'Could not capture active /dev/zram0 identity.'
fi

make_staging_files
write_root_helper

if [[ $MODE == --dry-run ]]; then
    log 'DRY-RUN: all checks are read-only; no Polkit request or system changes.'
    preflight_targets
    log 'DRY-RUN SUCCESS: target paths, contents, staged configuration and system preconditions validated; no system files changed.'
    exit 0
fi

if [[ $MODE == install ]]; then
    log "Active zram identity before: $LIVE_ZRAM_IDENTITY_BEFORE"
    log 'Runtime sysctl snapshot before installation:'
    while IFS= read -r line; do log "  $line"; done <<< "$RUNTIME_BEFORE"

    if validate_manifest_unprivileged; then
        log 'A valid committed manifest already exists; validating without Polkit.'
        validate_effective_files
        log 'SUCCESS: installation is already complete; no changes made.'
        exit 0
    elif [[ -e $MANIFEST_FILE || -L $MANIFEST_FILE ]]; then
        die 'A manifest exists but is invalid or represents an interrupted transaction. Run --status, inspect it, then use --rollback if STATE=PREPARED.'
    fi

    preflight_targets

    log 'Requesting privileged transaction through Polkit.'
    if ROOT_OUTPUT=$(pkexec /usr/bin/bash "$ROOT_HELPER" install "$STAGE_DIR" "$SYSCTL_STAGE" "$UDEV_STAGE" "$RUNTIME_STAGE" "$SYSCTL_FILE" "$UDEV_FILE" "$MANIFEST_DIR" "$MANIFEST_FILE" "$(id -u)" 2>&1); then
        ROOT_HELPER_SUCCEEDED=1
        ROOT_TRANSACTION_POSSIBLE=1
        printf '%s\n' "$ROOT_OUTPUT"
    else
        printf '%s\n' "$ROOT_OUTPUT"
        [[ -f $MANIFEST_FILE ]] && ROOT_TRANSACTION_POSSIBLE=1 || ROOT_TRANSACTION_POSSIBLE=0
        die 'Polkit authorization or privileged transaction failed.'
    fi

    validate_effective_files
    RUNTIME_AFTER=$(runtime_snapshot) || die 'Could not capture runtime sysctl values after installation.'
    [[ $RUNTIME_AFTER == "$RUNTIME_BEFORE" ]] || die 'Runtime sysctl values changed during configuration-only installation.'
    LIVE_ZRAM_IDENTITY_AFTER=$(get_live_zram_identity) || die 'Could not recapture active zram identity.'
    [[ $LIVE_ZRAM_IDENTITY_AFTER == "$LIVE_ZRAM_IDENTITY_BEFORE" ]] || die 'Active zram identity changed during installation.'
    validate_manifest_unprivileged || die 'Committed root transaction manifest failed final verification.'

    log '========== FINAL VERIFICATION =========='
    log "Sysctl file SHA-256: $(sha256sum "$SYSCTL_FILE" | awk '{print $1}')"
    log "Udev file SHA-256: $(sha256sum "$UDEV_FILE" | awk '{print $1}')"
    log "Root manifest: $MANIFEST_FILE"
    log 'Merged sysctl configuration: verified.'
    log 'Udev rule syntax and ordering: verified.'
    log 'Runtime sysctls and active zram identity remained unchanged.'
    log 'SUCCESS: transaction committed. Use --rollback to reverse script-owned changes.'
    log 'REBOOT REQUIRED for persistent values to take effect.'
    ROOT_TRANSACTION_POSSIBLE=0
elif [[ $MODE == --rollback ]]; then
    log 'Requesting explicit rollback through Polkit.'
    ROOT_OUTPUT=$(pkexec /usr/bin/bash "$ROOT_HELPER" rollback "$STAGE_DIR" "$SYSCTL_STAGE" "$UDEV_STAGE" "$RUNTIME_STAGE" "$SYSCTL_FILE" "$UDEV_FILE" "$MANIFEST_DIR" "$MANIFEST_FILE" "$(id -u)" 2>&1) || { printf '%s\n' "$ROOT_OUTPUT"; die 'Privileged rollback failed or was cancelled.'; }
    printf '%s\n' "$ROOT_OUTPUT"
    log 'Rollback completed. Run --status to inspect remaining configuration.'
fi

trap - EXIT
cleanup_temp
exit 0
