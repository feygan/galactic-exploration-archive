"""Player-visible intelligence, persistent interpretations and effective relationships.

The source snapshot is immutable between imports. Only player decisions, historical
observations and lore are persisted separately. Every projection computes both ends
of each relationship, including queries for reports, search and generation.
"""
from base64 import b64encode
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from uuid import uuid4

import dossier
import notifications
import science_history
import xeno_assessment
import xeno_encounters
from source import ArchiveError


CLASSES = {
    "unknown": "Unidentified contact", "npr": "NPR · level unknown",
    "preindustrial": "Pre-industrial NPR", "industrial": "Industrial NPR",
    "minor": "Minor Trans-Newtonian NPR", "major": "Major Trans-Newtonian NPR",
    "player": "Other player civilisation", "lost-colony": "Lost colony",
    "precursor": "Precursors", "swarm": "Star Swarm", "invader": "Invaders",
    "rakhas": "Rakhas", "raider": "Aether Raiders", "ancient": "Ancients",
    "other": "Unknown special entity", "custom": "Custom classification",
    "species": "Species", "derived": "Genetically derived species",
    "ruin": "Lost civilisation",
}
SPECIAL = {"precursor", "swarm", "invader", "rakhas", "raider", "ancient"}
GROUPS = dict.fromkeys(CLASSES, "civilisations")
GROUPS.update(dict.fromkeys(SPECIAL | {"other", "custom"}, "special"))
GROUPS.update(unknown="unidentified", species="species", derived="species", ruin="lost")
LORE_SOURCES = {"local": "Local interpretation", "openai": "OpenAI interpretation", "manual": "Player defined"}


def _digest(value):
    return sha256(json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                             separators=(",", ":")).encode()).hexdigest()


def _scope(record):
    c = record["campaign"]
    return f"{c['gameId']}:{c['startYear']}:{c['identity']['raceId']}"


def _load(conn, record):
    if conn is not None and conn.execute(
        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='xeno_register'"
    ).fetchone():
        row = conn.execute("SELECT document FROM xeno_register WHERE scope=?", (_scope(record),)).fetchone()
        if row:
            return json.loads(row[0])
    return {"profiles": {}, "manual": {}, "history": {}, "retired": {}, "links": {}}


def _save(conn, record, register):
    conn.execute("CREATE TABLE IF NOT EXISTS xeno_register (scope TEXT PRIMARY KEY, document TEXT NOT NULL)")
    conn.execute("""INSERT INTO xeno_register (scope,document) VALUES (?,?)
                    ON CONFLICT(scope) DO UPDATE SET document=excluded.document
                    WHERE document <> excluded.document""", (_scope(record), dossier.encode(register)))


def _picture(root, folder, filename):
    """Only accept revealed local bitmaps in the two Aurora artwork directories."""
    if not isinstance(filename, str) or not filename or any(c in filename for c in "\\/:\0"):
        return None
    if Path(filename).suffix.lower() not in (".bmp", ".png", ".jpg", ".jpeg", ".webp"):
        return None
    from PIL import Image
    try:
        path = root / folder / filename
        if path.resolve(strict=True) != path or not path.is_file() or path.stat().st_size > 12_000_000:
            return None
        with Image.open(path, formats=["BMP", "PNG", "JPEG", "WEBP"]) as image:
            if image.width * image.height > 16_000_000:
                return None
            image.thumbnail((300, 240) if folder == "Races" else (96, 72))
            out = BytesIO()
            image.convert("RGB").save(out, format="JPEG", quality=86)
            return "data:image/jpeg;base64," + b64encode(out.getvalue()).decode("ascii")
    except (OSError, RuntimeError, ValueError, Image.DecompressionBombError):
        return None


def observe(source, campaign):
    import xeno_source
    items = xeno_source.snapshot(source, campaign)
    cache = {}
    for row in items.values():
        for key, folder in (("portrait", "Races"), ("flag", "Flags")):
            name = row.pop(key + "File", None)
            if name:
                if (folder, name) not in cache:
                    cache[folder, name] = _picture(source.path.parent, folder, name)
                if cache[folder, name]:
                    row[key] = cache[folder, name]
    campaign["xenology"] = items


