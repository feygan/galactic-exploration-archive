# Galactic Exploration Archive

Phase 8 is the portable Windows release. Historical reports pull relevant facts from the selected civilisation's saved game, including terrain changes, related personnel postings, and dated ship and fleet records. Dramatised scenes are labelled and stored apart from source evidence. The Electron window calls a Python worker using scoped data from the local archive.

## Run from source

Use a Windows x64 Electron distribution and 64-bit CPython 3.12 for the pinned Windows wheels. Prepare the PDF dependencies before launching or building. Install ReportLab 4.4.9, Pillow 13.0.0, charset-normalizer 3.5.2, pypdf 6.21.4 and pdfjs-dist 5.6.205 into a local development environment. Supply their local directories to the preparation script.

```powershell
py -3.12 -B tools\prepare_pdf_dependencies.py `
  --python-site 'C:\path\to\Python312\Lib\site-packages' `
  --pdfjs 'C:\path\to\node_modules\pdfjs-dist'
```

Run the following from this project directory in PowerShell, substituting the local Electron executable path.

```powershell
& 'C:\path\to\electron.exe' .
```

The desktop host uses the bundled Python runtime when available and asks the Windows Python Launcher for Python 3.12 for source runs. To select a compatible interpreter or isolate development data from your normal archive, set the optional environment variables below before launch.

```powershell
$env:GALACTIC_ARCHIVE_PYTHON = 'C:\path\to\python.exe'
$env:GALACTIC_ARCHIVE_DATA_DIR = Join-Path (Get-Location) '.archive-dev'
```

## Build the portable package

```powershell
py -3 -B tools\package_windows.py `
  --electron-exe 'C:\path\to\electron.exe' `
  --output 'C:\path\to\GalacticExplorationArchive-Phase8-Windows-x64.zip'
```

The build packages the Electron runtime and its notices, Python and its licence, the application, and the user guide. The database is chosen in first-time setup.

For an existing Windows installation, build the smaller update package. Its folder contains the new app, PDF dependencies and guide. Extract it into the parent folder of the existing installation.

```powershell
py -3 -B tools\package_windows.py --update-only `
  --output 'C:\path\to\GalacticExplorationArchive-Phase8-Update.zip'
```

## Worker interface

Run `python -B backend/main.py <operation> --data-dir <path>` and supply a JSON object on standard input. The result is one JSON response on standard output. `probe`, `setup`, `state`, `sync` and `settings` handle import and configuration. `galaxy`, `system`, `mapSettings` and `route` use the local archive for exploration. Dossiers use the current body record and its archived survey evidence. Events, reports, history, and snapshots are read from the local archive. First-time setup and the explicit Sync action are the import entry points for Aurora data.
