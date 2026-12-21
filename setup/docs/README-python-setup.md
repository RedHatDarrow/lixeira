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
Bash implementation did issue that runtime command. The first follow-up
report showed three DropInPaths outside the roots recognized by collector 004;
because the XDG paths of the running user manager may differ from those of
the collector process, that report did not prove that no user.control override
was present. Collector 005 now checks every loaded DropInPath containing
user.control, including paths from other origins, without printing paths or
file contents. No runtime override is removed or recreated.
`src/01_session_slice.sh` remains a non-executing compatibility stub.

A validação somente leitura da fase 01 no host está registrada em
`log/info/001_fase01_session_slice_20261221T033434_440441Z.txt`. O relatório
registra systemd 262.2, propriedades efetivas de `session.slice`, 79 testes,
32 arquivos Python compilados em memória e sucesso dos modos `--status` e
`--dry-run` das fases 01/02 (`FINAL_RESULT=PASS`). Isso valida o estado
observado e os caminhos de diagnóstico; não comprova a instalação/rollback
em execução nem identifica a origem de cada propriedade efetiva.

O relatório `log/info/002_fase01_runtime_user_control_20261221T035233_308198Z.txt`
registrou três DropInPaths que o coletor 004 não classificou. A classificação
do coletor 004 dependia dos XDG paths do processo coletor, que podem não ser
os mesmos usados pelo user manager. Por isso, o resultado zero nas raízes
conhecidas não é prova de ausência de overrides user.control.

O `NEXT.sh` agora chama
`tools/info/005_validar_fase01_user_control_paths.py`. O coletor examina
todos os `DropInPaths` reportados pelo systemd que contenham o componente
`user.control`, inclusive origens não previstas, e classifica seu conteúdo
sem imprimir caminhos ou conteúdo de arquivos. O relatório sanitizado será
gravado em
`log/info/003_fase01_user_control_completo_<timestamp>.txt`. Nenhum arquivo,
propriedade ou unidade do host será alterado.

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
3. `04_zram_memory_tuning.sh` — persistent zram settings.
4. `05_memory_sysctl.sh install` — sysctl and udev settings.
5. `06_oomd_tuning.py --install` — OOMD policy.
6. `07_app_memory_slices.sh --install` — application slices and weights.
7. `08_app_policy.py sync --install` — synchronize the application catalogue.

The registry is an allowlist, not filesystem discovery. It excludes the
dangerous Btrfs swapfile operation, diagnostic tools, helper scripts, the
retired Bash runner, the retired Bash implementations of phases 01 and 02,
and the duplicate legacy `06_oomd_tuning.sh` because phases 01, 02 and 06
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
configuration. The root-level `NEXT.sh` is present temporarily and invokes
`tools/info/005_validar_fase01_user_control_paths.py`; it writes one sanitized
report to `log/info/` and inspects only the loaded `user.control` drop-ins
associated with `session.slice`. It must not run `--install`, `--rollback`,
`daemon-reload` or `set-property`. The earlier phase-02
recovery validation is recorded in
`log/migration/008_validacao_fase02_recovery_20261221T021721Z.txt`.
That report records 23 focused phase-02 tests, 66 tests in the full suite,
compileall, `--status` and `--dry-run` all passing. No install, auto-install
or rollback mode was run on the host.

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
`--status`/`--dry-run`. The current root-level `NEXT.sh` is dedicated to
the separate user.control provenance diagnostic in collector 005. Neither
collector may run `--install`, `--auto-install`, `--rollback`,
`daemon-reload` or `set-property`.
