"""Body-linked survey documents and artwork in the archive."""

from datetime import datetime, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from uuid import uuid4

import branding
import report_titles
import science_history
import science_lore
import survey_choices
from archive_labels import filename, label
from creative_choices import report_options, report_selection
from exploration import ensure_visible
from source import ArchiveError, DOSSIER_EVIDENCE_VERSION, finite_number


DEFAULT_SETTINGS = {"useOpenAI": False, "textModel": "", "imageModel": ""}
STYLES = {
    "Scientific survey plate": "a natural planetary-science survey plate with restrained annotation",
    "Orbital panorama": "a regional orbital panorama with diagnostic terrain and natural illumination",
    "Terrain cutaway": "an educational terrain cutaway with conjectural structure expressly marked as interpretive",
    "Report reconstruction": "a cinematic reconstruction of a moment from a planetary dossier",
    "Biosphere study": "an illustrated natural history plate of the native food web, with a consistent scale",
    "Archaeological reconstruction": "an interpretive archaeological site study showing materials, scale and preservation",
    "Construct study": "a detailed field illustration of a single ancient construct in its recorded state",
}
SCIENCE_STYLES = {"Biosphere study", "Archaeological reconstruction", "Construct study"}
ARTWORK_FORMATS = {"PNG": (".png", "image/png"), "JPEG": (".jpg", "image/jpeg"), "WEBP": (".webp", "image/webp")}
MAX_BYTES = 32 * 1024 * 1024
MODEL_PATTERN = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,79}\Z")
SIZES = {"1024x1024", "1536x1024", "1024x1536", "auto"}
QUALITIES = {"auto", "low", "medium", "high"}


