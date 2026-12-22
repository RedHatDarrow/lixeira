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
`src/05_memory_sysctl.py`, `src/02_session_memory_low.py`, `src/01_session_slice.py` and `src/07_app_memory_slices.py` (migrated installers),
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

## Phase 07 — application slices (Python migration)

`src/07_app_memory_slices.py` preserves the approved policy:
- `app.slice MemoryLow=2G`;
- `app-graphical.slice MemoryLow=1G`;
- `app-interactive.slice MemoryLow=1G`, `CPUWeight=300`, `IOWeight=300`.

The component validates the phase-02 ancestor/session budgets and phase-06 OOMD
topology. It does not classify or move applications. The catalogue in
`data/app-policy.toml` remains the only source for placement; Kando stays in
the interactive group and `app-interactive.slice`.

Python-created files use `IdentityFileTransaction`: CREATE is promoted with a
no-replace hard link and journaled by device/inode, UID, GID, mode, size and
SHA-256. KEEP files are exact pre-existing objects and are never claimed.
Rollback verifies object identity and link count and preserves external
replacements, including files with identical bytes. Failed systemd activation
remains marked in the journal so rollback can retry reload/start later.

The Bash FORMAT=2 manifest is parsed strictly. COMMITTED state permits
read-only verification and an `--install` no-op only after all three files
and effective systemd/cgroup values pass. The legacy journal is never
converted or rewritten. PREPARED, malformed or divergent legacy state fails
closed; rollback is refused because FORMAT=2 has no device/inode identity.
Coexisting Bash/Python journals are also refused.

Phase-07 `--status` and `--dry-run` use console-only logging and do not create
the private state directory, component logs or locks. They perform no reload,
unit start or configuration writes. Status fails on missing/mismatched files
or effective properties. Installation is manual, locked, and requires any
pre-existing KEEP file to be already effective before applying CREATE files.
The Bash file is a non-executing compatibility stub. The runner requires both
phase 02 and phase 06 before phase 07; phase 08 depends on phase 07.

Automated validation passed in GitHub Actions run `50966482678`: 209 tests
passed under Python 3.12 and 209 under Python 3.14; `compileall` and Bash
syntax validation also passed. The host-side collection
`log/info/007_fase07_auditoria_somente_leitura_20261222T035453_032409Z.txt`
then reported `RESULTADO_GLOBAL: PASS`: 54 Python sources compiled, 209 tests
passed under Python 3.14.10, all three phase-07 drop-ins were exact, the
legacy manifest was `VALID_COMMITTED`, `--status` and `--dry-run` passed,
the read-only snapshot was unchanged, and OOMD/cgroup preconditions passed.
No install, rollback, Polkit, sudo, systemd reload/start or runtime-control
write was executed. The legacy FORMAT=2 rollback remains blocked because it
does not record inode identity. The temporary root `NEXT.sh` was removed
after reviewing this report.

## Phase 08 — application catalogue (specialized utility)

`src/08_app_policy.py` remains a specialized tool rather than a generic
installer wrapper. Its TOML catalogue in `data/app-policy.toml` is the
single source of truth. The CLI includes catalogue operations
(`list`, `groups`, `validate`, `units`, `add`, `remove`,
`set-group`, `rename`, `add-unit`, `remove-unit`) and synchronization
modes (`sync --dry-run`, `sync --status`, `sync --install`,
`sync --rollback`). The runner registers `sync --install` after phase 07.

The initial static review found that the custom synchronization path is not
yet aligned with the shared filesystem/transaction guarantees:
- this was corrected in stats/058: catalogue reads and sync status/dry-run
  use a shared advisory directory lock; catalogue/sync writes use an exclusive
  lock on the same existing catalogue directory, without a persistent lock file;
  read-only sync modes no longer create the private state directory;
- its transaction journal stores before/after content snapshots, while
  rollback verifies content rather than the identity (device/inode) of each
  created, updated or removed object;
- filesystem access has no uniform no-follow and ancestry/identity protocol
  across reads, writes, lock and state paths;
- the new `tests/test_phase08.py` covers the deterministic catalogue, pattern
  precedence, desired rules, existing-file conflicts, path validation and the
  exact Kando legacy payload. The first CI attempt caught two fixture patterns
  missing the `.service` suffix; only test strings were corrected. Matrix run
  `50970112841` passed **228 tests under Python 3.12 and 228 under Python 3.14**,
  together with `compileall` and Bash syntax validation. Transaction and
  rollback coverage remains pending.

The first read-only lifecycle CI `50971440033` compiled production sources but
reported three test-harness NameErrors because `unittest.mock.patch` was not
imported. The test-only correction is recorded in stats/059; no production
logic was changed by that fix.
The corrected run `50972022290` passed **232 tests under Python 3.12 and 232
under Python 3.14**, with `compileall` and Bash syntax validation. Read-only
state/lock behavior is now CI-validated; transaction identity and rollback
coverage remain pending.

