#!/usr/bin/env python3
"""Report memory for session.slice at group, systemd-unit and program levels.

Creates four CSV reports:
  grupos.csv     every slice cgroup below session.slice (including session.slice)
  unidades.csv   first .service/.scope boundary below session.slice
  programas.csv  per program (process comm + executable), grouped by unit
  processos.csv  per-PID detail used to build the program totals

Cgroup memory.current includes charged page cache and kernel memory. It is
reported at group and unit level, but cannot be truthfully divided among
individual processes/programs. Program totals therefore use PSS, USS and RSS
from /proc/<pid>/smaps_rollup. PSS apportions shared resident pages; RSS does
not, so summed RSS may double-count shared pages.
"""
from __future__ import annotations

import argparse
import csv
import os
import re
import sys
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Optional

PROC = Path('/proc')
CGROOT = Path('/sys/fs/cgroup')
MIB = 1024 * 1024

STAT_FIELDS = (
    'anon', 'file', 'kernel', 'kernel_stack', 'pagetables', 'sock',
    'shmem', 'file_mapped', 'file_dirty', 'file_writeback',
    'active_anon', 'inactive_anon', 'active_file', 'inactive_file',
    'unevictable', 'slab_reclaimable', 'slab_unreclaimable',
    'workingset_refault_anon', 'workingset_refault_file',
    'pgfault', 'pgmajfault',
)
EVENT_FIELDS = ('low', 'high', 'max', 'oom', 'oom_kill', 'oom_group_kill')


def read_text(path: Path) -> Optional[str]:
    try:
        return path.read_text(errors='replace')
    except (OSError, PermissionError, ProcessLookupError):
        return None


def read_int(path: Path) -> Optional[int]:
    value = read_text(path)
    if value is None:
        return None
    try:
        return int(value.strip())
    except ValueError:
        return None


def parse_kv(text: Optional[str]) -> dict[str, int]:
    result: dict[str, int] = {}
    if not text:
        return result
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 2:
            try:
                result[parts[0]] = int(parts[1])
            except ValueError:
                pass
    return result


def parse_pressure(text: Optional[str]) -> dict[str, Optional[float]]:
    result: dict[str, Optional[float]] = {}
    if not text:
        return result
    for line in text.splitlines():
        parts = line.split()
        if not parts:
            continue
        kind = parts[0]
        for item in parts[1:]:
            if '=' not in item:
                continue
            key, value = item.split('=', 1)
            if key in ('avg10', 'avg60', 'avg300'):
                try:
                    result[f'{kind}_{key}'] = float(value)
                except ValueError:
                    result[f'{kind}_{key}'] = None
            elif key == 'total':
                try:
                    result[f'{kind}_total_us'] = float(value)
                except ValueError:
                    result[f'{kind}_total_us'] = None
    return result


def cgroup_v2_path(pid_dir: Path) -> Optional[str]:
    data = read_text(pid_dir / 'cgroup')
    if not data:
        return None
    for line in data.splitlines():
        fields = line.split(':', 2)
        if len(fields) == 3 and fields[0] == '0' and fields[1] == '':
            return fields[2]
    return None


def find_session_path(cgroup_path: str) -> Optional[str]:
    parts = [part for part in cgroup_path.split('/') if part]
    try:
        index = parts.index('session.slice')
    except ValueError:
        return None
    return '/' + '/'.join(parts[:index + 1])


def proc_memory(pid_dir: Path) -> Optional[tuple[int, int, int]]:
    text = read_text(pid_dir / 'smaps_rollup')
    if text is None:
        return None
    values: dict[str, int] = {}
    for line in text.splitlines():
        match = re.match(r'^(Rss|Pss|Private_Clean|Private_Dirty):\s+(\d+)\s+kB$', line)
        if match:
            values[match.group(1)] = int(match.group(2))
    if 'Rss' not in values or 'Pss' not in values:
        return None
    uss = values.get('Private_Clean', 0) + values.get('Private_Dirty', 0)
    return values['Pss'], uss, values['Rss']


