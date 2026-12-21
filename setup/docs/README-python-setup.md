# Python setup foundation

This is the current implementation baseline for the CachyOS + Hyprland setup.
Run the commands below from the `setup/` directory.

## Current directory layout

- `src/`: installer steps and the Python runner.
- `src/setup_core/`: shared Python installer library.
- `data/app-policy.toml`: application placement catalogue used by phase 08.
- `tests/`: automated tests.
- `tools/migration/`: migration and validation collectors.
- `tools/info/`: numbered, privacy-restricted host information collectors.
- `docs/`: specifications, decisions and historical records.
- `log/migration/`: migration/validation execution reports.
- `log/info/`: sanitized host-information reports from `tools/info/`.

The main executables are `src/setup.py` (runner), `src/06_oomd_tuning.py`,
`src/02_session_memory_low.py` and `src/01_session_slice.py` (migrated installers),
and `src/08_app_policy.py` (specialized application-policy utility). The
application catalogue is outside `src/`, at `data/app-policy.toml`.

## Universal command contract

Every migrated Python installer component using the shared CLI accepts exactly one of:

- no option or `--dry-run`: preflight and show the plan; no configuration changes;
- `--status`: inspect managed files and effective state, read-only;
- `--install`: apply the component transaction, with visible output and any required explicit authorization;
- `--auto-install`: component-specific unattended behavior; it must never request credentials or prompts;
- `--rollback`: restore the captured pre-install file state (contents, mode, owner and group) recorded by the component manifest.

`--auto-install` must never call `pkexec`, read from stdin, inherit a terminal
for subprocesses, or request confirmation. Read-only modes also receive closed
stdin. A step needing administrative approval or explicit human approval must
fail before changing configuration. `--install` may use Polkit through an
explicit privileged helper where a later step requires it. Phase 02 is
deliberately stricter: `--auto-install` only validates when every target is
already exact; any CREATE plan is rejected before Polkit or file changes.

This component-level contract does not make the central runner unattended:
`src/setup.py` deliberately does not expose `--auto-install`. Legacy Bash
phases keep their existing command-line interfaces; the central runner passes
their fixed installation arguments from the allowlist rather than assuming
that every script has the same default mode.

## Shared library

`src/setup_core/` provides command parsing, logging, process execution, file
snapshots, locks, systemd access, privilege policy and journaled transactions.
The transaction layer refuses to overwrite an existing unowned file, checks
for out-of-band edits, applies writes atomically, validates effective state,
and rolls back automatically after a failed apply/validation.

The manifest schema is new (`schema: 1`) and is not compatible with development
manifest formats from the earlier Bash/Python scripts. No compatibility layer
is maintained by design.

## First migrated component

`src/06_oomd_tuning.py` manages only the three user-manager drop-ins from the
validated phase-06 policy. It does not change system-manager ancestors,
MemoryLow, CPU/I/O weights, vendor files, or `oomd.conf`.
The exact drop-in contents are preserved so an existing correct policy is
recognized as pre-existing instead of rewritten.

## Second migrated component: phase 02

`src/02_session_memory_low.py` preserves the five approved MemoryLow
drop-ins: three system-manager files and two user-manager files. The normal
user process coordinates the user transaction and a narrow root helper at
`/usr/libexec/hypr-setup/02_session_memory_low_helper.py`. That helper
accepts only `apply` and `rollback`, derives the target UID from
`PKEXEC_UID`, and owns only the three fixed system-manager destinations.

The user coordinator, user-file transaction manifest and root helper journal
are separate records because they belong to different privilege domains.
The helper is installed only when at least one system-manager file needs to
be created. Existing exact files are kept. The old
`src/02_session_memory_low.sh` is now a non-executing stub.

On the current host, the policy is already installed and verified. Do not use
`--install` to test the migration; validate only with `--status` and
`--dry-run`.

## Third migrated component: phase 01

`src/01_session_slice.py` manages only
`~/.config/systemd/user/session.slice.d/10-desktop-responsiveness.conf`.
It preserves the exact approved properties `MemorySwapMax=0` and
`CPUWeight=500`, uses the shared `FileTransaction` manifest/rollback, and
validates both the effective systemd properties and the cgroup v2 files
`memory.swap.max` and `cpu.weight`.

The phase runs as the regular user and does not call Polkit. The persistent
drop-in is the source of truth; the component reloads the user manager and
checks the effective cgroup values rather than creating a separate
`set-property --runtime` override outside its transaction journal. The old
Bash implementation did issue that runtime command. Collector 004 initially
left three loaded DropInPaths unclassified because it compared them with the
collector process's XDG paths. Collector 005 subsequently examined every
loaded DropInPath containing `user.control`, regardless of origin.