def installed(conn):
    return conn is not None and conn.execute(
        "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = 'survey_reports'"
    ).fetchone() is not None


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS survey_reports (
        id TEXT PRIMARY KEY, body_id INTEGER NOT NULL, system_id INTEGER NOT NULL, star_id INTEGER,
        kind TEXT NOT NULL, created_at TEXT NOT NULL, game_date TEXT, title TEXT NOT NULL,
        document TEXT, evidence TEXT, provider TEXT, model TEXT,
        identity TEXT NOT NULL, outcome_retired INTEGER NOT NULL DEFAULT 0
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS survey_assets (
        id TEXT PRIMARY KEY, body_id INTEGER NOT NULL, report_id TEXT, kind TEXT NOT NULL,
        name TEXT NOT NULL, mime_type TEXT NOT NULL, suffix TEXT NOT NULL,
        created_at TEXT NOT NULL, details TEXT, identity TEXT NOT NULL,
        sha256 TEXT NOT NULL, payload BLOB NOT NULL
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS survey_reports_by_body ON survey_reports(body_id, created_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS survey_assets_by_body ON survey_assets(body_id, kind, report_id)")


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":"))


def provider_manifest(settings):
    from ai_provider import provider_status

    status = provider_status()
    return {
        "local": {"available": True},
        "openai": {
            "keyAvailable": status["configured"], "enabled": settings["useOpenAI"],
            "available": status["configured"] and settings["useOpenAI"],
            "textModel": settings["textModel"], "imageModel": settings["imageModel"],
            "textModelSuggestion": status["text_model_suggestion"],
            "imageModelSuggestion": status["image_model_suggestion"],
        },
    }


def preferences(settings):
    return DEFAULT_SETTINGS | settings.get("dossier", {})


def public_preferences(settings):
    value = preferences(settings)
    return value | {"openAIKeyAvailable": provider_manifest(value)["openai"]["keyAvailable"]}


def change_preferences(settings, update):
    if not isinstance(update, dict):
        raise ArchiveError("input_invalid", "Dossier preferences must be an object with model names and an opt-in setting.")
    current = preferences(settings)
    if "useOpenAI" in update:
        if type(update["useOpenAI"]) is not bool:
            raise ArchiveError("input_invalid", "The OpenAI setting requires a true or false value.")
        current["useOpenAI"] = update["useOpenAI"]
    for field in ("textModel", "imageModel"):
        if field in update:
            value = update[field]
            if not isinstance(value, str) or value and MODEL_PATTERN.fullmatch(value) is None:
                raise ArchiveError("input_invalid", "Use a valid OpenAI model identifier.")
            current[field] = value
    settings["dossier"] = current


def context(record, body_id, *, generating=False):
    campaign, settings = record["campaign"], record["settings"]
    body = ensure_visible(campaign["bodies"], body_id, "celestial body")
    system = campaign["systems"][str(body["systemId"])]
    star = campaign.get("stars", {}).get(str(body["starId"]))
    ready = campaign.get("dossierEvidenceVersion") == DOSSIER_EVIDENCE_VERSION
    if generating and not ready:
        raise ArchiveError("sync_required", "Press Sync to load the scientific evidence for planetary dossiers.")
    if generating and (star is None or star["systemId"] != body["systemId"]):
        raise ArchiveError("body_identity_unavailable", "This body's host star cannot be verified from the cached save.")
    selection = {
        "gameId": settings["gameId"], "raceId": settings["raceId"], "systemId": body["systemId"],
        "starId": body["starId"], "bodyId": body["bodyId"],
    }
    return campaign, body, star, system, selection, ready


def _has_retirement_column(conn):
    return any(column[1] == "outcome_retired" for column in conn.execute("PRAGMA table_info(survey_reports)"))


def _retired(row):
    return "outcome_retired" in row.keys() and bool(row["outcome_retired"])


def report_rows(conn, body_id, selection, *, active_only=False):
    if not installed(conn):
        return []
    rows = conn.execute("SELECT * FROM survey_reports WHERE body_id = ? ORDER BY game_date DESC, created_at DESC, rowid DESC", (body_id,))
    return [row for row in rows if json.loads(row["identity"]) == selection
            and (not active_only or not _retired(row))]


def biosphere_catalogue(conn, record):
    """Read the latest applicable survey per world, never run a new assessment."""
    from survey_report import validate_baseline

    if not installed(conn):
        return []
    campaign = record["campaign"]
    worlds = []
    seen = set()
    pending_sources = {}
    active = "AND outcome_retired = 0" if _has_retirement_column(conn) else ""
    rows = conn.execute(f"""SELECT id, body_id, game_date, identity, kind,
                                  json_extract(document, '$.sourceReportId') AS parent,
                                  json_extract(document, '$.baseline') AS baseline
                             FROM survey_reports WHERE document IS NOT NULL {active}
                         ORDER BY game_date DESC, created_at DESC, rowid DESC""")
    for row in rows:
        body_id = row["body_id"]
        if not row["baseline"] or str(body_id) not in campaign["bodies"]:
            continue
        original = row["kind"] in ("initial", "imported") and not row["parent"]
        if body_id in seen:
            # A resurvey can be the most recent edition shown in the guide.
            # Link the reset action to the active outcome's source edition.
            if original and body_id in pending_sources:
                entry, identity, live = pending_sources[body_id]
                if json.loads(row["identity"]) == identity and json.loads(row["baseline"]) == live:
                    entry["baselineReportId"] = row["id"]
                    del pending_sources[body_id]
            continue
        _, body, _, system, selection, _ = context(record, body_id)
        if json.loads(row["identity"]) != selection:
            continue
        baseline = json.loads(row["baseline"])
        if not validate_baseline(baseline):
            continue
        seen.add(body_id)
        profile = baseline["ecologicalBaseline"].get("biosphere")
        if profile:
            worlds.append({
                "bodyId": body_id, "bodyName": body["name"], "systemId": body["systemId"],
                "systemName": system["name"], "starId": body.get("starId"),
                "reportId": row["id"], "gameDate": row["game_date"], "initialDate": baseline.get("initialDate"),
                "baselineReportId": row["id"],
                **{k: profile[k] for k in ("chemistry", "complexity", "habitat", "naturalHistory", "organisms")},
            })
            if not original:
                pending_sources[body_id] = (worlds[-1], selection, baseline)
    return worlds


def confirmed_report_id(request):
    if request.get("confirmDeletion") is not True:
        raise ArchiveError("deletion_confirmation_required", "Confirm deletion of the selected report version.")
    return report_titles.report_id(request)


def _baseline_source(rows):
    """Find the origin of the live assessment, including older archives without lineage IDs."""
    from survey_report import validate_baseline

    source = baseline = None
    for row in rows:
        if _retired(row) or not row["document"]:
            continue
        document = json.loads(row["document"])
        candidate = document.get("baseline")
        if not validate_baseline(candidate):
            continue
        if source is None:
            # A pre-upgrade archive may only retain copies in later revisions.
            baseline = candidate
            source = row["id"]
        if candidate == baseline and row["kind"] in ("initial", "imported") and not document.get("sourceReportId"):
            return row["id"]
    return source


def _retire_outcome(conn, rows):
    """Keep immutable files and their evidence available, but never reuse them as a fallback."""
    if not _has_retirement_column(conn):
        # v2.27 and earlier remain readable without a migration until the first reset.
        conn.execute("ALTER TABLE survey_reports ADD COLUMN outcome_retired INTEGER NOT NULL DEFAULT 0")
    conn.executemany("UPDATE survey_reports SET outcome_retired = 1 WHERE id = ?", [
        (row["id"],) for row in rows if not _retired(row) and (
            row["evidence"] or row["document"] and json.loads(row["document"]).get("baseline")
        )
    ])


def delete_survey_outcome(conn, record, request):
    """Clear the current assessment without deleting any published editions or artwork."""
    report_id = confirmed_report_id(request)
    body_id = request.get("bodyId")
    selection = context(record, body_id)[4]
    require_report(conn, selection, report_id)
    rows = report_rows(conn, body_id, selection)
    if _baseline_source(rows) != report_id:
        raise ArchiveError("baseline_changed", "The current survey outcome has changed. Reopen the dossier and try again.")
    _retire_outcome(conn, rows)
    return read_dossier(conn, record, body_id)


def require_report(conn, selection, report_id):
    row = conn.execute(
        "SELECT * FROM survey_reports WHERE id = ? AND body_id = ?", (report_id, selection["bodyId"]),
    ).fetchone() if installed(conn) else None
    if row is None or json.loads(row["identity"]) != selection:
        raise ArchiveError("report_unavailable", "Select an existing report version for this body.")
    return row


def report_assets(conn, selection, report_id):
    rows = conn.execute(
        """SELECT id, kind, suffix, identity FROM survey_assets
           WHERE body_id = ? AND report_id = ?""", (selection["bodyId"], report_id),
    )
    return [asset for asset in rows if json.loads(asset["identity"]) == selection]


def rename_report(conn, record, request):
    report_id = report_titles.report_id(request)
    body_id = request.get("bodyId")
    _campaign, _body, _star, _system, selection, _ready = context(record, body_id)
    require_report(conn, selection, report_id)
    title = report_titles.save(conn, "survey", report_id, request.get("title"))
    conn.executemany("UPDATE survey_assets SET name = ? WHERE id = ?", [
        (filename(title, asset["suffix"]), asset["id"])
        for asset in report_assets(conn, selection, report_id) if asset["kind"] in ("pdf", "json")
    ])
    return read_dossier(conn, record, body_id)


def delete_report(conn, record, request):
    report_id = confirmed_report_id(request)
    body_id = request.get("bodyId")
    _campaign, _body, _star, _system, selection, _ready = context(record, body_id)
    require_report(conn, selection, report_id)
    rows = report_rows(conn, body_id, selection)
    if _baseline_source(rows) == report_id:
        _retire_outcome(conn, rows)
    removed_files = []
    for asset in report_assets(conn, selection, report_id):
        if asset["kind"] == "artwork":
            # Legacy artwork linked to a report still belongs in the body gallery.
            conn.execute("UPDATE survey_assets SET report_id = NULL WHERE id = ?", (asset["id"],))
        else:
            conn.execute("DELETE FROM survey_assets WHERE id = ?", (asset["id"],))
            removed_files.append({"id": asset["id"], "suffix": asset["suffix"]})
    conn.execute("DELETE FROM survey_reports WHERE id = ? AND body_id = ?", (report_id, body_id))
    report_titles.remove(conn, "survey", report_id)
    return read_dossier(conn, record, body_id), removed_files


def asset_manifest(row):
    return {
        "id": row["id"], "name": row["name"], "kind": row["kind"], "mimeType": row["mime_type"],
        "createdAt": row["created_at"],
    }


def asset_rows(conn, body_id, selection):
    if not installed(conn):
        return []
    rows = conn.execute("""SELECT id, report_id, mime_type, name, kind, created_at, details, identity FROM survey_assets
        WHERE body_id = ? ORDER BY created_at DESC, rowid DESC""", (body_id,))
    return [row for row in rows if json.loads(row["identity"]) == selection]


def terraforming_identity(selection):
    return (selection["gameId"], selection["raceId"], "terraforming", str(selection["bodyId"]))


def science_by_body(science):
    """Group player-visible interpretations once for a full review of the archive."""
    grouped = {}
    for item in science["ruins"] + science["constructs"]:
        grouped.setdefault(item["bodyId"], []).append(item)
    return grouped


def observation_state(body, star, system, campaign, sites=()):
    from survey_report import apply_attribution, visible_ruins
    atmosphere = body.get("atmosphere") or {}
    gas_rows = atmosphere.get("gases")
    gases = None if gas_rows is None else {
        row["name"]: [rounded(row.get("percentage"), 3), rounded(row.get("partialPressureAtm"), 6), row.get("frozenOut")]
        for row in gas_rows
    }
    minerals = body.get("minerals")
    deposits = None if minerals is None else {
        str(row["materialId"]): [rounded(row.get("amount"), 0), rounded(row.get("accessibility"), 3)]
        for row in minerals
    }
    colonies = [
        {"name": c["name"], "population": rounded(c["population"], 3), "terraformingStatus": c.get("terraformingStatus")}
        for c in campaign["colonies"].values() if c["bodyId"] == body["bodyId"] and c["systemId"] == body["systemId"]
    ]
    values = {
        "systemName": system["name"], "bodyName": body["name"],
        "hostType": (star or {}).get("spectralType"), "hostLuminosity": rounded((star or {}).get("luminositySolar"), 5),
        "terrain": body.get("dominantTerrain"), "surfaceTemperatureC": rounded(body.get("surfaceTemperatureC"), 1),
        "atmospherePressureAtm": rounded(body.get("atmospherePressureAtm"), 4), "gases": gases,
        "hydrospherePercent": rounded(body.get("hydrospherePercent"), 2), "hydrosphereTypeCode": body.get("hydrosphereTypeCode"),
        "surveyed": body["surveyed"], "minerals": deposits, "ruins": visible_ruins(body),
        "constructs": body.get("constructs"), "colonies": colonies,
    }
    if sites:
        # A second settlement can unlock material for this report. Compare
        # only what the reader can see, excluding the hidden master history.
        printed = []
        for site in sites:
            if site["kind"] == "ruin":
                apply_attribution(values, site)
            printed.append({key: site.get(key) for key in ("appearance", "lore", "relatedSites", "fragments")})
        values["scienceDigest"] = sha256(json.dumps(printed, sort_keys=True).encode("utf-8")).hexdigest()
    return values


def rounded(value, digits):
    number = finite_number(value)
    return round(number, digits) if number is not None else None


CHANGE_GROUPS = (
    ("Recorded body or system name changed.", ("bodyName", "systemName")),
    ("Host-star classification or luminosity changed.", ("hostType", "hostLuminosity")),
    ("Dominant terrain changed.", ("terrain",)),
    ("Mean surface temperature changed.", ("surfaceTemperatureC",)),
    ("Atmospheric pressure or composition changed.", ("atmospherePressureAtm", "gases")),
    ("Hydrosphere coverage or classification changed.", ("hydrospherePercent", "hydrosphereTypeCode")),
    ("Geological survey or known deposits changed.", ("surveyed", "minerals")),
    ("Known archaeological records changed.", ("ruins", "constructs")),
    ("Player colony or terraforming records changed.", ("colonies",)),
)


def stale_reasons(previous, current):
    if not previous:
        return []
    reasons = [
        label for label, keys in CHANGE_GROUPS
        if any(key in previous and previous[key] != current[key] for key in keys)
    ]
    if previous.get("archiveAttribution") != current.get("archiveAttribution"):
        reasons.append("The civilisation assigned to these ruins changed in the Archive.")
    elif previous.get("scienceDigest") and previous["scienceDigest"] != current.get("scienceDigest"):
        reasons.append("The Archive's interpretation or recovered fragments changed.")
    return reasons


def stale_reports(conn, record):
    if not installed(conn) or record["campaign"].get("dossierEvidenceVersion") != DOSSIER_EVIDENCE_VERSION:
        return []
    rows = conn.execute("SELECT DISTINCT body_id FROM survey_reports")
    sites = science_by_body(science_history.science_catalogue(conn, record))
    names = report_titles.titles(conn, "survey")
    reviews = []
    for row in rows:
        body_id = row["body_id"]
        if str(body_id) not in record["campaign"]["bodies"]:
            continue
        campaign, body, star, system, selection, _ready = context(record, body_id)
        latest = next((value for value in report_rows(conn, body_id, selection, active_only=True) if value["evidence"]), None)
        if latest is None:
            continue
        current = observation_state(body, star, system, campaign, sites.get(body_id, ()))
        reasons = stale_reasons(json.loads(latest["evidence"]), current)
        if reasons:
            reviews.append({
                "bodyId": body_id, "systemId": system["systemId"], "name": body["name"],
                "reportId": latest["id"], "title": names.get(latest["id"], latest["title"]), "reasons": reasons,
            })
    return reviews


def read_dossier(conn, record, body_id):
    from artwork import artwork_items

    campaign, body, star, system, selection, ready = context(record, body_id)
    science = science_history.body_science(conn, record, body_id)
    observations = observation_state(body, star, system, campaign, science["ruins"] + science["constructs"])
    assets = asset_rows(conn, body_id, selection)
    names = report_titles.titles(conn, "survey")
    reports = []
    review = None
    rows = report_rows(conn, body_id, selection)
    source_id = _baseline_source(rows)
    for row in rows:
        evidence = json.loads(row["evidence"]) if row["evidence"] else None
        document = json.loads(row["document"]) if row["document"] else None
        retired = _retired(row)
        reasons = stale_reasons(evidence, observations) if ready and not retired else []
        if evidence and review is None and not retired:
            review = reasons
        reports.append({
            "id": row["id"], "kind": row["kind"], "title": names.get(row["id"], row["title"]),
            "createdAt": row["created_at"], "gameDate": row["game_date"], "provider": row["provider"], "model": row["model"],
            "reportIdentifier": (document or {}).get("reportIdentifier"),
            "classification": (document or {}).get("classification"),
            **{key: document[key] for key in ("reportTheme", "reportThemeLabel", "reportStyle", "reportStyleLabel")
               if document and key in document},
            "baselineAvailable": bool(document and document.get("baseline")),
            "baselineSource": row["id"] == source_id, "baselineRetired": retired,
            "stale": bool(reasons), "staleReasons": reasons,
            "files": [asset_manifest(asset) for asset in assets if asset["report_id"] == row["id"]],
        })
    report_latest = reports[0] if reports else None
    artwork = [asset_manifest(row) | json.loads(row["details"] or "{}") for row in assets if row["kind"] == "artwork"]
    artwork.extend(item | {"sourceKind": "terraforming"} for item in artwork_items(conn, terraforming_identity(selection)))
    artwork.sort(key=lambda item: item["createdAt"], reverse=True)
    return {
        "bodyId": body_id, "bodyName": body["name"] or f"Body #{body_id}",
        "systemId": system["systemId"], "systemName": system["name"],
        "starId": body["starId"], "starName": star["name"] if star else None,
        "gameDate": campaign["gameDate"],
        "needsSync": not ready, "canGenerate": ready and star is not None,
        "stale": bool(review), "staleReasons": review or [],
        "latestReportId": report_latest["id"] if report_latest else None,
        "baselineAvailable": source_id is not None, "baselineReportId": source_id,
        "reportClassification": branding.settings_profile(record)["classifications"]["dossier"],
        "reports": reports, "artwork": artwork, "providers": provider_manifest(preferences(record["settings"])),
    } | report_options(survey_choices.THEMES, survey_choices.STYLES)


def provider_model(record, family):
    current = preferences(record["settings"])
    openai = provider_manifest(current)["openai"]
    model = current[family]
    if not openai["available"] or not model:
        raise ArchiveError(
            "provider_unavailable", "Enable OpenAI, configure the model in Settings, and set OPENAI_API_KEY before requesting it.",
        )
    return model


def save_report(conn, selection, item):
    install(conn)
    conn.execute("""
        INSERT INTO survey_reports (id, body_id, system_id, star_id, kind, created_at, game_date,
            title, document, evidence, provider, model, identity) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        item["id"], selection["bodyId"], selection["systemId"], selection["starId"], item["kind"],
        item["createdAt"], item["gameDate"], item["title"], encode(item["document"]) if item["document"] else None,
        encode(item["evidence"]) if item["evidence"] else None, item["provider"], item["model"], encode(selection),
    ))
    if item.get("baselineRetired"):
        # Editing a historical edition should not reactivate its old outcome.
        conn.execute("UPDATE survey_reports SET outcome_retired = 1 WHERE id = ?", (item["id"],))
    for asset in item["assets"]:
        save_asset(conn, selection, asset, item["id"])


def save_asset(conn, selection, asset, report_id=None):
    conn.execute("""
        INSERT INTO survey_assets (id, body_id, report_id, kind, name, mime_type, suffix,
            created_at, details, identity, sha256, payload) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        asset["id"], selection["bodyId"], report_id, asset["kind"], asset["name"], asset["mimeType"], asset["suffix"],
        asset["createdAt"], encode(asset["details"]), encode(selection), sha256(asset["payload"]).hexdigest(), asset["payload"],
    ))


