"""Frozen Xenology editions and art, scoped to one observing civilisation."""

from hashlib import sha256
import json
import re
from uuid import uuid4

import ai_provider
from archive_labels import filename
import artwork
import branding
import dossier
from history import table_exists
import notifications
import report_authoring
import report_titles
from source import ArchiveError
import xeno_creative


def _scope(record, key):
    return record["campaign"]["gameId"], record["settings"]["raceId"], key


def _album(scope):
    return *scope[:2], "xeno", scope[2]


def counts(conn, record, entry_id):
    scope = _scope(record, entry_id)
    reports = conn.execute("""SELECT COUNT(*) FROM xeno_reports
        WHERE game_id=? AND race_id=? AND entry_id=?""", scope).fetchone()[0] if table_exists(conn, "xeno_reports") else 0
    pictures = conn.execute("""SELECT COUNT(*) FROM record_artwork
        WHERE game_id=? AND race_id=? AND target_kind=? AND target_id=?""",
        _album(scope)).fetchone()[0] if table_exists(conn, "record_artwork") else 0
    return reports, pictures


def _save(conn, scope, document, files):
    conn.execute("""CREATE TABLE IF NOT EXISTS xeno_reports (
        id TEXT PRIMARY KEY, game_id INTEGER NOT NULL, race_id INTEGER NOT NULL, entry_id TEXT NOT NULL,
        created_at TEXT NOT NULL, document TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS xeno_report_files (
        id TEXT PRIMARY KEY, report_id TEXT NOT NULL, kind TEXT NOT NULL, name TEXT NOT NULL,
        mime_type TEXT NOT NULL, suffix TEXT NOT NULL, created_at TEXT NOT NULL,
        sha256 TEXT NOT NULL, payload BLOB NOT NULL
    )""")
    conn.execute("""CREATE INDEX IF NOT EXISTS xeno_reports_by_entry
        ON xeno_reports(game_id, race_id, entry_id, created_at DESC)""")
    conn.execute("CREATE INDEX IF NOT EXISTS xeno_files_by_report ON xeno_report_files(report_id)")
    identifier = uuid4().hex
    conn.execute("INSERT INTO xeno_reports VALUES (?, ?, ?, ?, ?, ?)",
                 (identifier, *scope, dossier.timestamp(), dossier.encode(document)))
    conn.executemany("INSERT INTO xeno_report_files VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)", [
        (asset["id"], identifier, asset["kind"], asset["name"], asset["mimeType"], asset["suffix"],
         asset["createdAt"], sha256(asset["payload"]).hexdigest(), asset["payload"]) for asset in files
    ])
    return identifier


def _document(conn, scope, report_id):
    identifier = report_titles.report_id({"reportId": report_id})
    row = conn.execute("""SELECT document FROM xeno_reports
        WHERE game_id=? AND race_id=? AND entry_id=? AND id=?""",
        (*scope, identifier)).fetchone() if table_exists(conn, "xeno_reports") else None
    if not row:
        raise ArchiveError("report_unavailable", "Select a report from this Xenology entry.")
    return json.loads(row[0])


def _entry(conn, record, request):
    import xenology

    key = request.get("entryId")
    if not isinstance(key, str) or not key:
        raise ArchiveError("selection_invalid", "Select a Xenology entry.")
    return xenology.detail(conn, record, key)