def proc_identity(pid_dir: Path) -> tuple[str, str, str]:
    try:
        exe_path = os.readlink(pid_dir / 'exe')
    except OSError:
        exe_path = ''
    executable = Path(exe_path).name if exe_path else '[unavailable]'
    comm = (read_text(pid_dir / 'comm') or '').strip() or executable
    cmdline = read_text(pid_dir / 'cmdline') or ''
    argv0 = cmdline.split('\0', 1)[0] if cmdline else ''
    argv0_name = Path(argv0).name if argv0 else comm
    # comm is generally the most useful process label for Electron/Chromium
    # subprocesses; retain executable and argv0 name as separate audit fields.
    program = comm if comm else (argv0_name or executable)
    return program, executable, argv0_name


def first_unit_and_group(relative_parts: list[str]) -> tuple[str, str, str]:
    """Return the first service/scope boundary and the nearest slice."""
    unit_parts: list[str] = []
    for part in relative_parts[1:]:
        unit_parts.append(part)
        if part.endswith(('.service', '.scope')):
            unit_path = '/' + '/'.join(relative_parts[:1] + unit_parts)
            slices = [p for p in relative_parts if p.endswith('.slice')]
            nearest_slice = slices[-1] if slices else 'session.slice'
            return part, unit_path, nearest_slice
    slices = [p for p in relative_parts if p.endswith('.slice')]
    nearest_slice = slices[-1] if slices else 'session.slice'
    # Distinguish processes directly attached to a slice from regular units.
    return f'[direct: {nearest_slice}]', '', nearest_slice


def cgroup_metrics(cgdir: Path) -> dict[str, object]:
    current = read_int(cgdir / 'memory.current')
    peak = read_int(cgdir / 'memory.peak')
    swap_current = read_int(cgdir / 'memory.swap.current')
    swap_peak = read_int(cgdir / 'memory.swap.peak')
    result: dict[str, object] = {
        'memory_current_bytes': current,
        'memory_current_mib': f'{current / MIB:.2f}' if current is not None else '',
        'memory_peak_bytes': peak,
        'memory_peak_mib': f'{peak / MIB:.2f}' if peak is not None else '',
        'memory_swap_current_bytes': swap_current,
        'memory_swap_current_mib': f'{swap_current / MIB:.2f}' if swap_current is not None else '',
        'memory_swap_peak_bytes': swap_peak,
        'memory_swap_peak_mib': f'{swap_peak / MIB:.2f}' if swap_peak is not None else '',
    }
    stat = parse_kv(read_text(cgdir / 'memory.stat'))
    for field in STAT_FIELDS:
        result[f'stat_{field}_bytes' if field not in ('workingset_refault_anon', 'workingset_refault_file', 'pgfault', 'pgmajfault') else f'stat_{field}'] = stat.get(field)
    events = parse_kv(read_text(cgdir / 'memory.events'))
    local_events = parse_kv(read_text(cgdir / 'memory.events.local'))
    for field in EVENT_FIELDS:
        result[f'events_{field}'] = events.get(field)
        result[f'events_local_{field}'] = local_events.get(field)
    pressure = parse_pressure(read_text(cgdir / 'memory.pressure'))
    result.update({f'psi_{k}': v for k, v in pressure.items()})
    return result


def discover_cgroups(session_abs: str) -> tuple[list[tuple[str, Path]], list[tuple[str, Path]]]:
    """Discover slice nodes and first service/scope unit boundaries below session.slice."""
    base = CGROOT / session_abs.lstrip('/')
    if not base.is_dir():
        raise RuntimeError(f'Cgroup de session não encontrado: {base}')

    slice_nodes: list[tuple[str, Path]] = []
    unit_nodes: dict[str, Path] = {}
    for root, dirs, _files in os.walk(base):
        root_path = Path(root)
        rel = root_path.relative_to(base)
        rel_parts = list(rel.parts)
        if root_path == base or root_path.name.endswith('.slice'):
            label = 'session.slice' if root_path == base else root_path.name
            slice_nodes.append((label, root_path))

        # A unit's first service/scope component is the accounting boundary.
        for component in rel_parts:
            if component.endswith(('.service', '.scope')):
                unit_nodes.setdefault(component, base.joinpath(*rel_parts[:rel_parts.index(component) + 1]))
                break
        # Don't descend into unrelated mount points; os.walk remains within this cgroup tree.
    units = sorted(unit_nodes.items(), key=lambda item: str(item[1]))
    slices = sorted(slice_nodes, key=lambda item: (len(item[1].parts), str(item[1])))
    return slices, units


