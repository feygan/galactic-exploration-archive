"""Observer-only evidence shared by the seven behavioural profiles.

Use the observed cards and revealed biology, never an underlying unit design,
an internal race type, generated text or a saved interpretation.
"""
from collections import defaultdict
import re


CATEGORIES = {
    "Biology and identity": "names physiology contact",
    "Ships and technology": "design comparison shields shipping",
    "Ground forces": "ground surface",
    "Military behaviour": "behaviour raid",
    "Territory and economy": "settlement expansion industry growth diplomacy stance population mineral",
    "History and encounters": "activity recurrence movement site pattern sizes numbers grouping",
}
CATEGORY = {tag: label for label, tags in CATEGORIES.items() for tag in tags.split()}


def breakdown(signals):
    groups = {label: dict(label=label, score=0, support=[], against=[]) for label in CATEGORIES}
    for (channel, _), (score, reason, _) in signals.items():
        group = groups[CATEGORY[channel]]
        group["score"] += score
        group["support" if score > 0 else "against"].append(f"{score:+d} · {reason}")
    return list(groups.values())


def rows(entry, title):
    for section in entry.get("sections", []):
        if section["title"] == title:
            for row in section["rows"]:
                if row.get("status") in ("Observed", "Confirmed"):
                    yield row


def measured(value):
    try:
        return float(str(value).replace(",", "")) > 0
    except ValueError:
        return False


# Only match a complete, publicly revealed fingerprint, including deviations.
# These are the ranges on the species card, with temperature in Celsius.
_TOLERANCES = {
    "precursor": ("0.03 to 0.57 atm", "-43.15 to 56.85 °C", "0.075 to 2.925 G", "10 atm"),
    "raider": ("0.04 to 0.36 atm", "-43.15 to 56.85 °C", "0.075 to 2.925 G", "10 atm"),
    "swarm": ("0.03 to 0.57 atm", "-93.15 to 106.85 °C", "0.1 to 3.9 G", "20 atm"),
    "rakhas": ("0.015 to 0.285 atm", "-53.15 to 66.85 °C", "0.075 to 2.925 G", "10 atm"),
}


def physiology(campaign):
    linked = defaultdict(list)
    entries = campaign.get("xenology", {})
    own = set(campaign.get("xenoOwnSpecies", []))
    for rid, item in entries.items():
        if item["kind"] == "race":
            for key in item.get("links", []):
                if key.startswith("species:"):
                    linked[key].append(rid)
    result = {}
    for sid, owners in linked.items():
        item = entries.get(sid)
        if (len(owners) != 1 or sid in own or not item or item.get("classification") != "species"
                or len(entries[owners[0]]["links"]) != 1):
            continue
        facts = {r["label"]: r["value"] for r in rows(item, "Biology") if r["status"] == "Confirmed"}
        if facts.get("Breathing gas") != "Oxygen":
            continue
        observed = tuple(facts.get(k) for k in ("Breathing gas partial pressure", "Temperature", "Gravity",
                                                "Maximum atmospheric pressure"))
        for kind, expected in _TOLERANCES.items():
            if observed == expected:
                result[owners[0]] = kind
    return result


_EXCLUDE = re.compile(r"\b(?:anti|counter|prevention|against|unconfirmed|possible|suspected|no|not|unknown)\b|\?", re.I)


def designation(value):
    return not _EXCLUDE.search(value) or value.casefold() == "decurion anti-aircraft mech"