def new_asset(kind, name, content, mime_type, suffix, *, model=None, prompt=None, settings=None):
    if not content or len(content) > MAX_BYTES:
        raise ArchiveError("file_size", "Survey files must be non-empty and no larger than 32 MB.")
    safe_name = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name)[:160]
    return {
        "id": uuid4().hex, "name": safe_name, "kind": kind, "payload": content, "mimeType": mime_type,
        "suffix": suffix, "createdAt": timestamp(),
        "details": {"model": model, "prompt": prompt, "settings": settings or {}} if kind == "artwork" else {},
    }


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def file_row(conn, selection, file_id):
    from artwork import scoped_file

    if not isinstance(file_id, str) or re.fullmatch("[0-9a-f]{32}", file_id) is None:
        raise ArchiveError("file_unavailable", "Select a file linked to the requested body.")
    row = conn.execute("SELECT * FROM survey_assets WHERE id = ? AND body_id = ?", (file_id, selection["bodyId"])).fetchone() if installed(conn) else None
    if row is not None and json.loads(row["identity"]) == selection:
        return row
    return scoped_file(conn, terraforming_identity(selection), file_id)


def is_terraforming_artwork(row):
    return "target_kind" in row.keys() and row["target_kind"] == "terraforming"


def renamed_artwork(request, row):
    title, suffix = request.get("title"), row["suffix"]
    if isinstance(title, str):
        title = title.rstrip(" ")
        extension = ".jpeg" if suffix == ".jpg" and title.lower().endswith(".jpeg") else suffix
        if title.lower().endswith(extension):
            title = title[:-len(extension)]
    title = label(title, noun="artwork")
    details = json.loads(row["details"] or "{}") | {"title": title}
    return filename(title, suffix), encode(details)


