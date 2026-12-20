#!/usr/bin/env bash
# Incremental setup runner for ~/.config/hypr/setup/src/.
# Supports direct-child Bash (.sh) and Python (.py) setup steps.
# Only direct-child setup steps are scanned. The dangerous/ subdirectory is excluded;
# data/, docs/, log/, tests/ and tools/ are sibling directories outside src/.
set -Eeuo pipefail

if [[ -z "${HOME:-}" || ! -d "$HOME" ]]; then
    printf 'setup: HOME is unset or does not exist.\n' >&2
    exit 1
fi

SELF="$(readlink -f -- "${BASH_SOURCE[0]}")" || {
    printf 'setup: cannot resolve this script path.\n' >&2
    exit 1
}
SETUP_DIR="$(dirname -- "$SELF")"
STATE_DIR="$HOME/.local/state/hypr-setup"
MARKER="$STATE_DIR/machine-id"
LOG_FILE="$STATE_DIR/setup.log"
LOCK_FILE="$STATE_DIR/setup.lock"
SCRIPT_STATE_DIR="$STATE_DIR/completed-scripts"
RUNNER_VERSION_FILE="$STATE_DIR/runner-version"
RUNNER_VERSION=3

mkdir -p -- "$STATE_DIR" "$SCRIPT_STATE_DIR"
chmod 700 -- "$STATE_DIR" "$SCRIPT_STATE_DIR"

log() {
    local message="$*"
    printf '[%s] %s\n' "$(date '+%Y-%m-%d %H:%M:%S')" "$message" | tee -a "$LOG_FILE"
}

if [[ ! -r /etc/machine-id ]]; then
    printf 'setup: /etc/machine-id is missing or unreadable; refusing to run.\n' >&2
    exit 1
fi
MACHINE_ID="$(tr -d '[:space:]' < /etc/machine-id)"
if [[ ! "$MACHINE_ID" =~ ^[[:xdigit:]]{32}$ ]]; then
    printf 'setup: /etc/machine-id is not a valid 32-character machine ID; refusing to run.\n' >&2
    exit 1
fi
MACHINE_ID="${MACHINE_ID,,}"

exec 9>"$LOCK_FILE"
if ! flock -n 9; then
    log 'Another setup.sh instance is already running; exiting.'
    exit 0
fi

