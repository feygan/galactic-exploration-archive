"""Archaeological evidence, local lore and one-off discoveries.

Only setup and Sync update the register, in the same transaction as the
campaign snapshot. The hidden histories live outside the campaign and its
ordinary export paths. Reports, artwork and the UI receive a projection.
"""

from collections import defaultdict
from hashlib import sha256
import json

import science_lore
from source import finite_number


STAGES = ("discovered", "identified", "recovering", "completed")


def _scope(campaign):
    return f"{campaign['gameId']}:{campaign.get('startYear')}:{campaign['identity']['raceId']}"


def _load(conn, campaign):
    if conn is None or not conn.execute(
        "SELECT 1 FROM sqlite_schema WHERE type='table' AND name='science_register'"
    ).fetchone():
        return None
    row = conn.execute("SELECT document FROM science_register WHERE scope=?", (_scope(campaign),)).fetchone()
    return json.loads(row[0]) if row else None


def _new_register():
    return {"sites": {}, "histories": {}}


def _draw(seed):
    # Exactly one quarter of the possible first bytes. The discovery, not
    # a report revision, sync timestamp or number of retries, selects a draw.
    return sha256(seed.encode("utf-8")).digest()[0] < 64


def _advance(site, seed, date, text, draw):
    site["lastProgress"] = date
    site["timeline"].append({"date": date, "text": text})
    if draw and _draw(seed):
        # An unidentified site can run out of recoveries without ever
        # yielding a translation. Only issue physical observations there.
        stage = "discovered" if site["kind"] == "ruin" and "builders" not in site else site["stage"]
        seen = {item["text"] for item in site["fragments"]}
        fragment = science_lore.fragment(seed, site["kind"], stage, seen)
        site["fragments"].append({"date": date, **fragment})


def _site(register, key, body, kind, date):
    return register["sites"].setdefault(key, {
        "kind": kind, "bodyId": body["bodyId"], "systemId": body["systemId"],
        "firstSeen": date, "timeline": [], "fragments": [],
    })


def _builders(register, site, ruin, scope):
    """Join only on a revealed identity. Older snapshots have names alone."""
    name = ruin.get("civilisation")
    if not name:
        return
    race = ruin.get("civilisationId")
    legacy = f"name:{name.casefold()}"
    key = f"id:{race}" if type(race) is int else site.get("builders", legacy)
    masters = register["histories"]
    if key not in masters:
        masters[key] = science_lore.master_history(f"{scope}/builders/{key}")
    site["builders"] = key
    site["civilisation"] = name
    if ruin.get("civilisationTechLevel") is not None:
        site["civilisationTechLevel"] = ruin["civilisationTechLevel"]


def _link_legacy(register, campaign):
    # Before v2.27, only the revealed name was retained. Use a unique match
    # across the new snapshot so even depleted sites keep their shared history.
    masters = register["histories"]
    old = {key for key in masters if key.startswith("name:")}
    if not old:
        return
    matches = defaultdict(set)
    for body in campaign["bodies"].values():
        ruin = body.get("ruins") or {}
        if body.get("surveyed") is True and ruin.get("civilisation") and type(ruin.get("civilisationId")) is int:
            matches["name:" + ruin["civilisation"].casefold()].add(f"id:{ruin['civilisationId']}")
    for legacy in old:
        if len(matches[legacy]) == 1:
            key, = matches[legacy]
            masters.setdefault(key, masters.pop(legacy))
            for site in register["sites"].values():
                if site.get("builders") == legacy:
                    site["builders"] = key


def _record_ruin(register, body, key, date, scope, draw):
    ruin = body.get("ruins") or {}
    seed = f"{scope}/{key}"
    # A missing optional table, a lost survey or an absent record never
    # proves depletion. A zero matters only for an already observed site.
    if not ruin:
        site = register["sites"].get(key)
        if not site or body.get("recoveryExhausted") is not True:
            return
        completed = site.get("lowest") == 0
        site.update(stage="completed", lowest=0, remainingRecoverySites=0)
        if not completed:
            _advance(site, seed + "/completed", date, "No recovery sites remain. Recovery is complete.", draw)
        return

    site = _site(register, key, body, "ruin", date)
    site["present"] = True
    site["description"] = ruin.get("description") or "Ruins discovered"
    if "appearance" not in site:
        site["appearance"] = science_lore.site_appearance(seed)
    identified = "builders" not in site and bool(ruin.get("civilisation"))
    _builders(register, site, ruin, scope)
    count = finite_number(ruin.get("remainingRecoverySites")) if ruin.get("civilisation") else None
    previous = site.get("lowest")
    progress = count is not None and previous is not None and 0 <= count < previous
    if count is not None and count >= 0:
        site["remainingRecoverySites"] = count
        if previous is None or progress:
            site["lowest"] = count
        if count > 0 and site.get("stage") == "completed":
            site["stage"] = "recovering"
    remaining = ""
    if count is not None:
        remaining = " One recovery site remains." if count == 1 else f" {count:,g} recovery sites remain."
    if not site["timeline"]:
        site["stage"] = "identified" if identified else "discovered"
        event = site["description"].rstrip(".") + "."
        if identified:
            event += f" Builders identified as {site['civilisation']}."
        _advance(site, seed + "/first", date, event + remaining, draw)
    elif identified:
        site["stage"] = "identified"
        event = f"Builders identified as {site['civilisation']}."
        _advance(site, seed + "/identified", date, event + remaining, draw)
    if progress:
        site["stage"] = "recovering" if count else "completed"
        event = f"Remaining recovery sites fell from {previous:,g} to {count:,g}."
        _advance(site, seed + f"/remaining/{count:g}", date, event, draw)


