#!/usr/bin/python3
"""Fixed-destination root transaction for persistent phase-04 zram policy."""
from __future__ import annotations
import fcntl, hashlib, json, os, secrets, stat, sys, tempfile
from datetime import datetime, timezone
from pathlib import Path

CONTENT = (
    b"# CachyOS + Hyprland desktop tuning, adapted from Omarchy 4.6.\n"
    b"# zram is intentionally capped at 8 GiB. No disk-swap overflow is configured\n"
    b"# by this project; therefore this will be the only configured swap device\n"
    b"# unless another swap device is added separately.\n"
    b"[zram0]\n"
    b"zram-size = min(ram / 2, 8192)\n"
    b"compression-algorithm = lzo-rle\n"
    b"swap-priority = 100\n"
    b"options = discard=pages\n"
)
TARGET = Path("/etc/systemd/zram-generator.conf.d/99-cachyos-desktop-zram.conf")
SYSTEM_ANCHOR = Path("/")
STATE_ANCHOR = Path("/")
STATE_DIR = Path("/var/lib/hypr-setup/phase04")
MANIFEST = STATE_DIR / "transaction.json"
LOCK = STATE_DIR / "transaction.lock"
COMPONENT = "04_zram_memory_tuning"
OWNER = (0, 0)
MODE = 0o644


class HelperError(RuntimeError):
    pass


def lstat(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def valid_dir(path, owner):
    info = lstat(path)
    return bool(info and stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode)
                and (info.st_uid, info.st_gid) == owner and not stat.S_IMODE(info.st_mode) & 0o022)


def ensure_dir(path, anchor, owner, mode=0o755):
    try:
        rel = path.relative_to(anchor)
    except ValueError as exc:
        raise HelperError("Managed directory escaped its fixed anchor.") from exc
    if not valid_dir(anchor, owner):
        raise HelperError(f"Unsafe directory anchor: {anchor}")
    made = None
    current = anchor
    for part in rel.parts:
        current = current / part
        info = lstat(current)
        if info is None:
            os.mkdir(current, mode)
            os.chown(current, *owner, follow_symlinks=False)
            os.chmod(current, mode, follow_symlinks=False)
            info = current.lstat()
            _fsync(current.parent)
            if current == path:
                made = (info.st_dev, info.st_ino)
        if not valid_dir(current, owner):
            raise HelperError(f"Unsafe directory component: {current}")
    return made


def verify_chain(path, anchor, owner):
    try:
        rel = path.relative_to(anchor)
    except ValueError as exc:
        raise HelperError("Path escaped its fixed anchor.") from exc
    current = anchor
    if not valid_dir(current, owner):
        raise HelperError(f"Unsafe directory: {current}")
    for part in rel.parts:
        current = current / part
        if not valid_dir(current, owner):
            raise HelperError(f"Unsafe directory: {current}")


def _fsync(path):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def identity(path, owner=OWNER):
    fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0))
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or (st.st_uid, st.st_gid) != owner or stat.S_IMODE(st.st_mode) != MODE:
            raise HelperError("Managed file metadata does not match the transaction.")
        h = hashlib.sha256()
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            h.update(chunk)
        current = os.fstat(fd)
        named = path.lstat()
        if (current.st_dev, current.st_ino) != (named.st_dev, named.st_ino):
            raise HelperError("Managed file changed during inspection.")
        result = {"dev": current.st_dev, "ino": current.st_ino, "uid": current.st_uid,
                  "gid": current.st_gid, "mode": stat.S_IMODE(current.st_mode),
                  "size": current.st_size, "sha256": h.hexdigest()}
        if result["size"] != len(CONTENT) or result["sha256"] != hashlib.sha256(CONTENT).hexdigest():
            raise HelperError("Managed file content differs from the approved zram policy.")
        return result
    finally:
        os.close(fd)


def matches(path, expected, owner=OWNER):
    try:
        actual = identity(path, owner)
    except FileNotFoundError:
        return False
    except HelperError:
        return False
    return all(actual.get(k) == expected.get(k) for k in ("dev", "ino", "uid", "gid", "mode", "size", "sha256"))