# Collect only direct-child setup steps. Sorting the combined list keeps .sh
# and .py steps in one deterministic lexical order (e.g. 01_, 02_, 06_).
# Helpers and data in dangerous/ and sibling directories ../data/, ../docs/,
# ../log/, ../tests/ and ../tools/ are deliberately excluded.
shopt -s nullglob
CANDIDATES=( "$SETUP_DIR"/*.sh "$SETUP_DIR"/*.py )
SCRIPTS=()
if (( ${#CANDIDATES[@]} > 0 )); then
    while IFS= read -r -d '' candidate; do
        [[ -f "$candidate" ]] || continue
        candidate_real="$(readlink -f -- "$candidate")" || continue
        [[ "$candidate_real" == "$SELF" ]] && continue
        SCRIPTS+=( "$candidate" )
    done < <(printf '%s\0' "${CANDIDATES[@]}" | sort -z)
fi

if (( ${#SCRIPTS[@]} == 0 )); then
    log "No direct-child .sh or .py setup steps found in $SETUP_DIR."
    exit 0
fi

previous_machine_id=''
if [[ -f "$MARKER" && -r "$MARKER" ]]; then
    previous_machine_id="$(tr -d '[:space:]' < "$MARKER")"
fi

if [[ -n "$previous_machine_id" && "$previous_machine_id" != "$MACHINE_ID" ]]; then
    log 'Installation ID changed; clearing per-step completion state for the new OS installation.'
    /usr/bin/rm -rf -- "$SCRIPT_STATE_DIR"
    mkdir -p -- "$SCRIPT_STATE_DIR"
    /usr/bin/rm -f -- "$RUNNER_VERSION_FILE"
fi

# One-time migration from the old machine-wide marker. The project logs show
# these historical steps had already completed before per-step hash tracking.
# Never adopt the sensitive/manual OOMD or application-policy steps here.
if [[ "$previous_machine_id" == "$MACHINE_ID" && ! -f "$RUNNER_VERSION_FILE" ]]; then
    log 'Migrating the old one-shot setup marker to per-step state.'
    LEGACY_COMPLETED=(
        '01_session_slice.sh'
        '02_session_memory_low.sh'
        '04_zram_memory_tuning.sh'
        '05_memory_sysctl.sh'
        '12_configurar-kando-session-slice.sh'
    )
    for legacy_name in "${LEGACY_COMPLETED[@]}"; do
        for script in "${SCRIPTS[@]}"; do
            if [[ "$(basename -- "$script")" == "$legacy_name" ]]; then
                hash="$(sha256sum -- "$script" | awk '{print $1}')"
                stamp="$SCRIPT_STATE_DIR/$legacy_name.sha256"
                printf '%s\n' "$hash" > "$stamp"
                chmod 600 "$stamp"
                log "Adopted previously completed step: $legacy_name"
                break
            fi
        done
    done
fi

printf '%s\n' "$RUNNER_VERSION" > "$RUNNER_VERSION_FILE"
chmod 600 "$RUNNER_VERSION_FILE"

is_manual_step() {
    local script="$1"
    # Only inspect the header; a documentation example later in the file must
    # not accidentally turn an otherwise automatic step into a manual one.
    grep -Fxq '# setup-runner: manual' <(sed -n '1,25p' "$script")
}

run_step() {
    local script="$1"
    case "$script" in
        *.sh) bash "$script" ;;
        *.py) python3 "$script" ;;
        *)
            printf 'ERROR: unsupported setup-step type: %s\n' "$script" >&2
            return 2
            ;;
    esac
}

log "Found ${#SCRIPTS[@]} direct-child setup step(s) in $SETUP_DIR (.sh and .py)."
FAILURES=()
MANUAL_STEPS=()

for script in "${SCRIPTS[@]}"; do
    name="$(basename -- "$script")"
    stamp="$SCRIPT_STATE_DIR/$name.sha256"

    # Manual steps are intentionally not executed or stamped, even when their
    # default mode is a dry-run. A preview must never count as installation.
    if is_manual_step "$script"; then
        log "Manual step (not executed or marked complete automatically): $name"
        MANUAL_STEPS+=( "$name" )
        continue
    fi

    current_hash="$(sha256sum -- "$script" | awk '{print $1}')"
    recorded_hash=''
    if [[ -f "$stamp" && -r "$stamp" ]]; then
        recorded_hash="$(tr -d '[:space:]' < "$stamp")"
    fi

    if [[ "$recorded_hash" == "$current_hash" ]]; then
        log "Already completed (unchanged): $name"
        continue
    fi

    if [[ -n "$recorded_hash" ]]; then
        log "Step changed since last successful run; re-running: $name"
    else
        log "New/incomplete setup step; running: $name"
    fi

    case "$script" in
        *.sh) log "Executing with Bash: $name" ;;
        *.py) log "Executing with Python 3: $name" ;;
    esac

    if [[ "$script" == *.py ]] && ! command -v python3 >/dev/null 2>&1; then
        status=127
        log "FAILED (exit $status): python3 is unavailable for $name"
        FAILURES+=( "$name (exit $status)" )
        continue
    fi

    if run_step "$script" >> "$LOG_FILE" 2>&1; then
        temp_stamp="$(mktemp "$SCRIPT_STATE_DIR/.${name}.XXXXXX")"
        printf '%s\n' "$current_hash" > "$temp_stamp"
        chmod 600 "$temp_stamp"
        mv -f -- "$temp_stamp" "$stamp"
        log "Succeeded: $name"
    else
        status=$?
        log "FAILED (exit $status): $name"
        FAILURES+=( "$name (exit $status)" )
    fi
done

if (( ${#FAILURES[@]} > 0 )); then
    log "${#FAILURES[@]} setup step(s) failed. Their completion stamps were not updated."
    for failure in "${FAILURES[@]}"; do
        log "  - $failure"
    done
    log "See log: $LOG_FILE"
    exit 1
fi

# Keep the legacy machine-id marker for compatibility with existing tooling.
temp_marker="$(mktemp "$STATE_DIR/.machine-id.XXXXXX")"
printf '%s\n' "$MACHINE_ID" > "$temp_marker"
chmod 600 "$temp_marker"
mv -f -- "$temp_marker" "$MARKER"

if (( ${#MANUAL_STEPS[@]} > 0 )); then
    log "All automatic setup steps completed successfully; ${#MANUAL_STEPS[@]} manual step(s) remain intentionally unexecuted:"
    for manual_step in "${MANUAL_STEPS[@]}"; do
        log "  - $manual_step"
    done
else
    log 'All setup steps are up to date and completed successfully.'
fi
log "Machine marker: $MARKER"
log "Per-step state: $SCRIPT_STATE_DIR"
log "Full log: $LOG_FILE"
exit 0