def manifest(conn, record, request, entry=None):
    entry = entry or _entry(conn, record, request)
    scope = _scope(record, entry["id"])
    reports = []
    if table_exists(conn, "xeno_reports"):
        titles = report_titles.titles(conn, "xeno")
        rows = conn.execute("""SELECT id, created_at, document FROM xeno_reports
            WHERE game_id=? AND race_id=? AND entry_id=? ORDER BY created_at DESC, rowid DESC""", scope)
        for row in rows:
            doc = json.loads(row["document"])
            files = conn.execute("""SELECT id, kind, name, mime_type, created_at FROM xeno_report_files
                WHERE report_id=? ORDER BY kind DESC""", (row["id"],))
            reports.append({
                "id": row["id"], "createdAt": row["created_at"], "title": titles.get(row["id"], doc["title"]),
                "review": doc["entryVersion"] != entry["version"], "canIllustrate": bool(doc["sections"]),
                "files": [dossier.asset_manifest(item) for item in files],
                **{key: doc.get(key) for key in ("provider", "model", "reportIdentifier", "reportType",
                                               "classification", "gameDate", "artworkId", "manualImportNotice")},
            })
    images = artwork.artwork_items(conn, _album(scope))
    for item in images:
        item["review"] = item["settings"].get("entryVersion") != entry["version"]
    return {
        "target": {"title": entry["name"]}, "reports": reports, "artwork": images,
        "version": entry["version"], "reportTypes": xeno_creative.report_types(entry),
        "artTypes": xeno_creative.art_types(entry),
        "providers": dossier.provider_manifest(dossier.preferences(record["settings"])),
        "reportClassification": branding.settings_profile(record)["classifications"]["diplomatic"],
    }


def _file(conn, scope, directory, request):
    file_id = request.get("fileId")
    if not isinstance(file_id, str) or not re.fullmatch(r"[0-9a-f]{32}", file_id):
        raise ArchiveError("file_unavailable", "Select a file from this Xenology entry.")
    row = conn.execute("""SELECT f.* FROM xeno_report_files f JOIN xeno_reports r ON r.id=f.report_id
        WHERE r.game_id=? AND r.race_id=? AND r.entry_id=? AND f.id=?""",
        (*scope, file_id)).fetchone() if table_exists(conn, "xeno_reports") else None
    if row is None:
        row = artwork.scoped_file(conn, _album(scope), file_id)
    return dossier.asset_manifest(row) | {"path": str(dossier.export_path(row, directory))}


def _picture(conn, scope, file_id):
    row = artwork.scoped_file(conn, _album(scope), file_id)
    if sha256(row["payload"]).hexdigest() != row["sha256"]:
        raise ArchiveError("file_unavailable", "The stored artwork failed its integrity check.")
    return row["payload"], row["mime_type"]


def _brief(request, types, field):
    choice = request.get(field)
    if choice not in types:
        raise ArchiveError("input_invalid", "Choose a supported subject for this Xenology entry.")
    notes = request.get("notes", "")
    if not isinstance(notes, str) or "\0" in notes or len(notes) > 500:
        raise ArchiveError("input_invalid", "Use up to 500 characters for additional direction.")
    return choice, notes.strip()


def _art_context(conn, scope, entry, request):
    source = request.get("sourceReportId")
    doc = _document(conn, scope, source) if source else None
    # An earlier edition may predate reclassification. Its plate belongs to that edition.
    evidence = doc["evidence"] if doc else entry
    return evidence, doc


def _read(conn, record, scope, entry, request):
    action = request.get("action", "manifest")
    if action == "manifest":
        return manifest(conn, record, request, entry)
    if action == "draft":
        report_id = request.get("reportId")
        doc = _document(conn, scope, report_id) if report_id else None
        return report_authoring.editor_draft(doc, default_title=entry["name"][:160],
                                             display_title=report_titles.titles(conn, "xeno").get(report_id))
    if action == "reportPrompt":
        kind, notes = _brief(request, xeno_creative.report_types(entry), "reportType")
        return {"prompt": xeno_creative.report_prompt(record, entry, kind, notes)}
    if action == "artPrompt":
        evidence, doc = _art_context(conn, scope, entry, request)
        kind, notes = _brief(request, xeno_creative.art_types(evidence), "artType")
        return {"prompt": xeno_creative.art_prompt(record, evidence, kind, notes, report=doc)}
    if action == "artTypes":
        evidence, _doc = _art_context(conn, scope, entry, request)
        return {"artTypes": xeno_creative.art_types(evidence)}
    raise ArchiveError("input_invalid", "Choose a Xenology report or artwork action.")