def _log(register, key, date, text, *, assessment=False, basis=""):
    events = register["history"].setdefault(key, [])
    event = {"date": date, "text": text}
    if key.startswith(("ship-class:", "ground-class:")):
        event["kind"] = "archive"
    if assessment:
        event["kind"] = "assessment"
        if basis:
            event["basis"] = basis
    if not events or events[-1] != event:
        events.append(event)


def _record_changes(register, key, old, new, date):
    """Keep dated observations even after contact expiry, transfer or renaming."""
    if old["name"] != new["name"]:
        _log(register, key, date, f"Recorded name changed from {old['name']} to {new['name']}.")
    if old.get("classification") != new.get("classification"):
        _log(register, key, date, "Aurora identification changed to " + CLASSES[new["classification"]] + ".")
    prior = {s["title"]: s["rows"] for s in old.get("sections", [])}
    current = {s["title"]: s["rows"] for s in new.get("sections", [])}
    for title in sorted(prior.keys() | current.keys()):
        if prior.get(title) == current.get(title):
            continue
        if title in ("Current contacts", "Known ships"):
            _log(register, key, date, f"{title} updated. {len(current.get(title, []))} observations on file.")
        else:
            before = {(r["label"], r["value"]) for r in prior.get(title, [])}
            after = {(r["label"], r["value"]) for r in current.get(title, [])}
            for name, value in sorted(after - before):
                _log(register, key, date, f"{title} · {name} · {value}")
            if before and not after:
                _log(register, key, date, f"{title} no longer current.")
    existing = {(i["date"], i["text"]) for i in new.get("timeline", [])}
    history = register["history"].setdefault(key, [])
    existing.update((i["date"], i["text"]) for i in history)
    history.extend(i for i in old.get("timeline", []) if (i["date"], i["text"]) not in existing)


def _judgement(result):
    if not result:
        return ""
    label = result["label"] or " or ".join(result["alternatives"])
    return result["status"] + (f" · {label}" if label else "")


def _assess(source, profile, surroundings, *, manual=False, stale=False):
    return xeno_assessment.assess(source, CLASSES, surroundings,
                                  assigned=profile.get("classification"),
                                  custom=profile.get("customLabel") or source.get("customLabel"),
                                  manual=manual, stale=stale)


def _own_species(campaign):
    if "xenoOwnSpecies" in campaign:
        return set(campaign["xenoOwnSpecies"])
    # Before the first Sync on an older archive we can still identify a
    # unique capital settlement and its resident descendants. Don't infer
    # ownership from a similar name or simply living on the same world.
    capitals = {(c["systemId"], c["bodyId"], c["name"])
                for c in campaign.get("colonyRecords", {}).values() if c.get("capital")}
    if not capitals:
        return set()
    native, children = set(), defaultdict(set)
    entries = campaign.get("xenology", {})
    foreign = {key for e in entries.values() if e["kind"] == "race" for key in e["links"]}
    for key, entry in entries.items():
        if entry["kind"] != "species":
            continue
        sites = {(r.get("systemId"), r.get("bodyId"), r["label"])
                 for s in entry["sections"] if s["title"] == "Settlement history" for r in s["rows"]}
        if sites & capitals:
            native.add(key)
        if sites and key not in foreign and entry["classification"] == "derived":
            for parent in entry["links"]:
                children[parent].add(key)
    if len(native) != 1:
        return set()
    pending = list(native)
    while pending:
        descendants = children[pending.pop()] - native
        native.update(descendants)
        pending.extend(descendants)
    return native