`IdentityFileTransaction` is CREATE/KEEP-only and is not a drop-in
replacement for phase-08 UPDATE/REMOVE operations. Preserve the specialized
catalogue CLI while designing a transaction that supports the complete
operation set with identity-safe recovery. The host report at
`log/info/007_fase07_auditoria_somente_leitura_20261222T035453_032409Z.txt`
observed the legacy Kando scope override as missing and the service/scope
drop-ins as exact. Do not recreate the missing legacy override or change the
catalogue without new evidence and an explicit policy requirement.

The read-only lifecycle CI `50972022290` passed 232 tests under Python 3.12
and 232 under Python 3.14. The phase-08 CLI/read-only lifecycle and catalogue
tests were updated without changing the TOML catalogue, installed drop-ins or
host configuration.

The selected identity-safe architecture is documented in docs/stats/061.
The low-level Linux primitives are in `setup_core/identity_mutation.py`:
`DirectoryChain`, `MutationObjectIdentity`, fd-relative capture/staging,
hard-link no-replace and `renameat2` exchange/no-replace. Their 14 tests and
the CI sequence are recorded in stats/062–065. The final workflow
`50975055713` passed 246 tests under Python 3.12 and 246 under Python 3.14,
with `compileall` and Bash syntax validation. The earlier fixture and Git-tree
failures were corrected and retained in the incremental history.

The first file-level identity transaction is present in
`setup_core/identity_mutation_transaction.py`. Commit `829e08e` passed the
full CI matrix under Python 3.12 and 3.14, including `compileall`, Bash syntax
checks and the complete test suite (workflow `50987718803`).

The transaction uses journal `identity-mutation-v3` / schema 3. In
addition to CREATE/KEEP/UPDATE/REMOVE file operations and identity-safe parent
directory lifecycle, it now supports one-generation handoff. A new PREPARED
journal embeds the previous COMMITTED generation before applying effects. If
the new generation fails before COMMITTED, rollback restores the previous
journal after restoring its file state. Once the new generation is COMMITTED,
identity-checked cleanup removes only UPDATE/REMOVE backups from the
superseded generation. Missing backups are treated idempotently; a different
inode or payload is preserved and leaves cleanup pending. `recover()` retries
cleanup, while subsequent apply/rollback operations wait for it. The active
generation retains its own backups for the latest rollback point. Earlier
generations are not kept as an unlimited rollback chain.

The suite now contains 53 tests, including sequential generations, prepared
generation recovery, interrupted cleanup, same-bytes/new-inode backup
replacement, and read-only dry-run with a committed generation. The v3
handoff passed both Python 3.12 and 3.14 jobs (workflow `50990943808`),
including `compileall`, Bash syntax checks and the complete suite under
restrictive umask. See docs/stats/069. The preceding directory-lifecycle
commit `d5113e7` was also approved in workflow `50989733333`.

The v1/v2 journal formats are not converted automatically. Superseded
generation directories are deliberately not pruned during backup cleanup,
because the current generation may still use them; empty old directories can
remain. The implementation is still not integrated with `08_app_policy.py`,
has no legacy manifest/transaction compatibility, and has not been validated
on the host or against live systemd. Do not call `sync --install` or
`sync --rollback` to test this layer.

## Phase 08 identity transaction

The phase-08 sync path now delegates file and manifest changes to
\`setup_core.identity_mutation_transaction.IdentityMutationTransaction\`.
The identity-v3 journal is \`identity-transaction.json\`; the new manifest
contains \`transaction_kind = "identity-mutation-v3"\`. The legacy
\`last-transaction.json\` is read only for compatibility and is never written
by the new sync path.

The TOML catalogue and CLI remain unchanged. Desired drop-ins are classified
as CREATE/KEEP/UPDATE using the inode identity from the active transaction;
previously managed targets that leave the catalogue are REMOVE operations.
The manifest is included in the same transaction, so the manifest and generated
drop-ins roll back together with daemon-reload/validation callbacks.

Legacy content-only manifests/transactions are never adopted or converted.
They are accepted only as an exact no-op when the catalogue hash, manifest
entries, committed after-snapshot, every current drop-in and absence of the
known Kando legacy override all match. Any discrepancy blocks mutation.
Legacy rollback is refused because no device/inode identity was recorded.
A new identity-v3 manifest without its journal, a journal without its matching
manifest, or coexistence with a legacy transaction all fail closed.

Only the exact known Kando legacy payload at its fixed path may be removed
and only when the current catalogue also generates the replacement Kando scope
drop-in. The dry-run applies the same gate. If no replacement rule is generated,
the legacy object is preserved and synchronization is refused. 
during the first identity-v3 sync. A different payload is preserved and blocks
the operation; an absent legacy file is never recreated. The TOML catalogue
is unchanged. After rolling back a committed update, the phase-08 adapter re-anchors the
restored prior objects in a new KEEP-only journal using the before-identities
from the just-reverted journal. This is not adoption from content. A KEEP-only
active generation has nothing to roll back and remains recorded, so subsequent
sync operations can continue to manage the same objects.

The new identity-v3 integration is awaiting CI; do not run
\`sync --install\` or \`sync --rollback\` on the host until CI and a sanitized
read-only collector have been completed.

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
6. `07_app_memory_slices.py --install` — application slices and weights.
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
