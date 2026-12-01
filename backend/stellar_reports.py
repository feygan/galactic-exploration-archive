"""Scoped system and stellar dossiers generated from the approved archive cache."""

from hashlib import sha256
import json
import re
from uuid import uuid4

import artwork
import branding
import dossier
import report_titles
from archive_labels import filename
from exploration import ensure_visible
from history import table_exists
from source import ArchiveError


def context(record, request):
    campaign, settings = record["campaign"], record["settings"]
    system_id, star_id = request.get("systemId"), request.get("starId")
    system = ensure_visible(campaign["systems"], system_id, "system")
    star = None
    if star_id is not None:
        star = ensure_visible(campaign.get("stars", {}), star_id, "star")
        if star["systemId"] != system_id:
            raise ArchiveError("selection_invalid", "Select a star in the requested system.")
    scope = (campaign["gameId"], settings["raceId"], system_id, star_id)
    label = {
        "targetKind": "star" if star else "system",
        "targetId": star_id if star else system_id,
        "systemId": system_id,
        "systemName": system["name"],
        "starId": star_id,
        "starName": star["name"] if star else None,
        "title": f"{system['name']} · {star['name']}" if star else system["name"],
        "gameDate": campaign["gameDate"],
    }
    return scope, label, system, star


def approved_connections(campaign, system_id):
    neighbours = {}
    systems = campaign["systems"]
    for edge in campaign["jumps"].values():
        source, destination = edge["fromSystemId"], edge["toSystemId"]
        if source == system_id:
            other, direction = destination, "outbound"
        elif destination == system_id:
            other, direction = source, "inbound"
        else:
            continue
        if str(other) in systems and other != system_id:
            neighbours.setdefault(other, set()).add(direction)
    result = []
    for other, directions in neighbours.items():
        direction = "both" if len(directions) == 2 else next(iter(directions))
        ordered = (other, system_id) if direction == "inbound" else (system_id, other)
        result.append({
            "otherSystemId": other, "otherSystemName": systems[str(other)]["name"], "direction": direction,
            "fromSystemId": ordered[0], "toSystemId": ordered[1],
        })
    return sorted(result, key=lambda item: (item["otherSystemName"].casefold(), item["otherSystemId"]))


def evidence(record, label, system, star):
    campaign = record["campaign"]
    system_id, star_id = label["systemId"], label["starId"]
    bodies = [
        body | {"name": body.get("name") or f"Body #{body['bodyId']}"}
        for body in campaign["bodies"].values()
        if body["systemId"] == system_id and (star is None or body.get("starId") == star_id)
    ]
    bodies.sort(key=lambda item: (item["bodyClass"] or 0, item["name"].casefold(), item["bodyId"]))
    known_bodies = {body["bodyId"]: body["name"] for body in bodies}
    colonies = [
        colony | {"bodyName": known_bodies[colony["bodyId"]]}
        for colony in campaign.get("colonyRecords", campaign["colonies"]).values()
        if colony["systemId"] == system_id and colony.get("bodyId") in known_bodies
    ]
    colonies.sort(key=lambda item: (item["name"].casefold(), item["colonyId"]))
    stars = [item for item in campaign.get("stars", {}).values() if item["systemId"] == system_id]
    stars.sort(key=lambda item: (item.get("componentNumber") or 0, item["starId"]))
    coverage = campaign["coverage"]
    survey_count = sum(body["surveyed"] is True for body in bodies) if coverage.get("bodySurveys") else None
    planets = sum(body["bodyClass"] == 1 for body in bodies)
    moons = sum(body["bodyClass"] == 2 for body in bodies)
    charted = None
    if coverage.get("jumps"):
        charted = sum(
            point["systemId"] == system_id and point["charted"] is True and point["explored"] is False
            for point in campaign["jumpPoints"].values()
        )
    return label | {
        "system": system, "star": star, "stars": stars, "bodies": bodies, "colonies": colonies,
        "survey": {
            "planets": planets, "moons": moons, "otherBodies": len(bodies) - planets - moons,
            "surveyedBodies": survey_count, "totalBodies": len(bodies),
            "gravitationalSurveyComplete": system.get("gravitationalSurveyComplete"),
        },
        "connections": approved_connections(campaign, system_id),
        "chartedOnlyJumpPointCount": charted,
    }


