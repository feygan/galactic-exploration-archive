"""Copy pinned PDF dependencies from local Windows CPython and PDF.js installs."""

from argparse import ArgumentParser
from pathlib import Path
from shutil import copy2, copytree, ignore_patterns


ROOT = Path(__file__).resolve().parents[1]
PYTHON_DISTRIBUTIONS = {
    "reportlab": "reportlab-4.4.9.dist-info",
    "PIL": "pillow-13.0.0.dist-info",
    "charset_normalizer": "charset_normalizer-3.5.2.dist-info",
    "pypdf": "pypdf-6.21.4.dist-info",
}


def prepare(python_site, pdfjs):
    from json import loads

    if loads((pdfjs / "package.json").read_text(encoding="utf-8"))["version"] != "5.6.205":
        raise ValueError("Use pdfjs-dist 5.6.205.")
    python_target = ROOT / "backend/vendor"
    pdf_target = ROOT / "ui/vendor/pdfjs"
    pdf_target.mkdir(parents=True, exist_ok=True)
    for package, notices in PYTHON_DISTRIBUTIONS.items():
        for directory in (package, notices):
            copytree(
                python_site / directory, python_target / directory, dirs_exist_ok=True,
                ignore=ignore_patterns("__pycache__", "*.pyc", "tests", "test"),
            )
    for filename in ("pdf.min.mjs", "pdf.worker.min.mjs"):
        copy2(pdfjs / "legacy/build" / filename, pdf_target / filename)
    copy2(pdfjs / "LICENSE", pdf_target / "LICENSE")
    for directory in ("cmaps", "standard_fonts", "iccs"):
        copytree(pdfjs / directory, pdf_target / directory, dirs_exist_ok=True)


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--python-site", type=Path, required=True)
    parser.add_argument("--pdfjs", type=Path, required=True)
    args = parser.parse_args()
    prepare(args.python_site.resolve(), args.pdfjs.resolve())
