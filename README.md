# Galactic Exploration Archive

A Windows companion for Aurora 4X that turns your civilisation's records into an explorable archive. Browse the galaxy, inspect your naval commands and fleets, and preserve your campaign in reports and artwork.

Aurora Electrons inspired the Archive’s layout and does an outstanding job of making Aurora 4X’s complex data easy to explore. The Archive is the roleplay side of that pairing, turning the records from your save into in-universe reports, artwork, and a history of your civilisation. [Aurora Electrons](https://github.com/rubybrowncoat/Aurora-Electrons)

## Download for Windows

**Current release · v2.1.0**

| Download | How to use it |
| --- | --- |
| [Full Windows x64 package](https://github.com/feygan/galactic-exploration-archive/releases/download/v2.1.0/GalacticExplorationArchive-v2.1.0-Windows-x64.zip) | Extract the ZIP and run **Galactic Exploration Archive.exe**. Choose your Aurora save and civilisation during setup. |
| [Update an existing installation](https://github.com/feygan/galactic-exploration-archive/releases/download/v2.1.0/GalacticExplorationArchive-v2.1.0-Update.zip) | Close the Archive. Extract the ZIP into the folder containing **Galactic Exploration Archive** and choose **Replace**. Keep your **ArchiveData** folder. |

[All releases](https://github.com/feygan/galactic-exploration-archive/releases) · [Changelog](CHANGELOG.md) · [User guide](USER-GUIDE.md) · [Build from source](docs/BUILDING.md) · [Publish a release](docs/BUILDING.md#publish-a-release)

## New in v2.1.0

Select a fleet in **Naval Organisation** to generate a report on its composition, command, location, and orders. Write it offline or with your configured OpenAI model. Reopen earlier revisions, rename or delete reports, and export PDF or JSON.

Each fleet has an artwork gallery. Import your own image or generate one with OpenAI, then select it as optional report artwork.

Autonomous civilian shipping is hidden by default. Turn on **Show civilian shipping** in **Settings** to include it. Your own freighters and other player-operated commercial vessels remain visible. Save in Aurora and select **Sync** once after updating. [Naval Organisation user guide](USER-GUIDE.md#naval-organisation)

## Explore your campaign

- Map discovered systems and compare routes using distances from your Aurora save.
- Explore stars, planets, moons, colonies, and geological surveys. Keep notes on systems and bodies.
- Browse your naval command hierarchy and review fleet assignments and orders from your latest sync.
- See terrain and atmosphere reflected in body portraits, with real Solar System imagery for worlds close to starting conditions. [Solar System image credits](ui/assets/bodies/sol/README.md)
- Browse your event history and turn game records into scientific, exploration, military, and colonial reports.
- Generate planetary surveys, fleet reports, and creative accounts of whole systems or individual stars, with PDF and JSON exports.
- Collect artwork for bodies, events, systems, stars, and fleets. Attach a saved illustration to a report.

## Set up the Archive

The Archive reads your Aurora save in read-only mode and keeps its own local records. Offline report writing is available after setup. Optional hosted narrative and image generation use the OpenAI models configured in **Settings**.
