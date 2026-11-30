# Build from source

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
  --output 'C:\path\to\GalacticExplorationArchive-Windows-x64.zip'
```

The build packages the Electron runtime and its notices, Python and its licence, the application, and the user guide. The database is chosen in first-time setup.

For an existing Windows installation, build the smaller update package. Its folder contains the new app, PDF dependencies and guide. Extract it into the parent folder of the existing installation.

```powershell
py -3 -B tools\package_windows.py --update-only `
  --output 'C:\path\to\GalacticExplorationArchive-Update.zip'
```

## Publish a release

Prepare the release commit from the current `main`. Set the app version in `package.json`, add that version's entry at the top of `CHANGELOG.md`, and update the current release, both download URLs, and the **New in** section in `README.md`.

Start a dry run in **Actions** on the branch you want to test, or push the commit to a branch under `release-test/`. A dry run builds and checks the full Windows x64 ZIP and the update ZIP. Download both from the run's artifacts.

When the release commit is ready, push it to `release/v<version>`. For example, `release/v1.11.0` matches version `1.11.0` in `package.json`. GitHub Actions verifies the packages, attaches both ZIPs to a draft, and publishes that release. Once the downloads are public, the workflow advances `main` to the release commit so the front page shows the new version and links. GitHub supplies the workflow's short-lived repository credential for the whole release.

The build uses a pinned Windows runtime archive for Electron, portable Python, and the bundled PDF dependencies. When one of those changes, refresh the runtime archive and its SHA-256 pin, then test the new runtime in a dry run.

Apply edits to GitHub workflow files on `main` separately before preparing a versioned release. The repository credential can publish app changes from a release branch that uses the workflow already installed on `main`.

## Worker interface

Run `python -B backend/main.py <operation> --data-dir <path>` and supply a JSON object on standard input. The result is one JSON response on standard output. `probe`, `setup`, `state`, `sync` and `settings` handle import and configuration. `galaxy`, `system`, `mapSettings` and `route` use the local archive for exploration. `naval` lists the synced commands and fleets, or returns one fleet's details when given a `fleetId`. Dossiers use the current body record and its archived survey evidence. Events, reports, history, and snapshots are read from the local archive. First-time setup and the explicit Sync action are the import entry points for Aurora data.
