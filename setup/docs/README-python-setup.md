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
`src/05_memory_sysctl.py`, `src/02_session_memory_low.py` and `src/01_session_slice.py` (migrated installers),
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

The shared-library manifest schema is new (`schema: 1`) and is not compatible
with development manifests from earlier Bash/Python scripts. The phase-05 root
journal is a deliberate transition exception: the unprivileged component can
recognize the exact historical Bash `FORMAT=2` record for read-only
verification and a no-op install, but never converts or rewrites it. Because
that format lacks device/inode identity, automatic rollback is refused.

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

## Phase 05 — sysctl and Udev (Python migration; host validation passed)

The persistent policy remains:

- vm.swappiness=1
- vm.page-cluster=0
- vm.watermark_boost_factor=0
- vm.watermark_scale_factor=125
- vm.dirty_background_bytes=67108864
- vm.dirty_bytes=268435456
- vm.dirty_writeback_centisecs=1500

Preserve CachyOS vm.vfs_cache_pressure=50; it is not part of the managed
payload. The Udev rule reapplies swappiness=1 only on the natural zram0
initialized event after the vendor 30-zram.rules value 150. Do not modify
vendor files, write runtime sysctls during installation, run sysctl --system,
or trigger Udev events.

src/05_memory_sysctl.py implements --dry-run, --status, --install and
--rollback, and refuses --auto-install. It runs as the regular user and
validates HOME and all private state directories before logs/locks/staging.
Read-only modes do not invoke Polkit.

src/05_memory_sysctl_helper.py is a fixed root-only helper installed through
a SHA-256-authenticated, no-replace bootstrap. It lives at
/usr/libexec/hypr-setup/05_memory_sysctl_helper.py, accepts only
apply <token> or rollback, and derives fixed destinations itself. The
root-owned journal at
/var/lib/cachyos-hypr-setup/05-memory-sysctl.manifest records CREATE/KEEP,
device/inode, uid/gid, mode, size and SHA-256, the seven runtime baselines,
and a pending Udev reload state. The helper repeats the vendor zram/Udev
and collision checks under its global lock.

CREATE uses staged payloads and atomic no-replace hard-links. Existing exact
files are KEEP and are never claimed. Rollback removes only the exact
created inode and preserves an external replacement even if its content is
identical. Runtime values are restored only when they still equal the managed
targets. Udev is reloaded without triggering events and only when the rule
was actually created or removed. The current zram device is never reset,
stopped, restarted, resized or disabled.

The previous Bash implementation left a line-based FORMAT=2 root journal.
The Python reader recognizes only its exact legacy schema, validates all
fields and hashes against the current payload, and requires both target
files to remain exact and root-owned. Status/dry-run may validate that
committed state and install is a no-op. Rollback of this legacy journal
remains blocked because it contains no device/inode identity.

src/05_memory_sysctl.sh is a non-executing compatibility stub. The runner
registers the Python implementation, includes the privileged helper in its
fingerprint, and retains the phase-04 dependency. tests/test_phase05.py
covers policy payloads, parser behavior, CREATE/KEEP, conflicts, symlinks,
no-replace races, PREPARED recovery, inode replacement, partial rollback,
conditional runtime restoration and Udev reload behavior.

**Host validation: PASS.** The newest valid report is
log/info/006_fase05_diagnostico_somente_leitura_20261221T235644_797858Z.txt
(2026-12-21 23:56:44 UTC): 153 tests passed, the legacy journal was
classified as LEGACY_FORMAT_2_VALID_COMMITTED, and both --status and
--dry-run passed. The previous 23:47:32 report recorded 14 test errors;
it is preserved as an intermediate run and is not the final evidence.
Neither report records an install, rollback, Polkit call, sysctl write,
Udev reload/trigger, active-zram control or reboot. The journal was not
converted.

## Phase 07 — application slices (legacy Bash; migration pending)

The approved policy remains app.slice MemoryLow=2G,
app-graphical.slice MemoryLow=1G, and app-interactive.slice MemoryLow=1G,
CPUWeight=300, IOWeight=300. This script does not classify or move
applications; the specialized 08_app_policy.py catalogue remains the
source of truth for app units. Kando is in the catalogue's interactive
group and belongs to app-interactive.slice, not app-graphical.slice.

