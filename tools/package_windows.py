"""Build a Windows portable application or an update for an existing installation."""

from argparse import ArgumentParser
from pathlib import Path
import shutil
import sys
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


APP_NAME = "Galactic Exploration Archive"
ROOT = Path(__file__).resolve().parents[1]


def install_electron(runtime_exe, destination):
    runtime_dir = runtime_exe.parent
    license_name = "LICENSE" if (runtime_dir / "LICENSE").is_file() else "LICENSE.electron.txt"
    expected = (license_name, "LICENSES.chromium.html", "icudtl.dat", "ffmpeg.dll")
    missing = [name for name in expected if not (runtime_dir / name).is_file()]
    if missing:
        raise ValueError(f"Electron runtime is missing {', '.join(missing)}")
    shutil.copy2(runtime_exe, destination / f"{APP_NAME}.exe")
    for source in runtime_dir.iterdir():
        if source.is_file() and (
            source.name in expected or source.suffix.lower() in (".dll", ".pak", ".bin")
            or source.name == "vk_swiftshader_icd.json"
        ):
            shutil.copy2(source, destination / source.name)
    shutil.copytree(runtime_dir / "locales", destination / "locales")


def install_python(python_home, destination):
    destination.mkdir()
    for name in ("python.exe", "LICENSE.txt"):
        shutil.copy2(python_home / name, destination / name)
    for name_pattern in ("python*.dll", "vcruntime*.dll"):
        for dll in python_home.glob(name_pattern):
            shutil.copy2(dll, destination / dll.name)
    libraries = shutil.ignore_patterns(
        "__pycache__", "site-packages", "test", "tests", "idlelib", "ensurepip",
        "turtledemo"
    )
    for directory in ("Lib", "DLLs"):
        shutil.copytree(python_home / directory, destination / directory, ignore=libraries)


def install_app(app_dir):
    for component in ("backend/vendor/reportlab", "ui/vendor/pdfjs"):
        if not (ROOT / component).is_dir():
            raise ValueError("Prepare the pinned PDF dependencies before packaging.")
    app_dir.mkdir()
    shutil.copy2(ROOT / "package.json", app_dir / "package.json")
    skip = shutil.ignore_patterns("__pycache__", "*.pyc", "tests", "test_*.py", "node_modules")
    for directory in ("desktop", "backend", "ui"):
        shutil.copytree(ROOT / directory, app_dir / directory, ignore=skip)


def write_package(output, electron_exe, python_home):
    if electron_exe is not None and not electron_exe.is_file():
        raise ValueError("Select the Electron runtime executable.")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix="galactic-package-", dir=output.parent) as workspace:
        workspace = Path(workspace)
        app = workspace / APP_NAME
        app.mkdir()
        resources = app / "resources"
        resources.mkdir()
        if electron_exe is not None:
            install_electron(electron_exe, app)
            install_python(python_home, resources / "python")
        install_app(resources / "app")
        shutil.copy2(ROOT / "USER-GUIDE.md", app / "USER-GUIDE.md")
        part = workspace / output.name
        with ZipFile(part, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
            for item in sorted(app.rglob("*")):
                if item.is_file():
                    # Keep retry builds byte-identical even when the checkout is newer.
                    member = ZipInfo(item.relative_to(workspace).as_posix())
                    member.create_system = 0
                    member.external_attr = 0x20
                    member.compress_type = ZIP_DEFLATED
                    member.file_size = item.stat().st_size
                    with item.open("rb") as source, archive.open(member, "w") as destination:
                        shutil.copyfileobj(source, destination)
        with ZipFile(part) as archive:
            damaged = archive.testzip()
            if damaged:
                raise ValueError(f"Package verification failed on {damaged}")
        part.replace(output)


def main():
    parser = ArgumentParser(description=__doc__)
    build = parser.add_mutually_exclusive_group(required=True)
    build.add_argument("--electron-exe", type=Path)
    build.add_argument("--update-only", action="store_true")
    parser.add_argument("--python-home", type=Path, default=Path(sys.base_prefix))
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    electron = args.electron_exe.resolve() if args.electron_exe else None
    write_package(args.output.resolve(), electron, args.python_home.resolve())
    print(args.output.resolve())


if __name__ == "__main__":
    main()