def _sync_cards(register, old, item, date):
    """A vanished class keeps its card and its original report target."""
    former = {c["id"]: c for c in (old or {}).get("classCards", [])}
    for card in item.get("classCards", []):
        key = card["id"]
        if prior := former.pop(key, None):
            if prior.get("stale"):
                _log(register, key, date, "Class record restored.")
            if prior != card:
                _record_changes(register, key, prior, card, date)
        elif not card["timeline"]:
            _log(register, key, date, "First recorded in the archive.")
    if former:
        rows = []
        for key, prior in former.items():
            if not prior.get("stale"):
                _log(register, key, date, "Class absent from the update. Last known details retained.")
            item.setdefault("classCards", []).append(prior | {"stale": True})
            rows.append({"label": prior["name"], "value": CARD_LABELS[prior["kind"]],
                         "status": "Outdated", "cardId": key})
        item["sections"].append({"title": "Earlier class observations", "rows": rows})


def synchronise(conn, record, previous=None):
    register = _load(conn, record)
    campaign = record["campaign"]
    date = campaign["gameDate"]
    current = campaign.get("xenology", {})
    former = (previous or {}).get("xenology", {})
    # A change of capital or the loss of the last colony must not bring back
    # a previously identified player species as a last-known alien.
    if "xenoOwnSpecies" in campaign:
        campaign["xenoOwnSpecies"] = sorted(set(campaign["xenoOwnSpecies"]).union(
            _own_species(previous or {})))
    before = xeno_assessment.context(previous, register["profiles"], register["retired"]) if previous else None
    for key in former.keys() - current.keys():
        retired = former[key].copy()
        if observed := retired.get("_observed"):
            retired["_observed"] = observed | {"live": {}, "sampled": None}
        register["retired"][key] = retired
        _log(register, key, date, "Absent from this intelligence update. Last known details retained.")
    # Update all physical observations before making any comparisons. The
    # result must not depend on the order of rows in Aurora.
    for key, item in current.items():
        if item["kind"] == "race":
            old = former.get(key) or register["retired"].get(key)
            _sync_cards(register, old, item, date)
            xeno_assessment.remember(item, old, campaign)
            xeno_encounters.record(item, old, campaign)
    surroundings = xeno_assessment.context(campaign, register["profiles"], register["retired"])
    for key, item in current.items():
        old = register["retired"].pop(key, None)
        if old:
            _log(register, key, date, "Contact record restored.")
        old = former.get(key, old)
        profile = register["profiles"].get(key, {})
        if item["kind"] == "race":
            prior = _judgement(_assess(old, profile, before or surroundings)) if old else ""
            result = _assess(item, profile, surroundings)
            now = _judgement(result)
            if prior != now and (prior or now != "Unidentified"):
                change = f"{prior} → {now}" if prior else now
                _log(register, key, date, "Intelligence assessment · " + change, assessment=True,
                     basis=" ".join((result["reasons"] or result["limits"])[:3]))
        if old and old != item:
            _record_changes(register, key, old, item, date)
        if key not in campaign.get("xenoOwnSpecies", []) and _conflict(profile, item["classification"]):
            notifications.add(conn, "xenology", "Check Xenology classification",
                              f"Aurora now identifies {item['name']} as {CLASSES[item['classification']]}. "
                              "Your assignment remains in use.",
                              key=f"{_scope(record)}:{key}:{item['classification']}:{profile['classification']}",
                              action={"kind": "xenology", "entryId": key, "label": "Review classification"})
    _save(conn, record, register)