def _record_construct(register, body, construct, key, date, scope, draw):
    site = _site(register, key, body, "construct", date)
    seed = f"{scope}/{key}"
    if "lore" not in site:
        site["lore"] = science_lore.construct_identity(seed)
    status = construct.get("status")
    stage = status if status in ("dormant", "active") else "unknown"
    site.update(present=True, stage=stage, constructId=construct["constructId"])
    # Only allowlist visible fields. No type, bonus or research hints are
    # copied from dormant rows, even if supplied by an older importer.
    for field in ("researchField", "researchBonusPercent"):
        if stage == "active" and construct.get(field) is not None:
            site[field] = construct[field]
        else:
            site.pop(field, None)
    if not site["timeline"]:
        _advance(site, seed + "/first", date, f"Ancient construct recorded. Status {stage}.", draw)
    elif stage == "active" and not site.get("activated"):
        _advance(site, seed + "/active", date, "Activation confirmed.", draw)
    if stage == "active":
        site["activated"] = True


def _observe(register, campaign, *, draw):
    date = campaign["gameDate"]
    scope = _scope(campaign)
    for site in register["sites"].values():
        site["present"] = False
    if campaign.get("coverage", {}).get("bodySurveys") is False:
        return
    _link_legacy(register, campaign)
    for body in campaign["bodies"].values():
        if body.get("surveyed") is not True:
            continue
        location = f"{body['systemId']}/{body['bodyId']}"
        if body.get("ruins") or body.get("recoveryExhausted"):
            _record_ruin(register, body, f"{location}/ruin", date, scope, draw)
        for construct in body.get("constructs") or []:
            if construct.get("constructId") is not None:
                key = f"{location}/construct/{construct['constructId']}"
                _record_construct(register, body, construct, key, date, scope, draw)


def sync_science(conn, record, previous=None):
    """Persist within the caller's transaction, including on first upgrade."""
    campaign = record["campaign"]
    conn.execute("""CREATE TABLE IF NOT EXISTS science_register (
        scope TEXT PRIMARY KEY, document TEXT NOT NULL
    )""")
    register = _load(conn, campaign)
    if register is None:
        register = _new_register()
        if previous and _scope(previous) == _scope(campaign):
            _observe(register, previous, draw=True)
    _observe(register, campaign, draw=True)
    conn.execute("""INSERT INTO science_register (scope, document) VALUES (?, ?)
                    ON CONFLICT(scope) DO UPDATE SET document=excluded.document
                    WHERE document <> excluded.document""",
                 (_scope(campaign), json.dumps(register, ensure_ascii=False, allow_nan=False)))


def _catalogue(conn, record, body_id):
    campaign = record["campaign"]
    register = _load(conn, campaign)
    result = {"ruins": [], "constructs": [], "syncRequired": register is None}
    if register is None:
        # A v2.26 archive can still open and illustrate an existing ruin
        # before its next sync. These reads never award fragments or write.
        register = _new_register()
        _observe(register, campaign, draw=False)
    visible = []
    builders = defaultdict(list)
    for site in register["sites"].values():
        body = campaign["bodies"].get(str(site["bodyId"]))
        system = campaign["systems"].get(str(site["systemId"]))
        if not body or not system or body["systemId"] != site["systemId"] or body.get("surveyed") is not True:
            continue
        site.update(bodyName=body["name"], systemName=system["name"], starId=body.get("starId"))
        if "builders" in site:
            builders[site["builders"]].append(site)
        if body_id is None or site["bodyId"] == body_id:
            visible.append(site)
    for key, related in builders.items():
        knowledge = max(("completed" if row.get("lowest") == 0 else row["stage"]
                         for row in related), key=STAGES.index)
        lore = science_lore.reveal_master(register["histories"][key], knowledge, len(related))
        identity = sha256(f"{_scope(campaign)}/{key}".encode("utf-8")).hexdigest()[:16]
        # The report cites up to three comparison sites. The UI uses the
        # stable key to link all of them without duplicating entire lists.
        examples = sorted(related, key=lambda row: row["bodyName"])[:4]
        for site in related:
            site.update(civilisationKey=identity, knowledgeStage=knowledge, lore=lore,
                        relatedSites=[other["bodyName"] for other in examples if other is not site][:3])
    for site in visible:
        site.pop("builders", None)
        site.pop("lowest", None)
        site.pop("activated", None)
        if site["kind"] == "ruin":
            site.setdefault("lore", {})
            site.setdefault("relatedSites", [])
            result["ruins"].append(site)
        else:
            if site["stage"] == "active":
                site["lore"]["response"] = science_lore.construct_response(site)
            else:
                site["lore"].pop("response", None)
            result["constructs"].append(site)
    for kind in ("ruins", "constructs"):
        result[kind].sort(key=lambda item: item["lastProgress"], reverse=True)
    return result


def science_catalogue(conn, record):
    return _catalogue(conn, record, None)


def body_science(conn, record, body_id):
    if type(body_id) is not int:
        return {"ruins": [], "constructs": [], "syncRequired": False}
    return _catalogue(conn, record, body_id)
