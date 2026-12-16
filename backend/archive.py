"""Persist the archive and enforce its explicit import and update boundaries."""

from contextlib import closing, contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sqlite3

import academy_reports
import academy_service
import api_models
import artwork
import backup
import branding
import colony_data
import colony_reports
import commander_data
import commander_origins
import commander_reports
import dossier
import fleet_reports
import governor_service
import group_overviews
import history
import history_assets
import historical_registry
import naval
import notes
import notifications
import report_authoring
import science_history
import search
import sector_data
import sector_governor
import sector_reports
import ship_class_artwork
import ship_class_reports
import ship_classes
import ship_data
import ship_reports
import stellar_reports
import subject_authoring
import terraforming
import xenology
from exploration import galaxy, map_settings, needs_sync, system_detail, update_map_settings
from source import ArchiveError, open_snapshot


WIDGET_IDS = ("exploration", "survey", "discoveries", "events", "suggestions", "reports", "notifications")
NAVIGATION_IDS = ("dashboard", "map", "system", "sectors", "colonies", "terraforming",
                  "archaeology", "xenotechnology", "xenology", "naval", "ship-class",
                  "commanders", "government-records", "events", "history", "search", "notifications", "settings")
NAVIGATION_GROUPS = {"cartography": "Cartography", "government": "Government", "science": "Science"}
EMPTY_STATE = {
    "configured": False, "settings": None, "identity": None, "dashboard": None, "syncSummary": None,
    "eventCategories": history.categories(None), "unreadNotifications": 0,
}
ARCHIVE_SCHEMA_VERSION = 1
ARCHIVE_APPLICATION_ID = 0x47454131
REPORT_EVIDENCE_VERSION = 2
AUTHORED_REPORT_SCOPES = {
    "survey": ("bodyId",), "event": ("eventId",), "stellar": ("systemId", "starId"),
    "fleet": ("fleetId",), "ship": ("shipId",), "ship-class": ("classId",),
    "colony": ("colonyId",), "commander": ("commanderId",), "academy": ("academyId",),
    "sector": ("sectorId",),
}


def authoring_kind(request):
    kind = request.get("reportKind")
    if not isinstance(kind, str) or kind not in AUTHORED_REPORT_SCOPES:
        raise ArchiveError("input_invalid", "Choose a report type and its archive record.")
    return kind


def purge_asset_previews(root, files):
    directory = root / "dossier-files"
    try:
        if directory.resolve() != directory:
            return
    except (OSError, RuntimeError):
        return
    for row in files:
        file_id, suffix = row["id"], row["suffix"]
        if not re.fullmatch(r"[0-9a-f]{32}", file_id) or suffix not in (".pdf", ".json", ".jpg", ".png", ".webp"):
            continue
        try:
            (directory / (file_id + suffix)).unlink(missing_ok=True)
        except OSError:
            # Windows may have the preview open. The archive no longer grants access to it.
            continue


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def validate_widgets(value):
    if not isinstance(value, list) or len(value) not in (len(WIDGET_IDS), len(WIDGET_IDS) - 1):
        raise ArchiveError("input_invalid", "Provide an order and visibility setting for each dashboard widget.")
    known = set(WIDGET_IDS)
    ordered = []
    for widget in value:
        if not isinstance(widget, dict) or type(widget.get("visible")) is not bool:
            raise ArchiveError("input_invalid", "Every dashboard widget needs a visibility setting.")
        widget_id = widget.get("id")
        if not isinstance(widget_id, str) or widget_id not in known:
            raise ArchiveError("input_invalid", "A dashboard widget identifier is unknown or duplicated.")
        ordered.append({"id": widget_id, "visible": widget["visible"]})
        known.remove(widget_id)
    if known == {"notifications"}:
        ordered.append({"id": "notifications", "visible": True})
    elif known:
        raise ArchiveError("input_invalid", "Provide an order and visibility setting for each dashboard widget.")
    return ordered


def validate_navigation_order(order):
    if (not isinstance(order, list) or len(order) != len(NAVIGATION_IDS)
            or any(not isinstance(item, str) for item in order) or set(order) != set(NAVIGATION_IDS)):
        raise ArchiveError("input_invalid", "Include each sidebar section once when saving its order.")
    return order


def validate_navigation_layout(layout):
    if not isinstance(layout, list):
        raise ArchiveError("input_invalid", "Provide the sidebar layout as a list of pages and sections.")
    sections = set()
    clean = []
    pages = []
    for entry in layout:
        if isinstance(entry, str):
            pages.append(entry)
            clean.append(entry)
            continue
        section_id = entry.get("id") if isinstance(entry, dict) else None
        if (not isinstance(section_id, str)
                or (section_id not in NAVIGATION_GROUPS and not re.fullmatch(r"section-[1-9][0-9]*", section_id))
                or section_id in sections
                or not isinstance(entry.get("pages"), list) or type(entry.get("collapsed")) is not bool):
            raise ArchiveError("input_invalid", "Each sidebar section needs a unique identifier, a list of pages and an expand setting.")
        name = NAVIGATION_GROUPS.get(section_id, entry.get("name"))
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 64:
            raise ArchiveError("input_invalid", "Enter a sidebar section name between 1 and 64 characters.")
        sections.add(section_id)
        pages.extend(entry["pages"])
        clean.append({"id": section_id, "name": name.strip(), "pages": entry["pages"], "collapsed": entry["collapsed"]})
    return clean, validate_navigation_order(pages)


def prefer_bool_setting(settings, request, key, field):
    if key not in request:
        return
    update = request[key]
    if not isinstance(update, dict) or type(update.get(field)) is not bool:
        raise ArchiveError("input_invalid", f"The {field} setting needs a true or false value.")
    settings[key] = settings.get(key, {}) | {field: update[field]}


def link_pairs(routes):
    pairs = {}
    for route in routes.values():
        source, destination = route["fromJumpPointId"], route["toJumpPointId"]
        key = (min(source, destination), max(source, destination))
        pairs.setdefault(key, route)
    return pairs


