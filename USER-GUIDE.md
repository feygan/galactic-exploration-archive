# Galactic Exploration Archive

## Install and launch

For a new installation, download the full Windows x64 ZIP from [latest release](https://github.com/feygan/galactic-exploration-archive/releases/latest). Extract it and open **Galactic Exploration Archive.exe** from the extracted **Galactic Exploration Archive** folder. The ZIP includes the Electron and Python runtimes and the report viewer. Keep the extracted files beside the executable. You can place the folder inside your Aurora installation.

The application uses **ArchiveData** beside the executable when that folder is writable. New installations in a protected directory use **%LOCALAPPDATA%\GalacticExplorationArchive\ArchiveData**. Keep your existing ArchiveData folder when updating. To make a manual backup, close the application and copy ArchiveData to another location.

### Update an existing installation

Download the update ZIP from the release you want to install. Updates are cumulative from v1.0.0. Close the archive and extract the ZIP into the folder **containing** your existing Galactic Exploration Archive folder. Allow Windows to replace the application files. Keep your **ArchiveData** folder.

### Archive data and configuration

| Location | What it contains |
| --- | --- |
| `resources/app` | Application code, bundled report libraries and the viewer |
| `resources/python` | Embedded Python runtime supplied by the full Windows package |
| `ArchiveData/archive.sqlite3` | Imported campaign data, configuration, notes, markers, report and artwork files, and history |
| `ArchiveData/api-credits.sqlite3` | Saved API credit balance and locally tracked usage for the estimate |
| `ArchiveData/backups` | Manual, automatic and pre-restore `.gea-backup` files |
| `ArchiveData/dossier-files` | Regenerated preview and export copies |
| `ArchiveData/diagnostics.log` | Recent archive worker errors |

The archive remembers the source database path in **Settings → Database**. Use the backups screen to move an archive to another PC. After restore, update the Aurora database path if the save lives somewhere different. The same campaign and civilisation must be present in that save before syncing.

## Set up your archive

1. Choose your Aurora save database, typically **AuroraDB.db**.
2. Validate the file and review the campaign and player civilisation detected in the save.
3. Review the imported civilisation identity and add any optional branding.
4. Start the initial import to open the Exploration Dashboard.

## Update the archive

Save your progress in Aurora, then choose **Sync** in the archive. The dashboard reflects the last successful import. It opens from saved archive data at startup. If Aurora is busy saving, let it finish and retry. Use **Settings** to select a relocated database for the same campaign and civilisation.

The archive reads the Aurora database in read-only mode. An unsuccessful import leaves the last successful archive data and sync summary available.

## Use the dashboard

The dashboard shows discovered systems, known planets and moons, survey progress, recent discoveries, and supported campaign events. Use the dashboard customisation controls to show or hide widgets, change their order, or restore the default layout. Your changes are remembered.

## Explore the galaxy

Open **Galaxy Map** and search for a discovered system or a known planet or moon. Select a system to see its information or open the **System Explorer**. Pan the map by dragging its background, and use the zoom controls or mouse wheel. Select **Move systems**, then drag a system or nudge it with the arrow keys. The archive saves the position. Select **Reset layout** to restore automatic placement.

The map layers show colonies, geological survey progress, known mineral resources, strategic markers, and annotations. You can turn them on or off independently. Select a system to add a marker or an annotation. The archive keeps those edits across manual syncs.

## Plan a route

Choose a departure system and a destination in the route planner. Select specific known objects or jump points if you want those in-system legs included. With an endpoint left blank, the total omits travel within that endpoint's system. The route result explains which legs it could measure.

The planner uses kilometres of in-system transit between the actual jump points in the save. It minimises physical distance over explored connections. If missing coordinates could change the answer, the result identifies that limitation. The route highlight follows the selected jump connections and the result gives the jump count separately.

## Explore a system

Open **System Explorer** from the sidebar or from a system on the map. Click a star in the diagram or on the star selector to open its measurements and relationships in the details panel. Click a planet or moon to show its characteristics and geological survey status. The orbital diagram is schematic. Charted-only jump points appear locally and explored connections can open the destination system. Mineral deposits appear when the player's civilisation has surveyed the body. Use the separate note editors to record information about the system or a selected body.

The bundled graphics show the recorded stellar and body types. Each body type has four illustrations, with a consistent choice for each world. Surface colours and textures are representative illustrations.

## Planetary dossiers and artwork

Select a body in System Explorer and choose **Open dossier**. Generate an initial survey using the offline template or import a PDF or JSON export from Surveyor. Review the body and host star before confirming the link for an older file. Reports and images remain attached to the selected body.

Use a report's controls to view, zoom, navigate pages, print or export the PDF, or open it in your Windows PDF viewer. The data export preserves the structured survey record. A follow-up survey uses the available earlier survey baseline and records environmental changes. Review the specific changes flagged after Sync before choosing to update a dossier. Earlier files remain available.

Use the artwork controls to import your own image or prepare an editable prompt from known data. Choose the style and review the prompt before using a hosted provider. You can attach saved artwork to a newly generated survey.

Optional hosted text and image generation uses the explicit model IDs entered in **Settings → AI and artwork**. Set the Windows environment variable `OPENAI_API_KEY`, restart the archive, and enable OpenAI there. The archive sends the approved report facts or the prompt only when you choose the hosted action. Offline generation needs no credentials.

In **Settings → API credits**, use **View API credit balance** to open OpenAI’s Billing Overview. Enter the displayed US dollar balance and choose **Save credit balance**. The sidebar shows an estimate based on the Archive’s subsequent OpenAI requests. Settings shows the latest priced use and flags requests whose cost could not be determined. Save a fresh balance after a credit renewal, top-up or spending elsewhere.

## System and star reports

In **System Explorer**, choose **System report** to write about the whole system. To focus on one star, select it in the orbital view and choose **Open star report** in its details panel. An individual report uses that star as its subject and can describe its known companions and orbits in context.

Choose **Expedition chronicle** for a bridge-side perspective, **Traveller's gazetteer** for a visiting reader, or **Deep-space feature** for a more reflective account. Offline writing works without API access. Your configured OpenAI narrative model can write a longer, more individual account from the approved save data. Each report opens with the prose and keeps its fictional scene and recorded facts labelled.

System and star reports can include artwork saved for the selected system or star. Choose **Star artwork** in the details panel or star report. Use **Generate image** with your configured OpenAI image model or **Import image** for your own file. Choose **Use in star report** on the artwork to preselect it for a new report PDF.

Use the report viewer to export its PDF or JSON, browse revisions, or delete a selected version. Find saved reports by name or text in **Search**.

## Events and reports

Open **Events** to review suggestions from the last and earlier syncs. Choose an event to see its in-game date, source, and available system information. Use **Generate report** to create an offline report or use your configured OpenAI narrative model. Generated reports are available on the event and in the exploration journal.

**Dismiss** clears one suggestion. **Ignore event type** suppresses suggestions in that category. You can re-enable it under **Settings → Event suggestions**. Dismissed and ignored events remain in the Historical Archive.

Production, Retirement, Commander Health, Minerals Exhausted, and Ship Construction come from your civilisation’s retained Aurora event log. **Newly observed colonies** and **Colony population arrivals** come from a comparison of your civilisation’s colony records between syncs. A site can appear with zero population. If a new site and its residents first appear in the same sync, the archive shows the site first and the population arrival second. When Aurora provides facility counts, the archive uses them to suggest the role of the settlement or outpost. These entries carry the observation date. The first Phase 6 sync establishes a baseline for sites already present.

The report opens with the date, location, verified participants and source. **Evidence for reports** shows context the archive found while syncing. Terrain events can use the transition in the log, the body record, and dated survey and facility data. For a discovery, the archive checks ship, fleet and command records. A ship or commander found in related records appears with its date and evidence, and only an unambiguous match earns discovery credit.

Both writing methods can add a **Dramatised reconstruction**. The offline method uses locally written scenes. OpenAI can write a longer scene with invented dialogue, crew, and plausible details. Treat the labelled scene as campaign fiction. Verified facts and dated context are available in the PDF and its JSON export.

Use the viewer to zoom, navigate, print, or export PDF and JSON. Generate a new version when you want to pull in evidence from a later sync. Select a version in the report history and choose **Rename report** to set its archive title and suggested export filename, or confirm **Delete report** to remove that version. The original PDF text and JSON contents are part of the saved revision.

In an artwork gallery, select an image to rename it or confirm its deletion. This works for body, event, system and star artwork. Deleting a gallery image leaves artwork already embedded in a saved PDF available in that report.

## Historical Archive

Open **Historical Archive** for the timeline, exploration journal, and galaxy milestones. Use the timeline filters to narrow records by date, category, or known star system. The exploration journal includes dated discoveries, events you pin, and event reports.

Use **Milestones** to view a previously saved galaxy map and add a named milestone for the latest sync. Historical discovery dates come from Aurora. Map geometry comes from dated snapshots recorded since Phase 5, and user-written milestones have their own provenance. Aurora retains a limited event log, so older discoveries can have verified dates even when their original log entries are unavailable.

## Search, notes and artwork

Open **Search** or press **Ctrl+K**. Search known systems and bodies, events, history, notes, report metadata, and available report text. Selecting a result opens its record or report revision. Scanned reports need a selectable text layer to match queries about their contents.

Edit or delete notes in System Explorer and the Event Inbox. The Galaxy Map can show custom markers, labels, and notes on known systems. System notes also appear on the map when they are part of a map annotation.

Select **Artwork** in a system or event to import your own image or prepare a data-based prompt. You can edit the prompt, choose a style and generate with your configured image model. Generating another image requires confirmation and retains earlier images. An event report can include artwork already attached to that event. Planetary artwork remains in the dossier viewer.

## Identity and reports

Use **Settings → Civilisation identity** to edit branding, import an emblem, and review identity changes proposed from Aurora. Use **Settings → Reports** to set the letterhead, report numbering, and default classifications. The generation form can override the classification for an individual report. Published files keep the settings used when they were created.

## Notifications and backups

The **Notification Centre** shows application alerts including completed reports, dossiers with newer source data, and sync issues. Use the unread filter, mark alerts as read, or dismiss them. **Customise dashboard** lets you reorder or hide widgets, including the new Archive alerts widget.

Under **Settings → Backups**, create a manual `.gea-backup` or set automatic backups and retention. Export a saved backup or open an existing backup file to inspect its campaign and date before restoring it. Restoring an existing archive makes a safety copy first. Backups contain Archive data only. The setup window can also restore an existing backup.

## Design inspiration

Aurora Electrons inspired the Archive’s layout. It makes Aurora 4X’s detailed game data easy to explore. The Archive focuses on campaign roleplay through in-universe reports, artwork, and a written campaign history. [Aurora Electrons](https://github.com/rubybrowncoat/Aurora-Electrons)