def _ruin_records(conn, record):
    """Read the same effective assignment and released fragments that Science shows."""
    science = science_history.science_catalogue(conn, record)
    sites = defaultdict(list)
    constructs = defaultdict(list)
    for item in science["ruins"]:
        if item.get("civilisationKey"):
            sites[item["civilisationKey"]].append(item)
    for item in science["constructs"]:
        constructs[item["bodyId"]].append(item)
    for civilisation in science["civilisations"]:
        code = civilisation["civilisationKey"]
        rows, notes, timeline = [], [], []
        for item in sites[code]:
            location = {"bodyId": item["bodyId"], "systemId": item["systemId"]}
            world = item["bodyName"] or f"Body {item['bodyId']}"
            rows.append({"label": world, "value": f"{item['systemName']} · {item['stage']}",
                         "status": "Player defined" if item.get("assigned") else "Confirmed", **location})
            for construct in constructs[item["bodyId"]]:
                rows.append({"label": f"Construct on {world}", "value": construct["stage"],
                             "status": "Observed", **location})
            for fragment in item["fragments"]:
                notes.append({"label": fragment["title"], "value": fragment["text"], "status": "Suspected", **location})
            timeline.extend({"date": i["date"], "text": f"{world} · {i['text']}"} for i in item["timeline"])
        if sites[code]:
            notes.extend({"label": k.capitalize(), "value": v, "status": "Suspected"}
                         for k, v in sites[code][0].get("lore", {}).items() if isinstance(v, str))
        sections = [{"title": "Archaeological sites", "rows": rows}]
        if notes:
            sections.append({"title": "Archaeological interpretations", "rows": notes})
        yield {"id": "ruin:" + code, "kind": "ruin", "name": civilisation["civilisation"],
               "classification": "ruin", "links": [], "sections": sections, "timeline": timeline}


def _conflict(profile, code):
    return (profile.get("classification") and code not in ("unknown", "other", "npr", profile["classification"])
            and code != profile.get("original"))


def _pair(first, second):
    return "|".join(sorted((first, second)))


def _relations(entries, register):
    """Rebuild edges from visible evidence and explicit two-way decisions only."""
    edges = set()
    for key, entry in entries.items():
        for target in entry["links"]:
            if target not in entries or target == key:
                continue
            other = entries[target]
            # Never merge populations by matching names, portraits or merely
            # having the same class. Keep the true original for restoration.
            if (entry["classification"] in SPECIAL and other["kind"] == "species"
                    and entry["assigned"] and entry["classification"] != entry["automatic"]
                    and other["classification"] != entry["classification"]):
                continue
            edges.add(_pair(key, target))
    # An independently identified Ancient contact can be cross-referenced
    # to known Ancient constructs. Guardians are not necessarily the builders.
    ancient = [i for i, e in entries.items() if e["kind"] == "race" and e["classification"] == "ancient"]
    if len(ancient) == 1:
        for key, e in entries.items():
            if (e["kind"] == "ruin" and e["classification"] in {"ancient", "ruin"}
                    and any(row["label"].startswith("Construct on ") for s in e["sections"] for row in s["rows"])
                    and not any(row["status"] == "Player defined" for s in e["sections"] for row in s["rows"])):
                edges.add(_pair(key, ancient[0]))
    for pair, decision in register["links"].items():
        a, b = pair.split("|")
        if a not in entries or b not in entries or a == b:
            continue
        if decision:
            edges.add(pair)
        else:
            edges.discard(pair)
    for e in entries.values():
        e["links"] = []
    for pair in sorted(edges):
        a, b = pair.split("|")
        entries[a]["links"].append(b)
        entries[b]["links"].append(a)
    return edges


