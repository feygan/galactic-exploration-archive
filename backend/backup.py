"""Archive snapshots and explicit restore. Aurora save files are never destinations."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
from tempfile import NamedTemporaryFile
from time import monotonic
from uuid import uuid4

from source import ArchiveError


BACKUP_EXTENSION = ".gea-backup"
ARCHIVE_NAME = "archive.sqlite3"
APPLICATION_ID = 0x47454131
ARCHIVE_SCHEMA_VERSION = 1
DEFAULT_PREFERENCES = {"automatic": True, "retention": 5}
NAME_FORMAT = re.compile(
    r"gea-(?P<date>[0-9]{8}T[0-9]{12}Z)-(?P<kind>manual|automatic|safety)-[a-f0-9]{8}\.gea-backup\Z"
)
DATE_FORMAT = "%Y%m%dT%H%M%S%fZ"
BLOCK_SIZE = 1024 * 1024


def preferences(value):
    defaults = DEFAULT_PREFERENCES.copy()
    if isinstance(value, dict):
        if type(value.get("automatic")) is bool:
            defaults["automatic"] = value["automatic"]
        retention = value.get("retention")
        if type(retention) is int and 1 <= retention <= 30:
            defaults["retention"] = retention
    return defaults


def validate_preferences(update, current=None):
    if not isinstance(update, dict) or update.keys() - DEFAULT_PREFERENCES.keys():
        raise ArchiveError("input_invalid", "Choose valid archive backup settings.")
    settings = preferences(current) | update
    retention = settings["retention"]
    if type(settings["automatic"]) is not bool or type(retention) is not int or not 1 <= retention <= 30:
        raise ArchiveError("input_invalid", "Choose a backup retention between 1 and 30 and a valid automatic backup setting.")
    return settings


def reparse(info):
    return bool(getattr(info, "st_file_attributes", 0) & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def regular_file(path):
    info = path.lstat()
    return stat.S_ISREG(info.st_mode) and not reparse(info) and info.st_nlink == 1


def archive_header(path):
    with path.open("rb") as handle:
        header = handle.read(100)
    return (
        len(header) == 100 and header.startswith(b"SQLite format 3\x00")
        and header[18:20] == b"\x01\x01"
        and int.from_bytes(header[60:64], "big") == ARCHIVE_SCHEMA_VERSION
        and int.from_bytes(header[68:72], "big") == APPLICATION_ID
    )


def managed_directory(data_dir, *, create=False):
    path = Path(data_dir).resolve() / "backups"
    if create:
        path.mkdir(parents=True, exist_ok=True)
    if path.exists() or path.is_symlink():
        info = path.lstat()
        if not stat.S_ISDIR(info.st_mode) or reparse(info) or path.resolve() != path:
            raise ArchiveError("backup_path", "The archive backup folder is unavailable or redirects to another location.")
    return path


def descriptor(path, match):
    try:
        created = datetime.strptime(match["date"], DATE_FORMAT).replace(tzinfo=timezone.utc)
        info = path.lstat()
        if not stat.S_ISREG(info.st_mode) or reparse(info) or info.st_nlink != 1 or not archive_header(path):
            return None
    except (OSError, ValueError):
        return None
    return {
        "id": path.name, "filename": path.name, "kind": match["kind"], "sizeBytes": info.st_size,
        "createdAt": created.isoformat(timespec="milliseconds").replace("+00:00", "Z"),
    }


def list_backups(data_dir, settings=None):
    directory = managed_directory(data_dir)
    items = []
    if directory.is_dir():
        for path in sorted(directory.iterdir(), reverse=True):
            match = NAME_FORMAT.fullmatch(path.name)
            if match and (item := descriptor(path, match)):
                items.append(item)
    return preferences(settings) | {"backups": items}


def open_db(path, read_only):
    if not archive_header(path):
        raise ArchiveError("backup_invalid", "Choose a compatible archive database in its original SQLite journal mode.")
    mode = "ro" if read_only else "rw"
    conn = sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=2, isolation_level=None)
    conn.execute("PRAGMA trusted_schema = OFF")
    if read_only:
        conn.execute("PRAGMA query_only = ON")
    return conn


def own_database(conn):
    return (
        conn.execute("PRAGMA application_id").fetchone()[0] == APPLICATION_ID
        and conn.execute("PRAGMA user_version").fetchone()[0] == ARCHIVE_SCHEMA_VERSION
    )


def backup_metadata(conn, *, validate=None):
    if not own_database(conn):
        raise ArchiveError("backup_invalid", "Choose a backup made by this version of Galactic Exploration Archive.")
    unexpected = conn.execute("SELECT 1 FROM sqlite_schema WHERE type IN ('view', 'trigger') LIMIT 1").fetchone()
    virtual = any(row[2] in ("virtual", "shadow") for row in conn.execute("PRAGMA table_list"))
    if unexpected or virtual or conn.execute("PRAGMA quick_check(1)").fetchone() != ("ok",):
        raise ArchiveError("backup_invalid", "The selected backup does not contain a healthy archive.")
    row = conn.execute("SELECT revision, document FROM archive_record WHERE singleton = 1").fetchone()
    if not row or type(row[0]) is not int or row[0] < 1:
        raise ArchiveError("backup_invalid", "The selected backup does not contain a configured archive.")
    try:
        record = json.loads(row[1])
        campaign = record["campaign"]
        settings = record["settings"]
        branding = settings["branding"]
        if not all(type(settings[key]) is int for key in ("gameId", "raceId")):
            raise ValueError("Invalid archive identifiers")
        if not isinstance(settings["databasePath"], str) or not settings["databasePath"].strip():
            raise ValueError("Invalid archive source preference")
        result = {
            "campaignName": campaign["gameName"], "civilisation": branding["name"], "gameDate": campaign["gameDate"],
        }
        if not all(isinstance(item, str) and len(item) <= 500 for item in result.values()):
            raise ValueError("Invalid backup metadata")
        if not all(isinstance(campaign[key], dict) for key in ("identity", "systems", "bodies", "jumps")):
            raise ValueError("Incomplete campaign")
        if validate is not None:
            previous_factory = conn.row_factory
            conn.row_factory = sqlite3.Row
            try:
                validate(conn, record)
            finally:
                conn.row_factory = previous_factory
        return result
    except (ArchiveError, AttributeError, IndexError, KeyError, TypeError, ValueError, sqlite3.Error) as exc:
        raise ArchiveError("backup_invalid", "The backup's campaign or archive records are invalid.") from exc


def copy_snapshot(source, destination):
    deadline = monotonic() + 5

    def progress(status, _remaining, _total):
        if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED) and monotonic() > deadline:
            raise ArchiveError("backup_busy", "The archive is busy. Wait for the current action to finish and retry.")

    source.backup(destination, pages=256, progress=progress, sleep=0.05)


@contextmanager
def temporary_path(directory):
    with NamedTemporaryFile(prefix=".gea-", suffix=".tmp", dir=directory, delete=False) as handle:
        path = Path(handle.name)
    try:
        yield path
    finally:
        path.unlink(missing_ok=True)


def publish_once(source, destination):
    # Windows and POSIX use different primitives for a no-overwrite publish.
    if os.name == "nt":
        source.rename(destination)
    else:
        os.link(source, destination)
        source.unlink()


def create_from(source, directory, kind):
    filename = "gea-" + datetime.now(timezone.utc).strftime(DATE_FORMAT) + f"-{kind}-{uuid4().hex[:8]}{BACKUP_EXTENSION}"
    destination = directory / filename
    with temporary_path(directory) as staged:
        with closing(sqlite3.connect(staged, isolation_level=None)) as target:
            copy_snapshot(source, target)
            target.execute("PRAGMA trusted_schema = OFF")
            backup_metadata(target)
        publish_once(staged, destination)
    return descriptor(destination, NAME_FORMAT.fullmatch(filename))


def trim_backups(data_dir, settings=None, *, preserve_routine=False):
    listing = list_backups(data_dir, settings)
    routine = [item for item in listing["backups"] if item["kind"] != "safety"]
    safety = [item for item in listing["backups"] if item["kind"] == "safety"]
    directory = managed_directory(data_dir)
    retired_routine = [] if preserve_routine else routine[listing["retention"]:]
    for item in retired_routine + safety[1:]:
        path = directory / item["id"]
        try:
            if regular_file(path) and archive_header(path):
                path.unlink()
        except OSError:
            # A locked backup can be retired on the next successful backup.
            pass


def create_backup(data_dir, settings=None, *, kind="manual"):
    if kind not in ("manual", "automatic"):
        raise ArchiveError("input_invalid", "Choose a valid backup type.")
    archive = Path(data_dir).resolve() / ARCHIVE_NAME
    try:
        if not regular_file(archive):
            raise ArchiveError("backup_unavailable", "Set up the archive before creating a backup.")
        with closing(open_db(archive, read_only=True)) as conn:
            if not own_database(conn):
                raise ArchiveError("backup_invalid", "The active database is not a compatible archive.")
            backup = create_from(conn, managed_directory(data_dir, create=True), kind)
        trim_backups(data_dir, settings)
        return backup
    except FileNotFoundError as exc:
        raise ArchiveError("backup_unavailable", "Set up the archive before creating a backup.") from exc
    except (OSError, sqlite3.Error) as exc:
        raise ArchiveError("backup_failed", "The archive backup could not be saved. Check available space and folder permissions.") from exc


def selected_path(data_dir, request):
    if "backupId" in request and "filePath" not in request:
        value = request["backupId"]
        if not isinstance(value, str) or NAME_FORMAT.fullmatch(value) is None:
            raise ArchiveError("backup_path", "Choose a backup from the archive's backup list.")
        path = managed_directory(data_dir) / value
    elif "filePath" in request and "backupId" not in request:
        value = request["filePath"]
        if not isinstance(value, str) or "\0" in value:
            raise ArchiveError("backup_path", "Select an exported archive backup.")
        path = Path(value).expanduser()
        if not path.is_absolute() or path.suffix.casefold() != BACKUP_EXTENSION:
            raise ArchiveError("backup_path", "Select an exported .gea-backup file.")
        if path.resolve(strict=True) != path:
            raise ArchiveError("backup_path", "Select the original backup file without a redirect.")
    else:
        raise ArchiveError("backup_path", "Select one backup to continue.")
    if not regular_file(path):
        raise ArchiveError("backup_path", "Select a regular backup file without links or redirects.")
    return path


def content_digest(path):
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(BLOCK_SIZE), b""):
            digest.update(block)
    return digest.hexdigest()


def inspection(path, external_name=None, *, validate=None, digest=None):
    with closing(open_db(path, read_only=True)) as conn:
        metadata = backup_metadata(conn, validate=validate)
    return metadata | {
        "filename": external_name or path.name, "sha256": digest or content_digest(path), "sizeBytes": path.stat().st_size,
    }


def inspect_backup(data_dir, request, *, validate=None):
    try:
        return inspection(selected_path(data_dir, request), validate=validate)
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
        raise ArchiveError("backup_invalid", "The selected backup could not be read or is incomplete.") from exc


def save_bytes(source, target):
    with source.open("rb") as old, target.open("wb") as new:
        shutil.copyfileobj(old, new, length=BLOCK_SIZE)
        new.flush()
        os.fsync(new.fileno())


def export_backup(data_dir, request):
    value = request.get("targetPath")
    if not isinstance(value, str) or "\0" in value:
        raise ArchiveError("backup_path", "Choose a destination for the exported backup.")
    target = Path(value).expanduser()
    if not target.is_absolute() or target.suffix.casefold() != BACKUP_EXTENSION:
        raise ArchiveError("backup_path", "Choose a new filename ending in .gea-backup.")
    try:
        root = Path(data_dir).resolve()
        target = target.parent.resolve(strict=True) / target.name
        if target.is_relative_to(root) or target.exists() or target.is_symlink():
            raise ArchiveError("backup_path", "Choose a new backup filename outside the archive data folder.")
        source = selected_path(data_dir, {"backupId": request.get("backupId")})
        with temporary_path(target.parent) as staged:
            save_bytes(source, staged)
            with closing(open_db(staged, read_only=True)) as conn:
                backup_metadata(conn)
            publish_once(staged, target)
        return {"filename": target.name}
    except (OSError, sqlite3.Error, ValueError) as exc:
        raise ArchiveError("backup_failed", "The backup export could not be saved. Choose an accessible location and a new filename.") from exc


def restore_existing(root, staged):
    archive = root / ARCHIVE_NAME
    if not regular_file(archive):
        raise ArchiveError("backup_path", "The active archive file is redirected. Restore requires the original archive file.")
    with closing(open_db(archive, read_only=False)) as live:
        if not own_database(live) or live.execute("PRAGMA journal_mode").fetchone()[0] != "delete":
            raise ArchiveError("backup_invalid", "Restore requires a compatible archive in its original SQLite journal mode.")
        # Keep an exclusive lock between the safety snapshot and the committed
        # restore. The SQLite backup API manages its own destination transaction.
        live.execute("PRAGMA locking_mode = EXCLUSIVE")
        live.execute("BEGIN EXCLUSIVE")
        live.commit()
        safety = create_from(live, managed_directory(root, create=True), "safety")
        with closing(open_db(staged, read_only=True)) as replacement:
            copy_snapshot(replacement, live)
    return safety


def restore_backup(data_dir, request, *, settings=None, validate=None):
    expected = request.get("expectedSha256")
    if request.get("confirmRestore") is not True or not isinstance(expected, str) or re.fullmatch(r"[0-9a-f]{64}", expected) is None:
        raise ArchiveError("backup_confirmation", "Review the backup and confirm that it should replace the current archive.")
    try:
        root = Path(data_dir).resolve()
        source = selected_path(root, request)
        root.mkdir(parents=True, exist_ok=True)
        with temporary_path(root) as staged:
            save_bytes(source, staged)
            if content_digest(staged) != expected:
                raise ArchiveError("backup_changed", "The selected backup changed after review. Inspect it again before restoring.")
            restored = inspection(staged, source.name, validate=validate, digest=expected)
            archive = root / ARCHIVE_NAME
            if archive.exists() or archive.is_symlink():
                safety = restore_existing(root, staged)
            else:
                publish_once(staged, archive)
                safety = None
    except (OSError, sqlite3.Error, RuntimeError, ValueError) as exc:
        raise ArchiveError("restore_failed", "The backup could not be restored. The current archive remains available.") from exc
    # Keep the latest safety copy outside normal manual and automatic retention.
    result = {"restored": restored, "safetyBackup": safety}
    if safety:
        try:
            trim_backups(root, settings, preserve_routine=True)
        except (ArchiveError, OSError):
            result["warning"] = "The restore succeeded. Older recovery copies could not be cleaned up."
    return result