def brief_system(system):
    return {key: system[key] for key in ("systemId", "name", "gameDate")}


def discovery_sort(system):
    return (system["gameDate"] or "", system["systemId"])


def brief_event(event):
    return {key: event[key] for key in ("id", "kind", "title", "gameDate", "systemId", "typeId") if key in event}


def comparisons(previous, current, new_events, synced_at):
    old_data = previous or {}
    earlier_systems = old_data.get("systems", {})
    new_systems = sorted(
        [brief_system(system) for key, system in current["systems"].items() if key not in earlier_systems],
        key=discovery_sort,
        reverse=True,
    )
    earlier_pairs = link_pairs(old_data.get("jumps", {}))
    current_pairs = link_pairs(current["jumps"])
    new_links = [
        {key: link[key] for key in ("fromSystemId", "toSystemId", "fromName", "toName")}
        for pair, link in current_pairs.items() if pair not in earlier_pairs
    ]
    survey_counts = {}
    earlier_bodies = old_data.get("bodies", {})
    if current["coverage"]["bodySurveys"]:
        for key, record in current["bodies"].items():
            if not record["surveyed"] or earlier_bodies.get(key, {}).get("surveyed"):
                continue
            system_id = record["systemId"]
            survey_counts[system_id] = survey_counts.get(system_id, 0) + 1
    survey_changes = [
        {"systemId": system_id, "name": current["systems"][str(system_id)]["name"], "newSurveyCount": count}
        for system_id, count in sorted(survey_counts.items())
    ]
    old_colonies = old_data.get("colonies", {})
    colony_changes = []
    if current["coverage"]["colonies"]:
        for key, colony in current["colonies"].items():
            earlier = old_colonies.get(key)
            if earlier and all(colony.get(field) == value for field, value in earlier.items()):
                continue
            colony_changes.append({
                "name": colony["name"], "systemId": colony["systemId"],
                "kind": "updated" if earlier else "newly-observed",
            })
        for key, colony in old_colonies.items():
            if key not in current["colonies"] and str(colony["systemId"]) in current["systems"]:
                colony_changes.append({"name": colony["name"], "systemId": colony["systemId"], "kind": "no-longer-active"})
    earlier_identity = old_data.get("identity", current["identity"])
    identity_changes = [
        {"field": key, "previous": earlier_identity.get(key), "current": value}
        for key, value in current["identity"].items() if value and earlier_identity.get(key) != value
    ]
    return {
        "syncedAt": synced_at,
        "gameDate": current["gameDate"],
        "initialImport": previous is None,
        "newSystems": new_systems,
        "newJumpConnections": new_links,
        "surveyChanges": survey_changes,
        "colonyChanges": colony_changes,
        "identityChanges": identity_changes,
        "newEvents": [brief_event(event) for event in new_events],
        "reportsNeedingAttention": [],
        "newMilestones": [
            {"kind": "discovery", "title": system["name"], "gameDate": system["gameDate"]}
            for system in new_systems
        ],
        "warnings": current["warnings"],
    }


def keep_verified_data(previous, current):
    """Keep established field evidence if an optional part of the new save is absent."""
    if not previous:
        return
    if not current["coverage"]["bodySurveys"] or not current["coverage"]["minerals"]:
        for key, body in current["bodies"].items():
            old = previous["bodies"].get(key)
            if not old or body["systemId"] != old["systemId"]:
                continue
            if not current["coverage"]["bodySurveys"]:
                body["surveyed"] = old["surveyed"]
            if body["surveyed"] and not current["coverage"]["minerals"]:
                body["minerals"] = old["minerals"]
    if not current["coverage"]["jumps"]:
        current["jumpPoints"] = {
            key: value for key, value in previous["jumpPoints"].items()
            if str(value["systemId"]) in current["systems"]
        }
        current["jumps"] = {
            key: value for key, value in previous["jumps"].items()
            if str(value["fromSystemId"]) in current["systems"] and str(value["toSystemId"]) in current["systems"]
        }
    if not current["coverage"]["colonies"]:
        current["colonies"] = {
            key: value for key, value in previous["colonies"].items()
            if str(value["systemId"]) in current["systems"]
        }


