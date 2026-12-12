"""Archaeological evidence, local lore and one-off discoveries.

Only setup and Sync record Aurora evidence and draw for discoveries.
Local interpretations are editable independently. Reports, artwork and
the UI receive a projection that leaves unrevealed history out.
"""

from collections import defaultdict
from hashlib import sha256
import json
from secrets import token_hex

import science_lore
from source import ArchiveError, finite_number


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
        site["fragments"].append({"date": date, "foundAt": stage, **fragment})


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
                if site.get("assignedBuilders") == legacy:
                    site["assignedBuilders"] = key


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
    if "appearance" not in site and "deletedLore" not in site:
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
    if "lore" not in site and "deletedLore" not in site:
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
    _save(conn, campaign, register)


def _save(conn, campaign, register):
    conn.execute("""INSERT INTO science_register (scope, document) VALUES (?, ?)
                    ON CONFLICT(scope) DO UPDATE SET document=excluded.document
                    WHERE document <> excluded.document""",
                 (_scope(campaign), json.dumps(register, ensure_ascii=False, allow_nan=False)))


def _key(scope, identity):
    return sha256(f"{scope}/{identity}".encode("utf-8")).hexdigest()[:16]


def _fragment_id(site_key, item):
    return _key(site_key, f"{item['date']}/{item['title']}/{item['text']}")


def _visible(register, campaign):
    """Use only observed, player-visible records, even for edit requests.

    Build the choice list from original evidence before any assignments.
    An empire remains selectable when all its sites have been reassigned.
    """
    scope = _scope(campaign)
    sites, known = {}, {}
    for location, site in register["sites"].items():
        body = campaign["bodies"].get(str(site["bodyId"]))
        system = campaign["systems"].get(str(site["systemId"]))
        if not body or not system or body["systemId"] != site["systemId"] or body.get("surveyed") is not True:
            continue
        sites[_key(scope, location)] = site
        key = site.get("builders")
        if key and (key not in known or site.get("present")):
            known[key] = {"civilisationKey": _key(scope, key), "civilisation": site["civilisation"]}
            if "civilisationTechLevel" in site:
                known[key]["civilisationTechLevel"] = site["civilisationTechLevel"]
    return sites, known


def _effective(site, known):
    assigned = site.get("assignedBuilders")
    return assigned if assigned in known else site.get("builders")


def _project_ruin(site, known, builders):
    original = site.get("builders")
    key = _effective(site, known)
    site.update(assigned=key != original, auroraStage=site["stage"],
                auroraCivilisation=site.get("civilisation"),
                auroraCivilisationKey=known[original]["civilisationKey"] if original else None,
                auroraCivilisationTechLevel=site.get("civilisationTechLevel"),
                civilisationLoreDeleted=False)
    if key:
        if site["assigned"]:
            # Only change attribution. The count, discovery events, fragments
            # and excavation state still come from this particular world.
            site.pop("civilisationTechLevel", None)
            site.update(known[key])
            if site["stage"] == "discovered":
                site["stage"] = "identified"
        builders[key].append(site)
    site.pop("assignedBuilders", None)
    site.pop("builders", None)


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
    sites, known = _visible(register, campaign)
    for site_key, site in sites.items():
        body = campaign["bodies"][str(site["bodyId"])]
        system = campaign["systems"][str(site["systemId"])]
        site.update(siteKey=site_key, bodyName=body["name"], systemName=system["name"], starId=body.get("starId"),
                    siteLoreDeleted=bool(site.pop("deletedLore", None)))
        if site["kind"] == "ruin":
            _project_ruin(site, known, builders)
        if body_id is None or site["bodyId"] == body_id:
            visible.append(site)
    if body_id is None:
        result["civilisations"] = sorted(
            (item | {"siteCount": len(builders.get(key, ()))} for key, item in known.items()),
            key=lambda row: (row["civilisation"].casefold(), row["civilisationKey"]),
        )
    for key, related in builders.items():
        knowledge = max(("completed" if row.get("lowest") == 0 else row["stage"]
                         for row in related), key=STAGES.index)
        master = register["histories"][key]
        lore = science_lore.reveal_master(master, knowledge, len(related))
        # The report cites up to three comparison sites. The UI uses the
        # stable key to link all of them without duplicating entire lists.
        examples = sorted(related, key=lambda row: row["bodyName"])[:4]
        for site in related:
            site.update(civilisationKey=known[key]["civilisationKey"], knowledgeStage=knowledge, lore=lore,
                        civilisationLoreDeleted="deletedLore" in master,
                        relatedSites=[other["bodyName"] for other in examples if other is not site][:3])
    for site in visible:
        site.pop("lowest", None)
        site.pop("activated", None)
        for item in site["fragments"]:
            item["fragmentId"] = _fragment_id(site["siteKey"], item)
            item.pop("foundAt", None)
        site.setdefault("lore", {})
        if site["kind"] == "ruin":
            site.setdefault("relatedSites", [])
            result["ruins"].append(site)
        else:
            if site["stage"] == "active" and site["lore"]:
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


