# Galactic Exploration Archive

A Windows companion for Aurora 4X that turns your civilisation's records into an explorable archive. Browse the galaxy, inspect your colonies and naval fleets, follow your commanders' careers, and preserve your campaign in reports and artwork.

Aurora Electrons inspired the Archive’s layout and does an outstanding job of making Aurora 4X’s complex data easy to explore. The Archive is the roleplay side of that pairing, turning the records from your save into in-universe reports, artwork, and a history of your civilisation. [Aurora Electrons](https://github.com/rubybrowncoat/Aurora-Electrons)

## Download for Windows

**Current release · v2.33.0**

| Download | How to use it |
| --- | --- |
| [Full Windows x64 package](https://github.com/feygan/galactic-exploration-archive/releases/download/v2.33.0/GalacticExplorationArchive-v2.33.0-Windows-x64.zip) | Extract the ZIP and run **Galactic Exploration Archive.exe**. Choose your Aurora save and civilisation during setup. |
| [Update an existing installation](https://github.com/feygan/galactic-exploration-archive/releases/download/v2.33.0/GalacticExplorationArchive-v2.33.0-Update.zip) | Close the Archive. Extract the ZIP into the folder containing **Galactic Exploration Archive** and choose **Replace**. Keep your **ArchiveData** folder. |

[All releases](https://github.com/feygan/galactic-exploration-archive/releases) · [Changelog](CHANGELOG.md) · [User guide](USER-GUIDE.md) · [Build from source](docs/BUILDING.md) · [Publish a release](docs/BUILDING.md#publish-a-release)

## New in v2.33.0

Open **Xenology → Intelligence → Behavioural profiles** and expand a profile to see which of six evidence categories support it and which count against it. All seven profiles now use revised weights. The Archive compares observed ship equipment, distinguishes a ruin’s builders from the forces present and recognises conflicting evidence from earlier encounters.

[Read the weights](USER-GUIDE.md#compare-behavioural-profiles) · [Compare saved judgements](USER-GUIDE.md#choose-an-intelligence-report)

## New in v2.32.0

Save in Aurora and run **Sync**. Xenology now leaves your own species and their resident genetic variants out of the register. Open a contact’s **Intelligence** and select a name under **Observed classes** or **Ground observations**. Each class has its own evidence, history, reports and artwork.

[Open a class card](USER-GUIDE.md#open-a-class-card) · [Create a report or recognition plate](USER-GUIDE.md#create-xenology-reports-and-artwork)

## New in v2.31.0

Open a contact in **Xenology → Intelligence**. Expand **Behavioural profiles** to compare seven explanations for the same sightings. Each profile shows the observations that support or contradict it, with points you can check. **Encounter record** shows where and when you saw the ships. **History** tracks changes in your interpretation.

Eight new reports range from a preliminary contact assessment to a misidentification inquiry. Compare two editions to see what changed your analysts' minds. [Compare profiles](USER-GUIDE.md#compare-behavioural-profiles) · [Choose a report](USER-GUIDE.md#choose-an-intelligence-report)

## New in v2.30.0

What do you actually know about **Aliens #17**? Open **Xenology → Intelligence** for a proposed identity, the observations behind it and any competing explanations. Use **Tentative identifications** to find leads. Review a suggestion before changing its classification, or leave it open and watch the assessment develop on Sync.

Save an **Intelligence assessment** report to preserve the judgement your analysts made that day. The assessment runs locally, even with hosted generation switched off. [Assess an unidentified contact](USER-GUIDE.md#assess-an-unidentified-contact)

## New in v2.29.0

Run **Sync**, then open **Xenology**. Follow a contact from its first sighting to a full dossier. Connect civilisations with their species, explore lost societies, and build up a history through reports, illustrations and editable lore. If you recognise a Star Swarm that Aurora still calls an NPR, preview the link changes before you reclassify it. [Explore Xenology](USER-GUIDE.md#xenology)

Choose narrative and image models from separate dropdowns in **Settings → AI and artwork**. Each time you run the Archive, the first OpenAI text request and the first OpenAI image request check for newer versions in their respective series. You decide whether to switch. [Choose models](USER-GUIDE.md#ai-and-artwork)

## New in v2.28.0

Give several settlements a shared history. In **Science → Archaeology**, select a ruin and assign it to a known civilisation, even after recovery is complete. You can return to Aurora's original identification at any time. [Assign ruins](USER-GUIDE.md#assign-ruins-to-a-civilisation)

Delete a single report or image from its list, regenerate a fragment, or clear a world's survey outcome to run a fresh initial survey while keeping the old reports. [Start a fresh survey](USER-GUIDE.md#start-a-fresh-initial-survey)

## New in v2.27.0

Save in Aurora, then **Sync** and open **Science**. Follow a lost civilisation across several worlds, track ancient constructs through activation, or open the **Biosphere field guide** to compare organisms from new surveys. **Terraforming** now sits in the same group. [Science guide](USER-GUIDE.md#science)

New planetary surveys can describe food webs in methane basins, ammonia landscapes, dry sulphurous regions and oceans under ice. The Archive keeps the first assessment and the history of each discovery. Revisit a site after a recovery to see what changed. [Planetary surveys](USER-GUIDE.md#initial-planetary-surveys-and-resurveys)

## New in v2.26.0

In **Terraforming → Synced terraforming capacity**, see how many people live on the surface and in orbit, how many work in services and how many are available for industry. If the ground terraformers are short of workers, the Archive estimates how many additional orbital residents would bring them to full staffing. [Workforce guide](USER-GUIDE.md#check-orbital-workforce-and-staffing)

## New in v2.25.0

In **Terraforming**, enter a total under **Planned ground facilities (optional)** to forecast a different build-out. Compare its output and schedule with your synced capacity. Enter **0** to model orbital terraformers alone, or clear the field to return to the saved workforce. [Facility planning guide](USER-GUIDE.md#model-a-different-number-of-terraforming-facilities)

## New in v2.24.1

The Terraforming **Body** list follows orbital order. Each planet is followed by its moons, so Earth and Luna appear together. Asteroids and comets follow the planetary groups. Colony cost is still shown beside each world. [Terraforming guide](USER-GUIDE.md#calculate-a-terraforming-plan-offline)

## New in v2.24.0

Select a **Final terrain** to see the water and temperature settings, the Aurora gas orders from your forecast, and how the result compares with that landscape’s requirements. If you can’t select a terrain, the card explains why and gives you a **Next step**. [Terrain planning guide](USER-GUIDE.md#choose-a-final-terrain)

## New in v2.23.0

The Terraforming Assistant now shows an optional **Final terrain** card after the forecast. Choose a landscape that fits the projected environment and the body's terrain family to read a short description. The card works offline. [Terrain planning guide](USER-GUIDE.md#choose-a-final-terrain)

## New in v2.22.2

Event reports now accept a factual account returned as a single paragraph. If part of a completed reply is unusable, the Archive can finish the report locally and show which part used offline writing. [Event reports guide](USER-GUIDE.md#event-reports-and-their-evidence)

## New in v2.22.1

- **Dramatised reconstruction** stays with the event until its outcome is clear. A fatal accident can end at the scene, and a research breakthrough can end with the observation that settles it.
- **Historical reconstruction** artwork for an event uses the action in the selected report. You can prepare a fresh prompt for a report you already have. [Event artwork guide](USER-GUIDE.md#illustrate-a-specific-event-report)

## New in v2.22.0

- Keep an event or a particular report revision in **Government → Government Records**. A filed record stays available after the officer leaves the roster. [Government Records guide](USER-GUIDE.md#government-records)
- New **Dramatised reconstruction** scenes stay close to the subject and its immediate consequence. A medical retirement, for example, can show how an illness brings the officer's service to an end. [Report writing guide](USER-GUIDE.md#generate-a-report-and-choose-a-writing-method)

## New in v2.21.0

- Generated reports keep their recorded evidence and add developed fictional scenes shaped by the subject, setting and outcome.
- Artwork prompts can take a visible moment from the selected report's reconstruction. [Writing and artwork guide](USER-GUIDE.md#generate-a-report-and-choose-a-writing-method)

## New in v2.20.0

- Select a table column heading to sort it, and select it again to reverse the order. The full filtered list sorts before the Archive shows a page or truncates a roster. [Sorting guide](USER-GUIDE.md#sort-table-columns)

## New in v2.19.0

- Open **Cartography** for a survey and exploration briefing and shortcuts to **Galaxy Map** and **System Explorer**.
- Open **Government** for a briefing on regional administration, settlements and serving personnel, alongside **Sectors**, **Colonies** and **Commanders**.
- Both pages use your latest synced campaign to write short offline briefings and link to the records they cover. [Cartography and Government guide](USER-GUIDE.md#cartography-and-government)

## New in v2.18.0

- Browse your civilisation's **Sectors**, including their headquarters, current governors, member systems and colonies. Open linked records or create a report or illustration for the sector.
- Shortlist or simulate a sector governor using Aurora's qualification and the needs of the member colonies. [Sectors guide](USER-GUIDE.md#sectors)

## New in v2.17.0

- A commander's **Traits** card pairs each recorded trait with a short, personalised piece of Archive lore. The vignettes draw on the commander's profile and work offline. [Commander backgrounds](USER-GUIDE.md#read-commander-backgrounds)

## New in v2.16.0

- Shortlist, select or simulate planetary governor appointments from a colony card. Candidate bonuses are weighed against what the colony does, along with experience, local connections and relevant traits. [Governor selection guide](USER-GUIDE.md#select-a-planetary-governor)
- Sync shows commanders' recorded graduation worlds and automatically creates lasting homeworlds and short biographies for Archive lore. [Commander background guide](USER-GUIDE.md#read-commander-backgrounds)

## New in v2.15.0

- Discover your civilisation's academies in **Commanders**, give them Military, Science or Civic identities, and simulate commandant appointments from eligible serving personnel.
- Generate academy names and appointment stories offline, then create dossiers and keep illustrations in each academy's gallery. [Academies guide](USER-GUIDE.md#manage-academies-and-simulate-appointments)

## New in v2.14.1

- Updated the [user guide](USER-GUIDE.md) included with the Windows packages.

## New in v2.14.0

- Browse the Aurora event types in your save and choose which ones appear in the Events inbox. [Events guide](USER-GUIDE.md#events)
- Focus on notifications from the current sync cycle, review older alerts in Archived, and dismiss a notification type to silence future alerts of that type. [Notifications guide](USER-GUIDE.md#notifications)
- Organise the sidebar into named, collapsible sections. Removing a section returns its entries to the main sidebar. [Sidebar guide](USER-GUIDE.md#reorder-the-sidebar)

## New in v2.13.1

- The terraforming picker uses the current synced body conditions to calculate colony cost when possible. Select a body to see a different colony value still recorded in the save.

## New in v2.13.0

- See the synced installations, workforce, orbital ships, and command bonuses behind each body's terraforming output. Low-gravity bodies show their colony cost and gravity suffix in the picker.
- The offline calculator can give you an Aurora **Maximum Atm** cutoff on cold and warm worlds. Enable lore to get a copy-ready fleet alarm for those stages. [Terraforming Assistant guide](USER-GUIDE.md#terraforming-assistant)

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
