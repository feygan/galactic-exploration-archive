# Galactic Exploration Archive user guide

The Archive is a Windows companion for Aurora 4X. It turns your civilisation's save data into a map, colony records, a naval command browser, a personnel directory, campaign history, and in-universe reports and artwork. This guide follows the v2.33.0 interface.

## Contents

- [Use the Archive without OpenAI](#use-the-archive-without-openai)
- [Installation and updates](#installation-and-updates)
- [Campaign setup and sync](#campaign-setup-and-sync)
- [Dashboard and navigation](#dashboard-and-navigation)
- [Cartography and Government](#cartography-and-government)
- [Science](#science)
- [Xenology](#xenology)
- [Galaxy map](#galaxy-map)
- [Route planner](#route-planner)
- [System Explorer](#system-explorer)
- [Sectors](#sectors)
- [Colonies](#colonies)
- [Terraforming Assistant](#terraforming-assistant)
- [Naval Organisation](#naval-organisation)
- [Commanders](#commanders)
- [Government Records](#government-records)
- [Notes and map markers](#notes-and-map-markers)
- [Reports and dossiers](#reports-and-dossiers)
- [Artwork](#artwork)
- [Events](#events)
- [Historical Archive](#historical-archive)
- [Search](#search)
- [Notifications](#notifications)
- [Settings](#settings)
- [Backups and moving to another PC](#backups-and-moving-to-another-pc)
- [Troubleshooting](#troubleshooting)
- [Design inspiration](#design-inspiration)

<details>
<summary>Show all subsections</summary>

- [Use the Archive without OpenAI](#use-the-archive-without-openai)
- [Installation and updates](#installation-and-updates)
  - [Install for Windows](#install-for-windows)
  - [Update an existing installation](#update-an-existing-installation)
  - [Where your archive lives](#where-your-archive-lives)
- [Campaign setup and sync](#campaign-setup-and-sync)
  - [Connect your Aurora save](#connect-your-aurora-save)
  - [Sync after playing Aurora](#sync-after-playing-aurora)
  - [Read the sync summary](#read-the-sync-summary)
  - [Move or replace the database file](#move-or-replace-the-database-file)
- [Dashboard and navigation](#dashboard-and-navigation)
  - [Move around the Archive](#move-around-the-archive)
  - [Reorder the sidebar](#reorder-the-sidebar)
  - [Sort table columns](#sort-table-columns)
  - [Read the campaign snapshot](#read-the-campaign-snapshot)
  - [Customise the dashboard](#customise-the-dashboard)
  - [Review the latest sync](#review-the-latest-sync)
- [Cartography and Government](#cartography-and-government)
- [Science](#science)
  - [Explore a living world](#explore-a-living-world)
  - [Follow a site through recovery](#follow-a-site-through-recovery)
  - [Assign ruins to a civilisation](#assign-ruins-to-a-civilisation)
  - [Delete or regenerate an interpretation](#delete-or-regenerate-an-interpretation)
  - [Illustrate a discovery](#illustrate-a-discovery)
- [Xenology](#xenology)
  - [Read a dossier](#read-a-dossier)
  - [Open a class card](#open-a-class-card)
  - [Assess an unidentified contact](#assess-an-unidentified-contact)
  - [Compare behavioural profiles](#compare-behavioural-profiles)
  - [Follow encounters](#follow-encounters)
  - [Choose an intelligence report](#choose-an-intelligence-report)
  - [Correct a classification](#correct-a-classification)
  - [Build a shared history](#build-a-shared-history)
  - [Create Xenology reports and artwork](#create-xenology-reports-and-artwork)
- [Galaxy map](#galaxy-map)
  - [Read and navigate the jump network](#read-and-navigate-the-jump-network)
  - [Find and inspect a system or world](#find-and-inspect-a-system-or-world)
  - [Use map layers](#use-map-layers)
  - [Arrange systems on the chart](#arrange-systems-on-the-chart)
- [Route planner](#route-planner)
  - [Choose departure and arrival points](#choose-departure-and-arrival-points)
  - [Understand the route result](#understand-the-route-result)
- [System Explorer](#system-explorer)
  - [Open a system and read its summary](#open-a-system-and-read-its-summary)
  - [Read the stellar and satellite diagrams](#read-the-stellar-and-satellite-diagrams)
  - [How body icons are chosen](#how-body-icons-are-chosen)
  - [Focus on a body's moons](#focus-on-a-bodys-moons)
  - [Filter the body catalogue](#filter-the-body-catalogue)
  - [Inspect a star](#inspect-a-star)
  - [Inspect a planet, moon, or minor body](#inspect-a-planet-moon-or-minor-body)
  - [Inspect jump points and colonies](#inspect-jump-points-and-colonies)
- [Sectors](#sectors)
  - [Browse a sector](#browse-a-sector)
  - [Select a sector governor](#select-a-sector-governor)
  - [Create sector reports and artwork](#create-sector-reports-and-artwork)
- [Colonies](#colonies)
  - [Browse settlements and outposts](#browse-settlements-and-outposts)
  - [Review or change a colony type](#review-or-change-a-colony-type)
  - [Select a planetary governor](#select-a-planetary-governor)
  - [Create colony reports and artwork](#create-colony-reports-and-artwork)
- [Terraforming Assistant](#terraforming-assistant)
  - [Calculate a terraforming plan offline](#calculate-a-terraforming-plan-offline)
  - [Model a different number of terraforming facilities](#model-a-different-number-of-terraforming-facilities)
  - [Choose a final terrain](#choose-a-final-terrain)
  - [Read the synced terraforming capacity](#read-the-synced-terraforming-capacity)
  - [Set water orders and fleet alarms](#set-water-orders-and-fleet-alarms)
  - [Write a report and illustrate the plan](#write-a-report-and-illustrate-the-plan)
- [Naval Organisation](#naval-organisation)
  - [Browse commands and fleets](#browse-commands-and-fleets)
  - [Review the fleet and its orders](#review-the-fleet-and-its-orders)
  - [Inspect an individual ship](#inspect-an-individual-ship)
  - [Browse ship classes](#browse-ship-classes)
  - [Set a class artwork standard](#set-a-class-artwork-standard)
  - [Show civilian shipping](#show-civilian-shipping)
- [Commanders](#commanders)
  - [Browse personnel and assignments](#browse-personnel-and-assignments)
  - [Read commander backgrounds](#read-commander-backgrounds)
  - [Create personnel reports and portraits](#create-personnel-reports-and-portraits)
  - [Manage academies and simulate appointments](#manage-academies-and-simulate-appointments)
- [Government Records](#government-records)
- [Notes and map markers](#notes-and-map-markers)
  - [Create or edit a system note](#create-or-edit-a-system-note)
  - [Keep a note on a specific world](#keep-a-note-on-a-specific-world)
  - [Mark a system on the map](#mark-a-system-on-the-map)
- [Reports and dossiers](#reports-and-dossiers)
  - [Write, edit and import reports](#write-edit-and-import-reports)
  - [Generate a report and choose a writing method](#generate-a-report-and-choose-a-writing-method)
  - [Initial planetary surveys and resurveys](#initial-planetary-surveys-and-resurveys)
  - [Start a fresh initial survey](#start-a-fresh-initial-survey)
  - [Choose the survey presentation](#choose-the-survey-presentation)
  - [Link an existing survey](#link-an-existing-survey)
  - [System and star reports](#system-and-star-reports)
  - [Fleet reports](#fleet-reports)
  - [Ship reports and artwork](#ship-reports-and-artwork)
  - [Event reports and their evidence](#event-reports-and-their-evidence)
  - [Read, print and export reports](#read-print-and-export-reports)
  - [Find, rename and delete report revisions](#find-rename-and-delete-report-revisions)
  - [Report presentation and numbering](#report-presentation-and-numbering)
- [Artwork](#artwork)
  - [Open the right gallery](#open-the-right-gallery)
  - [Import and preview an image](#import-and-preview-an-image)
  - [Prepare an illustration prompt](#prepare-an-illustration-prompt)
  - [Use ship-class references in fleet artwork](#use-ship-class-references-in-fleet-artwork)
  - [Illustrate a specific event report](#illustrate-a-specific-event-report)
  - [Generate an image with OpenAI](#generate-an-image-with-openai)
  - [Include an image in a report](#include-an-image-in-a-report)
  - [Rename, reuse, or delete artwork](#rename-reuse-or-delete-artwork)
- [Events](#events)
  - [Inbox and Reviewed](#inbox-and-reviewed)
  - [Where events come from](#where-events-come-from)
  - [Follow terraforming events](#follow-terraforming-events)
  - [Read the record and its evidence](#read-the-record-and-its-evidence)
  - [Dismiss, restore and ignore suggestions](#dismiss-restore-and-ignore-suggestions)
  - [Pin an event and save a personal note](#pin-an-event-and-save-a-personal-note)
- [Historical Archive](#historical-archive)
  - [Filter history and open linked records](#filter-history-and-open-linked-records)
  - [Read a saved galaxy map](#read-a-saved-galaxy-map)
  - [Add a player milestone](#add-a-player-milestone)
- [Search](#search)
  - [What Search can find](#what-search-can-find)
  - [Narrow the search and read results](#narrow-the-search-and-read-results)
- [Notifications](#notifications)
  - [Read and manage alerts](#read-and-manage-alerts)
  - [Control sync alerts](#control-sync-alerts)
- [Settings](#settings)
  - [Database and event suggestions](#database-and-event-suggestions)
  - [AI and artwork](#ai-and-artwork)
    - [Choose a narrative model](#choose-a-narrative-model)
    - [Choose an image model](#choose-an-image-model)
    - [Check model access for your API project](#check-model-access-for-your-api-project)
  - [API credit estimate](#api-credit-estimate)
  - [Civilisation identity](#civilisation-identity)
  - [Report defaults](#report-defaults)
  - [Appearance and notification preferences](#appearance-and-notification-preferences)
- [Backups and moving to another PC](#backups-and-moving-to-another-pc)
  - [Create, retain and export backups](#create-retain-and-export-backups)
  - [Review and restore a backup](#review-and-restore-a-backup)
  - [Transfer to another PC](#transfer-to-another-pc)
- [Troubleshooting](#troubleshooting)
  - [The app starts with an empty archive](#the-app-starts-with-an-empty-archive)
  - [The database will not validate or sync](#the-database-will-not-validate-or-sync)
  - [A system, body or event is missing](#a-system-body-or-event-is-missing)
  - [OpenAI generation is unavailable](#openai-generation-is-unavailable)
  - [A report or image is missing after an update](#a-report-or-image-is-missing-after-an-update)
  - [Report an issue](#report-an-issue)
- [Design inspiration](#design-inspiration)

</details>

## Use the Archive without OpenAI

You can set up and use the Archive without an OpenAI account, API key or paid API credits. Leave **Enable OpenAI generation** off in **Settings → AI and artwork**. The features below run locally and use no OpenAI API credits.

| Feature | What works without an API key |
| --- | --- |
| [Government Records](#government-records) | File selected events and report revisions, then search the register or reopen a preserved document or illustration. |
| [Campaign setup and sync](#campaign-setup-and-sync) | Import an Aurora save, refresh it after playing, review changes and customise your dashboard. |
| [Cartography and Government](#cartography-and-government) | Read local briefings based on the latest synced save and open the systems, sectors, colonies and commanders they highlight. |
| [Exploration](#galaxy-map) | Browse discovered systems, stars, worlds and moons. Calculate routes from saved jump-point locations, inspect surveys and minerals, and keep notes or map markers. Built-in star and body illustrations are included. |
| [Colonies](#colonies), [Naval Organisation](#naval-organisation) and [Commanders](#commanders) | Inspect facilities, fleets, orders, ships, classes and personnel. Use the local colony-type suggestion based on the save or set your own type. |
| [Sectors](#sectors) | Browse regional headquarters, governors, systems and colonies. Shortlist administrators and simulate a sector appointment. Write or import reports, prepare an artwork prompt and import images. |
| [Planetary governors](#select-a-planetary-governor) and [Commander backgrounds](#read-commander-backgrounds) | Shortlist and simulate governors, record the outcome and its story, and build commander backstories automatically on Sync. |
| [Academy commandants](#manage-academies-and-simulate-appointments) | Name and classify academies, simulate an appointment from serving personnel, and save its story. Academy dossiers support offline writing, and academy galleries support image imports and prompt preparation. |
| [Events](#events) and [Historical Archive](#historical-archive) | Review imported events and suggestions, follow discoveries and milestones, revisit saved maps and search your campaign. |
| [Science](#science) | Browse known sites and constructs, review recovered fragments and search your field guide. Each new planetary survey can generate a local ecology without an API key. |
| [Terraforming Assistant](#terraforming-assistant) | Calculate colony costs, gas and water orders, capacity and completion forecasts. Explore eligible terrain for the projected conditions. Enable lore for fleet alarm instructions and engineering reports you can create locally. |
| [Reports and dossiers](#reports-and-dossiers) | Generate reports and surveys using the built-in writing templates. Write, edit or import reports, attach saved artwork, and view, print or export PDF and JSON files where available. |
| [Artwork](#artwork) | Prepare and copy illustration prompts, import your own images, browse and export saved artwork, and use it in reports. |
| [Backups and moving to another PC](#backups-and-moving-to-another-pc) | Create, export and restore Archive backups. Local settings, notifications and report branding also work without a key. |

The hosted features that require an API key and a configured model are **OpenAI report writing**, **Generate image** and **Suggest with OpenAI** for colony types. You can skip [AI setup](#ai-and-artwork) and [the API credit estimate](#api-credit-estimate) if you use the local options.

## Installation and updates

### Install for Windows

1. Open [GitHub Releases](https://github.com/feygan/galactic-exploration-archive/releases/latest) and choose the **full Windows x64 package**.
2. Extract the ZIP to a folder where you can write files. You can put it inside the Aurora installation or keep it elsewhere.
3. Open **Galactic Exploration Archive.exe** from the extracted **Galactic Exploration Archive** folder. Keep the rest of the extracted files next to the executable.

The full download includes the Electron and Python runtimes and the PDF viewer. A first launch opens the setup wizard.

### Update an existing installation

1. Close the Archive.
2. Download the **Update** ZIP for the release you want. The updates are cumulative from v1.0.0.
3. Extract the ZIP into the folder **containing** your existing **Galactic Exploration Archive** folder. Let Windows replace the application files.
4. Reopen the existing executable. Keep your **ArchiveData** folder with the installation.

For example, if the executable is in `D:\Games\Galactic Exploration Archive`, extract the update into `D:\Games`. The update ZIP already contains a **Galactic Exploration Archive** folder.

After upgrading to v2.3.0, save in Aurora and select **Sync** to populate [Colonies](#colonies) and its links in System Explorer.

### Where your archive lives

Aurora and the Archive use separate databases. Aurora’s `AuroraDB.db` is the source for each import. The Archive opens it read-only and saves its own reports, notes and history separately.

The portable app uses **ArchiveData** beside the executable when it can write there. A fresh installation in a protected folder uses `%LOCALAPPDATA%\GalacticExplorationArchive\ArchiveData`. The app reuses an existing archive it finds in that fallback location.

| File or folder | What it contains |
| --- | --- |
| `resources/app` | Application code, report libraries and the PDF viewer |
| `resources/python` | Bundled Python runtime |
| `ArchiveData/archive.sqlite3` | Campaign data, settings, reports, artwork, notes, map markers and history |
| `ArchiveData/api-credits.sqlite3` | The saved USD credit balance and locally recorded usage used for the estimate |
| `ArchiveData/backups` | Manual, automatic and pre-restore `.gea-backup` files |
| `ArchiveData/dossier-files` | Managed copies used for previews and exports |
| `ArchiveData/diagnostics.log` | Recent errors from the Archive’s background worker |

## Campaign setup and sync

### Connect your Aurora save

Setup and **Sync** read your local Aurora save and work without configuring OpenAI.

1. On **Connect your Aurora save**, use **Browse** or enter the path to `AuroraDB.db`.
2. Select **Validate database**. The Archive checks that the file is readable and displays the **Saved game**, **Player civilisation**, and in-game date when available.
3. If the database contains several games, choose the game first. Then choose the civilisation whose discoveries, surveys and records the Archive should use.
4. Select **Continue**. On **Confirm civilisation identity**, review the imported name and species, and fill in the optional branding fields you want to appear in the Archive or on reports. You can edit these later under [Civilisation identity](#civilisation-identity).
5. Select **Import campaign** to create the initial archive and open the dashboard. Use **Back** before importing if you need to correct the source or selection.

### Sync after playing Aurora

1. Save your campaign in Aurora and let the save finish.
2. In the Archive choose **Sync** in the page header.
3. Open **Latest sync summary** in the sidebar to review the results.

Sync imports the latest state available to your selected civilisation. It checks newly known systems and routes, geological and colony changes, imported events, milestones, and whether planetary dossiers need attention. It also refreshes naval commands, fleets, and orders. The dashboard opens from the last successful import when you start the Archive. You choose when to sync.

The first import provides a baseline for detecting subsequent changes. An unsuccessful sync leaves the previous archive and summary available. The Archive refuses a source save older than its last successful sync so your history does not silently rewind.

### Read the sync summary

The summary shows the time of import, Aurora’s in-game date, and whether it was the initial import. Each heading shows the number of entries. Select it to see the details.

| Summary section | How to use it |
| --- | --- |
| **Newly discovered systems** and **New jump connections** | Review newly known locations and route links, then find them in the Galaxy Map. |
| **Survey changes** | See which systems have newly surveyed bodies. Open the system to inspect individual results. |
| **Colony changes** | See the settlements or population changes detected by the Archive. |
| **Civilisation identity changes** | Review differences and accept or reject proposed changes in Settings. |
| **Newly detected events** | Click an event title to open its details when the summary provides a link. |
| **Reports needing attention** | Open the affected planetary dossier from its title when linked. The summary lists the recorded reasons. |
| **Historical milestones** | See the new milestones recorded for the campaign. |
| **Warnings and incomplete data** | Check what could not be read or established in the sync. |

**Latest sync summary** always refers to the last successful sync. Use the [Historical Archive](#historical-archive) for earlier in-game records.

### Move or replace the database file

Use **Settings → Database**, change **Database file**, and select **Save database location**. Then select **Sync** to import from the new path. The replacement must represent the same campaign and player civilisation. If you have moved to a different PC, restore your Archive backup first and then repair the source path.

## Dashboard and navigation

### Move around the Archive

Use the sidebar to switch between the main views. **Sync** is available at the top of each view. The campaign name, **Latest sync summary**, and estimated API credit balance appear at the bottom of the sidebar. The estimate comes from the starting balance and archive usage recorded in **Settings → API credits**.

| Sidebar item | What it opens |
| --- | --- |
| **Dashboard** | The current campaign snapshot and widgets that summarise exploration, surveys, events, and work needing attention. |
| **Science** | An overview of discoveries, the biosphere field guide and links to **Terraforming**, **Archaeology** and **Xenotechnology**. |
| **Archaeology** | Known ruins, linked civilisations, recovery history and recovered fragments. |
| **Xenotechnology** | Known ancient constructs, investigation history and confirmed research benefits. |
| **Cartography** | The exploration briefing and a group for **Galaxy Map** and **System Explorer**. |
| **Galaxy Map** | The explored jump network, system summaries, map notes and markers, and the route planner. |
| **System Explorer** | The stars, bodies, jump points, and own colonies of a discovered system, with links to dossiers, reports, and artwork. |
| **Government** | The administration briefing and a group for **Sectors**, **Colonies**, **Commanders** and **Government Records**. |
| **Sectors** | Regional headquarters, sector governors, member systems and colonies, reports and artwork. |
| **Colonies** | Your civilisation's settlements, outposts, facilities, colony types, reports, and artwork. |
| **Naval Organisation** | The selected civilisation's command hierarchy, fleets, and orders from the last successful sync. |
| **Ship Classes** | Designs, reports, and artwork for the selected civilisation's ship classes. By default, this sits under **Naval Organisation**. |
| **Commanders** | Naval and ground force officers, scientists, and administrators with their assignments, career records, reports, and portraits. |
| **Events** | Imported event records and report suggestions. |
| **Government Records** | The events and report revisions you chose to keep for this campaign. |
| **Historical Archive** | The campaign timeline, dated archives, and milestones. |
| **Search** | Search across the archived records and saved reports. |
| **Notifications** | The Notification Centre. The number on this item is the unread count. |
| **Settings** | Campaign settings, reports, OpenAI, API credits, backups, and appearance. |

### Reorder the sidebar

Choose **Reorder navigation** in the sidebar. Drag entries within their level or use the up and down buttons. Choose **Save layout** to apply the order.

1. Enter a **Section name**, such as **Galaxy**, and choose **Add section**.
2. Use **Move to** beside a page to put it in the new section. Choose **Main sidebar** to move a page back out.
3. Choose **Save layout**. Select a custom section name to expand or collapse it. For **Cartography**, **Government** and **Science**, select the name to open the landing page or use the arrow beside it to show or hide its pages. The Archive remembers the layout and which sections are collapsed.

**Delete section** returns a custom section's pages to the main sidebar. You can move the three built-in groups and rearrange their pages. **Reset to default** restores the default grouping in the editor. Choose **Save layout** to apply either change. **Cancel** discards your edits.

### Sort table columns

Select a column heading with a sort arrow, or use **Tab** to focus it and press **Enter** or **Space**. The first selection sorts ascending. Select the same heading again to reverse it. The active arrow shows the direction, and unavailable values stay at the bottom. Names such as **Ship 2** and **Ship 10** follow natural number order.

The body catalogue and fleet ship roster sort all matching rows, including those on later pages or behind **Show more**. Filters still apply. Other sortable tables include mineral deposits, sector member colonies, colony installations and stocks, fitted components on ships and ship classes, and terraforming installation and atmospheric data.

Terraforming's environmental forecast can sort by **Measure** because its values use different units. The numbered **Orders to enter in Aurora** retain their execution sequence.

### Read the campaign snapshot

The banner shows the civilisation name, current in-game date, and branding details such as species or motto when configured. **Last synced** gives the date and time when the Archive last read the save. The in-game date and sync time answer different questions. You can make several successful imports on the same in-game date.

| Widget | What it tells you |
| --- | --- |
| **Exploration overview** | The number of discovered systems, known planets and moons, known connections, and own colonies in the imported snapshot. |
| **Survey progress** | The percentage and exact number of known bodies with geological surveys. The tally covers all known bodies across the campaign, including minor bodies where present. |
| **Recent discoveries** | Up to four recently discovered systems and their in-game discovery dates. |
| **Significant events** | Up to five significant events retained from the imported campaign log, with their in-game dates. |
| **Outstanding event suggestions** | The number of event suggestions awaiting attention. Select **Open Event Inbox** to review them. |
| **Reports requiring updates** | The number of existing planetary dossiers flagged for review against the latest imported survey data. Open **Latest sync summary** to read the reasons and follow available dossier links. |
| **Archive alerts** | The unread notification count. Select **Open Notification Centre** to see the individual alerts. |

### Customise the dashboard

1. Select **Customise dashboard** beside **Last synced**, or open it through **Settings → Appearance**.
2. Tick the widgets to show. Use the up and down buttons beside a widget to move it within the list.
3. Select **Save layout** to apply and remember your choices. Select **Restore defaults** to restore the original widget list and order in the editor, then save it.

When every widget is hidden, select **Choose widgets** on the dashboard to reopen the editor.

### Review the latest sync

Select **Latest sync summary** at the bottom of the sidebar to see what changed since the previous import. Expand the relevant category, such as **Reports needing attention**, to open any linked dossier. See [Read the sync summary](#read-the-sync-summary) for the meaning of each category.

## Cartography and Government

Select **Cartography** or **Government** in the sidebar to open its landing page. Use the arrow beside the name to expand or collapse its pages. Each landing page includes shortcuts to all of its related views, so you can use it even when its sidebar group is collapsed or a page has been moved into a custom folder.

| Landing page | What to look for | Related views |
| --- | --- | --- |
| **Cartography** | Discovery and survey figures, recent discoveries and highlights from the known jump network. The briefing puts the state of exploration into words and links to relevant systems. | [Galaxy Map](#galaxy-map) and [System Explorer](#system-explorer) |
| **Government** | The scale of settlement, regional administration and active personnel. The briefing describes the situation across the civilisation and links to the relevant records. | [Sectors](#sectors), [Colonies](#colonies), [Commanders](#commanders) and [Government Records](#government-records) |

The briefings are written locally from the selected campaign's latest synced records. The overview flags information the save could not confirm. Save in Aurora and select **Sync** to bring the pages up to date.

When you update, pages at the main level of the sidebar move into their new groups. Pages you placed in custom folders stay there. You can place them differently through **Reorder navigation**.

## Science

Save in Aurora and select **Sync** after updating the Archive. Select **Science** in the sidebar for a briefing on recent discoveries. Use its arrow to open **Terraforming**, **Archaeology** or **Xenotechnology**. A page that you moved to a custom folder stays there. All three views and the field guide work offline.

### Explore a living world

1. In **System Explorer**, open a body’s planetary dossier and generate an **Initial survey**. The **Biosphere and habitats** theme puts the ecological assessment near the start of the report. The same assessment runs with any theme.
2. Read **Biosphere assessment** for the proposed chemistry, habitat, natural history and examples of native organisms. Compare their sizes, behaviour and diets. Follow a grazer back to its food source or look at what returns nutrients to the same habitat.
3. Open **Science** and find the **Biosphere field guide**. Filter by biochemistry or search for an organism. Open the planetary dossier to see the report in context.

A world can have a complex ecology even if it could never support a human settlement. The first survey considers oxygen, methane, ammonia and sulphur dioxide environments, as well as water-based communities that can live without oxygen. Ice, sheltered pockets and heat sources can make a local habitat plausible on a hostile world. Gas giants remain atmospheric targets. Missing essential readings leave the outcome undetermined.

These organisms are Archive interpretations. They do not create populations or reveal undiscovered species in Aurora. A **Resurvey** keeps the original ecological baseline, including earlier assessments from before this update. Changes in temperature, terrain or population can prompt further investigation without deciding that a species has appeared or disappeared. The guide lists worlds with named communities in their saved surveys.

### Follow a site through recovery

Open **Science → Archaeology** or **Science → Xenotechnology**. Search the register, select a site and review **Discovery history**. Use **Planetary dossier** to generate a report or **System Explorer** to inspect the location. After making progress in Aurora, save, **Sync** and generate a **Resurvey**. The opening comparison reports changes such as a drop from three recovery sites to one, or a dormant construct becoming active.

| What Aurora has revealed | What to look for in the Archive |
| --- | --- |
| Ruins discovered | The site’s form, materials and surroundings. The builders can remain unidentified. |
| Builders identified | An emerging cultural history and links to other known sites belonging to those builders. |
| Recovery under way | New evidence about daily life, technology and trade. |
| Recovery complete | A fuller history with competing explanations for the settlement’s end. A missing reading alone cannot confirm completion. |
| Dormant construct | Its appearance and possible purpose. The research field and bonus stay concealed. |
| Active construct | The recorded research dividend where available, alongside an interpretation of how the installation works. |

Each newly observed discovery or advance has a one-in-four chance of adding a **Recovered fragment**. A fragment might be a message, a keepsake or part of a public notice. It stays in the register. Repeating **Sync**, changing report themes and generating another revision cannot repeat the draw. A sync that observes several recoveries together records the change it can verify.

The four subsections of the **Archaeological Report** and the six in the **Xenotechnology Dossier** keep the scientific guidance alongside labelled Archive lore. Optional OpenAI writing can add field journals based on the details already revealed. Older reports retain their original evidence and artwork.

### Assign ruins to a civilisation

Suppose Aurora names three different builders on three worlds, but you want to explore the story of one empire. Keep the first world's attribution. For each of the other two worlds, follow these steps.

1. Open **Science → Archaeology** and select the settlement. You can also select a site where recovery is complete.
2. Under **Civilisation in GEA**, choose the first world's civilisation and select **Assign**. The list contains civilisations known through sites in this campaign. The original identification remains visible alongside your choice.
3. Follow **Other sites** to visit the linked settlements. They now share a history and the knowledge uncovered by the most advanced investigation. Each site keeps its own appearance, recovery count, dated events and fragments.
4. Open **Planetary dossier** and generate a survey or resurvey to publish the new interpretation. Use the current site as your artwork source for the new design. Selecting an earlier report still gives you that edition's appearance.

Your assignment survives Sync. **Restore Aurora** returns this site to the identification in the game. Both actions update the grouping in GEA only. They leave Aurora, previous reports and saved images untouched. A site must have appeared in the Archive at least once for GEA to retain it after recovery.

### Delete or regenerate an interpretation

Open **Archaeology** or **Xenotechnology** and select the site. Use **Regenerate** to replace an interpretation or **Delete** to remove it. Review the scope before confirming.

| Selected item | Effect |
| --- | --- |
| Ruin appearance or construct notes | Changes only the selected site. You can regenerate the description after deleting it. |
| Shared history | Changes the lore for every site attributed to this civilisation. Each site's local evidence remains available. |
| Recovered fragment | Regeneration replaces that find and keeps its discovery date. Deletion removes it from the live register. Sync cannot bring it back. |

These controls leave the discovery history, Aurora's excavation and activation results, and existing reports intact. Generate another report to read the revised account.

### Illustrate a discovery

In the planetary dossier, select **Artwork → Prepare artwork**. Choose **Biosphere study** for a saved community, **Archaeological reconstruction** for ruins or **Construct study** for an installation. Select a specific report as the illustration source to keep the appearance and knowledge from that revision. For example, choosing an old dormant-construct report after activation gives you the earlier view. Preparing the prompt works offline. You can import an image or use the configured image service.

## Xenology

Save in Aurora and run **Sync** in the Archive. Open **Xenology → Overview** to see the records available to your selected civilisation. Search by name or a detail in a dossier, or use **Needs review**, **Reclassified** or **Player entries** to narrow the list. You can also open dossiers through the main Search.

| Register | What belongs here |
| --- | --- |
| **Civilisations** | Non-player races (NPRs), other player civilisations and lost colonies. Where there is evidence, the Archive distinguishes pre-industrial, industrial, minor Trans-Newtonian and major Trans-Newtonian NPRs. The level can remain unknown. |
| **Species** | Known alien species, including derived species and shared populations. An alien species can live in one of your settlements and still appear here. |
| **Special entities** | Precursors, Star Swarm, Invaders, Rakhas, Aether Raiders and Ancients. You can also use a custom classification or record an unknown special entity. |
| **Lost civilisations** | The civilisations behind your archaeological discoveries. Open a record from **Science → Archaeology** with **Open civilisation in Xenology**. [Assign ruins](#assign-ruins-to-a-civilisation) in Archaeology to give several sites a common history. |
| **Unidentified** | Contacts whose identity has yet to be established. Use **New entry** to record a lead yourself. Player entries stay in the Archive. |

The register leaves out the selected civilisation’s own species and its resident genetic variants. The Archive uses capital, genetic modification and ancestry records to identify them. It keeps your manual entries, other civilisations and rediscovered colonies. The filter leaves the underlying records intact. After updating, save in Aurora and run **Sync** to refresh the register and load class cards.

### Read a dossier

Open **Intelligence** for what your civilisation has learnt. The contents depend on the save and the subject. Look for contact and communication details, diplomatic standing, agreements, sightings, observed colonies, classes and ships, and known physiology. Follow **Relationships** to the species itself. Knowing a portrait does not imply that your scientists have established its biology. Open **History** to trace observations and changes to the dossier.

The reader uses the records available in Aurora 3.3.1. Unknowns can remain blank, estimates are labelled and older information can become outdated. A proposed feature in the Aurora 3.4 notes is insufficient evidence for a contact, casualty figure or battle location.

### Open a class card

1. Open a contact in **Xenology → Intelligence** and select a class name under **Observed classes** or **Ground observations**.
2. Read **Intelligence** for the observations that belong to that class. A ship card can show signature, speed, known hulls, sightings, equipment and damage. Ground cards show recorded hits, penetrations and losses where available. A hit count alone cannot tell you how many units took part.
3. Open **History** to check dated observations and changes since your first Sync with class cards. The date a class entered the Archive can be later than the encounter.
4. In **Reports & artwork**, choose **Ship class dossier** or **Ground unit dossier**. Both cards also offer **Technical assessment** and **Encounter history**. Create a recognition plate or import an illustration. Each class keeps its own editions and gallery. [Manage reports and artwork](#create-xenology-reports-and-artwork).
5. Use **Back to** followed by the contact’s name to return to the same row. You can also use the main **Search** to open the card or one of its reports directly.

A class stays under its contact when you reclassify the contact. If new evidence changes the interpretation, earlier reports stay as issued. Look under **Earlier class observations** for a class absent from the latest Sync. When an entire contact disappears, its last known dossier retains the cards.

The Archive follows Aurora’s observed class identifier across name changes. Where a save lacks a unique identifier, it uses the recorded name and the order of repeated names. A rename or a change in that order can affect which card receives later observations.

### Assess an unidentified contact

Save in Aurora, run **Sync** and open **Xenology**. Select a contact and look under **Intelligence → Intelligence assessment**. The main classification remains at the top of the dossier. The assessment gives you the best current explanation and tells you where the evidence falls short. To review suggestions across the register, choose **Tentative identifications** in the filter.

| Assessment | How to read it |
| --- | --- |
| **Unidentified** | No distinctive clue, or the leading explanations are too close to separate. Look under **Other possibilities** for competing candidates. |
| **Suspected** | One distinctive clue suggests a type. Contradictory evidence can also bring a stronger assessment back to this level. |
| **Probable** | A separate observation supports the proposed identity. |
| **Highly probable** | Several independent observations agree, with strong support beyond a name. The identification is still provisional. |
| **Confirmed** | The revealed contact or species record establishes the classification. A lost colony needs a rediscovery record that matches a single settlement. |
| **Player confirmed** | You chose a classification when creating an entry or reviewing one. GEA keeps your decision on Sync. |

For example, a class designated *Hive Ship* can suggest Star Swarm. More ships with similar names add no extra weight. If Aurora also records communication as impossible, the assessment can rise to **Probable**. An independent observation of a living hull can raise it to **Highly probable**. At this point *Aliens #17* is still filed under **Unidentified**. You can keep investigating without changing any of its links.

GEA looks for signs of Precursors, Star Swarm, Invaders, Rakhas, Aether Raiders and Ancients. It can compare a class group, observed signature and fastest recorded speed with other classes your civilisation has identified. It uses a match only when the comparable identified records agree. A ship may have changed hands. The readings alone cannot confirm its origin.

A contact's reported actions, known technology, ground observations, settlement figures, sightings across different systems and nearby surveyed ruins or constructs can contribute. GEA checks for explicit descriptions in the visible game log that name a single contact. It can miss unfamiliar wording. Your diplomatic stance cannot establish who attacked first. Sharing a system with a ruin does not establish who built it. GEA also avoids guessing an ordinary civilisation's NPR starting level from current ships or colonies.

**To accept a suggestion**, select **Review as** followed by the suggested identity. Inspect **Preview changes** before you confirm. You can choose a different identity through **Edit classification**. [Correct a classification](#correct-a-classification) explains what happens to links and how to restore Aurora's identification.

**To keep the evidence on file**, open **Reports & artwork** and choose **Intelligence assessment**. Save an edition now and another after the next discovery. Each edition retains the judgement made at the time. **History** records changes in confidence or proposed identity. Repeating Sync with the same observations adds no extra confidence.

Assessment works locally without an API key. Generated lore, your notes and earlier assessments carry no weight in future identifications. Choosing OpenAI to write a report is a separate action.

### Compare behavioural profiles

In a contact's **Intelligence** tab, open **Behavioural profiles**. Expand a row to see the points awarded and deducted. The Archive compares all seven profiles even when a name is uninformative. An established identification or your manual choice still takes precedence. Read **Intelligence requirements** for the next observations that would help distinguish the leading explanations.

After updating, save in Aurora and run **Sync** to collect any new observations. GEA also reassesses the evidence already on file when you open the register. A different assessment leaves your classification and links alone. Earlier reports keep their original findings.

Each profile shows subtotals for **Biology and identity**, **Ships and technology**, **Ground forces**, **Military behaviour**, **Territory and economy** and **History and encounters**. Open the profile and read the observations alongside each subtotal. **No scored evidence** means that GEA found nothing it could use in those categories. A zero subtotal with reasons means the evidence balances out.

| Profile | Examples of evidence and weights |
| --- | --- |
| Precursors | A recorded tomb emergence adds 24. Repeated sightings at a surveyed ruin add 14. Separate Praetorian and Decurion mech classes add 6, rising to 10 with a Centurion class. This ground pattern needs other evidence. |
| Star Swarm | Recorded bio-energy extraction adds 24. Rising ship numbers and a pronounced size difference in one group at the same repeatedly observed mineral site contribute 11 together. A convoy can look similar. Shield readings across multiple classes deduct 8. |
| Invaders | An attributed Aether Rift transit adds 24. Repeated rift transits add 8, rising to 12 for separate arrivals in the same system. Using a Raider gate counts 12 against. |
| Rakhas | Distinct warband and battlewagon designations contribute 18 together. Ground presence with measured zero civilians and installations and no known ships adds 14. Known vessels, even earlier losses, count 10 against. Tracking the same ship between systems strengthens the deduction to 12. |
| Aether Raiders | An attributed gate transit adds 24. A raid adds 12, rising to 16 when it follows a gate arrival in the same system within 30 days. A rift transit deducts 12 and shields on several classes deduct 8. |
| Ancients | Repeated ship observations at a surveyed construct add 12. A measured zero population and installations on the construct body raise that site contribution to 19. Recorded ground combat deducts 18. Point defence fire or an attributed attack also count against this profile. |
| Conventional civilisation | Populated settlements add 14. A commercial class contributes 5, rising to 9 with a spaceport at a populated settlement. Reciprocal treaty rights contribute 18 in place of the 14 for communication or a diplomatic class. The evidence cannot establish player control or a particular NPR level. |

**Worked example.** Ships repeatedly observed at a surveyed ruin give the Precursor profile 14 points. Two distinct mech designations in the pattern above add 6. That makes 20 points from two sources, enough for **Probable** if no other viable explanation or conflicting evidence remains. With only the unit names, GEA leaves the identity open. The force’s presence does not establish who built the ruins.

**Reading the scores.** Points express the strength of the evidence under GEA's rules. A score of 35 does not mean a 35% probability. For example, a distinctive designation adds 10 points and communication marked impossible adds 5. Those two observations together can support a **Probable** judgement. More ships with the same naming pattern add no extra points.

A leading explanation needs a distinctive clue and a positive total. General circumstances alone cannot identify a contact. **Probable** needs at least 15 points from two supporting observations. **Highly probable** needs at least 35 from three or more, including independent identifying characteristics or a strong combination of measured characteristics and behaviour. Contrary evidence or another viable explanation limits confidence to **Suspected**. A gap of three points or less between the two leading viable profiles leaves the identity open. No number of points confirms an identification.

**Reference contacts.** Compare class group, signature and fastest observed speed. A single exact match or two distinct, similarly measured classes can provide a lead. For the latter, both measurements must be within 10% of the larger reading in each pair. Known technologies and patterns such as repeat visits can help interpret the comparison. Shared technology alone cannot select an identity.

References come from your current campaign and civilisation. A physical match to an Aurora-confirmed contact can add 16 points. Comparable size and equipment on the same class can add 12, rising to 20 with identical signature and speed. GEA checks combinations of observed weapon or sensor readings, thermal signatures, shields, jammers and jump distances. Equipment from different classes cannot be combined to make a match. Player-confirmed comparisons receive half weight, rounded up. Only the best comparison contributes to each profile. If several identities match the same measurement, that comparison earns no points. Changing or restoring a reference classification recalculates other dossiers.

A complete, confirmed match to the known environmental tolerances of a single linked species can add 12 points. GEA skips this comparison when the association is ambiguous. A species may be a subject population. Missing information stays unknown, and combat totals do not earn points per hit or casualty. A weak naming pattern cannot confirm a species.

**Basis for these rules.** The weights are GEA judgements. For the game mechanics see Aurora’s notes on [Rakhas](https://aurora4x.com/t/aurora-v1-0-0-launch-documentation/40/33), [Aether Raiders](https://aurora4x.com/t/aurora-v2-0-0-patch-notes-august-6th-2022/28/6), [Enhanced Precursors](https://aurora4x.com/t/aurora-v2-6-0-patch-notes-september-6th-2025/23/18) and [Ancients](https://aurora4x.com/t/aurora-v2-7-0-patch-notes-october-30th-2025/48/5). The [3.3.1 reference](https://aurora4x-reference.vercel.app/special-race-lifecycles/) describes design and environmental traits. The Precursor unit pattern comes from a [player’s combat account](https://www.reddit.com/r/aurora/comments/lsbu9i/) and may occur elsewhere.

These weights, time windows and thresholds are GEA's own interpretation rules. Background reading includes the developer's notes on [special races and ordinary expansion](https://aurora4x.com/t/aurora-v2-6-0-patch-notes-september-6th-2025/23/15), [Rakhas](https://aurora4x.com/t/aurora-v1-0-0-launch-documentation/40/33), [Raiders](https://aurora4x.com/t/aurora-v2-0-0-patch-notes-august-6th-2022/28/6) and [Ancients](https://aurora4x.com/t/aurora-v2-7-0-patch-notes-october-30th-2025/48/5).

### Follow encounters

Save in Aurora and select **Sync**. Open **Encounter record** and select **View encounter history**. Repeating the same Sync adds no confidence. Detailed tracking starts with the first observation in this version. A previous detection date may be available even when earlier movements are unknown.

One episode groups ship sightings of the same contact in the same system across successive observations. Several ships seen together share an episode. A fresh sighting after lost contact starts another. The first and last observations describe the sampled span. GEA cannot reconstruct everything a vessel did between saves. A lost contact is no proof of departure or destruction. A higher visible ship count can reflect improved coverage.

Exact current positions can link sightings to a single surveyed body. Repeated observations over 30 days or separate visits can support a site association. Proximity alone cannot establish ownership or mining. Settlement comparisons use population and facility readings available at the time of observation. Missing readings stay unknown. Communication marked impossible is one status, regardless of how many times you Sync.

### Choose an intelligence report

Open **Reports & artwork** on a race dossier. Choose a report, then use local writing, an exported prompt or OpenAI if configured.

| Report | When to use it |
| --- | --- |
| Preliminary contact assessment | Record the first observations and questions. |
| Alien behavioural study | Describe repeated encounters and gaps in coverage. |
| Comparative xenological analysis | Compare the contact with previously identified races and check who confirmed them. |
| Intelligence estimate | Summarise the current judgement and its limitations. |
| Competing identity hypotheses | Set rival explanations alongside evidence for and against each. |
| Revised intelligence assessment | Explain what changed since an earlier assessment. |
| Historical intelligence review | Follow the sequence of judgements and sightings. |
| Misidentification inquiry | Examine why a discarded explanation once seemed credible and whether the record establishes an error. |

The report and prompt can use a selection of the earliest and most recent entries in long histories. Export JSON for the saved evidence. Reclassifying a contact leaves previous editions intact.

### Correct a classification

Suppose the register lists an NPR and you have identified it as Star Swarm.

1. Open its dossier, select **Edit classification** and choose **Star Swarm**.
2. Select **Preview changes**. Check the proposed links, the records that may need review and the identity of the contact.
3. Select **Confirm reclassification**. The contact moves to **Special entities**. An incompatible automatic species link disappears from both dossiers. Earlier diplomatic records stay available as historical evidence. The lore and report choices now reflect the Swarm.
4. Review **Relationships** and **Lore**. Use **Link** or **Unlink** to make an explicit decision about a relationship. These decisions survive Sync. **Check relationships** lets you check the register again.

The Archive rebuilds automatic links when the classification changes. It keeps your manual links and exclusions. If new evidence conflicts with your choice, check Notifications and the dossier. The override stays in force until you change it. To reverse it, open **Edit classification** and use **Restore Aurora** or **Restore original** for a player entry. Review the preview and confirm. None of these actions writes to Aurora.

### Build a shared history

In **Lore**, choose a subject and select **Write**, **Generate locally** or, when enabled, **Generate with OpenAI**. Record the details you want future work to remember. For example, establish how a species perceives sound before writing about a diplomatic incident involving one of its civilisations. There are topics for language, beliefs, government, architecture and everyday life. A Swarm has its own subjects, including hive consciousness, castes, feeding and migration.

Each piece is saved independently. **Edit**, regenerate or delete just that piece. When a change of identity or links puts a piece in doubt, it is marked for review. Check it before reusing it. An earlier report stays as written, so you can keep the first and possibly mistaken account of a contact.

### Create Xenology reports and artwork

Open **Reports & artwork** on the dossier. Choose a format appropriate to the subject, such as a first contact report, a linguistic analysis, a diplomatic assessment or a hive ecology study. Generate locally, use OpenAI if configured, or take the prompt elsewhere and bring the result back. Add a portrait, anatomical plate, cityscape or other illustration from the available choices. You can import your own art or supply a reference image for supported generation.

Use **View PDF**, **Export PDF** or **Export JSON** to read or take a copy. **Edit as revision** preserves the previous edition. **File in Government Records** files a separate copy. Use **Rename** or **Delete** on individual reports or images and check the selected item before confirming.

## Galaxy map

### Read and navigate the jump network

Open **Galaxy Map**. Each node is a system discovered by the selected civilisation. A line represents an explored connection between systems. An arrow shows the known direction when the link is recorded in one direction only. **Jump network** gives a system count and counts each connected pair once. Use the [route planner](#route-planner) for distances in kilometres. The distance between nodes on the chart is part of the layout.

- Drag the background to pan. Scroll over the map to zoom around the pointer, or use **Zoom in** and **Zoom out**. **Fit map to view** frames the known network. The percentage in the footer shows the zoom relative to that fitted view.
- With keyboard focus on the map background, use the arrow keys to pan, `+` and `−` to zoom, and `Home` to fit the map. With a system focused, use the arrow keys to select a system in that direction. `Enter` or `Space` selects and centres the focused system.
- On a busy map, zoom in or select a system to see its name more clearly.

### Find and inspect a system or world

Type a name or part of a name into **Find a system or planet**. The results group matching systems and worlds separately. A system result centres the map and opens its **System** panel. A world result opens the body directly in **System Explorer**. Use the up and down arrows to move through suggestions, `Enter` from the search field to open the first result, or `Esc` to close the results.

Select a node to see its discovery date, planet and moon counts, own colonies, geological surveys, gravitational survey, and known minerals. The **Explored connections** buttons select neighbouring systems on the map. **Open system** opens the full System Explorer. **Set as start** and **Set as destination** send the selected system to the [route planner](#route-planner).

### Use map layers

Open **Layers** to control the map symbols. The Archive saves which layers are active.

| Layer | What it adds |
| --- | --- |
| **Colonies** | Replaces the system dot with a square where your civilisation has at least one known colony. |
| **Survey progress** | Adds a survey ring where at least one body has been geologically surveyed. The ring is solid when all known bodies in the system have been surveyed. |
| **Known minerals** | Adds a diamond to systems with known deposits. With the layer on, choose a specific **Mineral** or leave **All known minerals** selected. Open a body in System Explorer to see its quantities and accessibilities. |
| **Strategic markers** | Shows your marker flags and short labels, including the **General**, **Strategic**, **Logistics**, and **Hazard** categories. |
| **Annotations** | Marks systems with notes. Hover over a marked system to read its note. You can also read or edit it in the **System** panel. |

### Arrange systems on the chart

1. Select **Move systems** and drag a system to its new position. With a system focused, the arrow keys nudge it and `Shift` makes a larger move.
2. Wait for **Map position saved**, then choose **Finish moving** to return to normal navigation.
3. Select **Reset layout** to return to automatic placement. The button appears after a layout has been saved.

The saved layout persists across syncs. **Fit map to view** adjusts the view of the current layout and keeps your saved positions. **Reset layout** removes those custom positions. Routes continue to use Aurora coordinates whichever layout you choose.

## Route planner

### Choose departure and arrival points

1. Open **Galaxy Map → Route planner** and choose the **Start system** and **Destination system**. You can also set either one from the map’s **System** panel.
2. Under **Start location** and **Destination location**, choose a known body, star, or charted jump point where the archive has usable coordinates. Leave either location blank to calculate a route from or to the local end of the jump network. A blank location leaves out the travel between that end and your intended starting point or destination.
3. Select **Calculate route**. The map frames the result and highlights the systems and the jump connections used.

Choose **Swap endpoints** to reverse both systems and their selected locations, then calculate again. A connection that is known in one direction may give a different result on the return journey. **Clear** removes the result and map highlight and keeps your endpoint selections. To measure a journey within one system, select the same system for both endpoints and choose both locations.

### Understand the route result

The planner finds the shortest measured route locally using synced jump connections and coordinates. It adds the straight-line distances between relevant points inside each system and displays the number of jumps separately. A route with more jumps can have a shorter measured distance. Jump crossings appear in the leg list with a dash in the distance column. System-to-system distances on the drawn map and travel times are outside this calculation.

| Result | How to read it |
| --- | --- |
| **Total physical distance** | All included in-system legs could be measured. Read the ordered leg list for the points used and the separate jump count. |
| **Distance excluding unspecified locations** | The figure covers the known route with the indicated start or destination leg omitted. Choose that location to include the leg. |
| **Shortest measured route** with a warning about other explored paths | This route has a complete measured distance. Another explored path includes unmeasured legs and could be shorter. |
| **Physical route distance** unavailable | An explored route exists, but at least one required leg lacks coordinates. Use the highlighted connections and any measured legs shown in the list. A measured subtotal covers only those legs. |
| **No explored route connects these endpoints** | The saved network has no route in the requested direction. Sync after new exploration to check again. |

## System Explorer

### Open a system and read its summary

Select **System Explorer** in the sidebar and choose a discovered system. You can also open it from Galaxy Map, a search result, or an explored jump connection in another system. Use **Known system** to switch systems and **Galaxy Map** to go back to the chart.

The system header shows the discovery date, numbers of stars, planets and moons, geological survey tally, and whether the gravitational survey is complete. Geological surveys describe known bodies. Gravitational survey status describes the system’s jump survey. **System report** opens the report collection for the entire system. **System artwork** opens its image gallery.

### Read the stellar and satellite diagrams

In **Stellar orbits**, select a stellar component above the diagram or the star at its centre. This switches the diagram and opens the star’s details. Select a planet in the diagram to open that world. When the selected planet has recorded satellites, expand **Satellite orbits around** that planet and select one from the chart. Tab to an orbit control and press `Enter` or `Space` to select it from the keyboard.

The diagrams are schematic. Colours, sizes, angles, and spacing are illustrative. Stellar portraits indicate the recorded stellar type when available. Orbital measurements are in the details panel. The stellar diagram shows up to 14 planetary orbits, including the selected planet where applicable. Use the full **Body catalogue** for systems with more bodies.

### How body icons are chosen

The orbit diagrams, body catalogue and details panel share the same body portrait. The Archive selects these pictures locally from its bundled illustrations. Each recognised terrain and each fallback body type has 16 prepared illustrations. The Archive picks a terrain group where applicable, then uses four temperature bands and four atmosphere bands to choose within the group. Similar conditions give similar portraits. Gas giants use cloud decks, and comet activity is illustrated from the latest distance to their host star and its luminosity when those measurements are available.

Recognised Solar System bodies with a bundled spacecraft image use it while their recorded conditions remain close to Aurora's starting values. A substantial change in terrain, temperature, pressure, hydrosphere or orbit switches the portrait to the current conditions. The Archive also checks major changes in gas composition for Earth, Venus, Mars and Titan when the save has that data. A terraformed Mercury can therefore show its new terrain and atmosphere. [Solar System image credits](https://github.com/feygan/galactic-exploration-archive/blob/v1.7.0/ui/assets/bodies/sol/README.md)

Press **Sync** after installing the update and whenever your game has advanced. The Archive picks the icons again from the new save data. Terraforming can change a world's terrain or atmosphere, and a highly eccentric orbit can change its recorded temperature as the body moves around its star. A comet can also change from a quiet nucleus to an active coma. Icons update when the new measurements cross a portrait band.

Gas giants and superjovians each have 16 ringed illustrations across the same temperature and atmosphere bands. The Archive uses the ring status saved by Aurora, whose game generation gives roughly a quarter of giants rings. When the ring field is unavailable, each extrasolar giant has a stable one-in-four chance of receiving illustrative rings. The card's **Ring system** field identifies a recorded, reference or illustrative ring system. Saturn uses its ringed reference image under its starting conditions. [Aurora's system body visuals](https://aurora4x.com/t/system-body-visuals/1371)

### Focus on a body's moons

1. Select a planet or other body with known moons. In its details panel, choose **Moon orbits**. The body replaces the star at the centre of the main diagram.
2. Select a moon in the diagram to open its details without leaving the moon view. Select the body at the centre to reopen the parent’s details.
3. Choose **Back to stellar orbits** to restore the stellar diagram with the parent body selected.

The moon diagram shows up to 14 directly orbiting moons, prioritised by recorded radius. It arranges those moons in orbital order. When radius is unavailable, a moon receives a place after moons with recorded sizes. You can select additional moons in the **Body catalogue** while the diagram continues to show the same selection of orbits.

### Filter the body catalogue

Use **Find a body** to search by name or type. The search also considers the body's orbital parent and host star. Use **Body type** to limit the list to **All bodies**, **Planets**, **Moons**, or **Minor bodies**. Use **Host star** to narrow the list in a system with several stellar components. These filters work together. Use **Previous** and **Next** below the results when there is more than one page.

Each entry shows the body name and type, the object it orbits, and its geological survey status. Select a body to open its details. In stellar view, the orbit diagram switches to its host star where that star is known. In a moon view, selecting the parent or one of its moons keeps that chart open. Selecting another body returns to the stellar view.

### Inspect a star

Above the star's name, the card shows a readable type derived from its spectral class and luminosity class. For example, `M6V` is shown as **Red dwarf**, `G2V` as **Yellow dwarf**, and `K0III` as **Red giant**. The exact code remains under **Spectral type**. The lookup also covers white and brown dwarfs, evolved stars, and special catalogue types such as Wolf–Rayet stars. [Stellar classification](https://en.wikipedia.org/wiki/Stellar_classification#Morgan%E2%80%93Keenan_classification) · [Dwarf stars](https://en.wikipedia.org/wiki/Dwarf_star)

The star details also show its effective temperature and its mass, radius and luminosity relative to the Sun. If the archive has the relevant parent and orbital measurements, it also shows the star's parent, eccentricity, distance, and period. Follow links to the parent and orbiting stars to switch components. Select an orbiting planet to open its details, or choose **Browse bodies for** the star to apply the host-star filter and clear the catalogue's other filters.

**Open star report** opens the report collection for that stellar component. **Star artwork** opens its gallery. Use **System notes** to record notes about a star in the context of its system.

### Inspect a planet, moon, or minor body

The body card shows its host star, orbital parent, distance and period, radius, surface gravity and temperature, atmospheric pressure, hydrosphere, and dominant terrain where available. Open **More orbital and physical data** for eccentricity, rotation period, mass and density relative to Earth, and tidal locking. Follow the parent, host-star, and satellite links to inspect related objects.

**Known minerals** lists available surveyed deposits in tonnes and their accessibility. **Unsurveyed** means the civilisation has yet to complete that geological survey. A surveyed body with no listed deposits displays **No known mineral deposits** when mineral information is available. **Own colonies** lists the civilisation’s settlements on that body and shows their recorded population in millions. Select **Open dossier** to view or create surveys and their accompanying artwork.

### Inspect jump points and colonies

The **Jump points** panel lists local points and explored outgoing links. Select an **Explored connection** to open the destination system. A **Charted local point** is recorded in the system and is marked **Unexplored** while its outward destination is unknown. A **Known jump point** with **Destination unavailable** or a **Recorded arrival point** with **Outbound connection unavailable** stays visible as a local record. When a point has usable coordinates, the displayed distance is from the system origin.

The system's **Own colonies** panel lists settlements and outposts throughout that system. The equivalent panel in a body's details narrows the list to that particular world. Select a colony to open its record in **Colonies**. Missing population figures are marked **Population unavailable**.

## Sectors

### Browse a sector

Save in Aurora and select **Sync** after updating. Open **Sectors** in the sidebar and choose a region. The overview shows the headquarters, recorded governor, surface population, systems, colonies and principal activities where the save supplies them. Select a linked system, colony, headquarters or commander to open its record. Membership follows Aurora's assignments, so a nearby system belongs to the sector only when Aurora records that assignment.

### Select a sector governor

Choose **Select governor** under **Administration** to see qualified active administrators. The sector requires a rating one point above the highest colony requirement in its member systems, with a minimum of A2. The eligibility check uses the save's population, installation and shipyard evidence. The panel explains when qualification cannot be verified. [Aurora civilian governance reference](https://aurora4x-reference.vercel.app/civilian-governance-and-sectors/#required-administration-and-eligibility)

Use **Sector fit** to weigh the needs of the member colonies, or choose a specific priority. The shortlist weighs applicable bonuses and the region's operations alongside recorded experience, local links and relevant traits. Available administrators are included by default. Turn on **Allow transfers from eligible colonies** to consider serving planetary governors with transferable posts. Existing sector governors, protected planetary governors and academy commandants are excluded from transfers.

Choose an appointment method, then select **Simulate appointment** or pick a candidate and use **Record selected appointment**. The Archive keeps the outcome and story alongside Aurora's recorded officeholder. To make the assignment in the game, select the candidate in Aurora, then save and sync.

To clear the simulated governor of a sector or colony, open **Select governor** and choose **Delete appointment**. This leaves Aurora's officeholder and earlier reports untouched.

### Create sector reports and artwork

From the sector card, open **Sector reports** to write, generate or import a report. Offline writing uses the synced region and can include the simulated appointment as a labelled lore section. The report view provides revision history and PDF and JSON exports. Open **Sector artwork** to keep images for the region and attach one to a report. Image imports and prompt preparation run locally. Image generation uses the configured OpenAI image model.

## Colonies

### Browse settlements and outposts

Open **Colonies** in the sidebar and select a record to see its location, population, facilities, and colony type. Use the system or body links to inspect its location in **System Explorer**. This view uses the records for the civilisation selected in your Archive.

In **Settings → Colonies**, enable **Show colonies with no facilities** to include established colony records whose facility count is zero. An unpopulated site with facilities, such as an automated mine, stays visible either way. If installation data is unavailable, the Archive displays the site with that limitation.

Choose **Delete colony** on a colony card to remove it from the directory and the colony lists in **System Explorer**. This action affects the Archive's listing. Saved reports and artwork remain in the Archive. To bring back an entry the save still contains, enable **Show removed colonies** and use **Restore colony**.

### Review or change a colony type

Where Aurora identifies a site by its function, the Archive shows that category. For other sites, including populated colonies, the Archive uses the recorded mix of facilities to suggest a type and explains the evidence for it. Read the [Aurora 4X installations reference](https://aurora4x.net/wiki/index.php/Installations) for what the installations do.

Choose **Edit type** and **Save type** to use your own label. A saved custom label remains in effect after Sync. Select **Use automatic type** to restore the locally suggested type. Both options work without an API key. If your OpenAI narrative model is configured, choose **Suggest with OpenAI** in the editor and review the suggestion before saving.

### Select a planetary governor

Save in Aurora and select **Sync** after updating. In **Colonies**, select a colony and open **Select governor** under **Governor**. The card shows the governor recorded by Aurora and the latest simulated appointment separately.

1. Check the administration requirement. Choose a colony priority or use the default based on the current colony type and facilities. A mining bonus has more influence on a mining settlement, while a colony with shipyards can also benefit from shipbuilding experience.
2. Choose **Popular election**, **Council appointment**, or **Emergency posting** under **Appointment method**. Elections give local ties more influence. Council and emergency appointments put more emphasis on experience.
3. Review eligible, active administrators and the reasons for their ranking. Enable transfers if you want candidates already governing other colonies. Sector governors, academy commandants, and governors of the three largest governed colonies stay in post. Aurora's qualification rules apply to every candidate.
4. Select a candidate in **Shortlist** and use **Record selected appointment**, or choose **Simulate appointment**. Applicable bonuses drive the ranking, with smaller contributions from experience, local connections and job-relevant personality traits. Close races can produce different winners.

The Archive records the outcome as lore. You can include it in a colony report and use the named candidate when making the appointment in Aurora. The selector and its story run offline.

### Create colony reports and artwork

Open **Colony reports** from a colony card. Choose **Offline writing** to build a report from the active colony type and facilities in the selected record, or choose your configured OpenAI text model. You can attach a saved image from **Colony artwork** with either method. Each revision keeps the evidence used when it was created.

Use the colony's artwork gallery to import an image or generate one from a prepared prompt. The prompt can use the active colony type, the host environment, and the facilities supported by the selected snapshot or report. Open a saved report through **Report history** or **Search** for PDF and JSON export, renaming, or deletion.

Choose from 30 **Settlement theme** options. Themes range from Frontier Western and Industrial company town to Arcology metropolis and Hyper-tech utopia. **As recorded** takes its cues from the synced colony and its facilities. Try **Subsurface refuge** with **Field dispatch** for a report about a remote settlement. In its gallery, use **Artwork type** to frame the scene and **Visual style** to choose from the 35 sci-fi looks also available in naval artwork. The style guides the colony's architecture and lighting.

Choose from 30 **Biosphere treatment** options separately. **Follow planetary survey** uses the available saved survey for the exact host world and relevant date. When survey evidence is unavailable, the default leaves native life unspecified. Other treatments include glacial edge blooms, kelp forests, dryland rosettes and glasshouse orchards. These treatments are creative interpretations within the recorded environmental limits. Artwork prepared from a saved report starts with that report's choices.

## Terraforming Assistant

Open **Science → Terraforming** for the planner. The forecast, gas orders and optional final terrain step work as before.

### Calculate a terraforming plan offline

The calculator uses the latest synced save data and runs without an API key. The lore toggle also works locally and adds atmosphere preferences, fleet alarms and optional engineering reports.

1. After updating, choose **Sync** to read the terraforming inputs from the Aurora save. Then choose **Terraforming** in the left menu, or open it from a colony or body.
2. Select the system, star and body. The **Body** list follows the numbering in your save. Each planet is followed by its moons in orbital order. With all stars in view, planetary groups are listed by stellar component, followed by asteroids and then comets. Selecting one star narrows the list to its bodies. If orbit numbers are missing, the picker uses orbital distance where available. Colony cost appears beside each body. Numeric costs can include Aurora's gravity suffixes. A body below 0.1 g can have a numeric colony cost even though it cannot retain an atmosphere for terraforming. High atmospheric pressure can raise the numeric cost. **CC N/A** identifies a body that cannot be colonised by the planning species, such as a gas giant or a body above the species' maximum gravity.
3. Enter the highest colony cost you want to accept. Supply a water coverage target and an ideal final temperature in Celsius if desired. A blank water target uses the world's present coverage and the species' requirements. A blank temperature leaves the planner free to choose a suitable temperature. By default the forecast uses the facility counts and workforce from your last sync.
4. Choose the orbital planning basis. **Whole orbit** checks the colony cost against the extremes. **Nearest point**, **Farthest point**, and **Midpoint in orbital distance** use the selected distance as the reference. **Best orbital compromise** prioritises reducing the highest colony cost along the orbit and reports the reference point it found. A low cost at one point can still leave an infrastructure requirement during the rest of the orbit.
5. Calculate and review the order table. Each operation gives the gas, direction, target pressure for **Maximum Atm**, or a condition for changing stages. If a target is out of reach, review the limiting factors and the closest modelled result before entering orders in Aurora. With lore enabled, **Atmosphere preference** offers **Preserve native mix** and **Distinctive mix**.

The picker calculates current colony cost from the synced body conditions where those readings are available. If Aurora still records a different value for the colony, the selected body shows it next to the estimate. The picker can use Aurora's recorded value when the body readings are incomplete.

Population capacity estimates the body's surface ceiling for your main species. Population supported by infrastructure uses existing infrastructure and the colony cost for the chosen basis. The whole-orbit and best-compromise modes use the worst cost across the orbit. Bodies below the species' minimum gravity need twice as much ordinary infrastructure at the same cost. The calculation runs offline. For a project already in progress, sync the new save and recalculate using its latest conditions.

### Model a different number of terraforming facilities

In **Terraforming**, select a body. If it has several colonies, choose the **Colony running the order**. Enter a whole number in **Planned ground facilities (optional)** and select **Calculate plan**. This works offline.

| Enter | How the forecast uses it |
| --- | --- |
| Leave blank | Uses the facilities and workforce from the last Sync. |
| 0 | Uses only the orbital terraformers assigned to the site. |
| 25, for example | Models **25 standard ground terraforming facilities in total**, fully staffed, alongside any synced orbital terraformers. If the colony already has 10 facilities, enter **25** to model expanding to 25. |

The forecast compares synced output with planned ground, orbital and total output. The new rate feeds into the gas order schedule and water stops. Check the assumptions for the facility’s output and the local bonuses or penalties. On a suitable uncolonised world you can model a future settlement, with assumptions shown for the colony details that do not exist yet.

Clear the field and select **Calculate plan** to return to the saved capacity. Choosing another body or operating colony also clears the override. After upgrading an existing Archive, select **Sync** to load the standard facility output and available local modifiers from your save.

### Choose a final terrain

1. Select **Sync** to bring in the terrain catalogue from your Aurora save. Open **Terraforming**, choose a body, set your usual targets and select **Calculate plan**. You can use the forecast and its orders with the terrain choice left blank.
2. Below the forecast, open **Terrain type** in **Final terrain (optional)**. The list uses the body’s terrain family and the conditions the plan reaches. For example, if you request 90% water and the forecast reaches 70%, the list uses 70%.
3. Select a landscape to read its description. Beside it, or underneath on a narrow screen, check **Target water coverage (%)** and **Ideal final temperature (°C)**. Compare the catalogue requirements with the forecast for water, temperature, oxygen, atmospheric pressure, any gas that must be present or frozen, and fixed geology. The orbital check tells you whether the temperature fits year-round or only at the planning position.
4. In Aurora’s **Economics → Environment**, follow the gas orders in sequence. Choose the named gas. Tick **Add Gas to Atmosphere** for an **Add** order, or clear it for **Remove**. Enter the listed **Maximum Atm** for that gas. For a timed water stop, also set the fleet message and delay when you start that stage. If the card suggests an alternative water target, enter it in **Target water coverage (%)** in GEA and select **Calculate plan** again. A different target can also change the temperature, gas orders and colony cost.
5. After Aurora processes the terraforming update, check **Economics → Environment → Dominant Terrain** in the game. In Aurora 3.3.1, a gas update that makes a new terrain eligible across the whole orbit can trigger another draw. The current terrain can win again. Simply removing competing terrains does not trigger that extra draw. The card identifies a threshold to watch when the save and forecast provide one. [Aurora 3.3.1 patch notes](https://aurora4x.com/t/aurora-v3-3-1-patch-notes-november-14th-2026/1386)

**If Terrain type is unavailable**, read the reason and **Next step** directly above it. If the site has no working terraformers, enter a positive **Planned ground facilities (optional)** count to model future capacity, or assign terraformers in Aurora, save and **Sync**. If the technology or local modifiers give zero output, follow the specific instruction on the card. For a water order without a usable pressure stop, the card can direct you to **Enable lore, fleet alarms, reports and artwork** to calculate a timed stop. If the body’s fixed conditions rule out a terrain, choose another body. Changing the body or plan inputs clears the old guidance. Reading the terrain guidance works offline with lore switched off.

### Read the synced terraforming capacity

Selecting a body shows the researched terraforming rate, campaign speed setting, surface-area multiplier, and resulting pressure change per game year. For each colony, the breakdown shows the installations and workforce, the planetary and sector governors, and the applied efficiency, radiation, stability and political-status modifiers. Orbital ships show their working modules, staffing, commanders and eligible naval command bonuses. The Archive flags estimates when the save lacks a value needed for the calculation.

If several colonies share a body, choose which colony will issue your order. Check existing orders on the other colonies because they can continue to change the shared atmosphere. The construction interval is the expected time between actual construction updates. Set it to match your planned cadence, such as 30 days, if it differs from the estimate based on the save.

### Check orbital workforce and staffing

Save in Aurora, select **Sync** in GEA, then open **Terraforming** and select the body. In **Synced terraforming capacity**, open the colony you want to inspect. The staffing estimate uses the installations at the last sync, even if you enter a value in **Planned ground facilities (optional)**. It works offline.

| Figure | How to read it |
| --- | --- |
| Surface and orbital population | The surface count comes from the colony. The orbital count is the colonists aboard your eligible ark ships at that colony, up to the number of working berths. Their fleets must be at the colony with no civilian role or pending move orders. GEA matches arks within the colony’s own star system. Empty berths and colonists still in transit contribute no workers. |
| Agriculture and services | Surface residents supply agriculture and environmental support. Service industries draw on the combined surface and orbital population. |
| Available industrial workers | The people left after those jobs can staff installations and local shipyards. Terraformers share the colony’s staffing efficiency with those other employers. |
| Additional orbital residents | The extra people who would have to arrive and stay in eligible ark berths to fully staff the installed ground terraformers, assuming the surface population, saved colony cost and industrial demand stay the same. The estimate recalculates service jobs as the population grows. |

For example, take a colony with one million people in orbit, nobody on the surface, and ten standard terraformers requiring 1.25 million workers in total. With no other employers, about 822,000 people are available for manufacturing. The immediate shortfall is about 428,000 workers, but you would need about **560,000 additional orbital residents** because some of the arrivals will also work in services.

**Saved workforce efficiency** is the figure Aurora used for the synced ground output. The staffing estimate uses the residents and facilities present in that save. If an ark has just arrived, those figures can differ until Aurora updates the colony. Let the next construction cycle finish, save and **Sync** again. To compare the figures in Aurora, open the colony’s **Economics → Summary** and check **Orbital Population**, **Service Industries** and **Manufacturing**. Aurora 3.3.1 can match identical map coordinates in different systems. GEA excludes arks in other systems even in that rare case. If the save lacks enough information for an estimate, the workforce panel explains what is missing.

### Set water orders and fleet alarms

The planner starts with the requested final water coverage and the vapour expected at the final conditions. It uses the water already on the surface and in the air to estimate how much needs to be added or removed. The estimate is in atm-equivalent and can include water held as ice, liquid or vapour.

- **Automatic pressure stop.** With lore off, the planner looks for a **Maximum Atm** cutoff that Aurora can reach at a construction update, including on cold and warm worlds. Use the listed water vapour pressure in the selected colony's order. Each update applies its whole dose before checking the cutoff. The forecast shows the water coverage at the stop and the projected result after settling. If the atmosphere cannot build up to a usable pressure, the planner explains why a cutoff is unavailable.
- **Fleet Message.** Enable lore for an alarm on a cold or warm stage. Enter **Maximum Atm 0** for that water order. At the same time, choose an idle fleet, target its current location, and issue **Send Message** with the listed **Order Delay** in seconds and **Message Text**. Leave **Cycle Moves** off for a one-off reminder. The message prompts you to check the water readings and switch gases or stop the order. Each delay starts when its own water stage begins. Hot stages can still use a pressure cutoff while the water stays airborne.

The timer uses the forecast capacity and the modelled construction cadence. If you supplied a planned facility count, its delay assumes that capacity is available when the water order runs. Changes to capacity, atmospheric conditions or turn lengths can shift the actual result. Water can keep settling after the order stops, so the checkpoint and the final target can show different amounts of surface water.

### Write a report and illustrate the plan

Turn on **Enable lore, fleet alarms, reports and artwork** after selecting a body. The report controls let you choose a scientist or planetary engineer voice, theme, style, and writing method. The engineering readout gives the planned orders, timings, population figures, and forecast assumptions. **Dramatised reconstruction** imagines a decision during the planned work and the effect it has on the people responsible. Choose **Offline writing** for a locally written version or choose your configured hosted model. Open the saved report in the body's dossier to edit, rename, print, export, or delete a revision.

Open **Terraforming artwork** to illustrate the plan. Choose an artwork type, theme, sci-fi visual style, and the usual image settings. Prepared prompts use the selected body and forecast and can be edited before generation. You can prepare a prompt, import your own image and manage saved artwork in the gallery without an API key. Turn the checkbox off to return to the calculator.

To revisit illustrations from any plan, open the relevant body's dossier and choose **Artwork**. Look for **Terraforming artwork** in the list, with the original targets and dates where available. Saved illustrations from earlier versions appear automatically after updating. Starting another plan keeps those illustrations on the same body. The dossier and the Terraforming gallery share the saved image, so a rename or deletion applies in both places. You can also select an image as **Cover artwork** for a dossier report.

## Naval Organisation

### Browse commands and fleets

Save your game in Aurora and select **Sync** in the Archive. Open **Naval Organisation** from the sidebar. If you already have an archive, run **Sync** once to import the naval records.

Expand branches in **Command structure** or use **Find a command or fleet** to filter the list. Select a command to see its headquarters, commander, and direct subordinates where available. Select a fleet to see where it sits in the command structure and open any attached subfleets. Use the path above the card to return to a higher command.

### Review the fleet and its orders

**Overview** shows the fleet's recorded location and available summary figures. **Ship roster** lists its ships. Open **Movement orders**, **Standing orders**, or **Formation orders** to review those assignments. Movement orders appear in queue order. A subfleet can show movement and standing orders inherited from its parent fleet.

The view reads the last successful local import for your selected civilisation and needs no API key. Save in Aurora and sync again to see recent changes. Naval records are read-only in the Archive.

### Inspect an individual ship

Open a fleet or subfleet, choose **Ship roster**, and select a ship. Its class design shows the specified role, capacity and performance, with the fitted components that are recorded in the save. The ship's own card has its assignment and commander, current crew and stores, and recorded armour or component damage when the save provides those records.

Ships of the same class share the design specification. Each has its own condition. The Archive links the vessel to the exact class record saved in Aurora, including refitted classes. Component names and quantities come from the class design. A campaign-designed fitting is identified from its origin and class assignment in the save.

### Browse ship classes

Open **Ship Classes** under **Naval Organisation** or follow the class link on an individual ship's card. The catalogue includes designs without a currently commissioned ship. Select a class to see class specifications, components, and any synced ships using the design. **Class reports** and **Class artwork** work at design level, with the same report revisions and the schematic and scenic styles available for individual ships.

Choose **Delete class** to remove a design from the class directory. The Archive remembers the removal after Sync and preserves the class's reports and artwork. Enable **Show removed classes** and use **Restore class** to bring back a design the save still contains.

### Set a class artwork standard

Open **Ship artwork** or **Class artwork**, select an imported or saved illustration, and check **Use as class standard**. An image selected on a ship is copied to its exact class gallery. Sister ships can preview that standard and select it for reports without an API key. Fleet artwork offers the class standard as the default reference for that design. Uncheck it to clear the standard, or select a different class image to replace it. Keep images of damaged or modified individual ships in their own galleries.

### Show civilian shipping

Naval Organisation hides fleets run by autonomous civilian shipping lines by default. In **Settings → Naval Organisation**, check **Show civilian shipping** to include them. The setting takes effect when you return to Naval Organisation. Player-operated freighters, transports, and other commercial designs are visible with either setting.

If the save does not record a fleet's shipping-line status, enable **Show civilian shipping** to see that fleet.

## Commanders

### Browse personnel and assignments

Open **Commanders** in the sidebar to browse or search active naval officers, ground force officers, scientists, and administrators. Each Sync moves newly retired or deceased personnel out of the active directory. Select **Retired and deceased** in **Service branch** to browse former personnel still recorded in the save. Select a person to see their rank or specialty, posting, biographical fields, bonuses, traits, medals, and career timeline where recorded.

Select a named commander on a naval command, fleet, or ship, or a governor on a colony card, to open the matching personnel record. Where the record has a visible assignment, you can use its link to return to the relevant ship, fleet, colony, or system. Save in Aurora and select **Sync** to refresh postings and career entries.

### Read commander backgrounds

The first Sync after updating fills in origins for existing personnel. Later syncs do the same for newcomers. **Graduation world** follows Aurora's recorded education colony, with the academy name shown where available. **Homeworld** in the lore section is an Archive-created origin from inhabited colonies in your civilisation. The selection gives bigger communities more weight and takes dated evidence into account where available.

The Archive keeps the chosen homeworld across syncs. It waits for a suitable inhabited colony when the synced evidence offers none. The short biography uses the available graduation, posting and trait information. A recorded local posting carries more weight in governor selection than an invented homeworld connection. A trait relevant to the work can add up to five points to a score out of 100. Personal details can inform the story. The background and appointment scores work without an API key.

Under **Origins and backstory**, use **Delete origin** to clear the generated homeworld and biography, or **Regenerate origin** to create a new account. The Archive chooses another eligible inhabited world when possible. Deletion persists across Sync. Aurora's personnel record, your saved reports and artwork stay as they were.

Open a commander's **Traits** card to see each recorded trait and its **Archive lore** vignette. The text imagines a personal habit, preference or way of working and uses the commander's service and background where available. The vignette is fictional and generated locally when you open the card.

### Create personnel reports and portraits

Open **Commander reports** on a commander card and choose **Offline writing** to build a profile from the saved personnel record. You can also choose a configured hosted model. View saved revisions and export PDF or JSON from the same screen. Choose **Report theme** for the aspect of the person's record you want to explore and **Report style** for how to present it. In **Commander artwork**, choose one of 30 **Visual theme** options to set the portrait's scene. Use **Visual style** to choose among the same 35 sci-fi looks as colony and naval artwork, adapted for wardrobe, materials and lighting. Appearance and presentation are open to artistic interpretation where the save gives no details. You can import a portrait and use it in a personnel report without an API key.

The portrait prompt uses the age from the selected personnel snapshot or saved report. A recognisable given name guides whether the fictional portrait depicts a man or a woman. An unfamiliar or ambiguous name gets a 50/50 choice that stays consistent for the same commander. This is a portrait choice and is saved with generated artwork.

When a governor has a recorded colony or a sector commander has a confirmed headquarters, the portrait uses the setting of that world. The local terrain, atmosphere, and survey evidence guide any exterior seen through a window. The Archive sends suitable saved artwork from the matching colony as an environmental reference when available. An enclosed interior is used when the exterior cannot be established for the selected date.

### Manage academies and simulate appointments

Save in Aurora and select **Sync** after updating the Archive. Open **Commanders → Academies**. The Archive lists one card for each colony in your civilisation with academy installations, including colonies with no residents. The card shows the installation count and the commandant recorded by Aurora, where available. Aurora has one commandant posting per colony, even when that colony has several installations.

1. Select **Academy type** and enter an **Academy name**, then choose **Save academy**. The name from the save is used initially where available.
2. Open **Name generator** if you want a suggestion. Choose **Name source** to blend local and imagined elements, use a recorded place name, or invent a name. Choose **Character** and **Institution** to set the tone and title. **Generate name** saves the suggestion. It can draw on the colony, body, system, or known landmarks on supported Solar System worlds.
3. Choose **Simulate appointment**. A Military academy considers naval officers, a Science academy considers scientists, and a Civic academy considers administrators. Candidates must be active, currently assigned, and meet the game's commandant rank or rating requirement for that colony's installation count. The first two tiers of naval administration, all sector governors, and the governors of the three largest governed colonies by population are protected. Equal populations are ordered by colony ID. Existing Aurora commandants and people already selected for another academy in the simulation are kept in those roles.
4. Read the **Latest simulated appointment** for the selection, previous posting, reasons and in-universe account. The shortlist weighs qualifications, years in service, relevant skills and medals where available. With a choice of candidates, a new simulation can select a different person. If there are no eligible candidates, the existing simulated appointment stays in place.

The naming and selection tools run offline. The academy type, name and simulated appointment live in the Archive. To apply an appointment in the game, assign the selected person in Aurora and then save and sync to see the new Aurora commandant on the card.

Use **Delete academy name** to clear the local name or **Delete appointment** to remove the simulated commandant. You can then generate another name or run the appointment again.

Choose **Academy reports** for the dossier, with offline and hosted writing, manual editing, imports and exports. **Academy artwork** opens the gallery. You can import images and prepare prompts without an API key. Generating an image within the app uses OpenAI.

## Government Records

Open **Government → Government Records**, below **Commanders** in the default sidebar. This is your campaign’s personal register of events and reports worth keeping. It starts empty. Filing, searching and reading it all work offline.

- **Keep an event.** Open the event and select **File in Government Records**. The register keeps a copy of the event, its saved personal note and the reports and artwork already attached to it. You can file a bare event, too.
- **Keep one report.** Open its viewer, select the revision you want and choose **File in Government Records**. You can do this with an existing report or a later revision. The filing preserves the selected edition.
- **Read it later.** Search the register or filter it to events or reports. Select an entry to read the recorded details and open or export its preserved files. A retired commander's record is available here even after their card leaves the active roster.
- **Remove a filing.** Select the entry, choose **Remove from register** and confirm. This removes the register's copy. The original event, report and gallery files are kept wherever they still exist.
- **Remove a single attachment.** Use **Delete filed artwork** or, within a filed event, **Delete filed report**. Other attachments and the originals stay in place.

For example, file an academy commandant's medical retirement from **Events** to keep the log entry and its existing report together. If you write a new version of the report later, file that revision from the report viewer to keep it as well.

## Notes and map markers

### Create or edit a system note

In **System Explorer**, find **System notes**, enter text in **Personal notes for** the system, and select **Save note**. The note is limited to 4,000 characters. Select **Delete note** beside a saved note to remove it.

**System notes** and **Map annotation** edit the same text. To edit from the map, select the system and expand **Marker and annotation** in the **System** panel. Edit **Map annotation** and choose **Save annotation**, or use **Remove annotation** to clear it. The **Annotations** layer controls whether it appears on the map.

### Keep a note on a specific world

Select the body in System Explorer. Use **Personal notes for** that body and choose **Save note**. Use **Delete note** to clear a saved entry. A body note belongs to the individual world and stays separate from the system annotation. Use it for survey plans, colony ideas, or notes that only make sense for that body.

### Mark a system on the map

Select a system in Galaxy Map and open **Marker and annotation**. Set a **Marker label** of up to 80 characters and choose a **Marker category**. **General**, **Strategic**, **Logistics**, and **Hazard** give the flags different colours. Choose **Save marker** to add or edit the marker, or **Remove marker** to clear it. The **Strategic markers** layer controls whether flags are shown. Each system can have a marker and a separate annotation.

The Archive saves these notes and markers locally with the campaign. They remain available after sync.

## Reports and dossiers

A report turns information from the last successful **Sync** into a document you can keep with your campaign. Pick the report for the subject you want to write about. Each subject has its own report history and its own artwork gallery.

| Report | Where to start | What it covers |
| --- | --- | --- |
| Planetary dossier | In **System Explorer**, select a body and choose **Open dossier**. | Survey findings about one planet, moon, or other body. A resurvey compares its current record with an earlier survey. |
| System report | In **System Explorer**, select the system and choose **System report**. | The system as a whole, including its known stars, orbital bodies, settlements, survey records, and connections where available. |
| Star report | In **System Explorer**, select a star and choose **Open star report**. | One stellar component and its known measurements, companions, and orbiting bodies. |
| Fleet report | In **Naval Organisation**, select a fleet or subfleet and choose **Fleet reports**. | The command, location, ship classes, and assignments recorded for that fleet. |
| Ship report | In a fleet's **Ship roster**, select a ship and choose **Ship reports**. | The vessel's recorded assignment and condition, its class design, and named fitted systems. |
| Ship class report | In **Ship classes**, select a design and choose **Class reports**. | The ship design's role, specifications, and fitted components. |
| Colony report | In **Colonies**, select a site and choose **Colony reports**. | The colony's location, population, active type, and recorded facilities. |
| Sector report | In **Sectors**, select a sector and choose **Sector reports**. | Regional headquarters, membership, population, activities and governor information. |
| Commander report | In **Commanders**, select a person and choose **Commander reports**. | A personnel profile covering recorded service, postings, and other known details. |
| Academy dossier | In **Commanders → Academies**, choose **Academy reports** on the academy card. | The academy's role, location, known commandant and any simulated appointment story. |
| Event report | In **Events**, select an event and choose **Generate report** or **Open reports**. | An in-universe account of one recorded event or archive observation, with the supported evidence and its dates. |

### Write, edit and import reports

1. Open the report view for the intended subject. Select **Write report** to start with a blank body. Enter a title and write your own sections, with headings and paragraphs in the order you want.
2. To revise an existing report, select it from **Report history** and choose **Edit report**. You can replace all its written content. Saving creates a separate revision with PDF and JSON exports. Select the earlier revision to open its original files.
3. Select **Import report** to attach a PDF, an Archive report JSON export, or a UTF-8 plain-text or Markdown file. The file opens in the selected subject's report history. Choose **Edit report** there to revise the imported writing.

Imported PDFs retain the original file for viewing, printing and export. When a PDF contains readable text, the editor uses it as a starting point. For image-only scans, you can supply your own text and keep the scanned original in history. Report writing and imports work offline.

For a planetary survey whose data needs to be checked against the body and used for a later resurvey, choose **Link archived survey** in the dossier. **Import report** is for the document and its editable text.

### Generate a report and choose a writing method

1. Open the report view for the subject you want. Check the name, location, and in-game date before generating.
2. Choose the **Generate** action. The event, system and star viewers show **Generate another report** once a report exists. The planetary dossier offers the survey type supported by the body's records.
3. Review the writing method, report type, classification, and artwork if those controls are present. **Report theme** changes the emphasis of an account. **Report style** changes how the report presents it. The available choices depend on the subject.
4. Choose **Generate report** or **Generate and set current**. The newest revision becomes **Current** in **Report history**. Earlier revisions remain selectable.

Choose **Offline template** in planetary dossiers and event reports, or **Offline writing** for other report types. The Archive combines the selected subject’s synced evidence with its built-in writing templates to create the report locally. If the configured OpenAI text model is available, **Writing method** also offers that model. Choosing it sends the evidence prepared for that report to OpenAI for the narrative. The Archive builds and saves the PDF and JSON for either writing method.

The factual account and source log tell you what Aurora recorded. **Dramatised reconstruction** tells a short fictional story about that same subject. An event scene can be a single paragraph. For a medical retirement it can invent a diagnosis and show why the officer has to step down. For a fatal accident it can show what happened, who was there and how the accident ended. A posting or colleague belongs in the scene when it helps explain the incident. Invented details belong to the labelled scene.

On an event with a saved report, choose **Generate another report** to write a new reconstruction. The earlier edition and its artwork stay in the Archive.

If the **Generate** action is disabled or the viewer asks for a sync, save your progress in Aurora and choose **Sync** in the Archive. A planetary survey also needs a confirmed host star. Existing files can still be opened if the viewer is waiting for updated survey evidence.

### Initial planetary surveys and resurveys

The planetary dossier has two tabs. **Survey reports** contains the reports and links to existing documents. **Artwork** contains images for that body and the tools to prepare a prompt, generate an image, or import one. Select a tab with the mouse or use the left and right arrow keys when its tab has focus.

- **Initial survey** opens with the scientific question that best fits the body's recorded data. It explains how the evidence shapes that question and proposes observations that could test it. For example, an eccentric gas giant's survey might calculate how much the host star's illumination changes over the orbit and recommend taking spectra at different orbital phases. The report includes an ecological baseline and can discuss known archaeological sites or constructs when the save provides the details.
- **Resurvey** compares usable measurements with an earlier survey and explains the most consequential changes for habitability or fieldwork. It can recommend repeating an earlier observation to check whether the result still holds. The earlier native-life assessment remains the ecological baseline. **Report type** offers the appropriate option based on whether a usable baseline exists.
- **Survey data has changed** lists the reasons an earlier dossier may need review. The Archive checks recorded names, host-star type or luminosity, terrain, temperature, atmosphere, hydrosphere, survey and mineral records, archaeology, and the player civilisation's colony or terraforming records. Check the listed changes, then choose **Generate resurvey** to make a new revision. The earlier report remains in **Report history**.

### Start a fresh initial survey

Open the world's **Planetary dossier → Survey reports**. For a world listed in the **Biosphere field guide**, you can also clear its assessment directly from the guide.

| What you want | What to select |
| --- | --- |
| Keep all reports and roll a fresh biosphere assessment | **Delete survey outcome**, then confirm. This clears the active assessment and removes the world from the field guide. |
| Delete the report that established the current assessment as well | Find the edition marked **Survey outcome source** and choose **Delete report**. Confirm **Delete report and outcome**. |
| Discard just one other report | Use the bin beside that edition or open it and select **Delete report**. The current assessment stays in use. |

After clearing the outcome, select **Generate initial survey** in the dossier. The new assessment can give a similar result because the world still has the same physical conditions. Later resurveys follow this new assessment. Editions marked **Previous survey outcome** stay readable without restoring the previous result, even after Sync.

### Choose the survey presentation

The **Survey Record** groups the underlying readings by topic, such as physical properties, the atmosphere, and the stellar and orbital environment. **Survey Archive** identifies the location and the in-game date when available. Use these fields to compare revisions. The account interprets the recorded evidence and identifies proposed fieldwork. The native-biosphere assessment is part of the campaign's roleplay. See [Science](#science) to follow a food web, excavation or construct across surveys.

In the report dialog, **Report theme** sets the focus of an initial survey or resurvey. **Report style** changes the structure and voice of the account. For example, pair **Atmosphere and climate** with **Scientific journal**. The measured data and baseline still follow the survey records. Choose **Artwork** to use the planetary gallery's visual controls.

Choose **Offline template** to build the account without an API key. If you choose your configured OpenAI model, it writes within the main scientific sections using the prepared survey evidence. The Archive supplies the recorded measurements and the ecological baseline for either writing method. To apply the new survey format to an existing dossier, generate a new revision from **Survey reports**.

In the generation form, select **Cover artwork** to use an image from that body's **Artwork** tab. Choose **No artwork** to omit it. Use **Classification** to change the label for this document.

If you want an illustration before generating the PDF, open **Artwork** and use **Load prepared prompt**. The planetary prompt draws on fields such as the body's type, terrain, atmosphere, hydrosphere, and host-star illumination when available. For a scene from an existing survey or terraforming report, choose that revision under **Illustration source** and select **Report reconstruction**. Review and edit the prompt before passing it to an image model, or import your own image and return to **Survey reports** to select it.

### Link an existing survey

1. Open the intended body's dossier and select **Survey reports**.
2. Choose **Link archived survey**, then select the PDF or Surveyor JSON. The Archive accepts non-empty survey files up to 32 MiB and unencrypted PDFs up to 80 pages.
3. Check the body before choosing **Link report**. The Archive keeps a copy with the dossier. A file already linked to that dossier is rejected as a duplicate.

The Archive checks body, system, host, and campaign information when the file supplies it. A supported survey with a verified ecological baseline can enable **Resurvey**. A PDF whose identity or assessment cannot be confirmed can still be linked as a reference if it passes validation and has no conflicting details. A scanned PDF requires a selectable text layer for searches within its contents.

### System and star reports

Use **System report** for an account of the whole system, or **Open star report** on the selected component for a report about that star. This matters in systems with multiple stars. The star report focuses on the component you select and records the measurements, companions, and orbiting bodies known for that subject. The system report uses the known system record, including star and body counts, surveys, colonies, and jump links where available.

| Report style | Perspective |
| --- | --- |
| **Expedition chronicle** | An account from the bridge. This is the default for system reports. |
| **Traveller's gazetteer** | A guide to the system or star as seen by an in-universe traveller. |
| **Deep-space feature** | A longer-view feature focused on the known characteristics of the subject. This is the default for star reports. |

Choose **Offline writing** to build the account from the known system or star record. **Dramatised reconstruction** imagines what observers have to decide or do under the recorded conditions. The supporting measurements and discoveries appear separately. Choose **System artwork** or **Star artwork** in the report viewer to open the gallery for that subject. If it has images, the generation form offers **Report artwork**. Choose **Override default classification** to apply a different classification to this revision.

### Fleet reports

Select a fleet or subfleet in **Naval Organisation** and choose **Fleet reports**. Generate a dated account of its command, location, ship classes, and recorded assignments, using the latest synced fleet data. The report identifies the available orders and distinguishes them from any interpretation of the fleet's role.

Choose **Offline writing** or your configured OpenAI model. Use the report theme and style to emphasise an aspect of the fleet's work and choose how it reads. Use **Report history** to reopen older revisions, rename a report, or delete it. Each revision has PDF and JSON files. Find saved reports in **Search** even if their fleet is no longer in the current naval snapshot.

Open **Fleet artwork** to import an image or prepare a prompt for your configured image model. Rename or delete saved images in the gallery. Select an image as **Report artwork** when generating a report to embed a copy in its PDF. To illustrate a saved report, choose **Use in fleet report** from the gallery, then **Create illustrated revision** to keep its wording and add the picture to a new PDF.

### Ship reports and artwork

From the ship or class record, open its reports and choose **Offline writing** or the configured OpenAI model. Ships and ship classes have independent **Report theme** and **Report style** selectors. Ship reports use the class design and the vessel's condition from the date of the last sync. **Report history** holds the saved revisions. Use the usual rename, delete, preview, print, and export controls for each revision.

Use the **Military**, **Logistics**, and **Science** selectors in the ship and class report or artwork form. Each starts at **N/A** and offers 20 ship types. For a freighter, for example, choose its type under **Logistics** and leave the other two at **N/A**. You can use more than one selector for a ship with several roles. Reports use the selections to focus the writing, and artwork uses them to emphasise relevant features of the hull. The save's equipment and figures remain authoritative. New reports and generated pictures keep their selected roles.

In **Ship artwork** or **Class artwork**, choose an **Artwork type** such as **Design schematic** for technical views or **Scenic shot** for a full scene. **Visual style** shapes the hull's silhouette, proportions, and main volumes. **Star Trek** can use swept curves and separated drive structures where they fit the design. **Star Wars** can use deeper wedges or stepped blocks.

The class role and fitted equipment guide the layout. A fuel harvester emphasises collector banks, a survey ship gives its instruments clear sightlines, and a freighter gives most of its volume to holds. The same hull shape carries across the views of one schematic. The Archive adds verified specifications and campaign-designed fittings beside the artistic interpretation. You can also import your own artwork and select it for a report.

### Event reports and their evidence

**Evidence for reports** in an event's details shows the context available for that event. The Archive can work from a retained Aurora log entry, a civilisation's recorded discovery, or an observation made when comparing syncs. A sync observation uses the day it was observed. Supporting records carry their own dates, so a current observation can appear alongside an earlier event.

An event report presents a briefing with the date, location, source, and available participants. Research accounts can use the project's recorded purpose and the site and people in the log. A personnel account can use the posting recorded at the time and distinguish death, retirement and long-term illness. A mining account distinguishes the exhaustion of one named mineral from the exhaustion of every deposit on that body. Terrain reports can use the recorded change and cause. For discoveries, the Archive credits a ship or commander when it finds an unambiguous historical match. Supporting records and later observations carry their own dates. When an event has a **Dramatised reconstruction**, read it as campaign fiction. The scene follows the person, place or object involved up to the point the event is resolved. A short game entry can have a short reconstruction. If an unfamiliar event gives the offline writer too little to stage a scene, the report keeps the factual account and the original log entry.

When you use OpenAI for an event report, the Archive reads the factual account and the fictional scene separately. If a completed reply has a usable scene but the account is missing, the Archive keeps the scene and supplies the account from the event record. It can also use the offline writer for a missing scene or the whole report. Open the saved report to see which parts used offline writing. This recovery uses the original reply, so it makes no second API request.

Choose **Offline template** to write the event report from the available evidence without an API key. **Report type** sets the purpose of the event report. **Report theme** and **Report style** set its emphasis and presentation. To illustrate the event, select a visual theme and style in **Event artwork** or import an image there.

| Report type | Typical use |
| --- | --- |
| **Scientific Report** | Research, surveys, terrain changes, terraforming, and archaeological findings. |
| **Military Briefing** | Naval operations, ship construction or losses, and commander records. |
| **Diplomatic Intelligence Record** | First contact and other diplomatic records. |
| **Colonial Report** | Colonies, population arrivals, industry, and resource changes. |
| **Exploration Log** | Discoveries and exploration notices. |

The observed event category suggests a default style. Pick any available style in **Report style** to change how the account is presented. If the event has saved images, **Report artwork** lets you include one. **Event artwork** in the report view opens that event's gallery. **Override default classification** applies to the new report only. When viewing the event in the **Exploration journal**, use **Open report** to return to its saved reports.

### Read, print and export reports

You can open, print and export saved reports locally, including reports originally written using OpenAI.

| Control | What it does |
| --- | --- |
| **Report format** | Select the file when the revision contains both formats. PDF is the formatted document. JSON contains structured report data. Event, fleet, system and star viewers can display the JSON text. Open planetary dossier JSON externally or export it. |
| **Previous page**, **Page number**, **Next page** | Move through a PDF or enter a specific page. In the planetary dossier's page pane, **Page Up** or **Page Down** changes pages when you reach the top or bottom. |
| **Zoom out**, **Zoom in**, **Fit width** | Change the PDF magnification or fit the page to the current viewing area. |
| **Full screen** | Expand the viewer inside the app. Press **Esc** or choose **Exit full screen** to return. |
| **Print report** | Open Windows print options for the PDF. Use **Open externally** to print a PDF longer than 40 pages. |
| **Open externally** | Open the PDF in your Windows PDF viewer. The planetary dossier also uses this control to open its JSON file. |
| **Export PDF** or **Export JSON** | Save a separate copy of the currently selected file to a location you choose. |

If the preview is unavailable, try **Open externally** or export a copy. In-game dates refer to the recorded campaign or event. The report's creation time refers to when the Archive generated or imported that revision.

### Find, rename and delete report revisions

- To keep an independent copy, select the revision and choose **File in Government Records**. You can reopen it from [Government Records](#government-records) if its source is later removed.
- To find an earlier revision from its subject, select it in **Report history**. The **Current** label marks the newest available revision. The headers show the report identifier, classification, or other metadata when the revision contains those fields.
- To find a report across the Archive, open **Search** or press **Ctrl+K**, then use the **Reports** filter. Search by title, subject, report identifier, or a term from searchable report text. Open a result to go directly to that revision.
- To change the displayed title, select the revision, choose **Rename report**, enter a title of up to 160 characters, and choose **Save name**. This updates the title in the Archive and the suggested filenames for new exports. The original generated PDF and JSON stay as saved, including their printed title.
- To remove one revision, use the bin beside it or choose **Delete report**, review the selected title, and confirm. This removes that report and its associated files. Initial surveys, resurveys, imported files and manually written reports all have this option. For the edition marked **Survey outcome source**, read [Start a fresh initial survey](#start-a-fresh-initial-survey) before confirming. Other reports, gallery artwork, Government Records copies and exported files remain available.

### Report presentation and numbering

In **Settings**, open **Reports** to set a **Report letterhead**, a **Report ID prefix**, the **Number of digits**, the **Next report number**, and default classifications. The prefix and number are joined with a hyphen. For example, a prefix of `GXA`, four digits, and a next number of `12` produce `GXA-0012`. Leave the prefix blank to turn numbering off. The next number advances when a numbered report is saved. Default classifications are available for planetary dossiers and each event report style. System and star reports use the exploration default.

Reports capture the civilisation branding, number, and classification used when you generate them. Changes to those settings apply to future documents. Use a new revision when you want an updated account, or **Rename report** when you only need to change the Archive's title and suggested export names.

## Artwork

The Archive keeps separate galleries for its report subjects. Without an API key, you can import, preview and export images, attach them to reports, and prepare prompts from the gallery's subject details. To bring in an illustration made elsewhere, copy the prepared prompt if you want it and import the finished file. New images generated within the Archive use OpenAI.

### Open the right gallery

| Subject | Where to open the gallery |
| --- | --- |
| Planet, moon, or other body | Select the body in **System Explorer**, click **Open dossier**, and select the **Artwork** tab. **Survey reports** returns to the body's reports. |
| Whole system | Click **System artwork** at the top of **System Explorer**. You can also open it from the system report. |
| Individual star | Select the star in **System Explorer** and click **Star artwork** in its details, or click **Star artwork** from that star's report. A system's stars each have their own gallery. |
| Event | Select the event and click **Event artwork** in its details or from the event report. |
| Fleet or subfleet | Open the fleet report and choose **Fleet artwork**. |
| Individual ship | Select a ship in **Ship roster** and open **Ship artwork**. You can also open it from a ship report. |
| Colony | Select a site in **Colonies** and open **Colony artwork**, or open it from a colony report. |
| Sector | Select a sector in **Sectors** and open **Sector artwork**, or open it from a sector report. |
| Academy | In **Commanders → Academies**, choose **Academy artwork**, or open it from the academy dossier. |

The dedicated galleries provide a **Back** button to return to the record or report you came from. Where the gallery provides a system link, use it to inspect the associated location.

### Import and preview an image

1. In **Linked artwork**, click **Import** in a body dossier or **Import image** in the other galleries.
2. Choose a PNG, JPEG, or WebP file up to 32 MB and 32 million pixels. The Archive stores a copy in the selected gallery.
3. Select an entry in **Linked artwork** to preview it. The panel shows the image title and available details such as its creation date, generation model, style, size, and quality. A generated image's prompt appears under **Generation prompt** in a body dossier or **Saved prompt** in the other galleries.

**Export image** saves a separate copy to a location you choose. **Open externally** opens the selected image in your default Windows viewer. Use either action if the in-app preview cannot display the picture.

### Prepare an illustration prompt

Open **Prepare artwork** and choose the settings for the subject. In colony, commander, event, ship, ship class, and fleet galleries, **Artwork type** sets the composition and **Visual style** adds a sci-fi influence to a photorealistic image. Colony, commander and naval galleries share 34 influences plus **Archive realism**. Choose **Archive realism** for a look drawn from the saved record or pick an influence such as **Star Trek** for polished exploratory design, **Star Wars** for lived-in hardware, or **The Expanse** for utilitarian engineering. Each style applies to the subject of the gallery.

Themes set the subject or setting independently, and colony galleries also offer a separate **Biosphere treatment**. Ships and ship classes use **Military**, **Logistics**, and **Science** roles to guide hull details within the selected **Visual style**. An **Engineering cutaway** in **The Expanse** style, for example, can use pressure decks along the thrust axis, with the Archive's verified class figures alongside. Select **Load prepared prompt** to fill the editable **Image prompt** field. In a body dossier, click **Prepare artwork** to expand its form.

| Gallery | Types or compositions |
| --- | --- |
| Body | **Scientific survey plate** presents the body as a scientific illustration with restrained annotation. **Orbital panorama** frames the terrain from above. **Terrain cutaway** illustrates a possible cross-section with conjectural structure treated as interpretation. |
| System | **Stellar panorama** frames the system's recorded stars in a wide view. **System field plate** gives the confirmed stellar components their own space on a field plate. **Observatory illustration** uses a subdued scientific-observation style. |
| Star | **Stellar portrait** centres the full stellar disc. **Photosphere study** moves in close to the limb and visible structure. **Observatory illustration** depicts the selected star in a telescope-style view against deep space. |
| Event | **Historical reconstruction** depicts the recorded event as a scene. **Editorial illustration** focuses on the verified subject. **Documentary study** uses a restrained style and avoids invented people, ship markings, and organisations. |
| Fleet | **Fleet formation** gives different classes distinct silhouettes in one group. **Mission scene** centres the recorded assignment. **Fleet portrait** frames a foreground vessel with other ships where the roster supports it. |
| Ship or ship class | **Design schematic** uses technical views and verified specifications. **Engineering cutaway** depicts a possible arrangement of the recorded components. **Scenic shot** depicts the vessel in its operational setting. |
| Colony | **Settlement panorama** places the colony in its recorded surroundings. **Facilities study** focuses on the recorded installation mix. **Colony survey plate** presents the site's terrain and facilities together. |
| Commander | A formal portrait, portrait on assignment, or archive study can draw on known career details and interpret the person's look. |

The proposed text draws on the Archive's available evidence. Body prompts can include the body type, terrain, atmosphere, water coverage, and host star. System prompts use the catalogued stars. Star prompts use catalogue details such as spectral type and temperature when known. Event prompts use the recorded subject, site, participants and outcome where available. The image prompt asks for a single scene that can sit alongside the report's own captions.

When illustrating a saved report, use its selected revision as the source. A scenic prompt can draw on the report's reconstruction for who is present, where the scene takes place, and which moment to show. The report's date, physical conditions and recorded facts guide the result. Choose a documentary or technical composition for an evidence-led illustration.

You can edit the prompt or write your own, up to 4,000 characters. Load a fresh prompt after changing the style to use that style's suggested wording. A body dossier labels this action **Reset to prepared prompt** once the field contains text. Imports and prepared prompts work offline, so you can copy the prompt into another tool and import the finished picture later.

### Use ship-class references in fleet artwork

Open **Fleet artwork** and inspect **Ship class references** before generating. The Archive matches saved class and ship artwork to the exact classes in the selected fleet record or report revision. It starts with the class standard when one is set. Review the chosen image for each matched class and select the design you want where alternatives exist. A class without a reference is identified in the form.

When you generate, the Archive sends the selected images along with the prompt. Each referenced hull keeps its geometry and markings. Classes without reference artwork use their recorded roles and the selected sci-fi geometry. The visual style also guides compatible scene elements such as lighting and surroundings. Open **Class references used** on a saved image to review which designs were provided.

### Illustrate a specific event report

1. Open the event report revision you want to illustrate and choose **Event artwork**. **Illustration source** shows which revision the gallery is using.
2. Choose **Historical reconstruction** to illustrate the central action in the selected revision. For an older report that also follows a witness later in the day, select **Load prepared prompt**. If the Archive can identify the incident, it uses that scene. Otherwise it draws on the recorded facts. Choose **Aftermath study** if you want to illustrate the immediate consequences. The editorial option uses the subject of the report’s account. **Documentary study** starts from the recorded evidence. You can select **Event record** as the source to work straight from the event.
3. Review the prepared prompt and generate or import a picture. Choose **Use in event report** on the gallery image. When a source revision is available, **Create illustrated revision** keeps that report's wording and adds the picture to a new PDF. From an event with no report, the action opens the report form with the picture selected.

### Generate an image with OpenAI

1. Under **Settings → AI and artwork**, enable **OpenAI generation**, choose an **Image model**, and use **Save AI settings**. The Archive also needs your `OPENAI_API_KEY` in its Windows environment. See [AI and artwork](#ai-and-artwork) for setup and [Choose an image model](#choose-an-image-model) for model IDs.
2. In the gallery, choose an **Image size** of **Landscape** (1536 × 1024), **Square** (1024 × 1024), **Portrait** (1024 × 1536), or **Automatic**. Choose **Low**, **Medium**, **High**, or **Automatic** for **Quality**. The default form uses landscape and medium quality.
3. Review **Image prompt**, click **Generate image**, and confirm the request. Star requests also provide the selected star's catalogue details. Hosted generation can incur OpenAI API charges.
4. The new image becomes a gallery entry. Earlier images remain available.

If **Generate image** is missing, check that OpenAI is enabled, the image model is set, and the app has access to the key. A dossier can also require **Sync** to refresh its survey evidence. You can still import artwork while hosted generation is unavailable.

### Include an image in a report

Save the image to the gallery for the report's subject before generating the report. In a body dossier, go back to **Survey reports** and select the image under **Cover artwork**. In an event, fleet, system, or star report generator, select it under **Report artwork**, which appears when the gallery contains images. **No artwork** generates the report without a picture.

In a star gallery, **Use in star report** opens the generation form with that image selected. Review the form and generate the report when ready. The image goes into the new PDF, so generate a new revision if you want different artwork in a report you have already saved.

### Rename, reuse, or delete artwork

- **Rename artwork** opens a name field for the selected gallery image. Enter a name and click **Save name**. The name identifies the gallery entry and is used as the suggested name for future image exports.
- **Reuse prompt** loads the selected image's saved generation prompt and supported settings when available. You can edit the prompt or try different size and quality settings before generating another image.
- **Delete artwork** asks for confirmation before permanently removing the selected image from that gallery. The image is then unavailable for new reports. Report PDFs that already contain it keep their embedded image, and separate copies you have exported stay available.
- Use the bin beside an image to delete it directly. For a shared ship design, **Delete class standard artwork** removes the shared picture used by that class. Review the affected class before confirming.

## Events

Open **Events** in the sidebar to review player-visible records imported during **Sync**. The Event Inbox builds its suggestions locally from the save and changes found during sync. Use the [Historical Archive](#historical-archive) to revisit the campaign’s recorded events, including ones you have already reviewed.

### Inbox and Reviewed

- **Inbox** shows suggestions marked **Needs review**. Its badge is the total number of pending suggestions across all event types and systems.
- **Reviewed** shows records with a completed report, dismissed suggestions, and events suppressed by an ignored type. Select a record to see its status.
- Use **Event type** and **System** to narrow either tab. Choose a type by its name under **Aurora event types**, or use **Archive event groups** for broader filters such as **Terraforming**. Choosing a system shows only entries with that known system. Select **All types** or **All systems** to clear a filter. Use **Previous** and **Next** to change pages.

### Where events come from

| Source | What it provides |
| --- | --- |
| Aurora discovery record | Discovery dates recorded for your selected civilisation. You can see a discovery even if its original announcement has rolled out of Aurora’s event log. |
| Aurora game log | Player-visible entries still retained in the save across every event type Aurora exposes. The Archive reads the type names from the game and keeps events it imported on earlier syncs. |
| Archive sync comparison | Newly observed colony sites and first observed positive populations detected by comparing supported colony records between syncs. An existing site can have zero population, and a populated site can produce both observations. The in-game date records when the Archive observed it. The first compatible sync establishes the baseline. |

Save in Aurora and run **Sync** after updating to import the additional event types still present in the game log. The event catalogue includes Aurora’s types even when the current save has no entries for them.

### Follow terraforming events

Select **Terraforming** in **Event type** to find gas addition and removal milestones, gases removed from the atmosphere, breathable-atmosphere notices, and ice sheets freezing or melting. A terrain change appears here if it names terraforming as the cause or shares a world and in-game time with a terraforming entry. It also remains under **Terrain changes**. Use **Timeline** in the Historical Archive to see the same events over the life of the campaign.

Run **Sync** after updating to bring in matching entries still in Aurora's player log. The Archive keeps these once imported. An individual project update can appear here only if Aurora recorded it in the log. Use the [Terraforming Assistant](#terraforming-assistant) to inspect the current project and forecast its progress.

### Read the record and its evidence

Select a row to see its **Aurora date** or **In-game observation date**, **Source**, and any known **System** or **Body**. **Recorded facts** summarises the entry. Where present, **Colony at observation** shows the recorded profile and resident count. Expand **Recorded facilities** to see facility names and quantities when the save provides them.

Expand **Evidence for reports** to see details grouped with the event, related entries and dated Archive context. For example, a discovery can have related ship, fleet and command records. A terrain change can have a transition from the original log and separate body or colony facts from a later sync. Read the dates to see which details come from the event and which describe a later observation.

- **Open body** or **Open system** opens the relevant location in System Explorer when the location is known.
- **View historical record** opens **Timeline** at the selected event.
- **File in Government Records** keeps a copy in your [Government Records](#government-records).
- **Generate report** opens report creation. **Open reports** opens the viewer when an event already has saved reports. See [Reports and dossiers](#reports-and-dossiers).
- **Event artwork** opens the gallery attached to that event.

### Dismiss, restore and ignore suggestions

Choose **Dismiss** to move one suggestion to **Reviewed**. Select it there and choose **Restore to inbox** when its type is enabled. Dismissing a suggestion keeps its event in history.

To review a batch, check individual suggestions or choose **Select all in Inbox**. With a filter applied, the checkbox is labelled **Select all matching events**. The selection includes every matching page. Choose **Dismiss selected** to move the checked events to **Reviewed** together. Changing a filter or leaving the Inbox clears the selection.

**Ignore event type** opens a confirmation for the selected event’s type. To choose which types appear, use **Event preferences** in the inbox or go to **Settings → Event suggestions**. Under **Aurora event types**, use **Find an Aurora event type** and tick the types you want to see. An individual type setting takes precedence over its broader Archive event group preference. Ignored records remain available under **Reviewed** and in history. Re-enabling a type can bring back pending suggestions. Dismissed events stay reviewed until you restore them.

In **Settings → Event suggestions**, turn on **Hide events about unassigned personnel** to remove pending suggestions when the original event explicitly records the person as unassigned. The rule applies across event types. Events with an active posting or no reliable assignment information remain eligible. You can still find records in the Historical Archive, and can turn the option off to restore eligible suggestions.

### Pin an event and save a personal note

Choose **Pin to journal** to add an event to the **Exploration journal**, or **Remove journal pin** to remove the manual pin. Discoveries and events with reports can qualify for the journal on their own.

Enter up to 4,000 characters in **Personal event note** and choose **Save note**. Edit the text and save again to revise it. Use **Delete note** to clear the saved note. You can find the saved text later through [Search](#search), which opens the event’s note directly.

## Historical Archive

Open **Historical Archive** from the sidebar to follow your civilisation’s history. The three views use in-game dates from your selected campaign. You can keep a shortlist of events and report editions in [Government Records](#government-records).

| View | What it shows |
| --- | --- |
| **Timeline** | Imported discoveries, Aurora log events and changes observed during sync. Includes dismissed and ignored events. |
| **Exploration journal** | Discoveries, events with saved reports and events you manually pinned. A card shows **Pinned to journal** for a manual pin. |
| **Milestones** | Discoveries, player-written milestones and saved galaxy maps from previous syncs. A player-written entry is labelled **Player milestone**. |

### Filter history and open linked records

Use **Category**, **Known system**, **From date** and **Through date** to narrow the active record list. The date range includes both endpoints. Leave a date blank to leave that end of the range open. **Clear filters** returns to the full list. Use **Previous page** and **Next page** when they appear.

An entry can show its date, location, event type and source. **Open system** goes to the current System Explorer for that location. **Event record** opens the event details, and **Open report** appears when a linked event report is available.

### Read a saved galaxy map

In **Milestones**, find **Saved galaxy maps** and choose **View saved map** beneath the date of interest. The expanded map shows the systems, stored positions and connections captured at that sync. Each card shows the total number of systems and connections in its snapshot. If a system had no stored position, the enlarged map reports that omission. Choose **Close map** to return to the gallery.

The Archive starts capturing maps with your first successful import or sync. Repeating a sync with the same game time and map reuses that snapshot. Discovery dates can predate your earliest saved map. A discovery date tells you when Aurora recorded the discovery, while a snapshot tells you what the map looked like when the Archive saved it.

### Add a player milestone

1. Open **Historical Archive → Milestones** and choose **Add milestone** next to **Saved galaxy maps**. Sync first if there are no maps yet.
2. Enter a **Title** of up to 120 characters. Add an optional **Description** of up to 1,200 characters.
3. Use **Saved map** to select the snapshot to attach. The latest snapshot is selected initially. The milestone takes its in-game date from the chosen snapshot.
4. Choose **Save milestone** to add the entry with a map preview and **View saved map** link, or **Cancel** to leave the form.

To remove one of your own entries, choose **Delete milestone** and confirm. The saved map and the discovery records imported from Aurora remain available.

## Search

Open **Search** in the sidebar or press **Ctrl+K** in the app. Type a name, report identifier, phrase or words from a note, then press **Enter** or choose **Search**. Search covers the imported archive for your selected campaign.

### What Search can find

| Results group | What it looks for and where it opens |
| --- | --- |
| **Systems** | Discovered system names. Opens System Explorer. |
| **Planets and other bodies** | Known body names, types and host system names. Opens System Explorer with the matching body selected. |
| **Events** | Event titles, categories, dates, known locations and summaries. Opens the record in Events. |
| **Reports** | Planetary dossiers, event reports, system reports and star reports, including their saved revisions. Searches titles, identifiers, classifications and available report text. Opens the matching revision. |
| **Artwork galleries** | Search by subject or image name to reach the gallery. Planetary results open the body's dossier. |
| **Historical records** | Journal entries, discoveries and player milestones. Opens the matching record or milestone. |
| **Notes** | Saved system, body and event notes. Opens the relevant note editor. |

### Narrow the search and read results

Search ignores letter case and looks for every word you enter. Words can match different parts of one record, so combining a system name with a distinctive report word can help. Exact title matches appear first within their group. The Archive highlights matching text and includes a short excerpt where available.

Each group displays up to 15 results and shows its total. Add a more distinctive name or keyword if you see **Showing … of … matches**. For a search with no results, try a shorter name or a different word. Search covers imported PDF text where the document has a text layer. A scanned page generally needs text recognition before its body text can be searched.

## Notifications

Choose **Notifications** in the sidebar to open the **Notification Centre**. The number beside the sidebar label counts unread **Current** alerts. You can also reach the centre through the **Archive alerts** dashboard widget.

### Read and manage alerts

**Current** shows alerts from the latest successful sync and those created since then. Each successful sync moves earlier alerts to **Archived**, where you can still open them. Use **Newer** and **Older** to move between pages when the archive fills up.

Alerts include completed reports, surveys that need review, and sync, database or generation issues. Each card shows the real-world time when the alert was created.

- Choose the card’s action, such as **Open report**, **Open dossier**, **View sync summary** or **Open settings**, to go straight to the item. Opening an unread alert through its action marks it as read.
- Choose **Mark read** to clear one alert from the unread count while keeping its card. **Mark all read** applies to the selected view.
- Turn on **Unread only** to focus on unread cards. Clear the checkbox to see the read cards again.
- Choose **Dismiss** to move one alert to **Archived**. The underlying report, event or archive entry remains available.
- Choose **Dismiss type** to move matching current alerts to **Archived** and silence future alerts of that type. Use **Muted types** and **Allow again** to resume future alerts.

### Control sync alerts

In **Settings → General**, toggle **Show sync warnings and dossier update alerts in the Notification Centre** to control those two notifications. You can still open **Latest sync summary** after syncing to review that sync’s results.

## Settings

The links at the top of **Settings** jump to the corresponding card. Each card with a Save button saves its own fields. Event suggestions, civilian shipping, reduced motion and the notification preference take effect when you change their checkbox.

### Database and event suggestions

- **Database** changes the path used for future imports. See [Move or replace the database file](#move-or-replace-the-database-file).
- **Events** controls which Aurora event types and Archive categories appear as suggestions in the inbox. Sync to load the available types from your save. The [Historical Archive](#historical-archive) still contains the events you hide from the inbox.
- **Hide events about unassigned personnel** filters pending suggestions using the assignment recorded at the time of the event. See [Dismiss, restore and ignore suggestions](#dismiss-restore-and-ignore-suggestions).

### AI and artwork

For local use, leave **Enable OpenAI generation** unchecked. [Use the Archive without OpenAI](#use-the-archive-without-openai) covers local reports, exported prompts and imported artwork.

1. In Windows, open **Edit environment variables for your account**. Create a user variable named `OPENAI_API_KEY` and put your API key in its value. Set it separately on each PC.
2. Restart the Archive. Open **Settings → AI and artwork** and check that the key is available. Select **Refresh model list** to retrieve your project's list immediately. You can do this before enabling hosted generation.
3. Check **Enable OpenAI generation**. Choose a **Narrative model**, an **Image model** or both from the dropdowns.
4. Select **Save AI settings** to apply the choices. Choose the OpenAI option when you want to send a report request or image prompt.

#### Choose a narrative model

The Archive writes hosted reports and lore through the Responses API. Select a text model that suits your project. For example, if you already use `gpt-6.3-astra`, leave it selected to continue using it. **Latest in series** compares Astra versions with other Astra versions. It does not rank the quality or price of different families. [OpenAI model catalogue](https://developers.openai.com/api/docs/models)

#### Choose an image model

Use the image dropdown for artwork. Flare and Sunburst are separate series. Check the rates shown for your selection before saving it. An image edit with a reference can have different input costs from a new illustration. [OpenAI image generation guide](https://developers.openai.com/api/docs/guides/image-generation)

#### Check model access for your API project

Each time you start the Archive, the first OpenAI text generation checks the available models once. The first OpenAI image generation or edit does its own check. Opening the app, syncing, making local reports, exporting prompts and importing artwork do not trigger these checks. There is no daily timer. Use **Refresh model list** for an extra check at any time.

The lookup asks OpenAI for model IDs. It sends no campaign material and creates no generation charge in the Archive's credit tracker. The actual generation is a separate request. Before a successful lookup the menus offer a built-in shortlist. The Archive keeps saved IDs even when it cannot verify them. A lookup failure leaves your selection in place and allows the generation attempt to proceed.

Check Notifications and Settings for a newer version in your series, a saved model absent from the project list or a known retirement. The Archive never switches models automatically. Project permissions, organisation verification and usage limits can still affect generation. Rates are estimates in US dollars per million tokens from the Archive's pricing table. An unknown rate does not mean free generation.

[List models API](https://developers.openai.com/api/reference/resources/models/methods/list) · [Model retirements](https://developers.openai.com/api/docs/deprecations) · [API pricing](https://developers.openai.com/api/docs/pricing) · [API credit estimate](#api-credit-estimate)

### API credit estimate

You can leave the balance blank if you use the Archive without OpenAI. The estimate is for hosted generation requests made through the Archive.

1. In **Settings → API credits**, choose **View API credit balance** to open OpenAI’s billing overview in your browser.
2. Enter that balance in **Known balance (USD)** and select **Save credit balance**.
3. The sidebar shows the estimate after the Archive records subsequent generation requests. The Settings card shows your saved starting amount, estimated spend, and latest request cost when it can calculate one.

The Archive uses reported API usage and its pricing table. If usage or a price cannot be determined, the Settings card shows that request as unknown and the sidebar identifies the estimate as partial. Small charges can change the more precise Settings figure before the sidebar moves by a cent. Save a fresh balance after a renewal, top-up, or spending outside the Archive.

### Civilisation identity

| Field | What it controls |
| --- | --- |
| **Civilisation name** | The name used in the Archive’s interface and report branding. |
| **Short name** | A shorter form for compact branding. |
| **Species** | The species identity carried through the Archive’s branding. |
| **Motto**, **Organisation**, **Department** | Optional details supplied to report branding and generation where applicable. |
| **Accent colour (hex)** | The campaign accent in the app and supported report designs. Enter a six-digit hex colour such as `#55d6df`. |

Choose **Save identity** after editing these fields. Use **Import emblem** for a PNG, JPEG or WebP image. The image may be up to 8 MiB and 16 million pixels. **Remove emblem** clears the custom image. The identity card lists Aurora’s recorded emblem filename when known.

If Sync detects a different civilisation name, species, colour or emblem in Aurora, look under **Aurora identity changes**. Choose **Approve** to apply a proposed change or **Reject** to retain your Archive choice.

### Report defaults

| Setting | What it controls |
| --- | --- |
| **Report letterhead** | The label carried into future report header branding. |
| **Report ID prefix** | The identifier prefix. Use up to 24 letters, numbers, hyphens or underscores. Leave it blank to turn off numbering. |
| **Number of digits** | The minimum displayed width of the numeric part, from 1 to 12. With `GEA`, four digits and the first number, the identifier is `GEA-0001`. |
| **Next report number** | The next sequence value. You can advance it to leave a gap. |
| **Default classifications** | The starting classification for planetary dossiers and scientific, military, diplomatic, colonial or exploration reports. Set an individual classification in the generation form if needed. |

Choose **Save report settings** after editing. The settings are used when the Archive creates future reports. Saved PDFs carry the branding used when they were generated.

### Appearance and notification preferences

- Under **Appearance**, **Reduce interface motion** uses reduced transitions. **Customise dashboard** opens the same widget controls as the dashboard button.
- Under **General**, **Show sync warnings and dossier update alerts in the Notification Centre** controls those two types of alerts. You can still review the latest sync summary and inspect dossiers directly.

## Backups and moving to another PC

### Create, retain and export backups

Open **Settings → Backups**.

- **Backup now** saves a manual `.gea-backup` file for the current Archive.
- **Back up before sync changes** creates an automatic backup before applying a sync that changes archived records. The default is on.
- **Backups to retain** limits routine saved backups to a number from 1 to 30. The default is five. Choose **Save backup preferences** to apply changes.
- **Show saved backups** lists the backups stored by the Archive. Each row has a date, **Restore** and **Export**. Use **Export** to save a copy to another drive or folder.

An Archive backup carries its own campaign data, reports, artwork, notes, settings and filed Government Records. Keep your Aurora save separately. The API credit estimate has its own local database beside the archive. The backup file restores the campaign archive rather than resetting that ledger.

### Review and restore a backup

1. Select **Restore** on a listed backup, or **Open backup file** to select an exported `.gea-backup`.
2. In **Restore archive backup**, check the filename, campaign, civilisation and in-game date.
3. Select **Restore backup** to replace the active Archive with that snapshot. If an archive already exists, the app creates a safety copy before replacing it. Use **Cancel** to keep browsing the current archive.

### Transfer to another PC

Export a backup from the old PC and install the full package on the new one. Select **Restore an archive backup** on the first-launch setup screen or **Open backup file** in Settings. Open your exported backup and restore it, then point **Settings → Database** at the corresponding Aurora save on the new machine. Configure the OpenAI key separately if you use hosted generation.

For a full manual copy, close the Archive before copying **ArchiveData**. That folder includes the local credits database and stored backups as well as the campaign archive.

## Troubleshooting

### The app starts with an empty archive

Check that you opened the executable from your existing installation. Extracting an update inside that folder can create a second **Galactic Exploration Archive** folder with its own executable. The intended update sits over the existing folder. Check both the portable and Windows fallback **ArchiveData** locations before starting a new import.

### The database will not validate or sync

Check that the selected file is the actual Aurora SQLite database. Wait for Aurora to finish saving, then try **Validate database** or **Sync** again. After moving a save, choose its new path in **Settings → Database**, save it, and sync. If the Archive says the save is older, use a save at or after the last archived in-game date.

### A system, body or event is missing

Save in Aurora and sync. Check the selected civilisation’s discoveries, surveys and event records. Some rows appear only after that civilisation learns them. Try the [Historical Archive](#historical-archive) if an event was dismissed or its category was hidden from Events.

### OpenAI generation is unavailable

Check that **Settings → AI and artwork** sees the Windows environment variable, **Enable OpenAI generation** is on, and the relevant model ID is saved. Reopen the app after setting the key. If OpenAI rejects the request, check the model's endpoint, your project's permissions and its available API balance. You can still use offline writing and import local artwork. [Check model access for your API project](#check-model-access-for-your-api-project)

### A report or image is missing after an update

Confirm you reopened the archive that contains the original report. Review the selected body, event, system or star, and select the intended revision in its report history. Renaming a report changes the archive title and suggested filenames. Previously generated PDFs keep their original printed title. A deleted gallery image remains visible in PDFs that already embedded it.

### Report an issue

Use the latest release and include the app version, the page or button you used, the steps that reproduce the problem, and the visible error text. **ArchiveData/diagnostics.log** can help you identify a failure. If you attach an excerpt, remove any private paths, account details, or campaign data you do not want to share. [GitHub issues](https://github.com/feygan/galactic-exploration-archive/issues)

## Design inspiration

Aurora Electrons inspired the Archive’s layout. It makes Aurora 4X’s detailed game data easy to explore. The Archive focuses on campaign roleplay through in-universe reports, artwork, and a written campaign history. [Aurora Electrons](https://github.com/rubybrowncoat/Aurora-Electrons)