Static review found that the Bash FORMAT=2 manifest has hashes and
CREATE/KEEP flags but no device/inode identity. Content-only cleanup and
rollback cannot distinguish an externally replaced file with identical
bytes. The status path can also return success despite a failed effective
state display. Its dry-run may create/chmod the private state directory,
write the component log and truncate the lock file; it does not install
drop-ins or reload/start systemd units. Do not run --install or --rollback
to validate this legacy component.

The host collector tools/info/009_auditar_fase07_readonly.py checks Python
compilation, tests, Bash syntax, the Kando catalogue, sanitized drop-in and
manifest states, systemd properties, active cgroup memory.low and io.weight,
and phase-06 OOMD prerequisites. It checks the private state/log/lock paths
before invoking the legacy --dry-run and skips that invocation when those
paths are unsafe. Its report is written under log/info/ with prefix
007_fase07_auditoria_somente_leitura. No install/rollback or systemd
configuration write is part of the collection.

The collector's subprocess environment explicitly sets
XDG_RUNTIME_DIR=/run/user/<uid> and
DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/<uid>/bus for connections to the
user systemd manager. It does not inherit the full desktop environment or
record these values. The first host report returned USER_MANAGER_UNAVAILABLE
and UNAVAILABLE for systemd-derived checks; inspection found that the
collector itself had omitted both bus variables. Keep that report as
historical evidence, not as proof that the host manager was unavailable.
The corrected collection at
`log/info/007_fase07_auditoria_somente_leitura_20261222T004932_696124Z.txt`
(2026-12-22 00:49:32 UTC) confirms that the user manager, runtime preflight,
OOMD prerequisite, active cgroup memory.low/io.weight, and phase-07 dry-run
all pass. All three managed phase-07 drop-ins are exact, the legacy manifest
is valid/committed, and the Kando service/scope drop-ins remain exact with no
legacy scope override present. The manifest still lacks device/inode identity.
The newer host report
`log/info/007_fase07_auditoria_somente_leitura_20261222T011132_859375Z.txt`
(2026-12-22 01:11:32 UTC) records 176 tests with exit code 1 and four errors:
one in prepared-transaction recovery and three in phase-01 legacy-file/status
tests. The collector recognized the static test identifiers, but reported
their exception type as UNKNOWN because its pattern did not recognize the
module-qualified/indented exception line. The next diagnostic revision fixes
that extraction and records the runtime version. CI has passed all 176 tests
under its previous default Python, but Python 3.14 was not yet part of the
matrix; the revised workflow runs both 3.12 and 3.14 before requesting another
host collection.
The first CI for that diagnostic revision (run `50941478185`) passed
compileall and both Bash syntax checks, but two new collector tests failed:
the generated regex had over-escaped parentheses and the synthetic unittest
fixtures contained literal backslash-n sequences. The implementation and
host policy were not changed by that failure; the regex and fixtures are
corrected in the follow-up revision.
The corrected diagnostic collector is validated by GitHub Actions run
`50941895734`, job `157259803709`, for commit `41ba4ce`: both Bash
syntax checks and Python compileall passed, and the complete suite reported
**176 tests, OK**. This is automated code validation, not a replacement for
the host audit. The next diagnostic pass adds module-qualified exception
class recognition and records the Python version. GitHub Actions now runs the
suite under Python 3.12 and 3.14 to check the host's runtime generation.
The first matrix run for commit `65f6a05` (workflow `50943211114`) installed
both versions successfully, but both jobs failed only in the two newly added
collector parser tests. The four transaction/phase-01 tests named in the host
report passed (`ok`) in both matrix jobs. The parser/fixture failure came
from doubled backslashes in the generated regular expressions; the next
commit corrects those literals and reruns the matrix.
The corrected matrix completed successfully in workflow `50943498883`:
Python 3.12 job `157265172189` and Python 3.14 job `157265172758`
each passed both Bash syntax checks, compileall and the full suite with
**176 tests, OK**. Importantly, the four test identifiers from the CachyOS
report were `ok` in both jobs. The new collector therefore checks the same
Python 3.14 generation but the four host errors remain environment-specific;
their concrete exception classes are not yet known. No production code in
`setup_core/transaction.py` or `01_session_slice.py` has been changed to
mask or speculate about those failures. The next host collection is needed
to identify only the exception class names.

The documentation/status update in commit `fdbfa00` was also validated by
workflow `50943806906`: Python 3.12 job `157266197644` and Python 3.14
job `157266198154` both completed successfully, with Bash syntax checks,
compileall and **176 tests, OK**. The final host-preparation commit restores
`NEXT.sh` only after this successful intermediate CI.
Neither report records install, rollback, Polkit, persistent configuration
writes, runtime resource-control writes, daemon reload, or unit starts.

