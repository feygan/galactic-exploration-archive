"""Player-visible events, inbox decisions and dated map records."""

from datetime import date, datetime, timezone
from hashlib import sha256
import json
import re
from uuid import uuid4

from event_context import discovery_context, readable
from exploration import ensure_visible, map_settings
from source import ArchiveError, finite_number


HISTORY_VERSION = 1
CATEGORIES = {
    "discovery": "System discoveries",
    "research": "Research completions",
    "colony": "Newly observed colonies",
    "colony-population": "Newly observed colony populations",
    "civilian-colony": "Civilian mining activity",
    "production": "Production",
    "retirement": "Retirement",
    "commander-health": "Commander health",
    "mineral-exhaustion": "Minerals exhausted",
    "ship-construction": "Ship construction",
    "terraforming": "Terraforming",
    "terrain": "Terrain changes",
    "contact": "Alien race reports",
    "combat": "Combat records",
    "ship-destruction": "Ship destruction reports",
    "archaeology": "Archaeological reports",
}
ASSIGNMENT_LABELS = {
    "current assignment", "assignment prior to death", "assignment prior to retirement",
    "assignment at retirement", "assignment recorded in the health entry",
}
FINAL_ASSIGNMENT = re.compile(
    r"(?:^|[.!?]\s+|\n) *(?:Current Assignment|Assignment prior to death|Assignment prior to retirement): *([^\r\n]{1,200})$",
    re.IGNORECASE,
)


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def table_exists(conn, name):
    return conn is not None and conn.execute(
        "SELECT 1 FROM sqlite_schema WHERE type = 'table' AND name = ?", (name,),
    ).fetchone() is not None


