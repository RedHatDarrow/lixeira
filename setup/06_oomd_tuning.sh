#!/usr/bin/env bash
# 06_oomd_tuning.sh
# Establish one OOMD memory-pressure monitoring boundary for this user's apps:
#   - Neutralize generated per-slice OOMD kill defaults in the user manager.
#   - Monitor only the user's app.slice for sustained memory pressure.
#   - Neutralize individual OOMD monitoring on transient app-*.scope units.
#   - Do not monitor user-manager cgroups by swap usage.
#   - Verify the system-manager ancestors remain auto/auto; never modify them.
#
# Modes:
#   install / --install  Install persistent user drop-ins and verify effective state.
#   --dry-run            Validate prerequisites and show the planned changes.
#   --status             Show managed files, effective properties and oomctl state.
#   --rollback           Remove only script-created files, if unchanged.
#
# This script does not change MemoryLow, CPUWeight, IOWeight, the system manager,
# systemd-oomd.conf, or any vendor-owned files. It manages three user drop-ins:
# a generic slice baseline, the app.slice pressure monitor, and app-*.scope defaults.

set -Eeuo pipefail
umask 077

if [[ -z "${HOME:-}" || ! -d "$HOME" ]]; then
    printf 'ERROR: HOME is unset or unavailable.\n' >&2
    exit 1
fi

readonly SCRIPT_NAME='06_oomd_tuning.sh'
readonly USER_SYSTEMD_DIR="$HOME/.config/systemd/user"
readonly BASE_DIR="$USER_SYSTEMD_DIR/slice.d"
readonly BASE_FILE="$BASE_DIR/20-desktop-oomd-baseline.conf"
readonly APP_DIR="$USER_SYSTEMD_DIR/app.slice.d"
readonly APP_FILE="$APP_DIR/30-desktop-oomd-monitor.conf"
readonly SCOPE_DIR="$USER_SYSTEMD_DIR/app-.scope.d"
readonly SCOPE_FILE="$SCOPE_DIR/10-desktop-oomd-defaults.conf"
readonly PREFIX_PROBE="$USER_SYSTEMD_DIR/app-.service.d/10-prefix-probe.conf"
readonly SCOPE_PROBE="$SCOPE_DIR/10-scope-prefix-probe.conf"
readonly STATE_DIR="$HOME/.local/state/hypr-setup"
readonly MANIFEST="$STATE_DIR/06_oomd_tuning.manifest"
readonly LOG_FILE="$STATE_DIR/06_oomd_tuning.log"
readonly LOCK_FILE="$STATE_DIR/06_oomd_tuning.lock"
readonly UID_NUM="$(id -u)"

readonly BASE_CONTENT=$'[Slice]\n# Disable CachyOS per-slice OOMD defaults inside this user manager.\n# The app.slice policy below is the sole user-app memory-pressure monitor.\nManagedOOMSwap=auto\nManagedOOMMemoryPressure=auto\n'
readonly APP_CONTENT=$'[Slice]\n# Monitor the application tree for sustained memory pressure only.\n# Swap occupancy alone is not used to kill user applications.\nManagedOOMSwap=auto\nManagedOOMMemoryPressure=kill\nManagedOOMMemoryPressureLimit=60%\nManagedOOMMemoryPressureDurationSec=10s\n'
readonly SCOPE_CONTENT=$'[Scope]\n# App scopes remain eligible below the app.slice monitor, but are not monitored separately.\nManagedOOMSwap=auto\nManagedOOMMemoryPressure=auto\n'
# Format-1 manifests were used by the previous revision, whose app policy used 30s.
# This exact legacy payload is accepted only for safe migration/rollback.
readonly APP_CONTENT_V1_30S=$'[Slice]\n# Monitor the application tree for sustained memory pressure only.\n# Swap occupancy alone is not used to kill user applications.\nManagedOOMSwap=auto\nManagedOOMMemoryPressure=kill\nManagedOOMMemoryPressureLimit=60%\nManagedOOMMemoryPressureDurationSec=30s\n'

sha_content() { printf '%s' "$1" | sha256sum | awk '{print $1}'; }
readonly BASE_SHA="$(sha_content "$BASE_CONTENT")"
readonly APP_SHA="$(sha_content "$APP_CONTENT")"
readonly APP_V1_30S_SHA="$(sha_content "$APP_CONTENT_V1_30S")"
readonly SCOPE_SHA="$(sha_content "$SCOPE_CONTENT")"
readonly MANIFEST_FORMAT_CURRENT=3

MODE=${1:-install}
[[ $# -le 1 ]] || {
    printf 'Usage: %s [--install|--dry-run|--status|--rollback]\n' "$SCRIPT_NAME" >&2
    exit 2
}
case "$MODE" in
    install|--install) MODE=install ;;
    --dry-run|--status|--rollback) ;;
    *)
        printf 'Unknown option: %s\nUsage: %s [--install|--dry-run|--status|--rollback]\n' "$MODE" "$SCRIPT_NAME" >&2
        exit 2
        ;;
esac

if (( EUID == 0 )); then
    printf 'ERROR: Run this script as your regular user, not as root.\n' >&2
    exit 1
fi

mkdir -p -- "$STATE_DIR"
chmod 700 -- "$STATE_DIR"
exec > >(tee -a "$LOG_FILE") 2>&1
log() { printf '[%s] %s\n' "$(date '+%F %T')" "$*"; }
die() { log "ERROR: $*"; exit 1; }

export SYSTEMD_PAGER=cat
export SYSTEMD_COLORS=0
export LC_ALL=C

exec 9>"$LOCK_FILE"
flock -n 9 || die 'Another instance of this script is already running.'

for cmd in systemctl oomctl awk cmp date dirname flock install mktemp mv mkdir chmod sha256sum tee stat head id sleep; do
    command -v "$cmd" >/dev/null 2>&1 || die "Required command not found: $cmd"