## Automated validation

The repository workflow `.github/workflows/validate-setup.yml` runs on relevant pushes to `main`. It checks `NEXT.sh` syntax when the entrypoint is present, the syntax of the legacy phase-07 Bash script, compiles Python sources and runs the complete `unittest` suite with `PYTHONPATH=setup/src`. The successful run for commit `4432b2b` (workflow `50932130446`, job `157226872503`) passed both Bash syntax checks, compileall and **172 tests, OK**, including the new phase-07 collector tests. This CI validates code only and does not replace the read-only checks on the CachyOS host; the phase-07 host report remains pending.

The follow-up environment correction in commit `a50ffa66` passed GitHub Actions run `50938440608`, job `157248159994`: the conditional NEXT check completed successfully while the script was intentionally absent, legacy phase-07 Bash syntax passed, Python compilation passed, and the complete suite reported **173 tests, OK**. The final host-preparation commit reintroduces `NEXT.sh`; the workflow also triggers on that path so its syntax is checked again. Host validation remains pending until the user runs the final entrypoint.

The 22/12/2026 host report identified four `ConflictError` test failures while Python 3.14.10 and all phase-07 runtime checks passed. Source review found that the failing recovery/phase-01 fixtures relied on the process umask when creating files, although the scenarios require mode `0644`; the production checks correctly reject different metadata. Those fixtures now set `0644` explicitly. The CI suite is also run with `umask 077` so file-mode assumptions are exercised under a restrictive environment. No production transaction or phase-01 code is changed.


The follow-up host-validation cycle for the four `ConflictError` cases is documented in stats 042–043. Commit `ba8134e` fixes only the file-mode assumptions in the test fixtures and changes CI to run the suite under `umask 077`. Workflow `50945429959` passed on both Python 3.12 (job `157271574644`) and Python 3.14 (job `157271575082`): each completed compileall, both Bash syntax checks and **176 tests, OK**. The actual host umask was not recorded; the CI result proves the tests no longer depend on it. The latest host collection at `log/info/007_fase07_auditoria_somente_leitura_20261222T013332_679100Z.txt` (22/12/2026 01:33:32 UTC) then passed all 176 tests on Python 3.14.10, with zero issues. All three phase-07 drop-ins, the legacy manifest, dry-run, private/runtime preflights, OOMD and active cgroup checks passed. No install, rollback, systemd reload/start, or persistent/runtime resource-control write was attempted. The host audit is closed; phase-07 Python migration remains pending because the Bash journal has no file inode identity.

## Phase 07 — host audit closed; Python migration pending

The most recent sanitized host report is `log/info/007_fase07_auditoria_somente_leitura_20261222T013332_679100Z.txt` (22/12/2026 01:33:32 UTC). It confirms Python 3.14.10, 176 tests with no errors, 50 Python sources compiled, legacy Bash syntax, all three installed app-slice drop-ins, the committed FORMAT=2 manifest, the dry-run, private/user-manager/OOMD preflights, and active `memory.low`/`io.weight` values. No installation, rollback, `sudo`/`pkexec`, persistent configuration write, runtime resource-control write, daemon reload or unit start was performed.

The four earlier host test errors came from fixtures relying on default creation permissions; the fixtures now set mode `0644`, and the CI passes all 176 tests under `umask 077` in Python 3.12 and 3.14. The actual host umask was not recorded. The next implementation step is to migrate `07_app_memory_slices.sh` to Python while retaining strict read-only compatibility for the Bash FORMAT=2 manifest. Because that manifest has no device/inode identity, the migration must not convert it or permit rollback of legacy objects. New Python-created files must be identity-journaled; KEEP files must remain unowned; status and dry-run must not create directories, logs or locks.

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
4. `05_memory_sysctl.py --install` — sysctl and Udev settings (fixed helper is fingerprinted, not a separate phase).
5. `06_oomd_tuning.py --install` — OOMD policy.
6. `07_app_memory_slices.sh --install` — application slices and weights.
7. `08_app_policy.py sync --install` — synchronize the application catalogue.

The registry is an allowlist, not filesystem discovery. It excludes the
dangerous Btrfs swapfile operation, diagnostic tools, helper scripts, the
retired Bash runner, the retired Bash implementations of phases 01, 02, 04 and 05,
and the duplicate legacy `06_oomd_tuning.sh` because phases 01, 02, 04, 05 and 06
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