The sanitized report
`log/info/003_fase01_user_control_completo_20261221T040633_387791Z.txt`
records a successful query: `session.slice` was loaded and active,
`NeedDaemonReload=no`, `MemorySwapMax=0`, `CPUWeight=500`, and zero
`user.control` DropInPaths across all inspected origins. This closes the
provenance investigation for the state observed at that timestamp only; the
six other DropInPaths were not inspected by this collector, and the report
does not prove historical or future absence. No override was removed or
recreated, and no phase-01 install or rollback was run. The temporary root
`NEXT.sh` used for this collection was removed before the documentation
commit. `src/01_session_slice.sh` remains a non-executing compatibility stub.

## Phase 04 — zram (Python migration)

The policy remains unchanged and persistent for the next boot:

```ini
[zram0]
zram-size = min(ram / 2, 8192)
compression-algorithm = lzo-rle
swap-priority = 100
options = discard=pages
```

`src/04_zram_memory_tuning.py` implements `--dry-run`, `--status`,
`--install`, and `--rollback`. It runs as the regular user, validates the
private state/log paths, checks active `/dev/zram0` identity before and
after, confirms `lzo-rle` support, verifies the merged generator config, and
runs the real `zram-generator` with isolated `ZRAM_GENERATOR_ROOT` trees
before and after a change. It does not reset, stop, restart, resize or disable
the active zram device; the persistent setting is for the next boot only.

`src/04_zram_memory_tuning_helper.py` is a narrow privileged helper installed
through Polkit only when a new target file is needed. It accepts fixed
`apply`/`rollback` actions, uses a root-owned journal, creates the
configuration by atomic no-replace hard-link, and binds rollback to the
created inode/device, owner, mode, size and SHA-256. Existing exact config
without a journal is treated as pre-existing KEEP and never claimed by this
transaction. Divergent files and replaced objects are preserved. The legacy
`src/04_zram_memory_tuning.sh` is now a non-executing compatibility stub.

The runner registers the Python phase with explicit `--install`,
`--dry-run`, and `--status` arguments; the helper is included in the
fingerprint and Phase 05 depends on the new Python filename. Automated
isolated tests cover policy parity, create/keep, conflicts, identity-safe
rollback, symlinks, no-replace races and staging recovery. GitHub Actions validation at commit `2cdf153` completed successfully:
`compileall` passed and the full suite reported **106 tests**, including the
10 phase-04 transaction tests and six collector tests. The initial CI attempt
exposed a discovery-path issue in two existing test modules (`setup_core` was
not on `PYTHONPATH`); the workflow now sets `PYTHONPATH=setup/src`. Host
validation also passed in two separate sanitized runs: 41 Python sources
compiled in memory, all 106 tests passed, and phase-04 `--status` and
`--dry-run` both returned PASS. Neither run invoked install, rollback,
`pkexec`, daemon reload or active-zram controls. Both reports are preserved in
`log/info/`; the temporary `NEXT.sh` was removed after review.

## Phase 05 — sysctl and Udev audit (Python migration pending)

The approved values remain `vm.swappiness=1`, `vm.page-cluster=0`,
`vm.watermark_boost_factor=0`, `vm.watermark_scale_factor=125`,
`vm.dirty_background_bytes=67108864`, `vm.dirty_bytes=268435456`, and
`vm.dirty_writeback_centisecs=1500`. Preserve `vm.vfs_cache_pressure=50`.
The Udev rule reapplies swappiness only on the natural zram0 initialized
event, after the vendor `30-zram.rules` sets 150. Never modify vendor files,
run `sysctl --system`, write sysctls during install, or trigger Udev events.

The Bash audit identified a privileged-boundary problem: its inline helper
is created in a user-writable staging directory and executed directly by
`pkexec /usr/bin/bash`. The configuration payloads are checked by fixed
SHA-256, but the privileged program itself is not installed/authenticated in
a root-owned path. It also creates/chmods the user state directory and opens
the log before validating the complete path ancestry. Finally, the root
journal records hashes and owner/mode but not device/inode, so rollback
cannot distinguish an identical-content inode replacement.

The Python migration must use a fixed root-owned helper with verified
owner/mode/path ancestry and fixed `apply`/`rollback` actions. Its journal
must record device/inode, uid/gid, mode, size and SHA-256 for every CREATE
file, retain PREPARED/COMMITTED recovery state, and never claim KEEP files.
Rollback must preserve modified/replaced files and restore runtime sysctls
only if their current values still equal the managed targets. Preserve
merged `sysctl.d` and vendor Udev ordering checks, `udevadm verify`, staged
payload hashes, and stable `/dev/zram0` identity checks. Install is persistent
for next boot: no `sysctl -w`, `sysctl --system`, `udevadm trigger`, swapoff,
reset or restart of the live zram. `udevadm control --reload` may be retained
only when the managed Udev file is actually created/removed. Existing exact
configuration must be KEEP and never rewritten during migration.