def _entries(conn, record, register):
    import xeno_creative
    baseline = {**register["retired"], **record["campaign"].get("xenology", {}), **register["manual"]}
    for key in _own_species(record["campaign"]):
        baseline.pop(key, None)
    baseline.update((s["id"], s) for s in _ruin_records(conn, record))
    entries = {}
    surroundings = xeno_assessment.context(record["campaign"], register["profiles"], register["retired"])
    for key, source in baseline.items():
        profile = register["profiles"].get(key, {})
        natural = source["classification"]
        code = profile.get("classification", natural)
        custom = profile.get("customLabel", source.get("customLabel", "")) if code == "custom" else ""
        entry = source | {
            "automatic": natural, "classification": code, "classificationLabel": custom or CLASSES[code],
            "customLabel": custom, "name": profile.get("name", source["name"]),
            "assigned": "classification" in profile, "manual": key in register["manual"],
            "stale": key in register["retired"], "lore": {},
            "timeline": sorted(source.get("timeline", []) + register["history"].get(key, []),
                               key=lambda item: item["date"], reverse=True),
        }
        entry.pop("classCards", None)
        entry.pop("sightedIn", None)
        entry.pop("_observed", None)
        entry.pop("observations", None)
        if source.get("_observed"):
            entry["encounters"] = xeno_encounters.visible(source, record["campaign"])
        if entry["kind"] == "race":
            entry["assessment"] = _assess(source, profile, surroundings,
                                          manual=entry["manual"], stale=entry["stale"])
        if _conflict(profile, natural):
            entry["conflict"] = f"Aurora now indicates {CLASSES[natural]}. Your assignment remains in use."
        if code in SPECIAL:
            entry["sections"] = [s for s in entry["sections"] if s["title"] not in ("Diplomacy", "Treaty rights")]
            for s in source["sections"]:
                if s["title"] in ("Diplomacy", "Treaty rights"):
                    entry["sections"].append({"title": "Earlier records · " + s["title"],
                                              "rows": [r | {"status": "Outdated"} for r in s["rows"]]})
        if entry["stale"]:
            entry["sections"] = [{"title": s["title"], "rows": [r | {"status": "Outdated"} for r in s["rows"]]}
                                 for s in entry["sections"]]
        entries[key] = entry
    _relations(entries, register)
    for key, entry in entries.items():
        # A contact may borrow its portrait from a known species. Never carry
        # that image across a broken link, or erase the original observation.
        if entry["kind"] == "race" and entry.get("portrait"):
            donors = {i for i in baseline[key]["links"] if i in entries and entries[i]["kind"] == "species"
                      and entries[i].get("portrait") == entry["portrait"]}
            if donors and donors.isdisjoint(entry["links"]):
                entry.pop("portrait")
        entry["topics"] = xeno_creative.topics(entry | {"related": [entries[i] for i in entry["links"]]})
        # A newly generated topic or a normal Sync must not retire all other lore.
        # Invalidate it when its subject or its linked identities actually change.
        entry["basis"] = _digest([entry["classificationLabel"], entry["name"],
                                  [(i, entries[i]["classificationLabel"], entries[i]["name"]) for i in entry["links"]]])
        for name, lore in register["profiles"].get(key, {}).get("lore", {}).items():
            entry["lore"][name] = {k: lore[k] for k in ("text", "date", "source")}
            entry["lore"][name]["review"] = lore["basis"] != entry["basis"] or name not in entry["topics"]
    linked = {k: _digest(_related(e)) for k, e in entries.items()}
    for entry in entries.values():
        state = [_scope(record), entry["basis"], entry["assigned"], entry["automatic"],
                 entry["sections"], entry["timeline"], entry["lore"], entry["stale"],
                 [linked[i] for i in entry["links"]]]
        # Preserve old report and art review state on upgrade when all we
        # have done is label an already known (or still unknown) identity.
        assessment = entry.get("assessment", {})
        if entry.get("encounters") or assessment.get("alternatives") or assessment.get("status") in ("Suspected", "Probable", "Highly probable"):
            state.append(assessment)
            if entry.get("encounters"):
                state.append(entry["encounters"])
        entry["version"] = _digest(state)
    return entries


CARD_LABELS = {"ship-class": "Observed ship class", "ground-class": "Observed ground class"}


def _classes(record, register, parent_id):
    source = record["campaign"].get("xenology", {}).get(parent_id, register["retired"].get(parent_id, {}))
    return source.get("classCards", [])


