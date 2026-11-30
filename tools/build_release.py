"""Build and verify both Windows ZIPs from a tagged checkout and pinned runtime."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from package_windows import APP_NAME


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_SHA256 = "d5e2058e47aa8a81517b69e60c50c72523e587bc1daaf86dc77fd520563cb07c"
APP_PATH = ("resources", "app")
PYTHON_PATH = ("resources", "python")
VENDOR_PATHS = (("backend", "vendor"), ("ui", "vendor", "pdfjs"))
ELECTRON_FILES = {
    f"{APP_NAME}.exe", "LICENSE", "LICENSE.electron.txt",
    "LICENSES.chromium.html", "icudtl.dat", "vk_swiftshader_icd.json",
}


def digest(path):
    with path.open("rb") as source:
        value = sha256()
        for block in iter(lambda: source.read(1024 * 1024), b""):
            value.update(block)
        return value.hexdigest()


def matches_runtime(parts):
    if len(parts) == 1:
        return parts[0] in ELECTRON_FILES or Path(parts[0]).suffix.lower() in (".dll", ".pak", ".bin")
    if parts[0] == "locales" or parts[:len(PYTHON_PATH)] == PYTHON_PATH:
        return True
    return any(parts[:len(APP_PATH + vendor)] == APP_PATH + vendor for vendor in VENDOR_PATHS)


def extract(archive, target, include):
    with ZipFile(archive) as source:
        for entry in source.infolist():
            name = entry.filename.removesuffix("/")
            parts = name.split("/")
            if (parts[0] != APP_NAME or any(part in ("", ".", "..") for part in parts)
                    or "\\" in name or ":" in name or stat.S_ISLNK(entry.external_attr >> 16)):
                raise ValueError(f"Unexpected path in {archive.name}: {entry.filename}")
            relative = tuple(parts[1:])
            if not relative or entry.is_dir() or not include(relative):
                continue
            destination = target.joinpath(*parts)
            if not destination.resolve().is_relative_to(target.resolve()):
                raise ValueError(f"Path outside the extraction folder: {entry.filename}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            with source.open(entry) as content, destination.open("xb") as output:
                shutil.copyfileobj(content, output)


def prepare_source(staging, runtime):
    staging.mkdir()
    ignore_files = shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules")

    def ignored(directory, names):
        skipped = set(ignore_files(directory, names))
        if Path(directory) in (ROOT / "backend", ROOT / "ui"):
            skipped.add("vendor")
        return skipped

    for directory in ("desktop", "backend", "ui"):
        shutil.copytree(ROOT / directory, staging / directory, ignore=ignored)
    for filename in ("package.json", "USER-GUIDE.md", "tools/package_windows.py"):
        target = staging / filename
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / filename, target)
    for path in VENDOR_PATHS:
        shutil.copytree(runtime.joinpath(*APP_PATH, *path), staging.joinpath(*path))


def checked_packages(full, update, tag, workspace):
    prefix = f"{APP_NAME}/resources/app/"
    guide = f"{APP_NAME}/USER-GUIDE.md"

    def manifest(archive):
        return {entry.filename: (entry.CRC, entry.file_size) for entry in archive.infolist()}

    with ZipFile(full) as complete, ZipFile(update) as upgrade:
        expected = {name: info for name, info in manifest(complete).items()
                    if name.startswith(prefix) or name == guide}
        if expected != manifest(upgrade):
            raise ValueError("The Windows packages contain different app or guide files.")
        version = json.loads(complete.read(f"{prefix}package.json"))["version"]
        if f"v{version}" != tag:
            raise ValueError("The packaged app has the wrong version.")

    def smoke_file(parts):
        return (parts[:len(PYTHON_PATH)] == PYTHON_PATH
                or parts[:len(APP_PATH) + 1] == APP_PATH + ("backend",))

    extract(full, workspace / "smoke", smoke_file)
    app = workspace / "smoke" / APP_NAME
    python = app.joinpath(*PYTHON_PATH, "python.exe")
    backend = app.joinpath(*APP_PATH, "backend", "main.py")
    state = subprocess.run(
        [str(python), "-E", "-s", "-B", "-X", "utf8", str(backend), "state",
         "--data-dir", str(workspace / "smoke-data")],
        input="{}", text=True, encoding="utf-8", capture_output=True, check=True, timeout=45,
    )
    response = json.loads(state.stdout)
    if not response.get("ok") or response["result"]["configured"] is not False:
        raise ValueError("The packaged backend failed first-run startup.")


def build_release(tag, runtime_zip, output):
    version = json.loads((ROOT / "package.json").read_text(encoding="utf-8"))["version"]
    if not re.fullmatch(r"v(?:0|[1-9][0-9]*)(?:\.(?:0|[1-9][0-9]*)){2}", tag) or tag != f"v{version}":
        raise ValueError("The release tag must match the app version in package.json.")
    if digest(runtime_zip) != RUNTIME_SHA256:
        raise ValueError("The pinned Windows runtime ZIP checksum did not match.")

    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="release-build-", dir=output) as directory:
        workspace = Path(directory).resolve()
        runtime_root = workspace / "runtime"
        extract(runtime_zip, runtime_root, matches_runtime)
        runtime = runtime_root / APP_NAME
        staging = workspace / "source"
        prepare_source(staging, runtime)

        python_home = runtime.joinpath(*PYTHON_PATH)
        python = str(python_home / "python.exe")
        environment = {key: value for key, value in os.environ.items()
                       if key.upper() not in ("OPENAI_API_KEY", "PYTHONPATH", "PYTHONHOME")}
        environment["PYTHONPATH"] = str(staging / "backend" / "vendor")
        test_temp = workspace / "test-temp"
        test_temp.mkdir()
        # Hosted Windows can supply an aliased user temp path. Backup tests
        # exercise real files and require the original, resolved path.
        environment["TMPDIR"] = str(test_temp.resolve())
        subprocess.run(
            [python, "-s", "-B", "-X", "utf8", "-m", "unittest", "discover",
             "-s", "backend", "-p", "test_*.py"],
            cwd=staging, env=environment, check=True, timeout=300,
        )

        packager = [python, "-E", "-s", "-B", str(staging / "tools" / "package_windows.py")]
        full = workspace / f"GalacticExplorationArchive-{tag}-Windows-x64.zip"
        update = workspace / f"GalacticExplorationArchive-{tag}-Update.zip"
        subprocess.run(
            [*packager, "--electron-exe", str(runtime / f"{APP_NAME}.exe"),
             "--python-home", str(python_home), "--output", str(full)],
            check=True, timeout=300,
        )
        subprocess.run([*packager, "--update-only", "--output", str(update)], check=True, timeout=180)
        checked_packages(full, update, tag, workspace)
        for package in (full, update):
            checksum = digest(package)
            package.replace(output / package.name)
            print(f"{checksum}  {package.name}", flush=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--runtime-zip", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build_release(args.tag, args.runtime_zip.resolve(), args.output.resolve())