def write_json(path, data, owner=OWNER):
    if path.exists() or path.is_symlink():
        st = path.lstat()
        if (
            stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode)
            or (st.st_uid, st.st_gid) != owner
            or stat.S_IMODE(st.st_mode) != 0o644
            or st.st_size > 65536
        ):
            raise HelperError("Root journal has unsafe metadata.")
    fd, name = tempfile.mkstemp(prefix=".transaction.", dir=path.parent)
    temp = Path(name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, sort_keys=True, indent=2)
            stream.write("\n")
            stream.flush()
            os.fchown(stream.fileno(), *owner)
            os.fchmod(stream.fileno(), 0o644)
            os.fsync(stream.fileno())
        os.replace(temp, path)
        os.chown(path, *owner, follow_symlinks=False)
        os.chmod(path, 0o644, follow_symlinks=False)
        _fsync(path.parent)
    except Exception:
        temp.unlink(missing_ok=True)
        raise


def read_json(path, target=TARGET, owner=OWNER):
    st = lstat(path)
    if st is None:
        return None
    if (stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode)
        or (st.st_uid, st.st_gid) != owner or stat.S_IMODE(st.st_mode) != 0o644 or st.st_size > 65536):
        raise HelperError("Root journal has unsafe metadata.")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise HelperError("Root journal is unreadable or invalid.") from exc
    if (not isinstance(data, dict) or data.get("schema") != 1 or data.get("component") != COMPONENT
        or data.get("target") != str(target) or data.get("state") not in {"prepared", "committed", "rollback_failed"}):
        raise HelperError("Root journal does not match this component.")
    ident = data.get("file_identity")
    if not isinstance(ident, dict) or not all(k in ident for k in ("dev", "ino", "uid", "gid", "mode", "size", "sha256")):
        raise HelperError("Root journal has no valid file identity.")
    stage = data.get("stage_name")
    if stage is not None and (not isinstance(stage, str) or not stage.startswith(f".{target.name}.stage-") or "/" in stage):
        raise HelperError("Root journal contains an unsafe stage name.")
    return data