def _cards(record, register, entries, target=None):
    # Cards are read-only subjects, separate from assignable register entries.
    # Their versions depend on their own observations and the contact's
    # effective identity, never on another class or the contact's entire file.
    for parent_id, parent in entries.items():
        for raw in _classes(record, register, parent_id):
            key, kind = raw["id"], raw["kind"]
            if (target and key != target) or raw["parentId"] != parent_id:
                continue
            stale = parent["stale"] or raw.get("stale", False)
            identity = {"title": "Contact", "rows": [
                {"label": "Contact", "value": parent["name"], "status": "Recorded"},
                {"label": "Classification", "value": parent["classificationLabel"],
                 "status": "Player defined" if parent["assigned"] else "Recorded"},
            ]}
            sections = [identity, *raw["sections"]]
            if stale:
                sections = [{"title": s["title"], "rows": [r | {"status": "Outdated"} for r in s["rows"]]}
                            for s in sections]
            card = raw | {
                "classification": kind, "classificationLabel": CARD_LABELS[kind], "automatic": kind,
                "stale": stale, "sections": sections, "links": [parent_id], "lore": {}, "topics": [],
                "assigned": False, "customLabel": "", "manual": False,
                "timeline": sorted(raw["timeline"] + register["history"].get(key, []),
                                   key=lambda event: event["date"], reverse=True),
            }
            card["version"] = _digest([_scope(record), parent["classification"], card])
            yield card


def catalogue(conn, record, *, entries=None, register=None, **extra):
    if register is None:
        register = _load(conn, record)
    if entries is None:
        entries = _entries(conn, record, register)
    campaign = record["campaign"]
    identity = campaign["identity"]
    return {
        "entries": sorted(entries.values(), key=lambda item: (item["name"].casefold(), item["id"])),
        "cards": list(_cards(record, register, entries)),
        "groups": GROUPS, "classes": CLASSES, "gameDate": campaign["gameDate"],
        "civilisation": identity.get("raceTitle") or identity["raceName"],
        "syncRequired": "xenology" not in campaign or "xenoOwnSpecies" not in campaign,
        "providers": dossier.provider_manifest(dossier.preferences(record["settings"])), **extra,
    }


def _require(entries, key, request=None):
    if not isinstance(key, str) or key not in entries:
        raise ArchiveError("selection_invalid", "Choose an entry from the current Xenology register.")
    entry = entries[key]
    if request is not None and request.get("version") != entry["version"]:
        raise ArchiveError("archive_conflict", "This entry has changed. Reopen it before making another change.")
    return entry


def _active_lore(row):
    return {k: v for k, v in row["lore"].items() if not v["review"]}


def _related(entry):
    def observations(*titles):
        return [r | ({"status": "Outdated"} if entry["stale"] else {})
                for s in entry["sections"] if s["title"] in titles for r in s["rows"]]
    return {k: entry[k] for k in ("id", "kind", "name", "classification", "classificationLabel")} | {
        "lore": _active_lore(entry), "biology": observations("Biology", "Species"),
        "archaeology": observations("Archaeological interpretations"),
    }


def detail(conn, record, entry_id):
    """Pass only effective, reviewed material to authors, including linked lore."""
    register = _load(conn, record)
    entries = _entries(conn, record, register)
    if isinstance(entry_id, str) and entry_id.startswith(("ship-class:", "ground-class:")):
        card = next(_cards(record, register, entries, entry_id), None)
        if card:
            parent = entries[card["parentId"]]
            related = {k: parent[k] for k in ("id", "kind", "name", "classification", "classificationLabel")}
            return card | {"related": [related]}
    entry = _require(entries, entry_id)
    related = [_related(entries[i]) for i in entry["links"]]
    return entry | {"related": related, "lore": _active_lore(entry),
                    "sections": [s for s in entry["sections"] if not s["title"].startswith("Earlier records · ")]}


def _text(request, key, maximum, required=True):
    value = request.get(key, "")
    if (not isinstance(value, str) or len(value) > maximum or (required and not value.strip())
            or any(ord(c) < 32 and (key != "text" or c not in "\r\n\t") for c in value)):
        raise ArchiveError("input_invalid", f"Enter valid {key} up to {maximum:,} characters.")
    return value.strip()