def confirm_artwork_deletion(request):
    if request.get("confirm") is not True:
        raise ArchiveError("deletion_confirmation_required", "Confirm deletion of the selected artwork.")


def scoped_artwork(conn, record, request):
    body_id = request.get("bodyId")
    selection = context(record, body_id)[4]
    row = file_row(conn, selection, request.get("fileId"))
    if row["kind"] != "artwork":
        raise ArchiveError("file_unavailable", "Select artwork linked to this body.")
    return body_id, row


def rename_artwork(conn, record, request):
    body_id, row = scoped_artwork(conn, record, request)
    name, details = renamed_artwork(request, row)
    table = "record_artwork" if is_terraforming_artwork(row) else "survey_assets"
    conn.execute(f"UPDATE {table} SET name = ?, details = ? WHERE id = ?", (name, details, row["id"]))
    return read_dossier(conn, record, body_id)


def delete_artwork(conn, record, request):
    confirm_artwork_deletion(request)
    body_id, row = scoped_artwork(conn, record, request)
    table = "record_artwork" if is_terraforming_artwork(row) else "survey_assets"
    conn.execute(f"DELETE FROM {table} WHERE id = ?", (row["id"],))
    return read_dossier(conn, record, body_id), [{"id": row["id"], "suffix": row["suffix"]}]


def export_path(row, archive_dir):
    root = Path(archive_dir).resolve()
    managed_path = root / "dossier-files"
    directory = managed_path.resolve()
    if directory != managed_path:
        raise ArchiveError("file_unavailable", "The survey files directory is outside this archive.")
    suffix = row["suffix"]
    if suffix not in {".pdf", ".json", ".jpg", ".png", ".webp"}:
        raise ArchiveError("file_unavailable", "The requested file format is unsupported.")
    target = directory / (row["id"] + suffix)
    if target.resolve().parent != directory or target.is_symlink():
        raise ArchiveError("file_unavailable", "The requested survey file path is outside this archive.")
    payload = row["payload"]
    if sha256(payload).hexdigest() != row["sha256"]:
        raise ArchiveError("file_unavailable", "The stored survey file failed its integrity check.")
    directory.mkdir(parents=True, exist_ok=True)
    if target.is_file() and target.stat().st_size == len(payload) and sha256(target.read_bytes()).hexdigest() == row["sha256"]:
        return target
    with NamedTemporaryFile(prefix=".survey-", dir=directory, delete=False) as temp:
        temp_path = Path(temp.name)
        temp.write(payload)
    try:
        temp_path.replace(target)
    finally:
        temp_path.unlink(missing_ok=True)
    return target