def _ground(source, add):
    # One row cannot fill two roles. Repeated labels, repeated IDs and
    # ambiguous labels cannot create another independent observation.
    units, designations = {}, set()
    for row in rows(source, "Ground observations"):
        name = " ".join(row["label"].casefold().split())
        key = row.get("cardId") or name
        if name and designation(name) and name not in designations and key not in units:
            units[key] = name
            designations.add(name)
    names = set(units.values())
    warbands = {n for n in names if re.search(r"\bwarbands?\b", n)}
    wagons = {n for n in names if re.search(r"\bbattlewagons?\b", n)}
    if warbands - wagons and wagons - warbands:
        add("rakhas", "ground", "Separate warband and battlewagon designations are recorded.", 18, True)
    # A reported formation pattern is supporting evidence, never a unique
    # race identifier. Use one combined contribution, regardless of losses.
    combat = any(re.fullmatch(r"praetorian (?:combat |battle )?mechs?", n) for n in names)
    support = any(re.fullmatch(r"decurion (?:aa |support |anti-aircraft )?mechs?", n) for n in names)
    if combat and support:
        full = bool(names & {"centurion", "centurions"})
        detail = " alongside Centurion units" if full else ""
        add("precursor", "ground", f"Separate Praetorian and Decurion mech classes{detail} resemble a reported "
            "Precursor force. The designations are not unique.", 10 if full else 6)
    return bool(units)


def _card_evidence(source, add):
    shields, ground_action, point_defence = set(), False, False
    for card in source.get("classCards", []):
        if card.get("stale") or card.get("parentId") != source.get("id"):
            continue
        if card["kind"] == "ground-class":
            for row in rows(card, "Ground observations"):
                if row["label"] in ("Hits", "Penetrations", "Units lost") and measured(row["value"]):
                    ground_action = True
        elif card["kind"] == "ship-class":
            for row in rows(card, "Combat observations"):
                if not measured(row["value"]):
                    continue
                if row["label"] == "Shield strength":
                    shields.add(card["name"].strip().casefold())
                if row["label"] in ("Total energy point defence shots", "Peak energy point defence shots"):
                    point_defence = True
    if len(shields) >= 2:
        for kind in ("swarm", "raider"):
            add(kind, "shields", f"Shield strength measured on {len(shields)} classes is atypical of this "
                "profile. Captured designs remain possible.", -8)
    if ground_action:
        add("ancient", "surface", "Ground units attributed to this contact have combat records. "
            "Abandoned Ancient sites have no defending forces.", -18)
    if point_defence:
        add("ancient", "behaviour", "Recorded point defence fire indicates operating ships.", -12)


def _vessels(source, visited):
    obs = source.get("observations", {})
    state = source.get("_observed", {})
    return bool(visited or obs.get("ships") or obs.get("tracks") or state.get("episodes")
                or state.get("paths") or any(r["label"] == "Discovered hulls" and measured(r["value"])
                                             for c in source.get("classCards", []) if c["kind"] == "ship-class"
                                             and c.get("parentId") == source.get("id")
                                             for r in rows(c, "Class profile"))
                or any(s["title"] == "Known ships" and s["rows"] for s in source["sections"]))


def additional(source, visited, events, biology, add):
    if kind := biology.get(source.get("id")):
        add(kind, "physiology", "The only linked species matches the oxygen, temperature, gravity and "
            "pressure tolerances of this profile. The species could be a subject population.", 12, True)
    _card_evidence(source, add)
    ground = _ground(source, add)
    vessels = _vessels(source, visited)
    if vessels:
        add("rakhas", "movement", "Known vessels, including earlier sightings and losses, conflict with "
            "a surface-only population.", -10)
    elif ground:
        obs = source.get("observations", {})
        settlements = obs.get("colonies", [])
        if (settlements and all(c.get("population") == 0 and c.get("installations") == 0 for c in settlements)
                and not obs.get("classes") and not source.get("_observed", {}).get("classes")):
            add("rakhas", "settlement", "Ground units and measured zero civilian populations, with no known "
                "ships or installations.", 14, True)
    if "Gate transit" in events:
        add("invader", "activity", "The contact used an Aether Gate, distinct from an Aether Rift.", -12)
    if "Rift transit" in events:
        add("raider", "activity", "The contact used an Aether Rift, distinct from a Raider gate.", -12)
    if any(r["value"] == "We grant: Granted · They grant: Granted" for r in rows(source, "Treaty rights")):
        add("conventional", "diplomacy", "Both civilisations grant treaty rights.", 18, True)
        for kind in ("precursor", "swarm", "invader", "rakhas", "raider", "ancient"):
            add(kind, "diplomacy", "Reciprocal treaty rights favour ordinary diplomatic relations.", -9)