def install(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS historical_discoveries (
        event_id TEXT PRIMARY KEY, source_time REAL NOT NULL, system_id INTEGER NOT NULL,
        document TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS historical_event_state (
        event_id TEXT PRIMARY KEY, status TEXT NOT NULL, journal INTEGER NOT NULL DEFAULT 0
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS historical_maps (
        id TEXT PRIMARY KEY, game_date TEXT NOT NULL, game_time REAL NOT NULL,
        created_at TEXT NOT NULL, document TEXT NOT NULL
    )""")
    conn.execute("""CREATE TABLE IF NOT EXISTS historical_milestones (
        id TEXT PRIMARY KEY, title TEXT NOT NULL, description TEXT, game_date TEXT NOT NULL,
        created_at TEXT NOT NULL, snapshot_id TEXT NOT NULL, system_id INTEGER, system_name TEXT
    )""")


def categories(record):
    ignored = set(record.get("ignoredEventCategories", [])) if record else set()
    return [{"id": key, "label": label, "ignored": key in ignored} for key, label in CATEGORIES.items()]


def set_preference(conn, record, kind, ignored):
    if not isinstance(kind, str) or kind not in CATEGORIES or type(ignored) is not bool:
        raise ArchiveError("input_invalid", "Choose a supported event category and an ignore setting.")
    existing = set(record.get("ignoredEventCategories", []))
    if ignored:
        existing.add(kind)
    else:
        existing.discard(kind)
    record["ignoredEventCategories"] = [value for value in CATEGORIES if value in existing]


def old_document(event, system_id):
    source = event.get("provenance") or "aurora-log"
    return event | {
        "provenance": source,
        "systemId": system_id,
        "summary": event.get("summary") or "Aurora recorded this event in the player's game log.",
        "evidence": event.get("evidence") or {"source": "save-log", "systemId": system_id, "gameDate": event["gameDate"]},
    }


def unassigned_personnel(event):
    evidence = event["evidence"]
    status = evidence.get("personnelAssignmentStatus")
    if status is not None:
        return status == "unassigned"

    # Earlier archive records may only have the assignment in the original log
    # or its recorded facts. A later snapshot says nothing about this event.
    if evidence.get("source") != "save-log":
        return False
    people = {readable(item.get("name")).casefold() for item in evidence.get("participants", ())}
    people.add(readable(evidence.get("commanderName")).casefold())
    people.discard("")
    if len(people) != 1:
        return False

    assignments = [fact.get("value") for fact in evidence.get("recordDetails", ())
                   if readable(fact.get("label")).casefold() in ASSIGNMENT_LABELS]
    message = evidence.get("logText")
    if isinstance(message, str) and (match := FINAL_ASSIGNMENT.search(message.strip())):
        assignments.append(match[1])
    return bool(assignments) and all(readable(value).rstrip(".").strip().casefold() == "unassigned" for value in assignments)


def event_query(conn):
    if not table_exists(conn, "historical_events"):
        return None
    tables = "SELECT event_id, source_time, system_id, document FROM historical_events"
    if table_exists(conn, "historical_discoveries"):
        tables += " UNION ALL SELECT event_id, source_time, system_id, document FROM historical_discoveries"
    status_table = table_exists(conn, "historical_event_state")
    report_table = table_exists(conn, "historical_reports")
    metadata = "flags.status, flags.journal" if status_table else "NULL AS status, 0 AS journal"
    report_count = "(SELECT count(*) FROM historical_reports r WHERE r.event_id = source.event_id)" if report_table else "0"
    query = f"SELECT source.*, {metadata}, {report_count} AS report_count FROM ({tables}) AS source"
    if status_table:
        query += " LEFT JOIN historical_event_state flags ON source.event_id = flags.event_id"
    return query


def manifest(row, record):
    system_id = row["system_id"]
    system = record["campaign"]["systems"].get(str(system_id))
    if system_id is not None and system is None:
        return None
    event = old_document(json.loads(row["document"]), system_id)
    kind = event["kind"]
    if kind not in CATEGORIES:
        return None
    body_id = event["evidence"].get("bodyId")
    body = record["campaign"]["bodies"].get(str(body_id)) if type(body_id) is int else None
    if body is None or body["systemId"] != system_id:
        body_id = None
        if "bodyId" in event["evidence"]:
            event["evidence"] = {key: value for key, value in event["evidence"].items() if key not in ("bodyId", "bodyName")}
    status = row["status"] or "pending"
    if row["report_count"]:
        status = "generated"
    elif status == "pending" and kind in record.get("ignoredEventCategories", []):
        status = "ignored"
    elif (status == "pending" and record.get("settings", {}).get("events", {}).get("hideUnassignedPersonnel") is True
          and unassigned_personnel(event)):
        status = "filtered-unassigned"
    return event | {
        "systemName": system["name"] if system else None, "bodyId": body_id,
        "reportCount": row["report_count"], "inboxStatus": status, "journal": bool(row["journal"]),
    }


def event_context(conn, record, event_id):
    if not isinstance(event_id, str) or len(event_id) > 120:
        raise ArchiveError("selection_invalid", "Select a known event from the current archive.")
    query = event_query(conn)
    row = conn.execute(query + " WHERE source.event_id = ?", (event_id,)).fetchone() if query else None
    result = manifest(row, record) if row is not None else None
    if result is None:
        raise ArchiveError("selection_invalid", "Select a known event from the current archive.")
    return result


def event_action(conn, record, event_id, action):
    event = event_context(conn, record, event_id)
    if action == "ignoreCategory":
        set_preference(conn, record, event["kind"], True)
        return
    if action not in ("dismiss", "restore", "saveToJournal", "removeFromJournal"):
        raise ArchiveError("input_invalid", "Choose an archive action for this event.")
    install(conn)
    previous = conn.execute("SELECT status, journal FROM historical_event_state WHERE event_id = ?", (event_id,)).fetchone()
    status, journal = (previous["status"], previous["journal"]) if previous else ("pending", 0)
    if action in ("dismiss", "restore"):
        status = "dismissed" if action == "dismiss" else "pending"
    else:
        journal = int(action == "saveToJournal")
    conn.execute("""
        INSERT INTO historical_event_state (event_id, status, journal) VALUES (?, ?, ?)
        ON CONFLICT(event_id) DO UPDATE SET status = excluded.status, journal = excluded.journal
    """, (event_id, status, journal))


def calendar(value):
    if not isinstance(value, str) or len(value) != 10:
        return None
    try:
        return date.fromisoformat(value).isoformat() if len(value.split("-")) == 3 else None
    except ValueError:
        return None


def filters(request, record):
    category = request.get("category")
    if category and (not isinstance(category, str) or category not in CATEGORIES):
        raise ArchiveError("input_invalid", "Choose a supported event category.")
    system_id = request.get("systemId")
    if system_id is not None:
        ensure_visible(record["campaign"]["systems"], system_id, "system")
    start = calendar(request["startDate"]) if request.get("startDate") else None
    end = calendar(request["endDate"]) if request.get("endDate") else None
    if (request.get("startDate") and not start) or (request.get("endDate") and not end) or (start and end and start > end):
        raise ArchiveError("input_invalid", "Choose a valid in-game date range.")
    return category, system_id, start, end


def matches(item, view_filters):
    category, system_id, start, end = view_filters
    terraforming_terrain = (category == "terraforming" and item["kind"] == "terrain"
                            and item["evidence"].get("terraformingRelated") is True)
    return (
        (not category or item["kind"] == category or terraforming_terrain)
        and (system_id is None or item["systemId"] == system_id)
        and (not start or item["gameDate"] >= start)
        and (not end or item["gameDate"] <= end)
    )


def events(conn, record, request):
    query = event_query(conn)
    if query is None:
        return []
    view_filters = filters(request, record)
    rows = conn.execute(query + " ORDER BY source.source_time DESC, source.event_id")
    events = []
    for row in rows:
        item = manifest(row, record)
        if item and matches(item, view_filters):
            events.append(item)
    return events


def systems(record):
    return [
        {"id": row["systemId"], "systemId": row["systemId"], "name": row["name"]}
        for row in sorted(record["campaign"]["systems"].values(), key=lambda row: row["name"].casefold())
    ]


def inbox(conn, record, request):
    all_events = events(conn, record, request)
    return {
        "initialized": record.get("historyVersion") == HISTORY_VERSION,
        "events": all_events,
        "suggestions": [event for event in all_events if event["inboxStatus"] == "pending"],
        "categories": categories(record), "systems": systems(record),
    }


def dismiss_events(conn, record, event_ids):
    if not isinstance(event_ids, list) or not event_ids or any(
        not isinstance(event_id, str) or not 0 < len(event_id) <= 120 for event_id in event_ids
    ):
        raise ArchiveError("input_invalid", "Select events from the inbox to dismiss.")
    selected = set(event_ids)
    data = inbox(conn, record, {})
    pending = data["suggestions"]
    dismissed = [event for event in pending if event["id"] in selected]
    if dismissed:
        install(conn)
        conn.executemany("""
            INSERT INTO historical_event_state (event_id, status) VALUES (?, 'dismissed')
            ON CONFLICT(event_id) DO UPDATE SET status = excluded.status
        """, ((event["id"],) for event in dismissed))
        for event in dismissed:
            event["inboxStatus"] = "dismissed"
        data["suggestions"] = [event for event in pending if event["inboxStatus"] == "pending"]
    return data | {"dismissedCount": len(dismissed)}


def dashboard(conn, record):
    data = inbox(conn, record, {})
    recent = [event for event in data["events"] if event["kind"] != "discovery" and event["inboxStatus"] != "filtered-unassigned"]
    return len(data["suggestions"]), recent[:8]


def insert_source_event(conn, table, event, ignored):
    record = {key: value for key, value in event.items() if key != "sourceTime"}
    result = conn.execute(
        f"INSERT OR IGNORE INTO {table} (event_id, source_time, system_id, document) VALUES (?, ?, ?, ?)",
        (event["id"], event["sourceTime"], event["systemId"], encode(record)),
    )
    if result.rowcount:
        if event["kind"] in ignored:
            conn.execute("INSERT OR IGNORE INTO historical_event_state (event_id, status, journal) VALUES (?, 'ignored', 0)",
                         (event["id"],))
        return True
    current = conn.execute(f"SELECT document FROM {table} WHERE event_id = ?", (event["id"],)).fetchone()
    if current:
        previous = json.loads(current["document"])
        # Evidence may be enriched from a retained source at a later sync.
        # Keep already-established context when an older row has rolled out.
        evidence = previous.get("evidence", {}) | record["evidence"]
        candidate = record | {"evidence": evidence}
        updated = encode(candidate)
        if updated != current["document"]:
            conn.execute(f"UPDATE {table} SET document = ? WHERE event_id = ?", (updated, event["id"]))
    return False


def chronological_discovery(campaign, system, source_events):
    game_date = system["gameDate"]
    source_time = finite_number(system.get("discoveredTime"))
    if source_time is None or source_time <= 0:
        source_time = (date.fromisoformat(game_date) - date(campaign["startYear"], 1, 1)).days * 86400
    evidence = discovery_context(campaign, system, source_events, source_time)
    more = campaign.get("discoveryEvidence", {}).get(str(system["systemId"]), {})
    for field in ("recordDetails", "relatedRecords"):
        additional = more.get(field, [])
        if additional:
            evidence[field] = merged_facts(evidence.get(field, []), additional)
    current = more.get("currentContext")
    if current and current["gameDate"] == evidence["currentContext"]["gameDate"]:
        evidence["currentContext"]["facts"] = merged_facts(evidence["currentContext"]["facts"], current["facts"])
    for field in ("discoveryActivity", "currentPresence", "participants"):
        if more.get(field):
            evidence[field] = more[field]
    return {
        "id": f"discovery:{campaign['gameId']}:{campaign['identity']['raceId']}:{system['systemId']}",
        "kind": "discovery", "title": f"{system['name']} discovered",
        "gameDate": game_date, "systemId": system["systemId"], "sourceTime": source_time,
        "provenance": "aurora-discovery",
        "summary": "The selected civilisation's Aurora exploration record gives this system's discovery date.",
        "evidence": {
            "source": "race-discovery", "systemId": system["systemId"], "gameDate": game_date,
            **evidence,
        },
    }


def merged_facts(first, second):
    result = list(first)
    result.extend(item for item in second if item not in result)
    return result


def colony_observations(previous, campaign):
    if not previous or not previous["coverage"]["colonies"] or not campaign["coverage"]["colonies"]:
        return []
    # Archives from before facility tracking provide no earlier zero-population
    # baseline. Start measuring changes once both snapshots use the new schema.
    if "colonyRecords" not in previous or "colonyRecords" not in campaign:
        return []
    result = []
    for key, colony in campaign["colonyRecords"].items():
        old = previous["colonyRecords"].get(key)
        identity = f"colony:{campaign['gameId']}:{campaign['identity']['raceId']}:{colony['colonyId']}"
        profile = colony["profile"]
        facts = {
            "source": "sync-observation", "colonyName": colony["name"], "bodyName": colony["bodyName"], "bodyId": colony["bodyId"],
            "colonyProfile": profile, "populationMillions": colony["population"], "systemId": colony["systemId"],
            "gameDate": campaign["gameDate"],
        }
        common = {
            "gameDate": campaign["gameDate"], "systemId": colony["systemId"], "sourceTime": campaign["gameTime"],
            "provenance": "sync-observation",
        }
        if old is None:
            result.append(common | {
                "id": identity, "kind": "colony", "title": f"{colony['name']} colony observed",
                "summary": (
                    f"Manual synchronisation first recorded this colony site. {profile['label']}. "
                    f"{profile['description']}"
                ),
                "evidence": facts | {"observationType": "colony-newly-observed"},
            })
        population = colony["population"]
        if population is not None and population > 0 and (old is None or old["population"] == 0):
            residents = population * 1_000_000
            shown_population = f"about {residents:,.0f} residents" if residents >= 1 else "a positive population"
            result.append(common | {
                "id": f"{identity}:population", "kind": "colony-population",
                "title": f"Population recorded at {colony['name']}",
                "summary": (
                    f"Manual synchronisation first recorded {shown_population} at this colony. "
                    f"{profile['label']}. {profile['description']}"
                ),
                "evidence": facts | {"observationType": "colony-population-observed"},
            })
    return result


def snapshot_manifest(row):
    data = json.loads(row["document"])
    return {
        "id": row["id"], "gameDate": row["game_date"], "createdAt": row["created_at"],
        "systemCount": len(data["systems"]), "connectionCount": len({
            tuple(sorted((route["fromJumpPointId"], route["toJumpPointId"]))) for route in data["connections"]
        }),
        "provenance": "sync-snapshot",
    }


def capture_map(conn, record, stamp):
    campaign = record["campaign"]
    positions = {point["systemId"]: point for point in map_settings(record)["positions"]}
    known_systems = []
    for system in campaign["systems"].values():
        position = positions.get(system["systemId"], system)
        known_systems.append({
            "systemId": system["systemId"], "name": system["name"], "gameDate": system["gameDate"],
            "x": position["x"], "y": position["y"],
        })
    known_systems.sort(key=lambda item: item["systemId"])
    connections = sorted(campaign["jumps"].values(), key=lambda link: (link["fromJumpPointId"], link["toJumpPointId"]))
    data = encode({"systems": known_systems, "connections": connections})
    identity = (campaign["gameId"], campaign["identity"]["raceId"], campaign["gameTime"], data)
    snapshot_id = sha256(encode(identity).encode("utf-8")).hexdigest()
    conn.execute("""
        INSERT OR IGNORE INTO historical_maps (id, game_date, game_time, created_at, document) VALUES (?, ?, ?, ?, ?)
    """, (snapshot_id, campaign["gameDate"], campaign["gameTime"], stamp, data))
    record["latestSnapshotId"] = snapshot_id


def synchronise(conn, record, previous, source_events, stamp):
    install(conn)
    campaign = record["campaign"]
    ignored = set(record.get("ignoredEventCategories", []))
    for system in campaign["systems"].values():
        if system["gameDate"]:
            event = chronological_discovery(campaign, system, source_events)
            insert_source_event(conn, "historical_discoveries", event, ignored)
    candidates = [*source_events.values(), *colony_observations(previous, campaign)]
    added = [event for event in candidates if insert_source_event(conn, "historical_events", event, ignored)]
    capture_map(conn, record, stamp)
    record["historyVersion"] = HISTORY_VERSION
    return sorted(added, key=lambda event: (-event["sourceTime"], event["id"]))


def historical_map(conn, snapshot_id):
    if not isinstance(snapshot_id, str) or len(snapshot_id) != 64 or not table_exists(conn, "historical_maps"):
        raise ArchiveError("selection_invalid", "Select a known historical map snapshot.")
    row = conn.execute("SELECT * FROM historical_maps WHERE id = ?", (snapshot_id,)).fetchone()
    if row is None:
        raise ArchiveError("selection_invalid", "Select a known historical map snapshot.")
    return {"snapshot": snapshot_manifest(row)} | json.loads(row["document"])


def create_milestone(conn, record, request):
    title, description = request.get("title"), request.get("description") or ""
    if not isinstance(title, str) or not title.strip() or len(title) > 120 or "\0" in title:
        raise ArchiveError("input_invalid", "A milestone needs a title of up to 120 characters.")
    if not isinstance(description, str) or len(description) > 1200 or "\0" in description:
        raise ArchiveError("input_invalid", "Milestone descriptions must have up to 1,200 characters.")
    system_id = request.get("systemId")
    snapshot_id = request.get("snapshotId") or record.get("latestSnapshotId")
    if snapshot_id is None:
        raise ArchiveError("sync_required", "Press Sync to capture an approved galaxy map before creating a milestone.")
    map_data = historical_map(conn, snapshot_id)
    snapshot = map_data["snapshot"]
    system_name = None
    if system_id is not None:
        snapshot_systems = {str(item["systemId"]): item for item in map_data["systems"]}
        system_name = ensure_visible(snapshot_systems, system_id, "system in this snapshot")["name"]
    conn.execute("""
        INSERT INTO historical_milestones (id, title, description, game_date, created_at, snapshot_id, system_id, system_name)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (uuid4().hex, title.strip(), description.strip(), snapshot["gameDate"], utc_now(), snapshot_id, system_id, system_name))


def archive_history(conn, record, request):
    timeline = events(conn, record, request)
    journal = []
    for event in timeline:
        if event["journal"]:
            reason = "saved"
        elif event["reportCount"] > 0:
            reason = "report"
        elif event["kind"] == "discovery":
            reason = "discovery"
        else:
            continue
        journal.append(event | {"journalReason": reason})
    view_filters = filters(request, record)
    milestones = [
        {
            "id": item["id"], "kind": "discovery", "title": item["title"], "description": item["summary"],
            "gameDate": item["gameDate"], "createdAt": None, "snapshotId": None, "systemId": item["systemId"],
            "systemName": item["systemName"], "provenance": item["provenance"],
        }
        for item in timeline if item["kind"] == "discovery"
    ]
    if table_exists(conn, "historical_milestones"):
        rows = conn.execute("SELECT * FROM historical_milestones")
        for row in rows:
            item = {
                "id": row["id"], "kind": "milestone", "title": row["title"], "description": row["description"],
                "gameDate": row["game_date"], "createdAt": row["created_at"], "snapshotId": row["snapshot_id"],
                "systemId": row["system_id"], "systemName": row["system_name"], "provenance": "manual",
            }
            if matches(item, view_filters):
                milestones.append(item)
    milestones.sort(key=lambda item: (item["gameDate"], item["createdAt"] or "", item["id"]), reverse=True)
    snapshots = []
    if table_exists(conn, "historical_maps"):
        rows = conn.execute("SELECT * FROM historical_maps ORDER BY game_time DESC, created_at DESC, id")
        snapshots = [snapshot_manifest(row) for row in rows]
    return {
        "initialized": record.get("historyVersion") == HISTORY_VERSION,
        "timeline": timeline, "journal": journal,
        "milestones": milestones, "snapshots": snapshots, "categories": categories(record), "systems": systems(record),
        "latestSnapshotId": record.get("latestSnapshotId"),
    }