def _snapshot(entry):
    # Keep the player-facing evidence and lore, never image data or file paths.
    if entry.get("kind") in xeno_creative.CLASS_DOSSIERS:
        # A class has its own history. Only the link back to the contact
        # belongs in this edition, never the parent's other observations.
        evidence = {key: entry[key] for key in (
            "id", "parentId", "kind", "name", "classification", "classificationLabel", "stale", "version",
        ) if key in entry}
        evidence["related"] = xeno_creative.class_parent(entry)
        evidence["sections"] = []
        for section in entry.get("sections", []):
            rows = [{key: row[key] for key in ("label", "value", "status") if key in row}
                    for row in xeno_creative.class_rows(section)]
            evidence["sections"].append({"title": section["title"], "rows": rows})
        evidence["timeline"] = [
            {key: event[key] for key in ("kind", "date", "text") if key in event}
            for event in entry.get("timeline", [])
        ]
        return evidence
    evidence = {key: entry[key] for key in (
        "id", "kind", "name", "classification", "classificationLabel", "automatic", "assigned", "manual", "customLabel",
        "sections", "timeline", "lore", "stale", "version", "related",
    ) if key in entry}
    if assessment := entry.get("assessment"):
        evidence["assessment"] = {key: assessment[key] for key in (
            "status", "candidate", "label", "reasons", "limits", "alternatives", "references", "requirements",
        ) if key in assessment}
        if "profiles" in assessment:
            profiles = []
            for row in assessment["profiles"]:
                profile = {key: row[key] for key in ("code", "label", "verdict", "score", "support", "against")
                           if key in row}
                if "categories" in row:
                    profile["categories"] = [
                        {key: group[key] for key in ("label", "score", "support", "against") if key in group}
                        for group in row["categories"]
                    ]
                profiles.append(profile)
            evidence["assessment"]["profiles"] = profiles
    if encounters := entry.get("encounters"):
        evidence["encounters"] = {key: encounters[key] for key in ("first", "last", "count", "systems", "summary")
                                  if key in encounters}
        evidence["encounters"]["history"] = [
            {key: item[key] for key in ("date", "text") if key in item} for item in encounters.get("history", [])
        ]
    return evidence