def import_bytes(path_value, extensions):
    if not isinstance(path_value, str) or not path_value.strip():
        raise ArchiveError("file_unavailable", "Choose a supported local file.")
    try:
        path = Path(path_value).resolve(strict=True)
        if path.suffix.lower() not in extensions or not path.is_file():
            raise ArchiveError("file_format", "The selected file type is unsupported.")
        with path.open("rb") as handle:
            content = handle.read(MAX_BYTES + 1)
    except (OSError, RuntimeError) as exc:
        raise ArchiveError("file_unavailable", "The selected file could not be read.") from exc
    if not content or len(content) > MAX_BYTES:
        raise ArchiveError("file_size", "Survey files must be non-empty and no larger than 32 MB.")
    return path, content


def verify_art(content):
    from PIL import Image, UnidentifiedImageError

    try:
        with Image.open(BytesIO(content)) as image:
            format_name, width, height = image.format, image.width, image.height
            if format_name not in ARTWORK_FORMATS or width * height > 32_000_000:
                raise ArchiveError("file_format", "Artwork must be a PNG, JPEG or WEBP image with no more than 32 million pixels.")
            image.verify()
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise ArchiveError("file_format", "The artwork file is corrupt or cannot be read.") from exc
    suffix, mime_type = ARTWORK_FORMATS[format_name]
    return suffix, mime_type, width, height


def known_parent(campaign, body):
    if body.get("bodyClass") != 2:
        return None
    parent = campaign["bodies"].get(str(body.get("parentBodyId")))
    if (parent and parent["bodyId"] != body["bodyId"] and parent["systemId"] == body["systemId"]
            and parent["starId"] == body["starId"]):
        return parent.get("name")
    return None


def report_artwork_observations(document):
    evidence = document.get("evidence") or {}
    if isinstance(evidence.get("observations"), dict):
        return evidence["observations"]
    observations = dict(document.get("archiveObservations") or {})
    if archived := observations.pop("gases", None):
        observations["gases"] = [{"name": name, "percentage": values[0], "partialPressureAtm": values[1],
                                  "frozenOut": values[2]} for name, values in archived.items()]
    observations["dominantTerrain"] = observations.get("terrain")
    observations["spectralType"] = observations.get("hostType")
    plan = document.get("terraformingPlan") or {}
    current = plan.get("current") or {}
    if current:
        observations = observations | {"surfaceTemperatureC": current.get("temperatureC"),
                                       "hydrospherePercent": current.get("hydroPercent"),
                                       "atmospherePressureAtm": current.get("atmosphereAtm")}
    return observations


def science_art(science):
    """Freeze only the visible appearance for this revision, never a master history."""
    return {
        "Archaeological reconstruction": science_lore.art_direction(science, "archaeology") if science["ruins"] else "",
        "Construct study": science_lore.art_direction(science, "construct") if science["constructs"] else "",
    }


def biosphere_art(baseline):
    profile = ((baseline or {}).get("ecologicalBaseline") or {}).get("biosphere")
    if not profile:
        return ""
    specimens = profile["organisms"]
    # Include the larger animals and their prey as well as the primary producer.
    subjects = [item for item in specimens if item["role"] in
                ("Producer", "Grazer", "Predator", "Apex predator", "Colonial grazer")]
    details = " ".join(f"{item['name']} ({item['size']}, {item['role']}) — {item['appearance']}. {item['behaviour']}"
                       for item in (subjects or specimens)[:4])
    return (f"Fictional {profile['chemistry']} ecology in {profile['habitat']}. "
            f"Show the organisms at their recorded relative sizes. {details}")[:1450]