def collect_processes(uid_filter: Optional[int], session_abs: str) -> tuple[list[dict[str, object]], int, int]:
    records: list[dict[str, object]] = []
    inaccessible = 0
    raced = 0
    session_parts = [p for p in session_abs.split('/') if p]

    for pid_dir in PROC.iterdir():
        if not pid_dir.name.isdigit():
            continue
        try:
            st = pid_dir.stat()
            uid = st.st_uid
        except OSError:
            raced += 1
            continue
        if uid_filter is not None and uid != uid_filter:
            continue

        absolute_cgroup = cgroup_v2_path(pid_dir)
        if not absolute_cgroup:
            inaccessible += 1
            continue
        cg_parts = [p for p in absolute_cgroup.split('/') if p]
        try:
            idx = cg_parts.index('session.slice')
        except ValueError:
            continue
        # Match the exact discovered session.slice subtree, not another user's session.
        if cg_parts[:idx + 1] != session_parts:
            continue
        relative = cg_parts[idx:]
        if len(relative) > 1:
            unit_name, unit_cg_rel, nearest_group = first_unit_and_group(relative)
        else:
            unit_name, unit_cg_rel, nearest_group = '[direct: session.slice]', '', 'session.slice'
        memory = proc_memory(pid_dir)
        if memory is None:
            inaccessible += 1
            continue
        program, executable, argv0_name = proc_identity(pid_dir)
        try:
            pid = int(pid_dir.name)
        except ValueError:
            continue
        records.append({
            'pid': pid,
            'uid': uid,
            'program': program,
            'executable': executable,
            'argv0': argv0_name,
            'unit': unit_name,
            'nearest_slice': nearest_group,
            'cgroup_path': absolute_cgroup,
            'pss_kib': memory[0],
            'uss_kib': memory[1],
            'rss_kib': memory[2],
        })
    return records, inaccessible, raced


def mib(value: object) -> str:
    if value is None:
        return ''
    return f'{int(value) / MIB:.2f}'


def write_csv(path: Path, headers: list[str], rows: list[dict[str, object]]) -> None:
    with path.open('w', newline='', encoding='utf-8') as f:
        writer = csv.DictWriter(f, fieldnames=headers, extrasaction='ignore')
        writer.writeheader()
        writer.writerows(rows)