def report_rows(conn, scope):
    if not table_exists(conn, "stellar_reports"):
        return []
    return conn.execute(
        """SELECT id, created_at, document FROM stellar_reports
            WHERE game_id = ? AND race_id = ? AND system_id = ? AND star_id IS ?
            ORDER BY created_at DESC, rowid DESC""", scope,
    ).fetchall()


def visible_reports(conn, record):
    if not table_exists(conn, "stellar_reports"):
        return
    campaign, settings = record["campaign"], record["settings"]
    names = report_titles.titles(conn, "stellar")
    rows = conn.execute(
        """SELECT id, system_id, star_id, created_at, document FROM stellar_reports
            WHERE game_id = ? AND race_id = ? ORDER BY created_at DESC, rowid DESC""",
        (campaign["gameId"], settings["raceId"]),
    )
    for row in rows:
        try:
            _scope, label, _system, _star = context(record, {"systemId": row["system_id"], "starId": row["star_id"]})
        except ArchiveError as exc:
            if exc.code == "selection_invalid":
                continue
            raise
        yield {
            "reportId": row["id"], "systemId": label["systemId"], "starId": label["starId"],
            "systemName": label["systemName"], "starName": label["starName"],
            "createdAt": row["created_at"], "document": json.loads(row["document"]), "title": names.get(row["id"]),
        }


def manifest(conn, record, request):
    from stellar_story import templates

    scope, target, _system, _star = context(record, request)
    reports = []
    names = report_titles.titles(conn, "stellar")
    for row in report_rows(conn, scope):
        document = json.loads(row["document"])
        files = conn.execute(
            """SELECT id, kind, name, mime_type, created_at FROM stellar_report_files
                WHERE report_id = ? ORDER BY kind DESC""", (row["id"],),
        )
        reports.append({
            "id": row["id"], "kind": target["targetKind"], "title": names.get(row["id"], document["title"]), "template": document["template"],
            "createdAt": row["created_at"], "gameDate": document["gameDate"],
            "reportIdentifier": document.get("reportIdentifier"), "classification": document.get("classification"),
            "provider": document["provider"], "model": document.get("model"),
            "authoredFromReportId": document.get("authoredFromReportId"),
            "manualImportNotice": document.get("manualImportNotice"),
            "files": [dossier.asset_manifest(asset) for asset in files],
        })
    pictures = artwork.manifest(conn, record, target)["artwork"]
    return {
        "target": target,
        "systemId": target["systemId"], "systemName": target["systemName"], "starId": target["starId"],
        "starName": target["starName"], "gameDate": target["gameDate"], "reportKind": target["targetKind"],
        "canGenerate": True, "latestReportId": reports[0]["id"] if reports else None,
        "reports": reports, "artwork": pictures,
        "reportClassification": branding.settings_profile(record)["classifications"]["exploration"],
        "providers": dossier.provider_manifest(dossier.preferences(record["settings"])),
        **templates(target),
    }


