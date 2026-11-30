# Galactic Exploration Archive

A Windows companion for Aurora 4X that turns your civilisation's records into an explorable archive. Browse the galaxy, inspect your colonies and naval fleets, follow your commanders' careers, and preserve your campaign in reports and artwork.

Aurora Electrons inspired the Archive’s layout and does an outstanding job of making Aurora 4X’s complex data easy to explore. The Archive is the roleplay side of that pairing, turning the records from your save into in-universe reports, artwork, and a history of your civilisation. [Aurora Electrons](https://github.com/rubybrowncoat/Aurora-Electrons)

## Download for Windows

**Current release · v2.5.4**

| Download | How to use it |
| --- | --- |
| [Full Windows x64 package](https://github.com/feygan/galactic-exploration-archive/releases/download/v2.5.4/GalacticExplorationArchive-v2.5.4-Windows-x64.zip) | Extract the ZIP and run **Galactic Exploration Archive.exe**. Choose your Aurora save and civilisation during setup. |
| [Update an existing installation](https://github.com/feygan/galactic-exploration-archive/releases/download/v2.5.4/GalacticExplorationArchive-v2.5.4-Update.zip) | Close the Archive. Extract the ZIP into the folder containing **Galactic Exploration Archive** and choose **Replace**. Keep your **ArchiveData** folder. |

[All releases](https://github.com/feygan/galactic-exploration-archive/releases) · [Changelog](CHANGELOG.md) · [User guide](USER-GUIDE.md) · [Build from source](docs/BUILDING.md) · [Publish a release](docs/BUILDING.md#publish-a-release)

## New in v2.5.4

- Check individual events or use **Select all in Inbox** to dismiss suggestions together. The selection follows any active filters. Dismissed items remain in **Reviewed**. [Events guide](USER-GUIDE.md#dismiss-restore-and-ignore-suggestions)
- Remove unwanted **Ship Classes** and **Colonies** entries from their directories. The Archive remembers the removals after Sync and preserves saved reports and artwork. Retired and deceased commanders leave the active directory when Sync imports their new status. [Ship Classes guide](USER-GUIDE.md#browse-ship-classes) · [Colonies guide](USER-GUIDE.md#browse-settlements-and-outposts) · [Commanders guide](USER-GUIDE.md#browse-personnel-and-assignments)

## Explore your campaign

- Map discovered systems and compare routes using distances from your Aurora save.
- Explore stars, planets, moons, colonies, and geological surveys. Keep notes on systems and bodies.
- Browse your naval command hierarchy and review fleet assignments and orders from your latest sync.
- See terrain and atmosphere reflected in body portraits, with real Solar System imagery for worlds close to starting conditions. [Solar System image credits](ui/assets/bodies/sol/README.md)
- Browse your event history and turn game records into scientific, exploration, military, and colonial reports.
- Generate planetary surveys, colony, fleet, ship, ship class and personnel reports, and creative accounts of whole systems or individual stars, with PDF and JSON exports.
- Collect artwork for bodies, events, systems, stars, colonies, fleets, ships, classes, and commanders. Attach a saved illustration to a report.

## Set up the Archive

The Archive reads your Aurora save in read-only mode and keeps its own local records. Offline report writing is available after setup. Optional hosted narrative and image generation use the OpenAI models configured in **Settings**.