class Archive:
    def __init__(self, data_dir):
        self.file = Path(data_dir).resolve() / "archive.sqlite3"

    @contextmanager
    def connect(self, write=False):
        try:
            if write:
                self.file.parent.mkdir(parents=True, exist_ok=True)
                conn = sqlite3.connect(self.file, timeout=5)
            else:
                conn = sqlite3.connect(self.file.as_uri() + "?mode=ro", uri=True, timeout=5)
        except (OSError, sqlite3.Error) as exc:
            raise ArchiveError("archive_unavailable", "The application archive cannot be opened.") from exc
        with closing(conn):
            conn.row_factory = sqlite3.Row
            version = conn.execute("PRAGMA user_version").fetchone()[0]
            kind = conn.execute("PRAGMA application_id").fetchone()[0]
            empty = version == 0 and kind == 0 and conn.execute("SELECT 1 FROM sqlite_schema LIMIT 1").fetchone() is None
            if not empty and (version != ARCHIVE_SCHEMA_VERSION or kind != ARCHIVE_APPLICATION_ID):
                raise ArchiveError("archive_incompatible", "This archive was created by a different version of the application.")
            if write:
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    if empty:
                        conn.execute("""CREATE TABLE IF NOT EXISTS archive_record (
                            singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                            revision INTEGER NOT NULL,
                            document TEXT NOT NULL
                        )""")
                        conn.execute("""CREATE TABLE IF NOT EXISTS historical_events (
                            event_id TEXT PRIMARY KEY,
                            source_time REAL NOT NULL,
                            system_id INTEGER,
                            document TEXT NOT NULL
                        )""")
                        conn.execute(f"PRAGMA user_version = {ARCHIVE_SCHEMA_VERSION}")
                        conn.execute(f"PRAGMA application_id = {ARCHIVE_APPLICATION_ID}")
                    yield conn
            else:
                conn.execute("PRAGMA query_only = ON")
                conn.execute("BEGIN")
                yield None if empty else conn

    @staticmethod
    def read_record(conn):
        if conn is None:
            return None, None
        row = conn.execute("SELECT revision, document FROM archive_record WHERE singleton = 1").fetchone()
        if row is None:
            return None, None
        return row["revision"], json.loads(row["document"])

    def read_previous(self):
        if not self.file.exists():
            return None, None
        with self.connect() as conn:
            return self.read_record(conn)

    @staticmethod
    def require_record(record):
        if record is None:
            raise ArchiveError("setup_required", "Complete the database setup and initial import first.")

    @staticmethod
    def assert_revision(conn, expected):
        actual, _previous = Archive.read_record(conn)
        if expected != actual:
            raise ArchiveError("archive_conflict", "The archive changed during this operation. Try again with the latest settings.")

    @staticmethod
    def save_record(conn, expected, record):
        revision = expected + 1 if expected is not None else 1
        conn.execute(
            """INSERT INTO archive_record (singleton, revision, document) VALUES (1, ?, ?)
               ON CONFLICT (singleton) DO UPDATE SET revision = excluded.revision, document = excluded.document""",
            (revision, encode(record)),
        )

    @staticmethod
    def public_state(conn, record):
        if record is None:
            return EMPTY_STATE.copy()
        campaign = record["campaign"]
        bodies = list(campaign["bodies"].values())
        systems = campaign["systems"]
        suggestion_count, recent_events = history.dashboard(conn, record)
        latest = record["latestSummary"]
        discoveries = sorted(systems.values(), key=discovery_sort, reverse=True)[:8]
        survey_value = sum(body["surveyed"] is True for body in bodies)
        report_reviews = dossier.stale_reports(conn, record)
        return {
            "configured": True,
            "settings": record["settings"] | {
                "dossier": dossier.public_preferences(record["settings"]),
                "modelChoices": api_models.catalogue(),
                "branding": branding.public_settings(record),
                "backups": backup.preferences(record["settings"].get("backups")),
                "events": {"hideUnassignedPersonnel": False} | record["settings"].get("events", {}),
                "naval": {"showCivilianShipping": False} | record["settings"].get("naval", {}),
                "colonies": {"showEmptyColonies": False} | record["settings"].get("colonies", {}),
            },
            "identity": branding.effective_identity(record),
            "identityReview": branding.identity_review(record),
            "eventCategories": history.categories(record),
            "unreadNotifications": notifications.unread_count(conn, latest["syncedAt"]),
            "dashboard": {
                "gameName": campaign["gameName"],
                "gameDate": campaign["gameDate"],
                "discoveredSystems": len(systems),
                "knownPlanets": sum(b["bodyClass"] == 1 for b in bodies),
                "knownMoons": sum(b["bodyClass"] == 2 for b in bodies),
                "surveyedBodies": survey_value if campaign["coverage"]["bodySurveys"] else None,
                "totalBodies": len(bodies),
                "knownJumpConnections": len(link_pairs(campaign["jumps"])) if campaign["coverage"]["jumps"] else None,
                "colonies": len(campaign["colonies"]) if campaign["coverage"]["colonies"] else None,
                "recentDiscoveries": [brief_system(system) for system in discoveries],
                "significantEvents": recent_events,
                "outstandingSuggestions": suggestion_count,
                "reportsNeedingUpdates": len(report_reviews),
                "lastSyncedAt": latest["syncedAt"],
            },
            "syncSummary": latest | {"newEvents": [
                event for event in latest.get("newEvents", [])
                if not history.event_is_ignored(record, event["kind"], event.get("typeId"))
            ]},
        }

    def state(self, _request):
        if not self.file.exists():
            return EMPTY_STATE.copy()
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            return self.public_state(conn, record)

    def galaxy(self, _request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return galaxy(record)

    def system(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        system_id = request.get("systemId")
        detail = system_detail(record, system_id)
        detail["colonyDirectory"] = (colony_data.visible_colonies(record, system_id=system_id)
                                     if colony_data.directory_status(record) == "ready" else None)
        return detail

    def naval(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return naval.organisation(record, request)

    def shipDetail(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return ship_data.ship_detail(record, request)

    def shipClasses(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return ship_classes.directory(record, request)

    def shipClass(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return ship_classes.detail(conn, record, request)

    def setShipClassRemoved(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            result = ship_classes.set_removed(conn, record, request)
            self.save_record(conn, revision, record)
            return result

    def commanders(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return commander_data.commanders(record, request)

    def commander(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return commander_data.commander(record, request)

    def updateCommanderOrigin(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            commander_origins.update_origin(record, request)
            detail = commander_data.commander(record, request)
            self.save_record(conn, revision, record)
            return detail

    def academyProfiles(self, _request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return academy_service.profiles(record)

    def updateAcademy(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            result, changed = academy_service.update(record, request)
            if changed:
                self.save_record(conn, revision, record)
            return result

    def colonies(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return colony_data.colonies(record, request)

    def groupOverview(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return group_overviews.overview(record, request)

    def xenology(self, _request):
        with self.connect() as conn:
            _, record = self.read_record(conn)
            self.require_record(record)
            return xenology.catalogue(conn, record)

    def updateXenology(self, request):
        preview = request.get("action") == "preview"
        with self.connect(write=not preview) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            result = xenology.update(conn, record, request)
            if not preview:
                self.save_record(conn, revision, record)
            return result

    def generateXenoLore(self, request):
        # Avoid holding a database lock while making a hosted request.
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            entry, topic, provider = xenology.prepare_lore(conn, record, request)
        import xeno_creative
        text = xeno_creative.generate_lore(record, entry, topic, provider)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            result = xenology.update(conn, record, request | {"action": "saveLore", "text": text}, provider=provider)
            self.save_record(conn, revision, record)
            return result

    def xenoReports(self, request):
        import xeno_reports
        return xeno_reports.handle(self, "xenoReports", request)

    def saveXenoReport(self, request):
        import xeno_reports
        return xeno_reports.handle(self, "saveXenoReport", request)

    def saveXenoArtwork(self, request):
        import xeno_reports
        return xeno_reports.handle(self, "saveXenoArtwork", request)

    def importXenoReport(self, request):
        import xeno_reports
        return xeno_reports.handle(self, "importXenoReport", request)

    def importXenoArtwork(self, request):
        import xeno_reports
        return xeno_reports.handle(self, "importXenoArtwork", request)

    def deleteXenoReport(self, request):
        import xeno_reports
        return xeno_reports.handle(self, "deleteXenoReport", request)

    def deleteXenoArtwork(self, request):
        import xeno_reports
        return xeno_reports.handle(self, "deleteXenoArtwork", request)

    def xenoFile(self, request):
        import xeno_reports
        return xeno_reports.handle(self, "xenoFile", request)

    def science(self, _request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return self.science_view(conn, record, science_history.science_catalogue(conn, record))

    @staticmethod
    def science_view(conn, record, catalogue):
        campaign = record["campaign"]
        identity = campaign["identity"]
        return catalogue | {
            "gameDate": campaign.get("gameDate"),
            "civilisation": identity.get("raceTitle") or identity.get("raceName"),
            "biospheres": dossier.biosphere_catalogue(conn, record),
        }

    def updateScience(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            catalogue = science_history.update_science(conn, record, request)
            self.refresh_survey_reviews(conn, record)
            self.save_record(conn, revision, record)
            return self.science_view(conn, record, catalogue)

    def sectors(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return sector_data.sectors(record, request)

    def sector(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        result = sector_data.sector(record, request)
        return result | {"sectorAppointment": sector_governor.appointment_for(record, request.get("sectorId"))}

    def sectorGovernorSelection(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return sector_governor.selection(record, request)

    def appointSectorGovernor(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            result = sector_governor.appoint(record, request)
            self.save_record(conn, revision, record)
            return result

    def colony(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        result = colony_data.colony(record, request)
        return result | {"governorAppointment": governor_service.appointment_for(record, request.get("colonyId"))}

    def governorSelection(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return governor_service.selection(record, request)

    def appointGovernor(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            result = governor_service.appoint(record, request)
            self.save_record(conn, revision, record)
            return result

    def terraforming(self, request):
        _, record = self.read_previous()
        self.require_record(record)
        return terraforming.manifest(record, request)

    def calculateTerraforming(self, request):
        _, record = self.read_previous()
        self.require_record(record)
        return terraforming.calculate(record, request)

    def createTerraformingReport(self, request):
        from terraforming_story import REPORT_TYPE, compose, creative_settings

        if request.get("loreEnabled") is not True:
            raise ArchiveError("input_invalid", "Enable lore, reports and artwork to write a terraforming report.")
        provider = request.get("provider", "local")
        if provider not in ("local", "openai"):
            raise ArchiveError("input_invalid", "Choose offline writing or the configured hosted model.")
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            forecast = terraforming.calculate(record, request)
            plan = forecast["plan"]
            if plan.get("status") == "unavailable":
                raise ArchiveError("report_unavailable", "Calculate a terraforming forecast before writing a report.")
            body_id = forecast["bodyId"]
            _campaign, body, system, _star, _data = terraforming.context(record, body_id)
            body = body | {"systemName": system["name"], "speciesName": forecast["speciesName"],
                           "gameDate": forecast["gameDate"]}
            artwork_id = request.get("artworkId")
            picture = artwork.selected_image(conn, record, "terraforming", body_id, artwork_id)
            conn.rollback()
            model = dossier.provider_model(record, "textModel") if provider == "openai" else None
            writing = compose(body, plan, request, model=model)
            presentation = creative_settings(request)
            fields = report_authoring.write_fields(writing) | {
                key: presentation[key]
                for key in ("reportTheme", "reportThemeLabel", "reportStyle", "reportStyleLabel", "voice", "voiceLabel")
            }
            fields |= {"terraformingPlan": plan, "terraformingScenario": forecast["scenario"]}
            if picture is not None:
                fields |= {"artworkId": artwork_id, "artworkScope": "terraforming"}
            selection, report = dossier.prepare_manual_report(
                conn, record, {"bodyId": body_id}, fields=fields, provider=provider, model=model,
                report_type=REPORT_TYPE, picture=picture,
            )
        manifest = self.save_dossier_result(revision, record, selection, report, is_report=True)
        return {key: manifest[key] for key in ("bodyId", "systemId")} | {"savedReportId": report["id"]}

    def setColonyRemoved(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            result = colony_data.set_removed(record, request)
            self.save_record(conn, revision, record)
            return result

    def setColonyType(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            result = colony_data.set_colony_type(record, request)
            self.save_record(conn, revision, record)
            return result

    def suggestColonyType(self, request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return colony_data.suggest_colony_type(record, request)

    def route(self, request):
        from routing import calculate_route

        _revision, record = self.read_previous()
        self.require_record(record)
        campaign = record["campaign"]
        if needs_sync(campaign):
            raise ArchiveError("sync_required", "Press Sync to load the exploration data required for routing.")
        return calculate_route(campaign, request)

    def mapSettings(self, request):
        revision, record = self.read_previous()
        self.require_record(record)
        if not request:
            return map_settings(record)
        updated = update_map_settings(record, request)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            self.save_record(conn, revision, record)
        return updated

    def events(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return history.inbox(conn, record, request)

    def search(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return search.archive_search(conn, record, request)

    def eventNote(self, request):
        write = "text" in request
        with self.connect(write=write) as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            operation = notes.write_event_note if write else notes.read_event_note
            return operation(conn, record, request)

    def notifications(self, request):
        if not self.file.exists():
            return notifications.list_items(None, request)
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            last_sync = record["latestSummary"]["syncedAt"] if record else None
            return notifications.list_items(conn, request, last_sync)

    def notificationAction(self, request):
        with self.connect(write=True) as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return notifications.change(conn, request, record["latestSummary"]["syncedAt"])

    def refreshModels(self, _request):
        from ai_provider import AIProviderError, list_models

        try:
            return api_models.catalogue(list_models())
        except AIProviderError as exc:
            raise ArchiveError(exc.code, str(exc)) from None

    def record_model_notices(self, notices):
        if not notices or not self.file.exists():
            return
        with self.connect(write=True) as conn:
            for title, message, severity in notices:
                notifications.add(conn, "model-update", title, message, key=title + message,
                                  severity=severity, action={"kind": "settings", "focus": "ai",
                                                             "label": "Review AI models"})

    def record_failure(self, operation, message):
        if not self.file.exists():
            return
        with self.connect(write=True) as conn:
            _revision, record = self.read_record(conn)
            if record is not None:
                notifications.failure(conn, operation, message)

    def eventAction(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            history.event_action(conn, record, request.get("eventId"), request.get("action"))
            self.save_record(conn, revision, record)
            return history.inbox(conn, record, request)

    def dismissEvents(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            result = history.dismiss_events(conn, record, request)
            if result["dismissedCount"]:
                self.save_record(conn, revision, record)
            return result

    def eventPreferences(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            history.set_preference(conn, record, request.get("kind"), request.get("ignored"))
            self.save_record(conn, revision, record)
            if request.get("categoriesOnly") is True:
                return {"categories": history.categories(record)}
            return history.inbox(conn, record, {})

    def history(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return history.archive_history(conn, record, request)

    def historicalArchive(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return historical_registry.read(conn, record, request)

    def keepHistoricalRecord(self, request):
        with self.connect(write=True) as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return historical_registry.file_record(conn, record, request)

    def historicalArchiveFile(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return historical_registry.file(conn, record, self.file.parent, request)

    def removeHistoricalRecord(self, request):
        with self.connect(write=True) as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            removed = historical_registry.remove(conn, record, request)
        purge_asset_previews(self.file.parent, removed)
        return {"removed": True, "removedFileIds": [item["id"] for item in removed]}

    def historyMap(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return history.historical_map(conn, request.get("snapshotId"))

    def deleteMilestone(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            result = history.delete_milestone(conn, record, request)
            self.save_record(conn, revision, record)
            return result

    def createMilestone(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            history.create_milestone(conn, record, request)
            self.save_record(conn, revision, record)
            if request.get("returnHistory") is False:
                return {"created": True}
            return history.archive_history(conn, record, {})

    def eventReport(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return history_assets.manifest(conn, record, request.get("eventId"))

    def generateEventReport(self, request):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            event_id, document, files = history_assets.prepare(conn, record, request)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            history_assets.save(conn, event_id, document, files)
            self.save_record(conn, revision, record)
            manifest = history_assets.manifest(conn, record, event_id)
            notifications.add(conn, "report-complete", "Event report ready", manifest["event"]["title"],
                key=manifest["latestReportId"], action={"kind": "event-report", "eventId": event_id,
                "reportId": manifest["latestReportId"], "label": "Open report"})
            return manifest

    def eventReportFile(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return history_assets.file(conn, record, self.file.parent, request)

    def stellarReport(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return stellar_reports.manifest(conn, record, request)

    def generateStellarReport(self, request):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            scope, document, files = stellar_reports.prepare(conn, record, request)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            report_id = stellar_reports.save(conn, scope, document, files)
            self.save_record(conn, revision, record)
            notifications.add(conn, "report-complete", "Star report ready" if request.get("starId") is not None else "System report ready",
                              document["title"], key=report_id, action={"kind": "stellar-report", "systemId": request["systemId"],
                              "starId": request.get("starId"), "reportId": report_id, "label": "Open report"})
            return stellar_reports.manifest(conn, record, request)

    def stellarReportFile(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return stellar_reports.file(conn, record, self.file.parent, request)

    def fleetReport(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return fleet_reports.manifest(conn, record, request)

    def generateFleetReport(self, request):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            scope, document, files = fleet_reports.prepare(conn, record, request)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            report_id = fleet_reports.save(conn, scope, document, files)
            self.save_record(conn, revision, record)
            notifications.add(conn, "report-complete", "Fleet report ready", document["title"], key=report_id,
                              action={"kind": "fleet-report", "fleetId": request["fleetId"],
                                      "reportId": report_id, "label": "Open report"})
            return fleet_reports.manifest(conn, record, request)

    def fleetReportFile(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return fleet_reports.file(conn, record, self.file.parent, request)

    def deleteFleetReport(self, request):
        return self.delete_report_version(request, fleet_reports.delete)

    def renameFleetReport(self, request):
        return self.rename_report_version(request, fleet_reports.rename)

    def shipReport(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return ship_reports.manifest(conn, record, request)

    def generateShipReport(self, request):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            scope, document, files = ship_reports.prepare(conn, record, request)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            report_id = ship_reports.save(conn, scope, document, files)
            self.save_record(conn, revision, record)
            notifications.add(conn, "report-complete", "Ship report ready", document["title"], key=report_id,
                              action={"kind": "ship-report", "shipId": request["shipId"],
                                      "reportId": report_id, "label": "Open report"})
            return ship_reports.manifest(conn, record, request)

    def shipReportFile(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return ship_reports.file(conn, record, self.file.parent, request)

    def deleteShipReport(self, request):
        return self.delete_report_version(request, ship_reports.delete)

    def renameShipReport(self, request):
        return self.rename_report_version(request, ship_reports.rename)

    def colonyReport(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return colony_reports.manifest(conn, record, request)

    def generateColonyReport(self, request):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            scope, document, files = colony_reports.prepare(conn, record, request)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            report_id = colony_reports.save(conn, scope, document, files)
            self.save_record(conn, revision, record)
            notifications.add(conn, "report-complete", "Colony report ready", document["title"], key=report_id,
                              action={"kind": "colony-report", "colonyId": request["colonyId"],
                                      "reportId": report_id, "label": "Open report"})
            return colony_reports.manifest(conn, record, request)

    def colonyReportFile(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return colony_reports.file(conn, record, self.file.parent, request)

    def deleteColonyReport(self, request):
        return self.delete_report_version(request, colony_reports.delete)

    def renameColonyReport(self, request):
        return self.rename_report_version(request, colony_reports.rename)

    def shipClassReport(self, request):
        return self.read_subject_report(request, ship_class_reports)

    def generateShipClassReport(self, request):
        return self.generate_subject_report(request, ship_class_reports, "classId", "ship-class-report", "Ship class report ready")

    def shipClassReportFile(self, request):
        return self.subject_report_file(request, ship_class_reports)

    def deleteShipClassReport(self, request):
        return self.delete_report_version(request, ship_class_reports.delete)

    def renameShipClassReport(self, request):
        return self.rename_report_version(request, ship_class_reports.rename)

    def commanderReport(self, request):
        return self.read_subject_report(request, commander_reports)

    def generateCommanderReport(self, request):
        return self.generate_subject_report(request, commander_reports, "commanderId", "commander-report", "Commander report ready")

    def commanderReportFile(self, request):
        return self.subject_report_file(request, commander_reports)

    def deleteCommanderReport(self, request):
        return self.delete_report_version(request, commander_reports.delete)

    def renameCommanderReport(self, request):
        return self.rename_report_version(request, commander_reports.rename)

    def academyReport(self, request):
        return self.read_subject_report(request, academy_reports)

    def generateAcademyReport(self, request):
        return self.generate_subject_report(request, academy_reports, "academyId", "academy-report", "Academy dossier ready")

    def academyReportFile(self, request):
        return self.subject_report_file(request, academy_reports)

    def deleteAcademyReport(self, request):
        return self.delete_report_version(request, academy_reports.delete)

    def renameAcademyReport(self, request):
        return self.rename_report_version(request, academy_reports.rename)

    def sectorReport(self, request):
        return self.read_subject_report(request, sector_reports)

    def generateSectorReport(self, request):
        return self.generate_subject_report(request, sector_reports, "sectorId", "sector-report", "Sector report ready")

    def sectorReportFile(self, request):
        return self.subject_report_file(request, sector_reports)

    def deleteSectorReport(self, request):
        return self.delete_report_version(request, sector_reports.delete)

    def renameSectorReport(self, request):
        return self.rename_report_version(request, sector_reports.rename)

    def read_subject_report(self, request, module):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return module.manifest(conn, record, request)

    def generate_subject_report(self, request, module, id_field, kind, title):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            scope, document, files = module.prepare(conn, record, request)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            report_id = module.save(conn, scope, document, files)
            self.save_record(conn, revision, record)
            notifications.add(conn, "report-complete", title, document["title"], key=report_id,
                              action={"kind": kind, id_field: request[id_field],
                                      "reportId": report_id, "label": "Open report"})
            return module.manifest(conn, record, request)

    def subject_report_file(self, request, module):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return module.file(conn, record, self.file.parent, request)

    def deleteStellarReport(self, request):
        return self.delete_report_version(request, stellar_reports.delete)

    def deleteEventReport(self, request):
        return self.delete_report_version(request, history_assets.delete)

    def deleteDossier(self, request):
        return self.delete_report_version(request, dossier.delete_report, survey=True)

    @staticmethod
    def refresh_survey_reviews(conn, record):
        reviews = dossier.stale_reports(conn, record)
        record["latestSummary"]["reportsNeedingAttention"] = reviews
        notifications.resolve_stale(conn, reviews)

    def deleteSurveyOutcome(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            manifest = dossier.delete_survey_outcome(conn, record, request)
            self.refresh_survey_reviews(conn, record)
            self.save_record(conn, revision, record)
            return manifest

    def renameStellarReport(self, request):
        return self.rename_report_version(request, stellar_reports.rename)

    def renameEventReport(self, request):
        return self.rename_report_version(request, history_assets.rename)

    def renameDossier(self, request):
        return self.rename_report_version(request, dossier.rename_report, survey=True)

    def rename_report_version(self, request, rename, *, survey=False):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            manifest = rename(conn, record, request)
            report_id = request["reportId"]
            title = next(item["title"] for item in manifest["reports"] if item["id"] == report_id)
            notifications.rename_report(conn, report_id, title)
            if survey:
                for review in record["latestSummary"].get("reportsNeedingAttention", []):
                    if review.get("reportId") == report_id:
                        review["title"] = title
                        self.save_record(conn, revision, record)
                        break
            return manifest

    def delete_report_version(self, request, remove, *, survey=False):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            manifest, removed_files = remove(conn, record, request)
            report_id = request["reportId"]
            notifications.dismiss_report(conn, report_id)
            if survey:
                self.refresh_survey_reviews(conn, record)
            self.save_record(conn, revision, record)
        purge_asset_previews(self.file.parent, removed_files)
        return manifest | {"removedFileIds": [row["id"] for row in removed_files]}

    def dossier(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return dossier.read_dossier(conn, record, request.get("bodyId"))

    def dossierPrompt(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return dossier.dossier_prompt(conn, record, request)

    def dossierFile(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            _campaign, _body, _star, _system, selection, _ready = dossier.context(record, request.get("bodyId"))
            asset = dossier.file_row(conn, selection, request.get("fileId"))
            public = dossier.asset_manifest(asset)
            return public | {"path": str(dossier.export_path(asset, self.file.parent))}

    def generateDossier(self, request):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            selection, report = dossier.generated_report(conn, record, request)
        return self.save_dossier_result(revision, record, selection, report, is_report=True)

    def importDossier(self, request):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            selection, report = dossier.imported_report(conn, record, request)
        return self.save_dossier_result(revision, record, selection, report, is_report=True)

    def reportEditor(self, request):
        kind = authoring_kind(request)
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            if kind == "survey":
                return dossier.report_editor(conn, record, request)
            if kind == "event":
                return history_assets.editor_draft(conn, record, request)
            return subject_authoring.draft(conn, record, request)

    def saveManualReport(self, request):
        kind = authoring_kind(request)
        return self.save_authored_report(kind, request, report_authoring.write_fields(request))

    def importManualReport(self, request):
        kind = authoring_kind(request)
        imported = report_authoring.import_file(request.get("filePath"))
        return self.save_authored_report(kind, request | {"sourceReportId": None}, imported.fields, imported)

    def save_authored_report(self, kind, request, fields, imported=None):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            if kind == "survey":
                scope, result = dossier.prepare_manual_report(conn, record, request, fields=fields, imported=imported)
            elif kind == "event":
                module = history_assets
                scope, document, files = module.prepare_authored(conn, record, request, fields=fields, imported=imported)
            else:
                module, scope, document, files = subject_authoring.prepare(conn, record, request, fields=fields, imported=imported)
        if kind == "survey":
            manifest = self.save_dossier_result(revision, record, scope, result, is_report=True)
            return manifest | {"savedReportId": result["id"]}
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            report_id = module.save(conn, scope, document, files)
            self.save_record(conn, revision, record)
            notifications.add(
                conn, "report-complete", "Report imported" if imported else "Report saved", document["title"],
                key=report_id, action={
                    "kind": kind + "-report", "reportId": report_id, "label": "Open report",
                    **{key: request.get(key) for key in AUTHORED_REPORT_SCOPES[kind]},
                },
            )
            manifest = module.manifest(conn, record, scope if kind == "event" else request)
            return manifest | {"savedReportId": report_id}

    def importArtwork(self, request):
        revision, record = self.read_previous()
        self.require_record(record)
        selection, asset = dossier.import_artwork(record, request)
        return self.save_dossier_result(revision, record, selection, asset, is_report=False)

    def generateArtwork(self, request):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            selection, asset = dossier.generate_artwork(conn, record, request)
        return self.save_dossier_result(revision, record, selection, asset, is_report=False)

    def renameArtwork(self, request):
        return self.rename_artwork(request, dossier.rename_artwork)

    def deleteArtwork(self, request):
        return self.remove_artwork(request, dossier.delete_artwork)

    def recordArtwork(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return artwork.manifest(conn, record, request)

    def recordArtworkPrompt(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return artwork.prompt(conn, record, request)

    def recordArtworkFile(self, request):
        with self.connect() as conn:
            _revision, record = self.read_record(conn)
            self.require_record(record)
            return artwork.file(conn, record, self.file.parent, request)

    def importRecordArtwork(self, request):
        return self.save_record_artwork(request, artwork.prepare_import)

    def generateRecordArtwork(self, request):
        return self.save_record_artwork(request, artwork.prepare_generation)

    def renameRecordArtwork(self, request):
        return self.rename_artwork(request, artwork.rename)

    def deleteRecordArtwork(self, request):
        return self.remove_artwork(request, artwork.delete)

    def setShipClassStandard(self, request):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            manifest = ship_class_artwork.set_standard(conn, record, request)
            self.save_record(conn, revision, record)
            return manifest

    def rename_artwork(self, request, rename):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            manifest = rename(conn, record, request)
            self.save_record(conn, revision, record)
            return manifest

    def remove_artwork(self, request, remove):
        with self.connect(write=True) as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            manifest, removed_files = remove(conn, record, request)
            self.save_record(conn, revision, record)
        purge_asset_previews(self.file.parent, removed_files)
        return manifest | {"removedFileIds": [row["id"] for row in removed_files]}

    def save_record_artwork(self, request, prepare):
        with self.connect() as conn:
            revision, record = self.read_record(conn)
            self.require_record(record)
            selection, asset = prepare(conn, record, request)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            artwork.save(conn, selection, asset)
            self.save_record(conn, revision, record)
            return artwork.manifest(conn, record, request)

    def save_dossier_result(self, revision, record, selection, result, *, is_report):
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            if is_report:
                dossier.save_report(conn, selection, result)
                self.refresh_survey_reviews(conn, record)
            else:
                dossier.install(conn)
                dossier.save_asset(conn, selection, result)
            self.save_record(conn, revision, record)
            manifest = dossier.read_dossier(conn, record, selection["bodyId"])
            if is_report:
                saved_report_id = result["id"]
                saved_report = next(item for item in manifest["reports"] if item["id"] == saved_report_id)
                notifications.add(conn, "report-complete", "Planetary dossier ready", saved_report["title"],
                    key=saved_report_id, action={"kind": "dossier", "systemId": record["campaign"]["bodies"][str(selection["bodyId"])]["systemId"],
                    "bodyId": selection["bodyId"], "reportId": saved_report_id, "label": "Open dossier"})
            return manifest

    def backupList(self, _request):
        _revision, record = self.read_previous()
        return backup.list_backups(self.file.parent, (record or {}).get("settings", {}).get("backups"))

    def backupCreate(self, _request):
        _revision, record = self.read_previous()
        self.require_record(record)
        return backup.create_backup(self.file.parent, record["settings"].get("backups"))

    def backupInspect(self, request):
        return backup.inspect_backup(self.file.parent, request, validate=self.public_state)

    def backupRestore(self, request):
        _revision, record = self.read_previous()
        result = backup.restore_backup(self.file.parent, request,
            settings=(record or {}).get("settings", {}).get("backups"), validate=self.public_state)
        return result | {"state": self.state({})}

    def backupExport(self, request):
        return backup.export_backup(self.file.parent, request)

    @staticmethod
    def probe(request):
        with open_snapshot(request.get("databasePath")) as source:
            return {"databasePath": str(source.path), "games": source.game_cards()}

    @staticmethod
    def source_ids(request):
        game_id, race_id = request.get("gameId"), request.get("raceId")
        if type(game_id) is not int or type(race_id) is not int:
            raise ArchiveError("selection_invalid", "Select a campaign and player-controlled civilisation.")
        return game_id, race_id

    def setup(self, request):
        settings = self.read_previous()[1]
        if settings is not None:
            raise ArchiveError("already_configured", "The archive is already set up. Use Settings to select another copy of its save.")
        game_id, race_id = self.source_ids(request)
        with open_snapshot(request.get("databasePath")) as source:
            path = str(source.path)
            campaign = source.read_campaign(game_id, race_id)
            xenology.observe(source, campaign)
        initial_branding = branding.validate_branding(request.get("branding", {}), branding.brand_defaults(campaign["identity"]))
        settings = {
            "databasePath": path, "gameId": game_id, "raceId": race_id,
            "branding": initial_branding, "widgets": [{"id": widget, "visible": True} for widget in WIDGET_IDS],
            "appearance": {"reduceMotion": False}, "notifications": {"syncResults": True},
            "dossier": dossier.DEFAULT_SETTINGS.copy(),
        }
        anchor = min(campaign["systems"].values(), key=discovery_sort, default=None)
        record = {
            "settings": settings, "firstSystemId": anchor["systemId"] if anchor else None,
            "campaign": campaign, "reportEvidenceVersion": REPORT_EVIDENCE_VERSION,
        }
        branding.discover_emblem(record)
        approved_events = campaign.pop("events")
        commander_origins.synchronise(record, campaign)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, None)
            stamp = utc_now()
            new_events = history.synchronise(conn, record, None, approved_events, stamp)
            science_history.sync_science(conn, record)
            xenology.synchronise(conn, record)
            record["latestSummary"] = comparisons(None, campaign, new_events, stamp)
            notifications.sync_alerts(conn, record["latestSummary"], settings["notifications"])
            self.save_record(conn, None, record)
            return self.public_state(conn, record)

    @staticmethod
    def same_campaign(record, game, systems=None):
        previous = record["campaign"]
        if game["startYear"] != previous["startYear"]:
            raise ArchiveError("selection_invalid", "The selected save does not match this archive's campaign start.")
        anchor = record["firstSystemId"]
        if systems is not None and anchor is not None and str(anchor) not in systems:
            raise ArchiveError("selection_invalid", "The selected save does not contain the archive's earliest known system.")
        old_time, new_time = previous["gameTime"], game["gameTime"]
        if old_time is not None and new_time is None:
            raise ArchiveError("database_incompatible", "The selected save does not expose a valid campaign clock.")
        if old_time is not None and new_time < old_time:
            raise ArchiveError("database_older", "This save is older than the last successful sync. Select a current save to prevent a campaign rewind.")

    def sync(self, _request):
        revision, record = self.read_previous()
        self.require_record(record)
        settings = record["settings"]
        with open_snapshot(settings["databasePath"]) as source:
            campaign = source.read_campaign(settings["gameId"], settings["raceId"])
            xenology.observe(source, campaign)
        self.same_campaign(record, campaign, campaign["systems"])
        approved_events = campaign.pop("events")
        previous = record["campaign"]
        keep_verified_data(previous, campaign)
        commander_origins.synchronise(record, campaign, previous=previous)
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            backup_settings = backup.preferences(settings.get("backups"))
            if backup_settings["automatic"]:
                known_events = {row[0] for row in conn.execute("SELECT event_id FROM historical_events")}
                if (record.get("reportEvidenceVersion") != REPORT_EVIDENCE_VERSION or
                        campaign != previous or approved_events.keys() - known_events):
                    backup.create_backup(self.file.parent, backup_settings, kind="automatic")
            record["campaign"] = campaign
            record["reportEvidenceVersion"] = REPORT_EVIDENCE_VERSION
            branding.observe_identity(record, previous["identity"])
            stamp = utc_now()
            new_events = history.synchronise(conn, record, previous, approved_events, stamp)
            science_history.sync_science(conn, record, previous)
            record["latestSummary"] = comparisons(previous, campaign, new_events, stamp)
            record["latestSummary"]["reportsNeedingAttention"] = dossier.stale_reports(conn, record)
            notifications.sync_alerts(conn, record["latestSummary"], settings.get("notifications", {}))
            xenology.synchronise(conn, record, previous)
            self.save_record(conn, revision, record)
            return self.public_state(conn, record)

    def settings(self, request):
        revision, record = self.read_previous()
        self.require_record(record)
        settings = record["settings"]
        if "databasePath" in request:
            with open_snapshot(request["databasePath"]) as source:
                game, _identity = source.selection(settings["gameId"], settings["raceId"])
                known = source.discover_systems(game, settings["raceId"], [])
                self.same_campaign(record, {"startYear": game["StartYear"], "gameTime": game["GameTime"]}, {str(k) for k in known})
                settings["databasePath"] = str(source.path)
        if "branding" in request:
            branding.update_branding(record, request["branding"])
        if "brandingEmblemPath" in request:
            branding.set_emblem(record, request["brandingEmblemPath"])
        if "identityReview" in request:
            branding.review_identity(record, request["identityReview"])
        if "backups" in request:
            settings["backups"] = backup.validate_preferences(request["backups"], settings.get("backups"))
        if "widgets" in request:
            settings["widgets"] = validate_widgets(request["widgets"])
        if "navigationLayout" in request:
            settings["navigationLayout"], settings["navigationOrder"] = validate_navigation_layout(request["navigationLayout"])
        elif "navigationOrder" in request:
            settings["navigationOrder"] = validate_navigation_order(request["navigationOrder"])
            settings.pop("navigationLayout", None)
        if "dossier" in request:
            dossier.change_preferences(settings, request["dossier"])
        prefer_bool_setting(settings, request, "appearance", "reduceMotion")
        prefer_bool_setting(settings, request, "notifications", "syncResults")
        prefer_bool_setting(settings, request, "events", "hideUnassignedPersonnel")
        prefer_bool_setting(settings, request, "naval", "showCivilianShipping")
        prefer_bool_setting(settings, request, "colonies", "showEmptyColonies")
        with self.connect(write=True) as conn:
            self.assert_revision(conn, revision)
            self.save_record(conn, revision, record)
            return self.public_state(conn, record)