def prepare(conn, record, request):
    from stellar_story import compose_report, templates

    scope, label, system, star = context(record, request)
    if report_rows(conn, scope) and request.get("confirmRegeneration") is not True:
        raise ArchiveError("regeneration_confirmation_required", "Approve a new report revision before generating it.")
    available = templates(label)
    template = request.get("template") or available["defaultTemplate"]
    if not isinstance(template, str) or template not in {item["id"] for item in available["templates"]}:
        raise ArchiveError("input_invalid", "Choose a supported stellar report template.")
    provider = request.get("provider", "local")
    if provider not in ("local", "openai"):
        raise ArchiveError("input_invalid", "Choose a supported stellar report provider.")
    model = dossier.provider_model(record, "textModel") if provider == "openai" else None
    artwork_id = request.get("artworkId")
    picture = artwork.selected_image(conn, record, label["targetKind"], label["targetId"], artwork_id)
    target = evidence(record, label, system, star)
    conn.rollback()

    campaign = record["campaign"]
    approved = {key: campaign[key] for key in ("gameId", "gameName", "gameDate", "identity")}
    approved["raceId"] = scope[1]
    imprint = branding.allocate_report(record, "exploration", request.get("classification"))
    composed = compose_report(
        target=target, campaign=approved, report_metadata=imprint, template=template,
        provider=provider, model=model, artwork=picture, emblem=branding.emblem_bytes(record),
    )
    document = composed["document"]
    document["archiveIdentity"] = {"gameId": scope[0], "raceId": scope[1], "systemId": scope[2], "starId": scope[3]}
    if picture:
        document["artworkId"] = artwork_id
    name = document["title"] + " " + (document["gameDate"] or "Undated")
    return scope, document, [
        dossier.new_asset("pdf", name + ".pdf", composed["pdf"], "application/pdf", ".pdf"),
        dossier.new_asset("json", name + ".json", dossier.encode(document).encode("utf-8"), "application/json", ".json"),
    ]


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS stellar_reports (
        id TEXT PRIMARY KEY, game_id INTEGER NOT NULL, race_id INTEGER NOT NULL, system_id INTEGER NOT NULL,
        star_id INTEGER, created_at TEXT NOT NULL, document TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS stellar_report_files (
        id TEXT PRIMARY KEY, report_id TEXT NOT NULL, kind TEXT NOT NULL,
        name TEXT NOT NULL, mime_type TEXT NOT NULL, suffix TEXT NOT NULL, created_at TEXT NOT NULL,
        sha256 TEXT NOT NULL, payload BLOB NOT NULL
    )""")
    conn.execute("CREATE INDEX IF NOT EXISTS stellar_reports_by_target ON stellar_reports(game_id, race_id, system_id, star_id, created_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS stellar_report_files_by_report ON stellar_report_files(report_id)")


def save(conn, scope, document, assets):
    install(conn)
    report_id = uuid4().hex
    conn.execute("INSERT INTO stellar_reports VALUES (?, ?, ?, ?, ?, ?, ?)",
                 (report_id, *scope, dossier.timestamp(), dossier.encode(document)))
    for asset in assets:
        payload = asset["payload"]
        conn.execute("INSERT INTO stellar_report_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", (
            asset["id"], report_id, asset["kind"], asset["name"], asset["mimeType"], asset["suffix"],
            asset["createdAt"], sha256(payload).hexdigest(), payload,
        ))
    return report_id


def require_report(conn, scope, report_id):
    row = table_exists(conn, "stellar_reports") and conn.execute(
        """SELECT document FROM stellar_reports WHERE id = ? AND game_id = ? AND race_id = ? AND system_id = ? AND star_id IS ?""",
        (report_id, *scope),
    ).fetchone()
    if not row:
        raise ArchiveError("report_unavailable", "Select an existing report version for this celestial record.")
    return row


def report_document(conn, scope, report_id):
    report_id = report_titles.report_id({"reportId": report_id})
    return json.loads(require_report(conn, scope, report_id)["document"])


def rename(conn, record, request):
    report_id = report_titles.report_id(request)
    scope, _target, _system, _star = context(record, request)
    require_report(conn, scope, report_id)
    title = report_titles.save(conn, "stellar", report_id, request.get("title"))
    files = conn.execute("SELECT id, suffix FROM stellar_report_files WHERE report_id = ?", (report_id,)).fetchall()
    conn.executemany("UPDATE stellar_report_files SET name = ? WHERE id = ?", [
        (filename(title, asset["suffix"]), asset["id"]) for asset in files
    ])
    return manifest(conn, record, request)


def delete(conn, record, request):
    report_id = dossier.confirmed_report_id(request)
    scope, _target, _system, _star = context(record, request)
    require_report(conn, scope, report_id)
    files = [dict(row) for row in conn.execute(
        "SELECT id, suffix FROM stellar_report_files WHERE report_id = ?", (report_id,),
    )]
    conn.execute("DELETE FROM stellar_report_files WHERE report_id = ?", (report_id,))
    conn.execute("DELETE FROM stellar_reports WHERE id = ?", (report_id,))
    report_titles.remove(conn, "stellar", report_id)
    return manifest(conn, record, request), files


def file(conn, record, archive_dir, request):
    scope, _target, _system, _star = context(record, request)
    file_id = request.get("fileId")
    if not table_exists(conn, "stellar_reports") or not isinstance(file_id, str) or re.fullmatch("[0-9a-f]{32}", file_id) is None:
        raise ArchiveError("file_unavailable", "Select a validated file linked to this stellar report.")
    row = conn.execute("""
        SELECT f.* FROM stellar_report_files f JOIN stellar_reports r ON f.report_id = r.id
        WHERE f.id = ? AND r.game_id = ? AND r.race_id = ? AND r.system_id = ? AND r.star_id IS ?
    """, (file_id, *scope)).fetchone()
    if row is None:
        raise ArchiveError("file_unavailable", "Select a validated file linked to this stellar report.")
    return dossier.asset_manifest(row) | {"path": str(dossier.export_path(row, archive_dir))}
