"""Exercise first setup and manual sync with a supplied Aurora save."""

from argparse import ArgumentParser
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_DB = "archive.sqlite3"


def call(data_dir, operation, request=None):
    completed = subprocess.run(
        [
            sys.executable, "-B", "-X", "utf8", str(ROOT / "backend" / "main.py"),
            operation, "--data-dir", str(data_dir),
        ],
        input=json.dumps(request or {}, ensure_ascii=False),
        text=True,
        encoding="utf-8",
        capture_output=True,
        timeout=45,
    )
    try:
        return json.loads(completed.stdout)
    except ValueError as error:
        raise AssertionError(f"{operation} produced invalid output: {completed.stderr}") from error


def result(data_dir, operation, request=None):
    response = call(data_dir, operation, request)
    assert response["ok"], f"{operation}: {response.get('error')}"
    return response["result"]


def file_hash(path):
    with path.open("rb") as source:
        digest = hashlib.sha256()
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def make_save_copy(source, destination):
    with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as original:
        with closing(sqlite3.connect(destination)) as copy:
            original.backup(copy)


def verify(source):
    source_hash = file_hash(source)
    with TemporaryDirectory(prefix="galactic-verify-") as folder:
        root = Path(folder)
        data_dir = root / "Archive data"
        assert not result(data_dir, "state")["configured"]
        assert not (data_dir / ARCHIVE_DB).exists()
        config = result(data_dir, "probe", {"databasePath": str(source)})
        assert not (data_dir / ARCHIVE_DB).exists()
        game = config["games"][0]
        player = game["players"][0]
        setup = result(data_dir, "setup", {
            "databasePath": str(source),
            "gameId": game["gameId"],
            "raceId": player["raceId"],
            "branding": {"motto": "Proof of orbit"},
        })
        assert setup["configured"]
        assert setup["settings"]["branding"]["motto"] == "Proof of orbit"
        initial = setup["dashboard"]
        assert initial["discoveredSystems"] > 0
        assert initial["surveyedBodies"] <= initial["totalBodies"]
        assert result(data_dir, "state") == setup
        print("PASS setup, initial import and archive-only startup")

        synced = result(data_dir, "sync")
        summary = synced["syncSummary"]
        for key in (
            "newSystems", "newJumpConnections", "surveyChanges",
            "colonyChanges", "newEvents", "newMilestones",
        ):
            assert summary[key] == [], f"Unexpected repeated import delta in {key}: {summary[key]}"
        assert synced["dashboard"]["discoveredSystems"] == initial["discoveredSystems"]
        assert synced["settings"]["branding"]["motto"] == "Proof of orbit"
        print("PASS repeat sync without duplicate changes")

        widgets = list(reversed(synced["settings"]["widgets"]))
        widgets[0] = {**widgets[0], "visible": False}
        updated = result(data_dir, "settings", {"widgets": widgets})
        assert updated["settings"]["widgets"] == widgets
        assert result(data_dir, "state") == updated
        print("PASS persisted dashboard order and visibility")

        moved = root / "Aurora test copy.db"
        make_save_copy(source, moved)
        path_changed = result(data_dir, "settings", {"databasePath": str(moved)})
        assert Path(path_changed["settings"]["databasePath"]) == moved.resolve()
        assert path_changed["syncSummary"] == updated["syncSummary"]
        moved.rename(root / "Relocated test copy.db")
        assert result(data_dir, "state") == path_changed, "Startup opened the missing source"
        failure = call(data_dir, "sync")
        assert failure["ok"] is False
        assert result(data_dir, "state") == path_changed
        print("PASS relocation without sync and preserved archive when source is missing")

        bad_db = root / "Other database.db"
        with closing(sqlite3.connect(bad_db)) as invalid:
            invalid.execute("CREATE TABLE unrelated(value TEXT)")
        rejected = call(data_dir, "settings", {"databasePath": str(bad_db)})
        assert rejected["ok"] is False
        assert result(data_dir, "state") == path_changed
        print("PASS incompatible database rejected without changing settings")

    assert file_hash(source) == source_hash, "Original Aurora database changed during verification"
    print("PASS original Aurora database SHA-256 unchanged")


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("aurora_save", type=Path)
    verify(parser.parse_args().aurora_save.resolve(strict=True))