def dossier_prompt(conn, record, request):
    from report_art_scene import append_scene
    from survey_report import observations_for, priorities

    report_id = request.get("sourceReportId")
    campaign, body, star, system, selection, _ready = context(record, request.get("bodyId"), generating=report_id is None)
    style = request.get("style") or next(iter(STYLES))
    if not isinstance(style, str) or style not in STYLES:
        raise ArchiveError("input_invalid", "Choose a supported planetary artwork style.")
    document = None
    if report_id is None:
        observations = observations_for(body, star, system, None)
        art = science_art(science_history.body_science(conn, record, body["bodyId"]))
        if style == "Biosphere study":
            previous = suggested_baseline(report_rows(conn, body["bodyId"], selection))
            art[style] = biosphere_art((previous or {}).get("baseline"))
        focus, _plan = priorities(observations)
        body_name, system_name, host_name = body["name"], system["name"], star["name"]
        date, parent = campaign.get("gameDate"), known_parent(campaign, body)
    else:
        row = require_report(conn, selection, report_titles.report_id({"reportId": report_id}))
        document = json.loads(row["document"] or "{}")
        art = dict(document.get("scienceArt") or {})
        art["Biosphere study"] = biosphere_art(document.get("baseline"))
        evidence = document.get("evidence") or {}
        observations = report_artwork_observations(document)
        focus = "the visible observation at the recorded site"
        body_name = evidence.get("bodyName") or observations.get("bodyName") or body["name"]
        system_name = evidence.get("systemName") or observations.get("systemName") or system["name"]
        host_name = evidence.get("hostName")
        date, parent = row["game_date"], evidence.get("parentBodyName")
    pressure = observations.get("atmospherePressureAtm")
    giant = observations.get("gaseousBody", body.get("bodyTypeId") in (4, 5))
    temperature_label = "Recorded model temperature" if giant else "Mean surface temperature"
    atmosphere = [gas["name"] for gas in observations.get("gases", []) if not gas["frozenOut"] and
                  (gas["partialPressureAtm"] or gas["percentage"] or 0) > 0][:3]
    facts = [
        f"Body type: {observations['bodyType']}." if observations.get("bodyType") else "",
        f"Dominant terrain in the game record: {observations['dominantTerrain']}." if observations.get("dominantTerrain") else "",
        f"{temperature_label}: {rounded(observations.get('surfaceTemperatureC'), 1)} °C."
        if observations.get("surfaceTemperatureC") is not None else "",
        f"Total atmosphere pressure: {rounded(pressure, 4)} atm." if pressure is not None else "",
        "Principal recorded gases: " + ", ".join(atmosphere) + "." if (giant or pressure) and atmosphere else "",
        f"Hydrosphere coverage: {rounded(observations['hydrospherePercent'], 2)}%."
        if observations.get("hydrospherePercent") is not None else "",
        f"Stellar illumination: type {observations['spectralType']}." if observations.get("spectralType") else "",
    ]
    if giant:
        view = "Use a wide orbital or atmospheric-limb view. Illustrate large-scale atmospheric structure without depicting solid ground."
    elif pressure == 0:
        view = "Show sharp illumination and shadows under a dark sky. Avoid haze, clouds or weather. Depict any volatile deposits as hypothetical."
    else:
        view = "Give the main view a regional scale. Keep atmospheric colour and any fluid phase consistent with the observations."
    subject = ""
    if style in SCIENCE_STYLES:
        subject = art.get(style)
        if not subject:
            reason = {
                "Biosphere study": "Choose a survey with a recorded native food web.",
                "Construct study": "Sync and choose a surveyed world or report with a known construct.",
                "Archaeological reconstruction": "Sync and choose a surveyed world or report with known ruins.",
            }
            raise ArchiveError("science_unavailable", reason[style])
        focus = style
    elif style == "Report reconstruction" and document:
        theme = document.get("reportTheme")
        if theme == "biosphere-and-habitats":
            subject = art.get("Biosphere study")
        elif theme == "archaeology-and-xenotechnology":
            subject = art.get("Archaeological reconstruction") or art.get("Construct study")
        else:
            subject = " ".join(value for value in art.values() if value)
    narrative = style == "Report reconstruction" and document is not None
    direction = (
        "Use protective equipment or an enclosed observing station for people whenever conditions are unsafe or unknown. "
        "Treat equipment and incidental crew as fictional staging." if narrative else
        "Keep the world itself in view, using the observer's chosen perspective without people, settlements or equipment."
    )
    if style in SCIENCE_STYLES:
        direction = "Keep the subject central. Include only the recorded site or ecosystem and its immediate surroundings."
        if style == "Biosphere study" and not giant:
            view = "Use a habitat-scale viewpoint or magnified detail. Respect subsurface and microscopic scales."
        elif not giant:
            view = ("Frame the known remains at ground level. Use hard shadows under a dark sky with no haze."
                    if pressure == 0 else "Frame the known remains at the scale of an observer on the site.")
    prompt = " ".join((
        f"Known location: {body_name}, {system_name}" + (f", hosted by {host_name}." if host_name else "."),
        *((f"In-game record date: {date}.",) if date else ()),
        *((f"Recorded parent body: {parent}.",) if parent else ()),
        f"Create {STYLES[style]} for a fictional Aurora 4X scientific archive.",
        f"Focus the plate on {focus.lower()}.",
        *(value for value in facts if value),
        view,
        "Keep the scene consistent with the recorded environment and mark invented geography as interpretation.",
        direction, ("Archive interpretation. Preserve this established appearance. " + subject[:1750])
        if subject else "Avoid unverified terrain materials, gases or native life.",
    ))
    if style != "Terrain cutaway" and style not in SCIENCE_STYLES:
        prompt = append_scene(prompt, document, staging=(
            "Show the visible moment with the observing crew or equipment framed safely." if narrative else
            "Express the scene through the selected viewpoint and the physical subject being observed."
        ))
    return {"prompt": prompt[:4000], "style": style}


def safe_filename(body_name, game_date, suffix):
    title = "_".join((body_name, "Planetary_Survey", game_date or "Undated"))
    return title + suffix


def suggested_baseline(rows):
    from survey_report import validate_baseline

    rows = [row for row in rows if not _retired(row)]
    previous = None
    for row in rows:
        if row["document"] is None:
            continue
        document = json.loads(row["document"])
        if validate_baseline(document.get("baseline")):
            previous = document
            break
    if previous is None:
        return None
    latest = next((row for row in rows if row["evidence"] and row["game_date"]), None)
    if latest is not None and latest["game_date"] >= (previous.get("evidence", {}).get("gameDate") or ""):
        earlier = json.loads(latest["document"]) if latest["document"] else {}
        report_evidence = earlier.get("evidence") or {}
        report_evidence = json.loads(latest["identity"]) | report_evidence
        report_evidence.setdefault("gameDate", latest["game_date"])
        report_evidence.setdefault("observations", json.loads(latest["evidence"]))
        previous = previous | {"evidence": report_evidence}
    return previous