def _prepare_report(conn, record, scope, entry, operation, request):
    source = request.get("sourceReportId")
    original = _document(conn, scope, source) if source else None
    illustration = request.get("artworkId")
    picture = _picture(conn, scope, illustration)[0] if illustration else None
    action = "import" if operation == "importXenoReport" else request.get("action", "generate")
    if action not in ("generate", "manual", "illustrate", "import") or (
        action == "import" and operation != "importXenoReport"
    ):
        raise ArchiveError("input_invalid", "Choose a writing method for this report.")
    if original and action not in ("illustrate", "manual"):
        raise ArchiveError("input_invalid", "Only editing or illustrating a revision can reuse earlier evidence.")
    if action in ("generate", "illustrate") and counts(conn, record, entry["id"])[0] and request.get("confirmRegeneration") is not True:
        raise ArchiveError("regeneration_confirmation_required", "Confirm adding another report revision.")

    classification = original.get("classification") if original else request.get("classification")
    imprint = branding.allocate_report(record, "diplomatic", classification)
    imported = None
    model = None
    conn.rollback()
    if action == "illustrate":
        if not original or not picture or not original["sections"]:
            raise ArchiveError("input_invalid", "Choose an editable report and a gallery image.")
        doc = original | {"reportIdentifier": imprint["reportIdentifier"], "artworkSourceReportId": source}
    else:
        if action == "manual":
            fields = report_authoring.write_fields(request)
            provider = "manual"
            kind = original["reportType"] if original else "Xenology report"
        elif action == "import":
            if picture:
                raise ArchiveError("input_invalid", "Add artwork in a separate illustrated revision.")
            imported = report_authoring.import_file(request.get("filePath"))
            fields = imported.fields
            provider, kind = "imported", "Imported Xenology report"
        else:
            kind, notes = _brief(request, xeno_creative.report_types(entry), "reportType")
            provider = request.get("provider", "local")
            if provider not in ("local", "openai"):
                raise ArchiveError("input_invalid", "Choose local writing or OpenAI.")
            if provider == "openai":
                model = dossier.provider_model(record, "textModel")
            result = xeno_creative.generate_report(record, entry, kind, provider, notes)
            fields = report_authoring.write_fields({
                "title": result["title"],
                "sections": [{"title": part["title"], "kind": part.get("kind", "account"),
                              "paragraphs": report_authoring.PARAGRAPH_BREAK.split(part["text"])}
                             for part in result["sections"]],
            })
        # Editing a historical report should not silently replace its evidence with present data.
        evidence = original["evidence"] if original else _snapshot(entry)
        date = original["gameDate"] if original else record["campaign"].get("gameDate")
        profile = imprint["branding"]
        doc = imprint | fields | {
            "schemaVersion": 1, "kind": "xeno", "reportType": kind, "provider": provider, "model": model,
            "entryVersion": evidence["version"], "gameDate": date,
            "issuer": profile["name"] or "Galactic Exploration Archive",
            "directorate": profile["department"] or profile["organisation"] or "Xenology",
            "subtitle": " · ".join(filter(None, (evidence["name"], evidence.get("classificationLabel"), date))),
            "evidence": evidence,
            "archiveIdentity": {"gameId": scope[0], "raceId": scope[1], "entryId": entry["id"]},
        }
        if original:
            doc["authoredFromReportId"] = source
        if imported and imported.notice:
            doc["manualImportNotice"] = imported.notice
    doc["generatedAtUtc"] = dossier.timestamp()
    if illustration:
        doc["artworkId"] = illustration
    files = report_authoring.pdf_and_json(doc, picture=picture, emblem=branding.emblem_bytes(record), imported=imported)
    return doc, files


def _prepare_art(conn, record, scope, entry, operation, request):
    evidence, source = _art_context(conn, scope, entry, request)
    settings = {"entryVersion": evidence["version"], "gameDate": record["campaign"].get("gameDate")}
    if source:
        settings.update(sourceReportId=request["sourceReportId"], sourceReportTitle=source["title"])
    model = None
    if operation == "importXenoArtwork":
        path, content = dossier.import_bytes(request.get("filePath"), artwork.ALLOWED_SUFFIXES)
        name = path.stem
        settings.update(method="imported")
        prompt = dossier.prompt_text(request.get("prompt"))
    else:
        if request.get("action", "generate") != "generate" or request.get("provider", "openai") != "openai":
            raise ArchiveError("input_invalid", "Choose OpenAI to generate an image, or import artwork.")
        if counts(conn, record, entry["id"])[1] and request.get("confirmRegeneration") is not True:
            raise ArchiveError("regeneration_confirmation_required", "Confirm adding another gallery image.")
        kind, notes = _brief(request, xeno_creative.art_types(evidence), "artType")
        model = dossier.provider_model(record, "imageModel")
        prompt = xeno_creative.art_prompt(record, evidence, kind, notes, report=source)
        size, quality = request.get("size", "1536x1024"), request.get("quality", "medium")
        reference = request.get("referenceId")
        references = [_picture(conn, scope, reference)] if reference else []
        if reference:
            settings["referenceId"] = reference
            guidance = "\nKeep visual continuity with the supplied reference, adapting the setting to the new subject."
            prompt = prompt[:4000 - len(guidance)] + guidance
        conn.rollback()
        try:
            generated = ai_provider.generate_artwork(prompt, model=model, size=size, quality=quality, references=references)
        except ai_provider.AIProviderError as exc:
            raise ArchiveError(exc.code, str(exc)) from exc
        content = generated["image_bytes"]
        name = f"{evidence['name'][:105]} · {kind}"
        model = generated["model"]
        settings.update(method="generated", provider=generated["provider"], requestId=generated.get("request_id"),
                        styleLabel=kind, size=size, quality=generated.get("quality") or quality)
    suffix, mime, width, height = dossier.verify_art(content)
    settings.update(width=width, height=height)
    return dossier.new_asset("artwork", filename(name, suffix), content, mime, suffix,
                             model=model, prompt=prompt, settings=settings)