def _classification(request):
    code = request.get("classification")
    if not isinstance(code, str) or code not in CLASSES:
        raise ArchiveError("input_invalid", "Choose a classification from the Xenology list.")
    return {"classification": code, "customLabel": _text(request, "customLabel", 80) if code == "custom" else ""}


def _check_duplicate(entries, name, skip=None):
    if any(e["id"] != skip and e["name"].casefold() == name.casefold() for e in entries.values()):
        raise ArchiveError("input_invalid", "An entry already uses that name. Include a location or another distinction.")


def _reclassify(conn, record, register, entries, entry, request):
    import xeno_reports
    key = entry["id"]
    profile = register["profiles"].setdefault(key, {})
    restore = request["action"] == "restore" or (request["action"] == "preview" and not request.get("classification"))
    if restore:
        for field in ("classification", "customLabel", "original"):
            profile.pop(field, None)
    else:
        profile.update(_classification(request), original=entry["automatic"])
    updated = _entries(conn, record, register)
    revised = updated[key]
    removed = sorted(set(entry["links"]) - set(revised["links"]))
    added = sorted(set(revised["links"]) - set(entry["links"]))
    changed = [i for i in entries if i != key and _judgement(entries[i].get("assessment")) !=
               _judgement(updated[i].get("assessment"))]
    impacted = {key, *entry["links"], *revised["links"], *changed}
    targets = impacted.union(card["id"] for card in _classes(record, register, key))
    counts = {i: xeno_reports.counts(conn, record, i) for i in sorted(targets)}
    reports = sum(value[0] for value in counts.values())
    artwork = sum(value[1] for value in counts.values())
    reviews = sum(l["review"] for i in impacted for l in updated[i]["lore"].values())
    summary = [f"{entry['classificationLabel']} → {revised['classificationLabel']}"]
    if entry.get("assessment") != revised.get("assessment"):
        summary.append("Intelligence assessment · " + _judgement(revised["assessment"]))
    for i in sorted(changed):
        summary.append(f"Reassess {entries[i]['name']} · {_judgement(updated[i]['assessment'])}")
    summary += ["Remove link · " + entries[i]["name"] for i in removed]
    summary += ["Add link · " + entries[i]["name"] for i in added]
    old = {s["title"] for s in entry["sections"]}
    new = {s["title"] for s in revised["sections"]}
    summary += ["Retire from current assessment · " + t for t in sorted(old - new) if not t.startswith("Earlier records")]
    summary += ["Add to current assessment · " + t for t in sorted(new - old) if not t.startswith("Earlier records")]
    summary += [f"{len(revised['links'])} current links after the change. Original observations will be retained.",
                f"Lore entries needing review · {reviews}",
                f"Linked reports · {reports}   Artwork · {artwork}. Saved copies stay unchanged."]
    token = _digest([key, restore, revised["version"], summary, counts, {i: entries[i]["version"] for i in impacted}])
    if request["action"] == "preview":
        return {"summary": summary, "token": token}
    if request.get("token") != token:
        raise ArchiveError("archive_conflict", "Review the current relationship changes before confirming.")
    text = "Original classification restored" if restore else "Reclassified in GEA"
    _log(register, key, record["campaign"]["gameDate"], f"{text} · {revised['classificationLabel']}.")
    for i in [key, *changed]:
        prior = _judgement(entries[i].get("assessment"))
        now = _judgement(updated[i].get("assessment"))
        if prior != now:
            basis = text if i == key else f"Reference classification changed for {entry['name']}."
            _log(register, i, record["campaign"]["gameDate"], f"Intelligence assessment · {prior} → {now}",
                 assessment=True, basis=basis)
    return None


def prepare_lore(conn, record, request):
    entry = detail(conn, record, request.get("entryId"))
    _require({entry["id"]: entry}, entry["id"], request)
    topic = request.get("topic")
    provider = request.get("provider", "local")
    if topic not in entry["topics"] or provider not in ("local", "openai"):
        raise ArchiveError("input_invalid", "Choose a current lore topic and a writing method.")
    settings = dossier.preferences(record["settings"])
    if provider == "openai" and (not settings["useOpenAI"] or not settings["textModel"]):
        raise ArchiveError("ai_not_configured", "Enable OpenAI and choose a text model in Settings first.")
    return entry, topic, provider