def generated_report(conn, record, request):
    from ai_provider import AIProviderError, generate_narrative
    from survey_report import prepare_survey, render_survey_pdf

    campaign, body, star, system, selection, _ready = context(record, request.get("bodyId"), generating=True)
    mode, provider = request.get("mode", "initial"), request.get("provider", "local")
    if mode not in ("initial", "resurvey") or provider not in ("local", "openai"):
        raise ArchiveError("input_invalid", "Choose a supported report mode and generation provider.")
    choices = report_selection(request, survey_choices.THEMES, survey_choices.STYLES)
    rows = report_rows(conn, selection["bodyId"], selection)
    if rows and request.get("confirmRegeneration") is not True:
        raise ArchiveError("regeneration_confirmation_required", "Approve a new dossier revision before generating another report.")
    previous = suggested_baseline(rows)
    if mode == "initial" and previous is not None:
        raise ArchiveError("baseline_exists", "A verified initial biosphere assessment already exists. Generate a resurvey to preserve it.")
    if mode == "resurvey" and previous is None:
        raise ArchiveError("baseline_required", "Generate an initial survey or import a verified survey baseline before requesting a resurvey.")

    artwork = None
    artwork_scope = None
    if request.get("artworkId") is not None:
        asset = file_row(conn, selection, request["artworkId"])
        if asset["kind"] != "artwork":
            raise ArchiveError("file_format", "Choose an artwork file linked to this body.")
        if sha256(asset["payload"]).hexdigest() != asset["sha256"]:
            raise ArchiveError("file_unavailable", "The stored artwork failed its integrity check.")
        if is_terraforming_artwork(asset):
            artwork_scope = "terraforming"
        artwork = [{
            "bytes": asset["payload"], "title": "Planetary plate",
            "caption": ("Terraforming illustration from this body's archive." if artwork_scope
                        else "Interpretive artwork from this body's archive."), "kind": "planet",
        }]
    science = science_history.body_science(conn, record, selection["bodyId"])
    conn.rollback()
    imprint = branding.allocate_report(record, "dossier", request.get("classification"))
    approved_campaign = {key: campaign[key] for key in ("gameId", "gameName", "gameDate", "identity")}
    approved_campaign["raceId"] = selection["raceId"]
    approved_campaign["colonies"] = {
        key: value for key, value in campaign["colonies"].items()
        if value["bodyId"] == body["bodyId"] and value["systemId"] == body["systemId"]
    }
    survey_body = body | {"parentBodyName": known_parent(campaign, body)}
    document = prepare_survey(
        campaign=approved_campaign, body=survey_body,
        star=star, system=system, mode=mode, previous=previous,
        report_metadata=imprint, companions=campaign["stars"].values(), report_choices=choices,
        science_context=science,
    )
    document["scienceArt"] = science_art(science)
    model = None
    if provider == "openai":
        model = provider_model(record, "textModel")
        measured = document["evidence"]["observations"]
        parts = document["sections"]
        try:
            result = generate_narrative({
                "system": system, "body": survey_body | {"ruins": measured["ruins"]},
                "star": star, "gameDate": campaign["gameDate"],
                "observations": measured, "baseline": document["baseline"], "mode": mode,
                "comparison": next((part["paragraphs"] for part in parts if part.get("key") == "comparison"), []),
                "fieldBriefs": [part for part in parts if part["kind"] == "field"],
                "interpretations": [part for part in parts if part["kind"] in ("archaeology", "construct")],
                "companions": measured["companionStars"],
            }, model=model, presentation=choices)
        except AIProviderError as exc:
            raise ArchiveError(exc.code, str(exc)) from exc
        notes = iter(result.get("fieldNotes", []))
        for part in parts:
            if part["kind"] in ("archaeology", "construct"):
                note = next(notes, None)
                if note:
                    part["paragraphs"].insert(2, "Field journal · Archive fiction — " + note)
            if part.get("key") in result["sections"]:
                part["paragraphs"] = result["sections"][part["key"]]
            elif part["kind"] == "fiction" and result.get("reconstruction"):
                part["paragraphs"] = result["reconstruction"]
                document["provenance"]["fiction"] = "AI-assisted dramatisation from the archived evidence"
        if result.get("naturalistNote"):
            assessment = next(part for part in parts if part["title"] == "Biosphere assessment")
            assessment["paragraphs"].append("Naturalist’s journal · Archive fiction — " + result["naturalistNote"])
        document["provenance"]["composition"] = "OpenAI field narrative with offline survey evidence and assessments"
        document["ai"] = {key: result[key] for key in ("provider", "model", "request_id", "response_id") if key in result}
        model = result["model"]
    observations = observation_state(body, star, system, campaign, science["ruins"] + science["constructs"])
    document["archiveIdentity"] = selection
    document["archiveObservations"] = observations
    if artwork is not None:
        document["artworkId"] = request["artworkId"]
        if artwork_scope:
            document["artworkScope"] = artwork_scope
    try:
        pdf = render_survey_pdf(document, artwork=artwork, emblem=branding.emblem_bytes(record))
    except (OSError, ImportError, ValueError) as exc:
        raise ArchiveError("report_render_failed", "The report could not be rendered. The existing dossier was preserved.") from exc
    title = document["title"]
    body_name = body["name"]
    game_date = campaign["gameDate"]
    assets = [
        new_asset("pdf", safe_filename(body_name, game_date, ".pdf"), pdf, "application/pdf", ".pdf"),
        new_asset("json", safe_filename(body_name, game_date, ".json"), encode(document).encode("utf-8"), "application/json", ".json"),
    ]
    return selection, {
        "id": uuid4().hex, "kind": mode, "createdAt": timestamp(), "gameDate": game_date, "title": title,
        "provider": provider, "model": model, "document": document, "evidence": observations, "assets": assets,
    }


def imported_report(conn, record, request):
    from legacy_dossier import legacy_json, legacy_pdf

    campaign, body, star, system, selection, _ready = context(record, request.get("bodyId"))
    if request.get("confirmLink") is not True:
        raise ArchiveError("link_confirmation_required", "Confirm that the selected file belongs to this body.")
    path, content = import_bytes(request.get("filePath"), {".pdf", ".json"})
    suffix = path.suffix.lower()
    if installed(conn):
        digest = sha256(content).hexdigest()
        duplicate = conn.execute("SELECT 1 FROM survey_assets WHERE body_id = ? AND sha256 = ?", (body["bodyId"], digest)).fetchone()
        if duplicate:
            raise ArchiveError("file_already_imported", "An identical file is already linked to this body's dossier.")
    conn.rollback()
    if suffix == ".pdf":
        baseline, evidence, game_date = legacy_pdf(content, campaign, body, star, system)
        mime = "application/pdf"
    else:
        baseline, evidence, game_date = legacy_json(content, campaign, body, star, system, selection)
        mime = "application/json"
    document = None
    if baseline is not None:
        document = {"baseline": baseline, "evidence": selection | {"gameDate": game_date, "observations": evidence or {}}}
    return selection, {
        "id": uuid4().hex, "kind": "imported", "createdAt": timestamp(), "gameDate": game_date,
        "title": path.stem.replace("_", " "), "document": document, "evidence": evidence,
        "provider": None, "model": None, "assets": [new_asset(suffix[1:], path.name, content, mime, suffix)],
    }


def report_editor(conn, record, request):
    from report_authoring import editor_draft, json_fields, pdf_text_sections

    _campaign, body, _star, _system, selection, _ready = context(record, request.get("bodyId"))
    default_title = f"{body['name'] or 'Planetary body'} — Survey report"
    if request.get("reportId") is None:
        return editor_draft(default_title=default_title)
    report_id = report_titles.report_id(request)
    row = require_report(conn, selection, report_id)
    title = report_titles.titles(conn, "survey").get(report_id, row["title"])
    document = json.loads(row["document"] or "{}")
    if "sections" not in document:
        for asset in report_assets(conn, selection, report_id):
            if asset["kind"] not in ("pdf", "json"):
                continue
            file = file_row(conn, selection, asset["id"])
            if sha256(file["payload"]).hexdigest() != file["sha256"]:
                continue
            try:
                if asset["kind"] == "json":
                    document.update(json_fields(file["payload"], default_title=title))
                else:
                    sections, notice = pdf_text_sections(file["payload"])
                    document.update(sections=sections, manualImportNotice=notice)
            except ArchiveError:
                document["manualImportNotice"] = (
                    "The archived report can be opened or exported. Paste text into this draft to write an editable revision."
                )
            if document.get("sections"):
                break
    return editor_draft(document, default_title=default_title, display_title=title)