def _assign(site, known, choice):
    if site["kind"] != "ruin":
        raise ArchiveError("input_invalid", "Only ruins can be assigned to a civilisation.")
    if choice == "":
        site.pop("assignedBuilders", None)
        return
    selected = next((key for key, civ in known.items() if civ["civilisationKey"] == choice), None)
    if not selected:
        raise ArchiveError("selection_invalid", "Select a known civilisation from this campaign.")
    if selected == site.get("builders"):
        site.pop("assignedBuilders", None)
    else:
        site["assignedBuilders"] = selected


def _edit_fragment(site, request, regenerate):
    items = site["fragments"]
    for index, item in enumerate(items):
        if _fragment_id(request["siteKey"], item) != request.get("fragmentId"):
            continue
        if regenerate:
            # Keep the date and kind of the original find, even if the site
            # has since been identified, exhausted or activated.
            stage = item.get("foundAt") or science_lore.fragment_stage(item, site["kind"])
            seen = {entry["text"] for entry in items}
            new = science_lore.fragment(token_hex(16), site["kind"], stage, seen)
            items[index] = {"date": item["date"], "foundAt": stage, **new}
        else:
            del items[index]
        return
    raise ArchiveError("selection_invalid", "This fragment is no longer available. Refresh the register.")


def _signature(lore):
    # A digest of the main description prevents an immediate repeat after
    # deletion without retaining the deleted text in the live register.
    if isinstance(lore, str):
        return _key("ruin", lore.partition(".")[0])
    if "deletedLore" in lore:
        return lore["deletedLore"]
    if "culture" in lore:
        return _key("civilisation", lore["culture"])
    return _key("construct", lore["form"].partition(".")[0])


def _replacement(generate, previous):
    seed = token_hex(16)
    for attempt in range(64):
        value = generate(f"{seed}/{attempt}")
        if _signature(value) != previous:
            return value
    raise ArchiveError("generation_failed", "A different interpretation could not be prepared. Try again.")


def _edit_site(site, regenerate):
    if site["kind"] == "ruin":
        field, generate = "appearance", science_lore.site_appearance
    else:
        field, generate = "lore", science_lore.construct_identity
    previous = site.get("deletedLore") or _signature(site[field])
    if regenerate:
        site[field] = _replacement(generate, previous)
        site.pop("deletedLore", None)
    else:
        site["deletedLore"] = previous
        site.pop(field, None)


def update_science(conn, record, request):
    """Edit one local interpretation, using the caller's write transaction."""
    campaign = record["campaign"]
    register = _load(conn, campaign)
    if register is None:
        raise ArchiveError("sync_required", "Sync before editing discoveries.")
    sites, known = _visible(register, campaign)
    site_key = request.get("siteKey")
    if not isinstance(site_key, str) or site_key not in sites:
        raise ArchiveError("selection_invalid", "Select a recorded site in this campaign.")
    site = sites[site_key]
    action = request.get("action")
    choice = request.get("civilisationKey")
    if action == "assign":
        _assign(site, known, choice)
    elif request.get("confirmDeletion") is not True:
        raise ArchiveError("deletion_confirmation_required", "Confirm the change to this Archive interpretation.")
    elif action in ("deleteFragment", "regenerateFragment"):
        _edit_fragment(site, request, action == "regenerateFragment")
    elif action in ("deleteSiteLore", "regenerateSiteLore"):
        _edit_site(site, action == "regenerateSiteLore")
    elif action in ("deleteCivilisationLore", "regenerateCivilisationLore"):
        key = _effective(site, known)
        if not key or known[key]["civilisationKey"] != choice:
            raise ArchiveError("selection_invalid", "Select the civilisation currently assigned to this site.")
        histories = register["histories"]
        previous = _signature(histories[key])
        if action == "regenerateCivilisationLore":
            histories[key] = _replacement(science_lore.master_history, previous)
        else:
            histories[key] = {"deletedLore": previous}
    else:
        raise ArchiveError("input_invalid", "Choose a valid Science action.")
    _save(conn, campaign, register)
    return science_catalogue(conn, record)