def update(conn, record, request, *, provider="manual"):
    register = _load(conn, record)
    entries = _entries(conn, record, register)
    date = record["campaign"]["gameDate"]
    action = request.get("action")
    key = request.get("entryId")
    if action in ("remove", "deleteLore") and request.get("confirmDeletion") is not True:
        raise ArchiveError("deletion_confirmation_required", "Confirm the deletion in Xenology.")
    message = "Xenology updated."
    if action == "check":
        # Regenerate direct and inverse links from evidence. Retain intentional
        # unlink decisions so that a subsequent Sync cannot silently undo them.
        known = entries.keys() | _own_species(record["campaign"])
        for pair in list(register["links"]):
            a, b = pair.split("|")
            if a == b or a not in known or b not in known:
                del register["links"][pair]
        links = sum(len(e["links"]) for e in entries.values()) // 2
        message = f"Checked {len(entries)} entries and rebuilt {links} two-way relationships."
        key = None
    elif action == "create":
        name = _text(request, "name", 120)
        _check_duplicate(entries, name)
        classification = _classification(request)
        group = GROUPS[classification["classification"]]
        kind = {"species": "species", "lost": "ruin"}.get(group, "race")
        key = "manual:" + uuid4().hex
        register["manual"][key] = {"id": key, "kind": kind, "name": name, **classification,
                                   "links": [], "sections": [], "timeline": [{"date": date, "text": "Created in GEA."}]}
        message = "Entry created."
    else:
        entry = _require(entries, key, request)
        profile = register["profiles"].setdefault(key, {})
        if action in ("preview", "assign", "restore"):
            preview = _reclassify(conn, record, register, entries, entry, request)
            if preview:
                return preview
            message = "Classification updated. All relationships checked."
        elif action in ("link", "unlink"):
            target = _require(entries, request.get("targetId"))
            second = target["id"]
            if key == second:
                raise ArchiveError("input_invalid", "Select a different entry to link.")
            add = action == "link"
            register["links"][_pair(key, second)] = add
            message = "Relationship added." if add else "Relationship removed."
            for item, other in ((entry, target), (target, entry)):
                _log(register, item["id"], date, ("Linked to " if add else "Unlinked from ") + other["name"] + " in GEA.")
        elif action in ("saveLore", "deleteLore"):
            topic = _text(request, "topic", 160)
            lore = profile.setdefault("lore", {})
            if action == "deleteLore" and topic in lore:
                del lore[topic]
                message = "Lore removed. Earlier reports and artwork are unchanged."
            elif action == "saveLore" and (topic in entry["topics"] or topic in lore):
                lore[topic] = {"date": date, "text": _text(request, "text", 12000),
                               "source": LORE_SOURCES[provider], "basis": entry["basis"]}
                message = "Lore saved."
            else:
                raise ArchiveError("input_invalid", "Choose an available topic for this classification.")
        elif action == "rename":
            name = _text(request, "name", 120, entry["manual"])
            if name:
                _check_duplicate(entries, name, key)
                profile["name"] = name
            else:
                profile.pop("name", None)
        elif action == "remove" and entry["manual"]:
            import xeno_reports
            if any(xeno_reports.counts(conn, record, key)):
                raise ArchiveError("entry_in_use", "Delete this entry’s reports and artwork before removing it.")
            for field in ("profiles", "manual", "history"):
                register[field].pop(key, None)
            register["links"] = {k: v for k, v in register["links"].items() if key not in k.split("|")}
            key = None
            message = "Manual entry and its links removed."
        else:
            raise ArchiveError("input_invalid", "Choose a valid Xenology action.")
    projected = _entries(conn, record, register)
    _save(conn, record, register)
    return catalogue(conn, record, entries=projected, register=register, entryId=key, message=message)