def _edit_saved(conn, scope, operation, request):
    """Rename display metadata or remove one original. Frozen editions keep their own files."""
    if operation.endswith("Artwork"):
        row = artwork.scoped_file(conn, _album(scope), request.get("fileId"))
        if operation == "deleteXenoArtwork":
            dossier.confirm_artwork_deletion(request)
            conn.execute("DELETE FROM record_artwork WHERE id=?", (row["id"],))
            return [{"id": row["id"], "suffix": row["suffix"]}]
        name, details = dossier.renamed_artwork(request, row)
        conn.execute("UPDATE record_artwork SET name=?, details=? WHERE id=?", (name, details, row["id"]))
        return []
    deleting = operation == "deleteXenoReport"
    report_id = dossier.confirmed_report_id(request) if deleting else report_titles.report_id(request)
    _document(conn, scope, report_id)
    files = conn.execute("SELECT id, suffix FROM xeno_report_files WHERE report_id=?", (report_id,)).fetchall()
    if deleting:
        conn.execute("DELETE FROM xeno_report_files WHERE report_id=?", (report_id,))
        conn.execute("DELETE FROM xeno_reports WHERE id=?", (report_id,))
        notifications.dismiss_report(conn, report_id)
        report_titles.remove(conn, "xeno", report_id)
        return files
    title = report_titles.save(conn, "xeno", report_id, request.get("title"))
    conn.executemany("UPDATE xeno_report_files SET name=? WHERE id=?",
                     [(filename(title, row["suffix"]), row["id"]) for row in files])
    notifications.rename_report(conn, report_id, title)
    return []


def handle(archive, operation, request):
    """Keep hosted work outside the write transaction. Reject a changed record before saving."""
    from archive import purge_asset_previews

    deleting = operation in ("deleteXenoReport", "deleteXenoArtwork")
    renaming = operation in ("saveXenoReport", "saveXenoArtwork") and request.get("action") == "rename"
    with archive.connect() as conn:
        revision, record = archive.read_record(conn)
        archive.require_record(record)
        entry = _entry(conn, record, request)
        scope = _scope(record, entry["id"])
        if operation == "xenoFile":
            return _file(conn, scope, archive.file.parent, request)
        if request.get("version", entry["version"]) != entry["version"]:
            raise ArchiveError("archive_conflict", "This dossier has changed. Reopen the entry before continuing.")
        if operation == "xenoReports":
            return _read(conn, record, scope, entry, request)
        if not (deleting or renaming):
            if operation in ("saveXenoReport", "importXenoReport"):
                document, files = _prepare_report(conn, record, scope, entry, operation, request)
            elif operation in ("saveXenoArtwork", "importXenoArtwork"):
                asset = _prepare_art(conn, record, scope, entry, operation, request)
            else:
                raise ArchiveError("input_invalid", "Choose a supported Xenology action.")
    with archive.connect(write=True) as conn:
        archive.assert_revision(conn, revision)
        if deleting or renaming:
            removed = _edit_saved(conn, scope, operation, request)
        elif operation.endswith("Report"):
            identifier = _save(conn, scope, document, files)
            notifications.add(conn, "report-complete", "Xenology report saved", document["title"], key=identifier,
                              action={"kind": "xenology", "entryId": entry["id"], "reportId": identifier,
                                      "label": "Open Xenology"})
        else:
            artwork.save(conn, _album(scope), asset)
        archive.save_record(conn, revision, record)
        result = manifest(conn, record, request, entry)
    if deleting:
        purge_asset_previews(archive.file.parent, removed)
        result["removedFileIds"] = [row["id"] for row in removed]
    return result