def prepare_manual_report(conn, record, request, *, fields, imported=None, report_type=None,
                          provider=None, model=None, picture=None):
    from report_authoring import pdf_and_json

    campaign, body, _star, system, selection, _ready = context(record, request.get("bodyId"))
    source_id = request.get("sourceReportId")
    source = (require_report(conn, selection, report_titles.report_id({"reportId": source_id}))
              if source_id is not None else None)
    previous = json.loads(source["document"] or "{}") if source else {}
    observations = json.loads(source["evidence"]) if source and source["evidence"] else None
    kind = "imported" if imported is not None else "manual"
    body_name = body["name"] or f"Body #{body['bodyId']}"
    game_date = source["game_date"] if source else campaign["gameDate"]
    created_at = timestamp()
    artwork_id = fields.get("artworkId") or previous.get("artworkId")
    artwork_scope = fields.get("artworkScope") or previous.get("artworkScope")
    if artwork_id and picture is None:
        try:
            asset = file_row(conn, selection, artwork_id)
        except ArchiveError as error:
            if error.code != "file_unavailable":
                raise
        else:
            if asset["kind"] == "artwork" and sha256(asset["payload"]).hexdigest() == asset["sha256"]:
                picture = asset["payload"]
                artwork_scope = "terraforming" if is_terraforming_artwork(asset) else None
    conn.rollback()
    imprint = branding.allocate_report(record, "dossier", previous.get("classification"))
    brand = imprint["branding"]
    evidence = selection | {"bodyName": body_name, "systemName": system["name"], "gameDate": game_date}
    evidence.update(previous.get("evidence") or {})
    terraforming_fields = {key: previous[key] for key in ("terraformingPlan", "terraformingScenario")
                           if key in previous}
    document = {
        **imprint, **terraforming_fields, **fields, "schemaVersion": 1, "mode": kind, "provider": provider or kind,
        "reportType": report_type or (previous.get("reportType") if terraforming_fields else None) or "Planetary dossier",
        "bodyId": selection["bodyId"],
        "systemId": selection["systemId"], "starId": selection["starId"],
        "subtitle": f"{body_name} · {system['name']}", "gameDate": game_date,
        "issuer": brand["name"] or "Galactic Exploration Archive",
        "directorate": brand["department"] or brand["organisation"] or "Planetary Survey Directorate",
        "archiveIdentity": selection, "generatedAtUtc": created_at,
        "evidence": evidence,
        "provenance": {"composition": (
            "Hosted terraforming narrative" if provider == "openai" else
            "Offline terraforming narrative" if provider == "local" else
            "Imported report" if imported is not None else "Manually authored report"
        )},
    }
    if previous.get("baseline"):
        document["baseline"] = previous["baseline"]
    if observations:
        document["archiveObservations"] = observations
    if source_id is not None:
        document["sourceReportId"] = source_id
    if picture is not None:
        document["artworkId"] = artwork_id
        if artwork_scope:
            document["artworkScope"] = artwork_scope
    if imported is not None and imported.notice:
        document["manualImportNotice"] = imported.notice
    assets = pdf_and_json(document, picture=picture, emblem=branding.emblem_bytes(record), imported=imported)
    return selection, {
        "id": uuid4().hex, "kind": kind, "createdAt": created_at, "gameDate": game_date, "title": fields["title"],
        "provider": provider or kind, "model": model, "document": document, "evidence": observations, "assets": assets,
        "baselineRetired": source is not None and _retired(source),
    }


def prompt_text(value, *, required=False):
    if value is None and not required:
        return None
    if not isinstance(value, str) or len(value) > 4000 or "\0" in value or required and not value.strip():
        raise ArchiveError("input_invalid", "Artwork prompts must contain up to 4,000 characters.")
    return value.strip()


def import_artwork(record, request):
    _campaign, _body, _star, _system, selection, _ready = context(record, request.get("bodyId"))
    path, content = import_bytes(request.get("filePath"), {".png", ".jpeg", ".jpg", ".webp"})
    suffix, mime, width, height = verify_art(content)
    asset = new_asset("artwork", path.name, content, mime, suffix, prompt=prompt_text(request.get("prompt")),
                      settings={"method": "imported", "width": width, "height": height})
    return selection, asset


def generate_artwork(conn, record, request):
    from ai_provider import AIProviderError, generate_artwork as call_provider

    source_id = request.get("sourceReportId")
    _campaign, body, _star, _system, selection, _ready = context(record, request.get("bodyId"), generating=source_id is None)
    model = provider_model(record, "imageModel")
    prompt = prompt_text(request.get("prompt"), required=True)
    style = request.get("style") or next(iter(STYLES))
    size, quality = request.get("size", "1024x1024"), request.get("quality", "auto")
    if not isinstance(style, str) or style not in STYLES:
        raise ArchiveError("input_invalid", "Choose a supported planetary artwork style.")
    if not isinstance(size, str) or size not in SIZES or not isinstance(quality, str) or quality not in QUALITIES:
        raise ArchiveError("input_invalid", "Choose a supported image size and quality.")
    provider_prompt = prompt
    if source_id is not None or style in SCIENCE_STYLES:
        prepared = dossier_prompt(conn, record, request)["prompt"]
        provider_prompt = prepared if prompt == prepared else (
            prepared + "\n\nApply these additional composition notes within the recorded constraints. " + prompt
        )
    conn.rollback()
    try:
        generated = call_provider(provider_prompt, model=model, size=size, quality=quality)
    except AIProviderError as exc:
        raise ArchiveError(exc.code, str(exc)) from exc
    suffix, mime, width, height = verify_art(generated["image_bytes"])
    metadata = {
        "provider": generated["provider"], "requestId": generated.get("request_id"), "size": size,
        "quality": quality, "style": style, "width": width, "height": height,
    }
    if source_id is not None:
        metadata["sourceReportId"] = source_id
    name = f"{body['name'].replace(' ', '_')}_Survey_Plate{suffix}"
    return selection, new_asset("artwork", name, generated["image_bytes"], mime, suffix, model=generated["model"], prompt=prompt, settings=metadata)