done
[[ -x /usr/bin/rm ]] || die 'Required command not found: /usr/bin/rm'

[[ "$(stat -fc '%T' /sys/fs/cgroup 2>/dev/null || true)" == 'cgroup2fs' ]] || \
    die 'Unified cgroup v2 is not active.'

version_line="$(systemctl --no-pager --version | head -n 1)"
version_num="$(awk '{print $2}' <<< "$version_line")"
[[ "$version_num" =~ ^[0-9]+$ ]] || die "Cannot determine systemd version: $version_line"
(( version_num >= 257 )) || die "systemd >= 257 is required for ManagedOOMMemoryPressureDurationSec=; found: $version_line"

systemctl --user --no-pager show-environment >/dev/null 2>&1 || \
    die 'The systemd user manager is unavailable.'

if [[ "$MODE" == install || "$MODE" == --dry-run ]]; then
    systemctl --no-pager is-active --quiet systemd-oomd || \
        die 'systemd-oomd is not active in the system manager.'
    oomctl --no-pager dump >/dev/null 2>&1 || \
        die 'oomctl cannot read the current systemd-oomd state.'
    if [[ -e "$PREFIX_PROBE" || -L "$PREFIX_PROBE" ]]; then
        die "The experimental app-.service.d probe is still present: $PREFIX_PROBE. Remove that test file before applying the OOMD policy."
    fi
    if [[ -e "$SCOPE_PROBE" || -L "$SCOPE_PROBE" ]]; then
        die "The experimental app-.scope.d probe is still present: $SCOPE_PROBE. Remove that test file before applying the OOMD policy."
    fi
fi

file_state() {
    local path="$1" expected="$2"
    if [[ -L "$path" ]]; then
        printf 'symlink'
    elif [[ -f "$path" ]]; then
        if cmp -s -- "$path" <(printf '%s' "$expected"); then
            printf 'exact'
        else
            printf 'different'
        fi
    elif [[ -e "$path" ]]; then
        printf 'other'
    else
        printf 'missing'
    fi
}

file_state_either() {
    local path="$1" expected_a="$2" expected_b="$3" state
    state="$(file_state "$path" "$expected_a")"
    [[ "$state" == exact ]] && { printf 'exact-a'; return 0; }
    state="$(file_state "$path" "$expected_b")"
    [[ "$state" == exact ]] && { printf 'exact-b'; return 0; }
    printf '%s' "$state"
}

get_system_oom_properties() {
    local unit="$1"
    systemctl --no-pager show -p ManagedOOMSwap -p ManagedOOMMemoryPressure -- "$unit"
}

get_property_from_output() {
    local output="$1" property="$2"
    awk -F= -v key="$property" '$1 == key { print $2; found=1 } END { if (!found) exit 1 }' <<< "$output"
}

SYSTEM_ANCESTORS=( '-.slice' 'user.slice' "user-${UID_NUM}.slice" "user@${UID_NUM}.service" )

show_system_ancestors() {
    local unit props
    log 'System-manager ancestors of this user session:'
    for unit in "${SYSTEM_ANCESTORS[@]}"; do
        printf '\n--- system: %s ---\n' "$unit"
        props="$(get_system_oom_properties "$unit")" || return 1
        printf '%s\n' "$props"
    done
}

check_system_ancestors() {
    local unit props swap pressure
    log 'Checking that system-manager ancestors do not impose OOMD kill monitoring.'
    for unit in "${SYSTEM_ANCESTORS[@]}"; do
        props="$(get_system_oom_properties "$unit")" || {
            log "ERROR: Could not query system-manager unit: $unit"
            return 1
        }
        swap="$(get_property_from_output "$props" ManagedOOMSwap)" || return 1
        pressure="$(get_property_from_output "$props" ManagedOOMMemoryPressure)" || return 1
        log "system $unit: ManagedOOMSwap=$swap ManagedOOMMemoryPressure=$pressure"
        if [[ "$swap" != auto || "$pressure" != auto ]]; then
            log "ERROR: $unit is not auto/auto. Refusing to install; this script will not modify system-manager units."
            return 1
        fi
    done
}

