"""Write and import reports for scoped stellar and directory records."""

import json

import academy_reports
import academy_story
import artwork
import branding
import colony_reports
import colony_story
import commander_reports
import commander_story
import dossier
import fleet_reports
import fleet_story
import report_authoring
import report_titles
import sector_reports
import sector_story
import ship_class_reports
import ship_class_story
import ship_reports
import ship_story
import stellar_reports
import stellar_story
from source import ArchiveError


SUBJECTS = {
    "fleet": (fleet_reports, fleet_story, "fleet", "military"),
    "ship": (ship_reports, ship_story, "ship", "military"),
    "ship-class": (ship_class_reports, ship_class_story, "class", "military"),
    "colony": (colony_reports, colony_story, "colony", "colonial"),
    "commander": (commander_reports, commander_story, "commander", "colonial"),
    "academy": (academy_reports, academy_story, "academy", "colonial"),
    "sector": (sector_reports, sector_story, "sector", "colonial"),
}


def resolve(conn, record, request):
    kind = request.get("reportKind")
    if kind == "stellar":
        scope, target, system, star = stellar_reports.context(record, request)
        return stellar_reports, scope, target, (system, star)
    if not isinstance(kind, str) or kind not in SUBJECTS:
        raise ArchiveError("selection_invalid", "Select a supported report subject.")
    module, _story, _name, _category = SUBJECTS[kind]
    scope, target, current = module.target(conn, record, request)
    return module, scope, target, current


def draft(conn, record, request):
    module, scope, target, _current = resolve(conn, record, request)
    report_id = request.get("reportId")
    if report_id is None:
        return report_authoring.editor_draft(default_title=target["title"])
    document = module.report_document(conn, scope, report_id)
    display_title = report_titles.titles(conn, request["reportKind"]).get(report_id)
    return report_authoring.editor_draft(document, display_title=display_title)


def new_document(conn, record, kind, module, scope, target, current):
    identity = {"gameId": scope[0], "raceId": scope[1]}
    if kind == "stellar":
        template = stellar_story.templates(target)["defaultTemplate"]
        system, star = current
        evidence = stellar_story.approved_facts(module.evidence(record, target, system, star), template)
        subject = {key: target[key] for key in ("systemId", "systemName", "starId", "starName")}
        identity.update(systemId=scope[2], starId=scope[3])
        report_type = "Star report" if star is not None else "System report"
    else:
        _module, story, noun, _category = SUBJECTS[kind]
        id_field, name_field = noun + "Id", noun + "Name"
        subject = {id_field: scope[2], name_field: target[name_field]}
        identity[id_field] = scope[2]
        template, report_type = story.TEMPLATE, story.REPORT_TYPE
        if current is not None:
            evidence = module.facts(record, target, current)
            if kind == "colony":
                evidence["surveyBiosphere"] = module.approved_survey(conn, record, evidence)
        else:
            prior = next(iter(module.report_rows(conn, scope)), None)
            evidence = json.loads(prior["document"])["evidence"] if prior is not None else {
                "name": target[name_field], "snapshotDate": target["gameDate"],
            }
            if kind == "sector" and prior is None:
                evidence["headquarters"] = target.get("headquarters")
    return subject | {
        "schemaVersion": 1, "kind": target["targetKind"], "targetKind": target["targetKind"],
        "targetId": target["targetId"], "gameDate": target["gameDate"], "template": template,
        "reportType": report_type, "subtitle": target["title"], "evidence": evidence,
        "archiveIdentity": identity,
    }


def edited_picture(conn, record, document):
    artwork_id = document.get("artworkId")
    if artwork_id is None:
        return None
    try:
        return artwork.selected_image(conn, record, document["targetKind"], document["targetId"], artwork_id,
                                      ship_class_id=document.get("evidence", {}).get("classId"))
    except ArchiveError as exc:
        if exc.code != "file_unavailable":
            raise
        return None


def prepare(conn, record, request, *, fields, imported=None):
    kind = request.get("reportKind")
    module, scope, target, current = resolve(conn, record, request)
    source_id = request.get("sourceReportId")
    if source_id is not None and imported is not None:
        raise ArchiveError("input_invalid", "Import the report as a separate revision.")
    original = module.report_document(conn, scope, source_id) if source_id is not None else None
    if original is None:
        document = new_document(conn, record, kind, module, scope, target, current)
        picture = None
    else:
        document = original.copy()
        picture = edited_picture(conn, record, document)
        for key in ("artworkSourceReportId", "manualImportNotice"):
            document.pop(key, None)
        if picture is None:
            document.pop("artworkId", None)
        document["authoredFromReportId"] = source_id

    if kind == "stellar":
        category = "exploration"
    elif kind in ("commander", "academy"):
        category = module.classification(original["evidence"] if original else target)
    else:
        category = SUBJECTS[kind][3]
    conn.rollback()
    imprint = branding.allocate_report(record, category, original.get("classification") if original else None)
    brand, identity = imprint["branding"], imprint["civilisationIdentity"]
    composition = "Imported report" if imported is not None else "Manually written report"
    document.update(imprint | fields | {
        "headline": fields["title"], "generatedAtUtc": dossier.timestamp(),
        "provider": "imported" if imported is not None else "manual", "model": None,
        "provenance": {"composition": composition}, "briefing": [],
        "issuer": brand.get("name") or identity.get("raceTitle") or "Galactic Exploration Archive",
        "directorate": brand.get("department") or brand.get("organisation") or "Galactic Exploration Archive",
    })
    if imported is not None and imported.notice:
        document["manualImportNotice"] = imported.notice
    files = report_authoring.pdf_and_json(document, picture=picture, emblem=branding.emblem_bytes(record), imported=imported)
    return module, scope, document, files