## Automated validation

The repository workflow `.github/workflows/validate-setup.yml` runs on relevant pushes to `main`. It compiles Python sources and runs the complete `unittest` suite with `PYTHONPATH=setup/src`. The first run exposed a discovery-path issue in two existing test modules; setting the project source path fixed the invocation. The latest successful run recorded 106 passing tests. This CI is offline code validation only and does not replace the read-only checks on the CachyOS host.

## Runner

`src/setup.py` is the single orchestration entrypoint. It is not called by
the project itself at login or session startup; the user launches it manually.

**A manual call with no arguments starts the installation sequence.** The
runner presents every registered phase in order and asks for confirmation
before starting each one. Only an explicit affirmative answer runs a phase;
Enter or `n` skips it, and `q` stops the sequence. The runner requires both
stdin and stdout to be interactive terminals, so a call from an ordinary
non-interactive autostart cannot proceed.

Commands, from the `setup/` directory:

- `python src/setup.py`: interactive installation, with a separate prompt per phase.
- `python src/setup.py --install`: same interactive installation.
- `python src/setup.py --status`: read-only status for phases with a status mode.
- `python src/setup.py --dry-run`: dry-run for phases that implement a safe dry-run.
- `python src/setup.py --auto-install`: not supported by the central runner.
- `python src/setup.py --rollback`: not supported as a global operation.

The explicit installation registry currently contains:

1. `01_session_slice.py --install` — session responsiveness.
2. `02_session_memory_low.py --install` — session MemoryLow hierarchy (support helper is fingerprinted, not a separate phase).
3. `04_zram_memory_tuning.py --install` — persistent zram settings (privileged helper is fingerprinted, not a separate phase).
4. `05_memory_sysctl.sh install` — sysctl and udev settings.
5. `06_oomd_tuning.py --install` — OOMD policy.
6. `07_app_memory_slices.sh --install` — application slices and weights.
7. `08_app_policy.py sync --install` — synchronize the application catalogue.

The registry is an allowlist, not filesystem discovery. It excludes the
dangerous Btrfs swapfile operation, diagnostic tools, helper scripts, the
retired Bash runner, the retired Bash implementations of phases 01, 02 and 04,
and the duplicate legacy `06_oomd_tuning.sh` because phases 01, 02, 04 and 06
run through their Python implementations.

Some legacy phases do not implement a read-only `--status` or `--dry-run`
mode. The runner marks those modes as unavailable and does not launch those
scripts during inspection. During installation, it passes fixed arguments
for each registered phase and inherits the interactive terminal, allowing
the individual script or Polkit to request further authorization.

A failed phase stops the sequence; dependent phases are not run after a
prerequisite failure. Declining a phase does not silently count as success:
the runner lets the phase's own preflight validate whether its configuration
is already present before a dependent phase can complete.

`src/setup.sh` is a deprecated compatibility stub. It does not discover or
execute setup phases. It only prints the manual command for starting
`src/setup.py`. This stub affects only that versioned file; it does not
replace a separate older copy at `~/.config/hypr/setup/setup.sh`.

The runner does not implement global `--rollback` until it has a journal that
coordinates all registered phases. Use `--rollback` on an individual
component in the meantime.

The host startup configuration is outside the versioned project. The
autostart collector did not inspect the user's symlinked Hyprland directory,
so its empty result is not proof that no call exists. The user will remove
that local call manually; this repository does not edit the host's Hyprland
configuration. The root-level `NEXT.sh` used for the phase-01 user.control
collection was removed after report 003 was reviewed; no host command is
pending from that diagnostic. The earlier phase-02 recovery validation is
recorded in
`log/migration/008_validacao_fase02_recovery_20261221T021721Z.txt`.
That report records 23 focused phase-02 tests, 66 tests in the full suite,
compileall, `--status` and `--dry-run` all passing. No install,
auto-install or rollback mode was run on the host.

## Tests

Run from the `setup/` directory:

```sh
PYTHONPATH=src python -m unittest discover -s tests -v
python -m compileall -q src
```

The `PYTHONPATH=src` prefix makes `src/setup_core/` available to test modules.
The helper tests use temporary directories and simulated failures; they do
not alter the live systemd manager or the user's configuration. The collector `003_validar_fase01_session_slice.py` is the host validation
runner for tests, in-memory compilation, and phase-01/phase-02
`--status`/`--dry-run`. The phase-01 user.control provenance diagnostic in collector 005 is complete; no root-level `NEXT.sh` remains and no host command is pending. Neither collector may run `--install`, `--auto-install`, `--rollback`, `daemon-reload` or `set-property`.