get_user_root_cgroup() {
    local output value
    output="$(systemctl --user --no-pager show -p ControlGroup -- -.slice)" || return 1
    value="$(get_property_from_output "$output" ControlGroup)" || return 1
    [[ "$value" == /* ]] || return 1
    printf '%s' "${value%/}"
}

show_effective() {
    local unit
    show_system_ancestors || log 'WARNING: could not query every system-manager ancestor.'

    log 'Effective user-manager OOM properties:'
    printf '\n--- user manager root (-.slice) ---\n'
    systemctl --user --no-pager show -p ControlGroup -p ManagedOOMSwap \
        -p ManagedOOMMemoryPressure -p ManagedOOMMemoryPressureLimit \
        -p ManagedOOMMemoryPressureDurationUSec -p ManagedOOMPreference \
        -p DropInPaths -- -.slice || return 1

    while IFS= read -r unit; do
        [[ -n "$unit" ]] || continue
        # The root unit is queried explicitly above. It is named "-.slice",
        # so never pass it as a positional argument without an option terminator.
        [[ "$unit" == '-.slice' ]] && continue
        printf '\n--- %s ---\n' "$unit"
        systemctl --user --no-pager show \
            -p ControlGroup -p ManagedOOMSwap -p ManagedOOMMemoryPressure \
            -p ManagedOOMMemoryPressureLimit -p ManagedOOMMemoryPressureDurationUSec \
            -p ManagedOOMPreference -p DropInPaths -- "$unit" || return 1
    done < <(systemctl --user --no-pager list-units --all --type=slice --no-legend | awk '$1 ~ /\.slice$/ { print $1 }')
}

show_oomctl() {
    log 'Current systemd-oomd monitoring (oomctl):'
    oomctl --no-pager dump
}

parse_oomctl_paths() {
    awk '
        /^[[:space:]]*Swap Monitored CGroups:/ {
            section = "swap"
            next
        }
        /^[[:space:]]*Memory Pressure Monitored CGroups:/ {
            section = "memory"
            next
        }
        /^[[:space:]]*Path:[[:space:]]*/ {
            if (section != "") {
                line = $0
                sub(/^[[:space:]]*Path:[[:space:]]*/, "", line)
                print section "\t" line
            }
        }
    '
}

verify_oomctl_topology_once() {
    local dump root expected entry section path
    local memory_count=0 swap_count=0 bad=0
    local -a entries=()

    dump="$(oomctl --no-pager dump)" || return 1
    root="$(get_user_root_cgroup)" || return 1
    expected="${root%/}/app.slice"
    mapfile -t entries < <(parse_oomctl_paths <<< "$dump")

    for entry in "${entries[@]}"; do
        section="${entry%%$'\t'*}"
        path="${entry#*$'\t'}"
        case "$path" in
            "$root"|"$root"/*)
                if [[ "$section" == memory ]]; then
                    ((memory_count += 1))
                    if [[ "$path" != "$expected" ]]; then
                        log "ERROR: unexpected user memory-pressure monitor: $path"
                        bad=1
                    fi
                elif [[ "$section" == swap ]]; then
                    ((swap_count += 1))
                    log "ERROR: unexpected user swap monitor: $path"
                    bad=1
                fi
                ;;
        esac
    done

    log "oomctl user-tree topology: memory monitors=$memory_count; swap monitors=$swap_count; expected memory path=$expected"
    (( bad == 0 && memory_count == 1 && swap_count == 0 ))
}

verify_oomctl_topology() {
    local attempt
    log 'Verifying the actual OOMD monitoring topology for this user.'
    for attempt in {1..12}; do
        if verify_oomctl_topology_once; then
            log 'OOMD topology verified: app.slice is the only memory-pressure monitor in this user manager; no user swap cgroups are monitored.'
            return 0
        fi
        (( attempt == 12 )) || sleep 0.25
    done
    log 'ERROR: oomctl did not converge to the expected user-manager topology.'
    log 'Full oomctl output follows for diagnosis:'
    oomctl --no-pager dump || true
    return 1
}

verify_user_slices() {
    local unit props swap pressure
    local found_app=0
    while IFS= read -r unit; do
        [[ -n "$unit" ]] || continue
        # -.slice is validated separately in verify_effective().
        [[ "$unit" == '-.slice' ]] && continue
        if [[ "$unit" == app.slice ]]; then
            found_app=1
            continue
        fi
        props="$(systemctl --user --no-pager show \
            -p ManagedOOMSwap -p ManagedOOMMemoryPressure -- "$unit")" || return 1
        swap="$(get_property_from_output "$props" ManagedOOMSwap)" || return 1
        pressure="$(get_property_from_output "$props" ManagedOOMMemoryPressure)" || return 1
        printf '%-44s ManagedOOMSwap=%-5s ManagedOOMMemoryPressure=%s\n' "$unit" "$swap" "$pressure"
        [[ "$swap" == auto && "$pressure" == auto ]] || {
            log "ERROR: loaded user slice $unit is not auto/auto."
            return 1
        }
    done < <(systemctl --user --no-pager list-units --all --type=slice --no-legend | awk '$1 ~ /\.slice$/ { print $1 }')
    (( found_app == 1 )) || {
        log 'ERROR: app.slice is not loaded in the user manager.'
        return 1
    }
}

verify_user_scopes() {
    local root unit props cgroup swap pressure
    local found=0
    root="$(get_user_root_cgroup)" || return 1

    log 'Checking loaded app-*.scope units use ManagedOOMSwap=auto and ManagedOOMMemoryPressure=auto.'
    while IFS= read -r unit; do
        [[ -n "$unit" ]] || continue
        [[ "$unit" == app-*.scope ]] || continue

        props="$(systemctl --user --no-pager show \
            -p ControlGroup -p ManagedOOMSwap -p ManagedOOMMemoryPressure -- "$unit")" || return 1
        cgroup="$(get_property_from_output "$props" ControlGroup)" || return 1
        [[ "$cgroup" == "$root"/* ]] || continue

        swap="$(get_property_from_output "$props" ManagedOOMSwap)" || return 1
        pressure="$(get_property_from_output "$props" ManagedOOMMemoryPressure)" || return 1
        printf '%-58s ManagedOOMSwap=%-5s ManagedOOMMemoryPressure=%s\n' "$unit" "$swap" "$pressure"
        ((found += 1))

        if [[ "$swap" != auto || "$pressure" != auto ]]; then
            log "ERROR: active scope $unit is still an independent OOMD monitor. The transaction will roll back. Close this application/surface, rerun --install while it is closed, then launch it again after installation succeeds."
            return 1
        fi
    done < <(systemctl --user --no-pager list-units --all --type=scope --no-legend --plain | awk 'NF { print $1 }')

    log "Verified $found active app-*.scope unit(s) under this user manager: all are auto/auto."
}

verify_effective() {
    local root_props root_swap root_mem app_swap app_mem app_limit app_duration
    root_props="$(systemctl --user --no-pager show -p ManagedOOMSwap -p ManagedOOMMemoryPressure -- -.slice)" || return 1
    root_swap="$(get_property_from_output "$root_props" ManagedOOMSwap)" || return 1
    root_mem="$(get_property_from_output "$root_props" ManagedOOMMemoryPressure)" || return 1
    app_swap="$(systemctl --user --no-pager show app.slice -p ManagedOOMSwap --value)"
    app_mem="$(systemctl --user --no-pager show app.slice -p ManagedOOMMemoryPressure --value)"
    app_limit="$(systemctl --user --no-pager show app.slice -p ManagedOOMMemoryPressureLimit --value)"
    app_duration="$(systemctl --user --no-pager show app.slice -p ManagedOOMMemoryPressureDurationUSec --value)"

    printf '\n========== EFFECTIVE POLICY CHECK =========\n'
    printf 'user manager root: ManagedOOMSwap=%s ManagedOOMMemoryPressure=%s\n' "$root_swap" "$root_mem"
    # systemctl show exposes the normalized *USec property name*, but formats
    # the value as a human-readable timespan (e.g. "10s"), not necessarily as
    # the raw integer 10000000. Accept both representations for portability.
    printf 'app.slice:         ManagedOOMSwap=%s ManagedOOMMemoryPressure=%s Limit=%s Duration=%s\n' \
        "$app_swap" "$app_mem" "$app_limit" "$app_duration"

    [[ "$root_swap" == auto && "$root_mem" == auto ]] || return 1
    [[ "$app_swap" == auto && "$app_mem" == kill ]] || return 1
    # systemctl show exposes ManagedOOMMemoryPressureLimit as uint32 fixed-point:
    # 60% of UINT32_MAX = 2576980377.
    [[ "$app_limit" == 2576980377 ]] || return 1
    case "$app_duration" in
        10s|10000000) ;;
        *)
            log "ERROR: expected a 10-second memory-pressure duration; systemctl returned '$app_duration'."
            return 1
            ;;
    esac

    check_system_ancestors || return 1
    verify_user_slices || return 1
    verify_user_scopes || return 1
    verify_oomctl_topology || return 1
}

write_manifest() {
    local state="$1" base_action="$2" app_action="$3" scope_action="$4" tmp
    tmp="$(mktemp "$STATE_DIR/.06-oomd-manifest.XXXXXX")" || return 1
    {
        printf 'FORMAT=%s\n' "$MANIFEST_FORMAT_CURRENT"
        printf 'STATE=%s\n' "$state"
        printf 'BASE_ACTION=%s\n' "$base_action"
        printf 'APP_ACTION=%s\n' "$app_action"
        printf 'SCOPE_ACTION=%s\n' "$scope_action"
        printf 'BASE_SHA256=%s\n' "$BASE_SHA"
        printf 'APP_SHA256=%s\n' "$APP_SHA"
        printf 'SCOPE_SHA256=%s\n' "$SCOPE_SHA"
    } > "$tmp" || { /usr/bin/rm -f -- "$tmp"; return 1; }
    chmod 600 "$tmp" || { /usr/bin/rm -f -- "$tmp"; return 1; }
    mv -f -- "$tmp" "$MANIFEST" || { /usr/bin/rm -f -- "$tmp"; return 1; }
}

MANIFEST_FORMAT=''
MANIFEST_STATE=''
MANIFEST_BASE_ACTION=''
MANIFEST_APP_ACTION=''
MANIFEST_SCOPE_ACTION='NONE'
MANIFEST_BASE_SHA=''
MANIFEST_APP_SHA=''
MANIFEST_SCOPE_SHA=''
MANIFEST_APP_EXPECTED=''

load_manifest() {
    [[ -f "$MANIFEST" && ! -L "$MANIFEST" ]] || return 1
    local key value
    local -A fields=()
    while IFS='=' read -r key value || [[ -n "${key:-}" ]]; do
        [[ -n "${key:-}" ]] || continue
        [[ -z "${fields[$key]+present}" ]] || return 1
        case "$key" in
            FORMAT|STATE|BASE_ACTION|APP_ACTION|SCOPE_ACTION|BASE_SHA256|APP_SHA256|SCOPE_SHA256)
                fields["$key"]="$value" ;;
            *) return 1 ;;
        esac
    done < "$MANIFEST"

    [[ -n "${fields[FORMAT]:-}" ]] || return 1
    MANIFEST_FORMAT="${fields[FORMAT]}"
    [[ "$MANIFEST_FORMAT" == 1 || "$MANIFEST_FORMAT" == 2 || "$MANIFEST_FORMAT" == "$MANIFEST_FORMAT_CURRENT" ]] || return 1

    if [[ "$MANIFEST_FORMAT" == "$MANIFEST_FORMAT_CURRENT" ]]; then
        [[ "${#fields[@]}" -eq 8 ]] || return 1
        MANIFEST_SCOPE_ACTION="${fields[SCOPE_ACTION]:-}"
        MANIFEST_SCOPE_SHA="${fields[SCOPE_SHA256]:-}"
        [[ "$MANIFEST_SCOPE_ACTION" == CREATE || "$MANIFEST_SCOPE_ACTION" == KEEP ]] || return 1
        [[ "$MANIFEST_SCOPE_SHA" == "$SCOPE_SHA" ]] || return 1
    else
        [[ "${#fields[@]}" -eq 6 ]] || return 1
        MANIFEST_SCOPE_ACTION=NONE
        MANIFEST_SCOPE_SHA=''
    fi

    MANIFEST_STATE="${fields[STATE]:-}"
    MANIFEST_BASE_ACTION="${fields[BASE_ACTION]:-}"
    MANIFEST_APP_ACTION="${fields[APP_ACTION]:-}"
    MANIFEST_BASE_SHA="${fields[BASE_SHA256]:-}"
    MANIFEST_APP_SHA="${fields[APP_SHA256]:-}"

    [[ "$MANIFEST_STATE" == PREPARED || "$MANIFEST_STATE" == COMMITTED ]] || return 1
    [[ "$MANIFEST_BASE_ACTION" == CREATE || "$MANIFEST_BASE_ACTION" == KEEP ]] || return 1
    [[ "$MANIFEST_APP_ACTION" == CREATE || "$MANIFEST_APP_ACTION" == KEEP ]] || return 1
    [[ "$MANIFEST_BASE_SHA" == "$BASE_SHA" ]] || return 1

    if [[ "$MANIFEST_FORMAT" == "$MANIFEST_FORMAT_CURRENT" ]]; then
        [[ "$MANIFEST_APP_SHA" == "$APP_SHA" ]] || return 1
        MANIFEST_APP_EXPECTED="$APP_CONTENT"
    elif [[ "$MANIFEST_APP_SHA" == "$APP_SHA" ]]; then
        MANIFEST_APP_EXPECTED="$APP_CONTENT"
    elif [[ "$MANIFEST_APP_SHA" == "$APP_V1_30S_SHA" ]]; then
        MANIFEST_APP_EXPECTED="$APP_CONTENT_V1_30S"
    else
        return 1
    fi
}

replace_file_atomically() {
    local path="$1" content="$2" dir tmp mode
    dir="$(dirname -- "$path")"
    mode="$(stat -c '%a' -- "$path")" || return 1
    tmp="$(mktemp "$dir/.06-oomd-migrate.XXXXXX")" || return 1
    if ! printf '%s' "$content" > "$tmp"; then
        /usr/bin/rm -f -- "$tmp"
        return 1
    fi
    chmod "$mode" "$tmp" || { /usr/bin/rm -f -- "$tmp"; return 1; }
    if ! mv -f -- "$tmp" "$path"; then
        /usr/bin/rm -f -- "$tmp"
        return 1
    fi
    [[ "$(file_state "$path" "$content")" == exact ]]
}

migrate_legacy_manifest_if_needed() {
    load_manifest || die 'Manifest is missing, malformed, or has unexpected hashes; refusing migration.'
    [[ "$MANIFEST_FORMAT" != "$MANIFEST_FORMAT_CURRENT" ]] || return 0

    log "Found a valid FORMAT=$MANIFEST_FORMAT manifest; migrating it to FORMAT=$MANIFEST_FORMAT_CURRENT with the generic scope policy."
    if [[ "$MANIFEST_STATE" == PREPARED ]]; then
        log 'The legacy manifest records an interrupted transaction; rolling back only unchanged script-created files before continuing.'
        rollback_files || die 'Could not safely roll back the interrupted legacy transaction.'
        return 2
    fi

    [[ "$(file_state "$BASE_FILE" "$BASE_CONTENT")" == exact ]] || \
        die "Legacy manifest baseline is missing or changed: $BASE_FILE"

    if [[ "$MANIFEST_APP_SHA" == "$APP_V1_30S_SHA" ]]; then
        if [[ "$MANIFEST_APP_ACTION" == KEEP ]]; then
            die "The legacy app drop-in was pre-existing (KEEP) and still uses 30s. It will not be modified automatically: $APP_FILE. Review that user-owned file manually."
        fi
        local legacy_state current_state
        legacy_state="$(file_state "$APP_FILE" "$APP_CONTENT_V1_30S")"
        current_state="$(file_state "$APP_FILE" "$APP_CONTENT")"
        if [[ "$legacy_state" == exact ]]; then
            log 'Migrating the script-owned app.slice drop-in from 30s to 10s.'
            replace_file_atomically "$APP_FILE" "$APP_CONTENT" || die 'Could not atomically migrate the legacy app.slice drop-in.'
        elif [[ "$current_state" == exact ]]; then
            log 'The app drop-in already contains the 10s payload; completing interrupted migration.'
        else
            die "Legacy script-owned app drop-in is missing or has unexpected content: $APP_FILE"
        fi
    else
        [[ "$(file_state "$APP_FILE" "$APP_CONTENT")" == exact ]] || \
            die "Legacy manifest app drop-in is missing or changed: $APP_FILE"
    fi

    local scope_state scope_action
    scope_state="$(file_state "$SCOPE_FILE" "$SCOPE_CONTENT")"
    case "$scope_state" in
        exact) scope_action=KEEP ;;
        missing) scope_action=CREATE ;;
        *) die "Refusing to adopt or overwrite unexpected scope policy path ($scope_state): $SCOPE_FILE" ;;
    esac

    # Record the scope action before creating the new file. The old manifest
    # remains recoverable until the FORMAT=3 commit is written.
    write_manifest PREPARED "$MANIFEST_BASE_ACTION" "$MANIFEST_APP_ACTION" "$scope_action" || \
        die 'Could not write FORMAT=3 migration manifest.'

    if [[ "$scope_action" == CREATE ]]; then
        install_file "$SCOPE_FILE" "$SCOPE_CONTENT" || {
            log 'Could not install generic scope policy during manifest migration; rolling back managed files.'
            rollback_files || true
            die 'Scope policy migration failed.'
        }
    fi

    systemctl --user --no-pager daemon-reload || {
        log 'daemon-reload failed during manifest migration; attempting rollback.'
        rollback_files || true
        die 'daemon-reload failed during manifest migration.'
    }
    if ! verify_effective; then
        log 'Migrated policy verification failed; attempting safe rollback.'
        rollback_files || true
        die 'Legacy policy migration could not be verified.'
    fi

    write_manifest COMMITTED "$MANIFEST_BASE_ACTION" "$MANIFEST_APP_ACTION" "$scope_action" || \
        die 'The migrated policy is active, but the FORMAT=3 manifest could not be committed.'
    log 'Manifest successfully migrated to FORMAT=3.'
}

install_file() {
    local path="$1" content="$2" dir tmp
    dir="$(dirname -- "$path")"
    install -d -m 0755 -- "$dir"
    tmp="$(mktemp "$dir/.06-oomd.XXXXXX")" || return 1
    if ! printf '%s' "$content" > "$tmp"; then
        /usr/bin/rm -f -- "$tmp"
        return 1
    fi
    chmod 0644 "$tmp" || { /usr/bin/rm -f -- "$tmp"; return 1; }
    if ! mv -n -- "$tmp" "$path"; then
        /usr/bin/rm -f -- "$tmp"
        return 1
    fi
    # mv -n may leave the temporary file when another process created the target.
    if [[ -e "$tmp" ]]; then
        /usr/bin/rm -f -- "$tmp"
        [[ "$(file_state "$path" "$content")" == exact ]]
        return
    fi
    [[ "$(file_state "$path" "$content")" == exact ]]
}

remove_created_file() {
    local path="$1" action="$2" expected="$3" current
    [[ "$action" == CREATE ]] || return 0
    current="$(file_state "$path" "$expected")"
    if [[ "$current" == missing ]]; then
        log "Already absent: $path"
        return 0
    fi
    [[ "$current" == exact ]] || {
        log "WARNING: preserving changed or unexpected file during rollback: $path"
        return 1
    }
    /usr/bin/rm -f -- "$path" || return 1
    log "Removed script-created file: $path"
}

remove_created_app_file() {
    [[ "$MANIFEST_APP_ACTION" == CREATE ]] || return 0
    if [[ "$MANIFEST_FORMAT" == 1 && "$MANIFEST_APP_SHA" == "$APP_V1_30S_SHA" ]]; then
        local current
        current="$(file_state_either "$APP_FILE" "$APP_CONTENT_V1_30S" "$APP_CONTENT")"
        if [[ "$current" == missing ]]; then
            log "Already absent: $APP_FILE"
            return 0
        fi
        [[ "$current" == exact-a || "$current" == exact-b ]] || {
            log "WARNING: preserving changed or unexpected legacy app drop-in during rollback: $APP_FILE"
            return 1
        }
        /usr/bin/rm -f -- "$APP_FILE" || return 1
        log "Removed script-created legacy app file: $APP_FILE"
        return 0
    fi
    remove_created_file "$APP_FILE" "$MANIFEST_APP_ACTION" "$APP_CONTENT"
}

remove_created_scope_file() {
    [[ "$MANIFEST_FORMAT" == "$MANIFEST_FORMAT_CURRENT" ]] || return 0
    remove_created_file "$SCOPE_FILE" "$MANIFEST_SCOPE_ACTION" "$SCOPE_CONTENT"
}

rollback_files() {
    load_manifest || die 'Manifest is missing, malformed, or has unexpected hashes; refusing rollback.'
    local state="$MANIFEST_STATE" base_action="$MANIFEST_BASE_ACTION"
    local base_state app_state scope_state
    log "Rolling back 06 OOMD tuning (manifest format=$MANIFEST_FORMAT state=$state)."

    # Preflight every script-created file before removing any of them.
    if [[ "$base_action" == CREATE ]]; then
        base_state="$(file_state "$BASE_FILE" "$BASE_CONTENT")"
        [[ "$base_state" == missing || "$base_state" == exact ]] || {
            log "WARNING: preserving the complete transaction; baseline was changed or replaced: $BASE_FILE"
            return 1
        }
    fi

    if [[ "$MANIFEST_APP_ACTION" == CREATE ]]; then
        if [[ "$MANIFEST_APP_SHA" == "$APP_V1_30S_SHA" ]]; then
            app_state="$(file_state_either "$APP_FILE" "$APP_CONTENT_V1_30S" "$APP_CONTENT")"
            [[ "$app_state" == missing || "$app_state" == exact-a || "$app_state" == exact-b ]] || {
                log "WARNING: preserving the complete transaction; legacy app drop-in was changed or replaced: $APP_FILE"
                return 1
            }
        else
            app_state="$(file_state "$APP_FILE" "$APP_CONTENT")"
            [[ "$app_state" == missing || "$app_state" == exact ]] || {
                log "WARNING: preserving the complete transaction; app drop-in was changed or replaced: $APP_FILE"
                return 1
            }
        fi
    fi

    if [[ "$MANIFEST_FORMAT" == "$MANIFEST_FORMAT_CURRENT" && "$MANIFEST_SCOPE_ACTION" == CREATE ]]; then
        scope_state="$(file_state "$SCOPE_FILE" "$SCOPE_CONTENT")"
        [[ "$scope_state" == missing || "$scope_state" == exact ]] || {
            log "WARNING: preserving the complete transaction; scope drop-in was changed or replaced: $SCOPE_FILE"
            return 1
        }
    fi

    remove_created_scope_file || return 1
    remove_created_app_file || return 1
    remove_created_file "$BASE_FILE" "$base_action" "$BASE_CONTENT" || return 1

    systemctl --user --no-pager daemon-reload || {
        log 'Rollback files were removed, but daemon-reload failed. The manifest is retained so rollback can be retried.'
        return 1
    }
    /usr/bin/rm -f -- "$MANIFEST"
    log 'Rollback completed. CachyOS vendor OOMD defaults are active again for user slices and app scopes.'
}

validate_target_paths() {
    local state
    state="$(file_state "$BASE_FILE" "$BASE_CONTENT")"
    [[ "$state" == missing || "$state" == exact ]] || die "Refusing to overwrite unexpected baseline path ($state): $BASE_FILE"
    state="$(file_state "$APP_FILE" "$APP_CONTENT")"
    [[ "$state" == missing || "$state" == exact ]] || die "Refusing to overwrite unexpected app-policy path ($state): $APP_FILE"
    state="$(file_state "$SCOPE_FILE" "$SCOPE_CONTENT")"
    [[ "$state" == missing || "$state" == exact ]] || die "Refusing to overwrite unexpected scope-policy path ($state): $SCOPE_FILE"
}

validate_dry_run_with_manifest() {
    local base_state app_state scope_state
    load_manifest || die 'An existing manifest is malformed or belongs to an unsupported configuration; refusing dry-run.'

    base_state="$(file_state "$BASE_FILE" "$BASE_CONTENT")"
    app_state="$(file_state "$APP_FILE" "$MANIFEST_APP_EXPECTED")"
    scope_state="$(file_state "$SCOPE_FILE" "$SCOPE_CONTENT")"

    if [[ "$MANIFEST_STATE" == COMMITTED ]]; then
        [[ "$base_state" == exact ]] || die "Committed manifest baseline is missing or changed: $BASE_FILE"
        if [[ "$MANIFEST_FORMAT" == 1 && "$MANIFEST_APP_SHA" == "$APP_V1_30S_SHA" && "$MANIFEST_APP_ACTION" == KEEP && "$app_state" == exact ]]; then
            die "The legacy app drop-in is user-owned (KEEP) and still uses 30s; automatic migration will not modify it: $APP_FILE"
        fi
        if [[ "$app_state" != exact ]]; then
            if [[ "$MANIFEST_FORMAT" != "$MANIFEST_FORMAT_CURRENT" && "$MANIFEST_APP_SHA" == "$APP_V1_30S_SHA" && "$MANIFEST_APP_ACTION" == CREATE && "$(file_state "$APP_FILE" "$APP_CONTENT")" == exact ]]; then
                log 'Legacy app drop-in already contains the new 10s payload; install can finish the manifest migration.'
            else
                die "Committed manifest app drop-in is missing or changed: $APP_FILE"
            fi
        fi
        if [[ "$MANIFEST_FORMAT" == "$MANIFEST_FORMAT_CURRENT" ]]; then
            [[ "$scope_state" == exact ]] || die "Committed manifest scope drop-in is missing or changed: $SCOPE_FILE"
        else
            [[ "$scope_state" == missing || "$scope_state" == exact ]] || die "Unexpected scope drop-in blocks legacy manifest migration: $SCOPE_FILE"
        fi
    else
        # PREPARED means a previous install was interrupted. The install path
        # will roll back only unchanged CREATE files before starting again.
        [[ "$base_state" == missing || "$base_state" == exact ]] || die "Interrupted transaction has an unexpected baseline file: $BASE_FILE"
        if [[ "$MANIFEST_APP_ACTION" == CREATE ]]; then
            [[ "$app_state" == missing || "$app_state" == exact || "$(file_state "$APP_FILE" "$APP_CONTENT")" == exact ]] || \
                die "Interrupted transaction has an unexpected app file: $APP_FILE"
        else
            [[ "$app_state" == exact ]] || die "Interrupted transaction's KEEP app file changed: $APP_FILE"
        fi
        if [[ "$MANIFEST_FORMAT" == "$MANIFEST_FORMAT_CURRENT" && "$MANIFEST_SCOPE_ACTION" == CREATE ]]; then
            [[ "$scope_state" == missing || "$scope_state" == exact ]] || die "Interrupted transaction has an unexpected scope file: $SCOPE_FILE"
        elif [[ "$MANIFEST_FORMAT" == "$MANIFEST_FORMAT_CURRENT" ]]; then
            [[ "$scope_state" == exact ]] || die "Interrupted transaction's KEEP scope file changed: $SCOPE_FILE"
        else
            [[ "$scope_state" == missing || "$scope_state" == exact ]] || die "Unexpected scope path blocks legacy migration: $SCOPE_FILE"
        fi
    fi
}

log "Starting $SCRIPT_NAME (mode=$MODE)"
log "User manager drop-in: $BASE_FILE"
log "App monitor drop-in:  $APP_FILE"
log "Manifest:             $MANIFEST"
log "Log:                  $LOG_FILE"

case "$MODE" in
    --status)
        printf 'BASE FILE: %s\n' "$(file_state "$BASE_FILE" "$BASE_CONTENT")"
        printf 'APP FILE:   %s\n' "$(file_state_either "$APP_FILE" "$APP_CONTENT" "$APP_CONTENT_V1_30S")"
        printf 'SCOPE FILE: %s\n' "$(file_state "$SCOPE_FILE" "$SCOPE_CONTENT")"
        if [[ -e "$MANIFEST" ]]; then
            if load_manifest; then
                log "Manifest: valid (format=$MANIFEST_FORMAT state=$MANIFEST_STATE)."
                if [[ "$MANIFEST_FORMAT" != "$MANIFEST_FORMAT_CURRENT" ]]; then
                    log "Manifest migration to FORMAT=$MANIFEST_FORMAT_CURRENT is pending; --install performs a guarded migration."
                fi
                cat "$MANIFEST"
            else
                log 'WARNING: manifest exists but is invalid or does not match a supported configuration.'
            fi
        else
            log 'Manifest: absent.'
        fi
        show_effective || log 'WARNING: could not query every effective property.'
        check_system_ancestors || log 'WARNING: one or more system-manager ancestors are not auto/auto.'
        show_oomctl || log 'WARNING: could not query oomctl.'
        exit 0
        ;;
    --dry-run)
        check_system_ancestors || die 'System-manager ancestor preflight failed; no configuration was changed.'
        if [[ -e "$MANIFEST" ]]; then
            validate_dry_run_with_manifest
            if [[ "$MANIFEST_FORMAT" != "$MANIFEST_FORMAT_CURRENT" ]]; then
                log "A legacy FORMAT=$MANIFEST_FORMAT manifest exists; --install will migrate it to FORMAT=$MANIFEST_FORMAT_CURRENT."
            else
                log "A FORMAT=$MANIFEST_FORMAT_CURRENT manifest exists (state=$MANIFEST_STATE)."
            fi
        else
            validate_target_paths
        fi
        log 'DRY RUN: no managed drop-ins or systemd properties changed (the diagnostic log/lock may be updated).'
        log 'Would install the generic slice baseline (OOM swap=auto, memory-pressure=auto).'
        log 'Would enable memory-pressure monitoring only at app.slice (60% for 10s; swap=auto).'
        log 'Would neutralize individual OOMD monitoring on all app-*.scope units (swap=auto; memory-pressure=auto).'
        log "  $BASE_FILE"
        printf '%s' "$BASE_CONTENT"
        log "  $APP_FILE"
        printf '%s' "$APP_CONTENT"
        log "  $SCOPE_FILE"
        printf '%s' "$SCOPE_CONTENT"
        exit 0
        ;;
    --rollback)
        rollback_files
        exit 0
        ;;
    install) ;;
esac

# Install mode: verify system-side ancestry before touching user drop-ins.
check_system_ancestors || die 'System-manager ancestor preflight failed; refusing to install.'

# Recover or migrate a previous transaction before calculating a new plan.
if [[ -e "$MANIFEST" ]]; then
    load_manifest || die 'An existing manifest is malformed or belongs to an unsupported script version. Inspect it; refusing to overwrite.'
    if [[ "$MANIFEST_STATE" == PREPARED ]]; then
        log 'Found an interrupted PREPARED transaction; safely rolling it back before retrying installation.'
        rollback_files || die 'Could not safely recover the interrupted transaction.'
    elif [[ "$MANIFEST_FORMAT" != "$MANIFEST_FORMAT_CURRENT" ]]; then
        migrate_legacy_manifest_if_needed
        [[ "$(file_state "$BASE_FILE" "$BASE_CONTENT")" == exact ]] || die "Migrated baseline file is missing or changed: $BASE_FILE"
        [[ "$(file_state "$APP_FILE" "$APP_CONTENT")" == exact ]] || die "Migrated app monitor file is missing or changed: $APP_FILE"
        [[ "$(file_state "$SCOPE_FILE" "$SCOPE_CONTENT")" == exact ]] || die "Migrated scope policy file is missing or changed: $SCOPE_FILE"
        systemctl --user --no-pager daemon-reload || die 'systemctl --user --no-pager daemon-reload failed after manifest migration.'
        verify_effective || die 'Migrated OOMD policy or actual topology does not match the expected configuration.'
        show_effective
        show_oomctl
        log 'SUCCESS: legacy OOMD policy and manifest migrated and verified; original CREATE/KEEP ownership was preserved.'
        exit 0
    else
        log 'A valid FORMAT=3 COMMITTED manifest already exists; verifying the existing installation.'
        [[ "$(file_state "$BASE_FILE" "$BASE_CONTENT")" == exact ]] || die "Managed baseline file is missing or changed: $BASE_FILE"
        [[ "$(file_state "$APP_FILE" "$APP_CONTENT")" == exact ]] || die "Managed app monitor file is missing or changed: $APP_FILE"
        [[ "$(file_state "$SCOPE_FILE" "$SCOPE_CONTENT")" == exact ]] || die "Managed scope policy file is missing or changed: $SCOPE_FILE"
        systemctl --user --no-pager daemon-reload || die 'systemctl --user --no-pager daemon-reload failed.'
        verify_effective || die 'Effective properties or actual OOMD topology do not match the managed configuration.'
        show_effective
        show_oomctl
        log 'SUCCESS: existing OOMD policy verified.'
        exit 0
    fi
fi

base_state="$(file_state "$BASE_FILE" "$BASE_CONTENT")"
app_state="$(file_state "$APP_FILE" "$APP_CONTENT")"
scope_state="$(file_state "$SCOPE_FILE" "$SCOPE_CONTENT")"
case "$base_state" in exact) base_action=KEEP ;; missing) base_action=CREATE ;; *) die "Refusing to overwrite unexpected baseline path ($base_state): $BASE_FILE" ;; esac
case "$app_state" in exact) app_action=KEEP ;; missing) app_action=CREATE ;; *) die "Refusing to overwrite unexpected app policy path ($app_state): $APP_FILE" ;; esac
case "$scope_state" in exact) scope_action=KEEP ;; missing) scope_action=CREATE ;; *) die "Refusing to overwrite unexpected scope policy path ($scope_state): $SCOPE_FILE" ;; esac

log "Preflight passed (baseline=$base_action; app-policy=$app_action; scope-policy=$scope_action)."
write_manifest PREPARED "$base_action" "$app_action" "$scope_action" || die 'Could not write transaction manifest.'

install_failed=0
if [[ "$base_action" == CREATE ]]; then
    install_file "$BASE_FILE" "$BASE_CONTENT" || install_failed=1
fi
if (( install_failed == 0 )) && [[ "$app_action" == CREATE ]]; then
    install_file "$APP_FILE" "$APP_CONTENT" || install_failed=1
fi
if (( install_failed == 0 )) && [[ "$scope_action" == CREATE ]]; then
    install_file "$SCOPE_FILE" "$SCOPE_CONTENT" || install_failed=1
fi
if (( install_failed != 0 )); then
    log 'Installation failed while creating drop-ins; attempting safe rollback.'
    rollback_files || true
    die 'Could not install all OOMD drop-ins.'
fi

systemctl --user --no-pager daemon-reload || {
    log 'User manager daemon-reload failed; attempting safe rollback.'
    rollback_files || true
    die 'systemctl --user --no-pager daemon-reload failed.'
}

if ! verify_effective; then
    log 'Effective properties or OOMD topology did not match the target policy; attempting safe rollback.'
    rollback_files || true
    die 'OOMD policy verification failed; no unverified policy was intentionally retained.'
fi

write_manifest COMMITTED "$base_action" "$app_action" "$scope_action" || die 'Configuration is active, but the committed manifest could not be written; the PREPARED manifest is retained for safe recovery.'

show_effective
show_oomctl

log 'SUCCESS: system-manager ancestors remain auto/auto; app.slice is the sole user-app memory-pressure monitor; app-*.scope units are auto/auto.'
log 'Swap-based OOMD monitoring is disabled for this user-manager tree; pressure monitoring remains active at app.slice (60% for 10s). Generic app-.scope policy disables individual scope monitoring.'
log 'No MemoryLow, CPU, I/O, system-manager, or vendor configuration was changed.'