def memory_row(label: str, cgdir: Path, kind: str, **extra: object) -> dict[str, object]:
    data: dict[str, object] = {'level': kind, 'name': label, 'cgroup_path': str(cgdir)}
    data.update(cgroup_metrics(cgdir))
    data.update(extra)
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, help='Diretório para os quatro CSVs (padrão: ~/session-memory-AAAAmmdd-HHMMSS)')
    parser.add_argument('--uid', type=int, help='Filtrar por UID; por padrão inclui todos os processos dentro desta session.slice')
    parser.add_argument('--overwrite', action='store_true', help='Permitir substituir relatórios existentes no diretório')
    parser.add_argument('--interval', type=float, default=60.0, help='Intervalo entre amostras, em segundos (padrão: 60)')
    parser.add_argument('--duration', type=float, help='Duração total da coleta, em segundos; omitido = uma única amostra')
    args = parser.parse_args()

    if args.interval <= 0:
        parser.error('--interval deve ser maior que zero')
    if args.duration is not None and args.duration <= 0:
        parser.error('--duration deve ser maior que zero')

    # Find the exact session.slice path from a process in the current session.
    this_uid = os.getuid()
    session_abs = None
    for pid_dir in PROC.iterdir():
        if not pid_dir.name.isdigit():
            continue
        try:
            if pid_dir.stat().st_uid != this_uid:
                continue
        except OSError:
            continue
        path = cgroup_v2_path(pid_dir)
        if path and (candidate := find_session_path(path)):
            session_abs = candidate
            break
    if session_abs is None:
        print('Não foi possível localizar session.slice para o usuário atual.', file=sys.stderr)
        print('Execute de dentro da sessão gráfica e confira: systemd-cgls --user --no-pager session.slice', file=sys.stderr)
        return 2

    stamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    outdir = args.output_dir.expanduser() if args.output_dir else Path.home() / f'session-memory-{stamp}'
    outdir.mkdir(parents=True, exist_ok=True)
    names = ('grupos.csv', 'unidades.csv', 'programas.csv', 'processos.csv')
    existing = [outdir / name for name in names if (outdir / name).exists()]
    if existing and not args.overwrite:
        print('Relatórios já existem; escolha outro --output-dir ou use --overwrite:', file=sys.stderr)
        for item in existing:
            print(f'  {item}', file=sys.stderr)
        return 2

    meta_headers = ['sample_index', 'sampled_at', 'elapsed_seconds']
    group_headers = ['level', 'name', 'cgroup_path',
                     'memory_current_bytes', 'memory_current_mib',
                     'memory_peak_bytes', 'memory_peak_mib',
                     'memory_swap_current_bytes', 'memory_swap_current_mib',
                     'memory_swap_peak_bytes', 'memory_swap_peak_mib']
    for field in STAT_FIELDS:
        group_headers.append(f'stat_{field}_bytes' if field not in ('workingset_refault_anon', 'workingset_refault_file', 'pgfault', 'pgmajfault') else f'stat_{field}')
    for field in EVENT_FIELDS:
        group_headers.extend([f'events_{field}', f'events_local_{field}'])
    group_headers.extend([f'psi_{k}' for k in ('some_avg10', 'some_avg60', 'some_avg300', 'some_total_us', 'full_avg10', 'full_avg60', 'full_avg300', 'full_total_us')])
    unit_headers = group_headers + ['process_count', 'process_pss_mib', 'process_uss_mib', 'process_rss_mib']
    program_headers = ['systemd_unit_or_direct_group', 'program', 'executable', 'process_names', 'process_count', 'pss_mib', 'uss_mib', 'rss_mib', 'pids']
    process_headers = ['pid', 'uid', 'program', 'executable', 'argv0', 'systemd_unit_or_direct_group', 'nearest_slice', 'cgroup_path', 'pss_mib', 'uss_mib', 'rss_mib']
    headers = {
        'grupos.csv': meta_headers + group_headers,
        'unidades.csv': meta_headers + unit_headers,
        'programas.csv': meta_headers + program_headers,
        'processos.csv': meta_headers + process_headers,
    }

    handles = {}
    writers = {}
    try:
        for filename in names:
            handle = (outdir / filename).open('w', newline='', encoding='utf-8')
            handles[filename] = handle
            writer = csv.DictWriter(handle, fieldnames=headers[filename], extrasaction='ignore')
            writers[filename] = writer
            writer.writeheader()

        start = time.monotonic()
        next_sample = start
        sample_index = 0
        interrupted = False

        while True:
            now = time.monotonic()
            if args.duration is not None and now - start >= args.duration:
                break
            delay = next_sample - now
            if delay > 0:
                time.sleep(delay)
            now = time.monotonic()
            if args.duration is not None and now - start >= args.duration:
                break

            sampled_at = datetime.now().astimezone().isoformat(timespec='seconds')
            elapsed = now - start
            try:
                slice_nodes, unit_nodes = discover_cgroups(session_abs)
                records, inaccessible, raced = collect_processes(args.uid, session_abs)
            except RuntimeError as exc:
                print(f'Falha na amostra: {exc}', file=sys.stderr)
                return 2

            sample_index += 1
            meta = {
                'sample_index': sample_index,
                'sampled_at': sampled_at,
                'elapsed_seconds': f'{elapsed:.1f}',
            }
            group_rows: list[dict[str, object]] = []
            for label, cgdir in slice_nodes:
                row = memory_row(label, cgdir, 'slice')
                row.update(meta)
                group_rows.append(row)

            unit_processes: dict[str, list[dict[str, object]]] = defaultdict(list)
            for rec in records:
                unit_processes[str(rec['unit'])].append(rec)

            unit_rows: list[dict[str, object]] = []
            for label, cgdir in unit_nodes:
                members = unit_processes.get(label, [])
                row = memory_row(
                    label, cgdir, 'systemd-unit',
                    process_count=len(members),
                    process_pss_mib=f"{sum(int(p['pss_kib']) for p in members) / 1024:.2f}",
                    process_uss_mib=f"{sum(int(p['uss_kib']) for p in members) / 1024:.2f}",
                    process_rss_mib=f"{sum(int(p['rss_kib']) for p in members) / 1024:.2f}",
                )
                row.update(meta)
                unit_rows.append(row)

            for label, members in sorted(unit_processes.items()):
                if label.startswith('[direct:') and not any(row['name'] == label for row in unit_rows):
                    row = {
                        'level': 'direct-process-group', 'name': label, 'cgroup_path': '',
                        'memory_current_bytes': '', 'memory_current_mib': '',
                        'memory_peak_bytes': '', 'memory_peak_mib': '',
                        'process_count': len(members),
                        'process_pss_mib': f"{sum(int(p['pss_kib']) for p in members) / 1024:.2f}",
                        'process_uss_mib': f"{sum(int(p['uss_kib']) for p in members) / 1024:.2f}",
                        'process_rss_mib': f"{sum(int(p['rss_kib']) for p in members) / 1024:.2f}",
                    }
                    row.update(meta)
                    unit_rows.append(row)

            programs: dict[tuple[str, str], list[dict[str, object]]] = defaultdict(list)
            for rec in records:
                programs[(str(rec['unit']), str(rec['executable']))].append(rec)
            program_rows: list[dict[str, object]] = []
            for (unit, executable), members in sorted(
                programs.items(), key=lambda item: sum(int(p['pss_kib']) for p in item[1]), reverse=True
            ):
                row = {
                    'systemd_unit_or_direct_group': unit,
                    'program': executable,
                    'executable': executable,
                    'process_names': ';'.join(sorted({str(p['program']) for p in members})),
                    'process_count': len(members),
                    'pss_mib': f"{sum(int(p['pss_kib']) for p in members) / 1024:.2f}",
                    'uss_mib': f"{sum(int(p['uss_kib']) for p in members) / 1024:.2f}",
                    'rss_mib': f"{sum(int(p['rss_kib']) for p in members) / 1024:.2f}",
                    'pids': ';'.join(str(p['pid']) for p in sorted(members, key=lambda p: int(p['pid']))),
                }
                row.update(meta)
                program_rows.append(row)

            process_rows: list[dict[str, object]] = []
            for rec in sorted(records, key=lambda p: int(p['pss_kib']), reverse=True):
                row = {
                    'pid': rec['pid'], 'uid': rec['uid'], 'program': rec['program'],
                    'executable': rec['executable'], 'argv0': rec['argv0'],
                    'systemd_unit_or_direct_group': rec['unit'],
                    'nearest_slice': rec['nearest_slice'], 'cgroup_path': rec['cgroup_path'],
                    'pss_mib': f"{int(rec['pss_kib']) / 1024:.2f}",
                    'uss_mib': f"{int(rec['uss_kib']) / 1024:.2f}",
                    'rss_mib': f"{int(rec['rss_kib']) / 1024:.2f}",
                }
                row.update(meta)
                process_rows.append(row)

            for filename, rows in (
                ('grupos.csv', group_rows),
                ('unidades.csv', unit_rows),
                ('programas.csv', program_rows),
                ('processos.csv', process_rows),
            ):
                writers[filename].writerows(rows)
                handles[filename].flush()

            print(
                f"Amostra {sample_index}: {sampled_at} | "
                f"processos={len(records)} | inacessíveis={inaccessible} | encerrados durante coleta={raced}",
                flush=True,
            )
            next_sample = start + sample_index * args.interval

        duration_text = 'uma amostra' if args.duration is None else f'{args.duration:g} s'
        print(f'\nColeta encerrada: {sample_index} amostra(s), duração solicitada: {duration_text}.')
        print(f'Relatórios salvos em: {outdir}')
        for filename in names:
            print(f'  {filename}')
        print('\nNota: não some memory.current de grupos/unidades ancestrais com descendentes: os valores são hierárquicos.')
        print('Nota: memory.current não pode ser dividido com precisão entre processos; os programas usam PSS/USS/RSS.')
        return 0
    except KeyboardInterrupt:
        print('\nColeta interrompida pelo usuário. As amostras já gravadas foram preservadas.')
        print(f'Relatórios parciais em: {outdir}')
        return 130
    finally:
        for handle in handles.values():
            handle.close()


if __name__ == '__main__':
    raise SystemExit(main())