class Transaction:
    def __init__(self, *, target=TARGET, config_dir=None, state_dir=STATE_DIR,
                 system_anchor=SYSTEM_ANCHOR, state_anchor=STATE_ANCHOR,
                 owner=OWNER, require_root=True):
        self.target = Path(target)
        self.config_dir = Path(config_dir) if config_dir else self.target.parent
        self.state_dir = Path(state_dir)
        self.journal_path = self.state_dir / "transaction.json"
        self.lock_path = self.state_dir / "transaction.lock"
        self.system_anchor, self.state_anchor = Path(system_anchor), Path(state_anchor)
        self.owner, self.require_root = owner, require_root

    def lock(self):
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0), 0o600)
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or (st.st_uid, st.st_gid) != self.owner:
            os.close(fd)
            raise HelperError("Root lock has unsafe metadata.")
        os.fchown(fd, *self.owner)
        os.fchmod(fd, 0o600)
        fcntl.flock(fd, fcntl.LOCK_EX)
        return fd

    def apply(self):
        if self.require_root and os.geteuid() != 0:
            raise HelperError("Helper must run as root.")
        ensure_dir(self.state_dir, self.state_anchor, self.owner)
        verify_chain(self.system_anchor, self.system_anchor, self.owner)
        fd = self.lock()
        try:
            journal = read_json(self.journal_path, self.target, self.owner)
            if journal:
                if journal["state"] == "committed" and matches(self.target, journal["file_identity"], self.owner):
                    return "ALREADY_COMMITTED"
                raise HelperError("An unresolved phase-04 transaction exists; use --rollback first.")
            made_dir = ensure_dir(self.config_dir, self.system_anchor, self.owner)
            named = lstat(self.target)
            if named:
                if stat.S_ISLNK(named.st_mode) or not stat.S_ISREG(named.st_mode):
                    raise HelperError("Target exists but is not a regular file.")
                identity(self.target, self.owner)
                return "KEEP"
            stage_name = f".{self.target.name}.stage-{secrets.token_hex(8)}"
            stage = self.config_dir / stage_name
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
            sfd = os.open(stage, flags, 0o600)
            try:
                os.fchown(sfd, *self.owner)
                os.fchmod(sfd, MODE)
                view = memoryview(CONTENT)
                while view:
                    n = os.write(sfd, view)
                    view = view[n:]
                os.fsync(sfd)
                st = os.fstat(sfd)
                ident = {"dev": st.st_dev, "ino": st.st_ino, "uid": st.st_uid, "gid": st.st_gid,
                         "mode": stat.S_IMODE(st.st_mode), "size": st.st_size,
                         "sha256": hashlib.sha256(CONTENT).hexdigest()}
            finally:
                os.close(sfd)
            data = {"schema": 1, "component": COMPONENT, "state": "prepared",
                    "target": str(self.target), "created_at": datetime.now(timezone.utc).isoformat(),
                    "file_identity": ident, "stage_name": stage_name,
                    "created_directory": ({"dev": made_dir[0], "ino": made_dir[1]} if made_dir else None)}
            try:
                write_json(self.journal_path, data, self.owner)
            except Exception:
                # No journal means no transaction can own this stage. Remove it
                # only after verifying the exact staged inode and payload.
                if matches(stage, ident, self.owner):
                    stage.unlink()
                    _fsync(self.config_dir)
                if made_dir is not None:
                    current = lstat(self.config_dir)
                    if current is not None and (current.st_dev, current.st_ino) == made_dir:
                        try:
                            self.config_dir.rmdir()
                            _fsync(self.config_dir.parent)
                        except OSError:
                            pass
                raise
            # Hard-link is atomic and fails rather than overwriting a racing target.
            os.link(stage, self.target, follow_symlinks=False)
            _fsync(self.config_dir)
            data["state"] = "committed"
            data["committed_at"] = datetime.now(timezone.utc).isoformat()
            write_json(self.journal_path, data, self.owner)
            stage.unlink()
            _fsync(self.config_dir)
            data["stage_name"] = None
            write_json(self.journal_path, data, self.owner)
            return "CREATED"
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)

    def rollback(self):
        if self.require_root and os.geteuid() != 0:
            raise HelperError("Helper must run as root.")
        ensure_dir(self.state_dir, self.state_anchor, self.owner)
        verify_chain(self.system_anchor, self.system_anchor, self.owner)
        if lstat(self.config_dir) is not None:
            verify_chain(self.config_dir, self.system_anchor, self.owner)
        fd = self.lock()
        try:
            data = read_json(self.journal_path, self.target, self.owner)
            if data is None:
                return "NO_TRANSACTION"
            ident, state = data["file_identity"], data["state"]
            target_info = lstat(self.target)
            if target_info:
                if matches(self.target, ident, self.owner):
                    self.target.unlink()
                    _fsync(self.config_dir)
                elif state in {"committed", "rollback_failed"}:
                    if state == "committed":
                        data["state"] = "rollback_failed"
                        write_json(self.journal_path, data, self.owner)
                    raise HelperError("Committed target was replaced or modified; it was preserved.")
                # A different target during prepared state is external and is preserved.
            stage_name = data.get("stage_name")
            if stage_name:
                stage = self.config_dir / stage_name
                if lstat(stage):
                    if not matches(stage, ident, self.owner):
                        data["state"] = "rollback_failed"
                        write_json(self.journal_path, data, self.owner)
                        raise HelperError("Staging file identity changed; it was preserved.")
                    stage.unlink()
                    _fsync(self.config_dir)
            created = data.get("created_directory")
            if isinstance(created, dict):
                info = lstat(self.config_dir)
                if info and (info.st_dev, info.st_ino) == (created.get("dev"), created.get("ino")):
                    try:
                        self.config_dir.rmdir()
                        _fsync(self.config_dir.parent)
                    except OSError:
                        pass
            self.journal_path.unlink()
            _fsync(self.state_dir)
            return "ROLLED_BACK"
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)
            os.close(fd)


def _verify_executable():
    executable = Path(os.path.abspath(__file__))
    parent = executable.parent
    while parent != Path("/"):
        st = parent.lstat()
        if (stat.S_ISLNK(st.st_mode) or not stat.S_ISDIR(st.st_mode)
            or st.st_uid != 0 or st.st_gid != 0 or stat.S_IMODE(st.st_mode) & 0o022):
            raise HelperError("Privileged helper parent path is unsafe.")
        parent = parent.parent
    st = executable.lstat()
    if (stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode)
        or st.st_uid != 0 or st.st_gid != 0 or stat.S_IMODE(st.st_mode) != 0o755 or st.st_nlink != 1):
        raise HelperError("Privileged helper must be root-owned, mode 0755 and have one link.")


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    try:
        if os.geteuid() != 0:
            raise HelperError("Privileged helper must run as root.")
        _verify_executable()
        if len(args) != 1 or args[0] not in {"apply", "rollback"}:
            raise HelperError("Unsupported helper action.")
        transaction = Transaction()
        print(transaction.apply() if args[0] == "apply" else transaction.rollback())
        return 0
    except (HelperError, OSError, ValueError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
