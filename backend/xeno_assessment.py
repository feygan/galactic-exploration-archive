"""Explain an identification using only the observer's released Xenology record.

A judgement is never promoted to a classification. Repeated names, classes and
sightings count once per channel. No database connection, appearance, generated
text, player notes, previous assessments or inferred links enter the ranking.
"""

from collections import defaultdict
import re


# A designation is weak evidence even if several ships share it. Prefer specific
# phrases over common words ("ancient", "worker", "raider", "drone", "gate").
_NAMES = {
    "swarm": r"star swarm|swarm (?:worker|queen|hive|drone|ship)s?|hive (?:ship|mind|queen)s?|bio[- ]?ships?",
    "precursor": r"precursors?|precusors?|tomb (?:ship|fleet|guardian)s?",
    "invader": r"invaders?|invasion command|(?:aether )?rift (?:ship|fleet|traveller)s?",
    "rakhas": r"rakhas|greenskins?",
    "raider": r"eldar|aether raiders?|aether gate (?:ship|tender)s?",
    "ancient": r"ancients|ancient (?:defence forces|relics?|harvester|outpost|station|constructs?)",
}
_NAMES = {k: re.compile(r"\b(?:" + v + r")\b", re.I) for k, v in _NAMES.items()}
_PROFILE = {
    "swarm": r"bio[- ]?energy|hive (?:ship|mind|growth)|swarm (?:worker|extraction)|living hull",
    "precursor": r"precursor (?:automation|control|technology)|tomb (?:complex|guardian)",
    "invader": r"aether rift (?:transit|travel|drive)|invader technology",
    "raider": r"aether gate (?:generator|transit|drive|travel)|eldar technology",
    "ancient": r"ancient (?:automation|technology|harvester|construct control)",
    "rakhas": r"rakhas (?:warband|technology|battlewagon)",
}
_PROFILE = {k: re.compile(r"\b(?:" + v + r")\b", re.I) for k, v in _PROFILE.items()}

# Only match directly attributed actions from player-visible log messages.
# A rift mentioned elsewhere in a system, a victim or a question is insufficient.
_ACTIVITY = (
    ("Rift transit", r"(?:arrived|emerged|entered|passed) (?:from |through |via )(?:an? |the )?aether rift"),
    ("Gate transit", r"(?:arrived|emerged|entered|passed|departed) (?:from |through |via )(?:an? |the )?aether gate"),
    ("Tomb emergence", r"emerged from (?:an? |the )?(?:precursor )?tomb"),
    ("Bio-energy extraction", r"(?:extracted|absorbed|harvested) bio[- ]?energy"),
    ("Raid", r"raided (?:our |the )?(?:colony|settlement|population)"),
    ("Attack", r"(?:attacked|opened fire on|fired on|boarded) (?:our|a friendly)"),
)


def activity(text, designation):
    """Return a bounded observation, never the arbitrary contents of a log line."""
    if len(text) > 800 or "?" in text:
        return
    match = re.match(r"^(?:ships? (?:of|belonging to) |a fleet of )?" + re.escape(designation)
                     + r"(?:['’]s)? (?:ships? |vessels? |fleet )?(?:ha(?:ve|s) )?", text, re.I)
    if match:
        action = text[match.end():]
        for label, expression in _ACTIVITY:
            if re.match(expression + r"(?!\w)", action, re.I):
                return label


def _rows(source, title):
    for section in source["sections"]:
        if section["title"] == title:
            yield from section["rows"]


def _seen(source):
    systems = set()
    for row in _rows(source, "Current contacts"):
        if row["value"].startswith("Ship · "):
            systems.add(row.get("systemId"))
    for row in _rows(source, "Known ships"):
        if row.get("status") == "Observed" or "Last seen " in row["value"]:
            systems.add(row.get("systemId"))
    return {i for i in systems if isinstance(i, int)}


def remember(source, old, campaign):
    """Keep one record per sighted system across Sync, even after a ship moves."""
    systems = _seen(source)
    if old:
        systems.update(_seen(old))
        systems.update(old.get("sightedIn", []))
    source["sightedIn"] = sorted(i for i in systems if str(i) in campaign["systems"])


def context(campaign):
    """Index only the surveyed sites in the player's existing map, once per view."""
    sites = defaultdict(set)
    for body in campaign.get("bodies", {}).values():
        for key in ("constructs", "ruins"):
            if body.get(key):
                sites[key].add(body["systemId"])
    # A class match is useful when all comparable, independently identified
    # observations agree. An ordinary civilisation with the same measurements
    # disqualifies the match. Never learn from a player assignment or a guess.
    profiles = defaultdict(set)
    for entry in campaign.get("xenology", {}).values():
        if entry["kind"] != "race" or entry["classification"] in ("unknown", "other"):
            continue
        for signature in _profiles(entry):
            profiles[signature].add(entry["classification"])
    return sites, campaign.get("systems", {}), profiles


def _profiles(source):
    for row in _rows(source, "Observed classes"):
        # Use the already-released readings, including v2.29 records.
        if row["label"].endswith((" · Notes", " · Summary")):
            continue
        parts = row["value"].split(" · ")
        if parts[0] not in ("Military", "Commercial", "Light naval"):
            continue
        readings = [p for p in parts[1:] if p.startswith(("Observed signature ", "Fastest observed "))]
        if len(readings) == 2:
            yield parts[0], *readings


def _result(status, code="", label="", reasons=(), limits=(), alternatives=()):
    return dict(status=status, candidate=code, label=label, reasons=list(reasons),
                limits=list(limits), alternatives=list(alternatives))


def assess(source, labels, surroundings, *, assigned="", custom="", manual=False, stale=False):
    code = assigned or source["classification"]
    limits = []
    if stale:
        limits.append("This contact is absent from the latest Sync. Only its last known record is available.")
    if assigned or manual:
        if code == "unknown":
            return _result("Unidentified", limits=limits + ["You left the identification open in GEA."])
        return _result("Player confirmed", code, custom if code == "custom" and custom else labels[code],
                       ["You chose this classification in GEA."], limits)
    if code not in ("unknown", "other"):
        if code == "lost-colony":
            reason = "A rediscovery record matches a single known settlement in that system."
        elif code in _NAMES:
            reason = "Aurora's revealed contact or species record identifies this special race."
        else:
            reason = "Aurora has identified the contact through established communication and a revealed portrait."
        if code == "npr":
            limits.append("The NPR's starting level is unknown.")
        return _result("Confirmed", code, labels[code], [reason], limits)
    if stale:
        return _result("Unidentified", limits=limits)
    if code == "other":
        limits.append("Aurora reports a special race outside the recognised set.")

    # Each candidate must have a specific indicator. General context alone
    # (hostility, traffic, a failed translation, a nearby ruin) cannot select one.
    leads = defaultdict(dict)

    def add(key, channel, reason):
        leads[key].setdefault(channel, reason)

    def match(text, patterns, channel, origin):
        if re.search(r"\b(?:anti|counter|prevention|against|unconfirmed|possible|suspected|no|not)\b|\?", text, re.I):
            return
        for key, rule in patterns.items():
            if found := rule.search(text):
                quote = text if len(text) <= 100 else found.group()
                add(key, channel, f"{origin} “{quote}” is consistent with {labels[key]}.")

    match(source["name"], _NAMES, "names", "Aurora's contact designation")
    for row in _rows(source, "Observed classes"):
        name = row["label"]
        if name.endswith(" · Notes"):
            continue
        if name.endswith(" · Summary"):
            # Class summaries can repeat a designation. Never count a repeated
            # name as independent evidence about the design.
            design = re.sub(re.escape(name.removesuffix(" · Summary")), "", row["value"], flags=re.I)
            design = re.sub(r"\bhive (?:ship|mind)\b", "", design, flags=re.I)
            match(design, _PROFILE, "design", "The observed class summary")
        else:
            match(name, _NAMES, "names", "The class designation")
    for title in ("Known ships", "Current contacts", "Ground observations"):
        for row in _rows(source, title):
            if row["status"] == "Observed" and (title != "Current contacts" or row["value"].startswith("Ship · ")):
                match(row["label"], _NAMES, "names", "The observed designation")
    for row in _rows(source, "Known technology"):
        match(row["label"], _PROFILE, "design", "The observed technology")
    ground = " ".join(r["label"] for r in _rows(source, "Ground observations")).casefold()
    if re.search(r"\bwarbands?\b", ground) and re.search(r"\bbattlewagons?\b", ground):
        add("rakhas", "ground", "Both warbands and battlewagons appear in ground observations.")
    events = {r["label"]: r["value"] for r in _rows(source, "Encounter evidence")}
    for event, key in (("Rift transit", "invader"), ("Gate transit", "raider"),
                       ("Tomb emergence", "precursor"), ("Bio-energy extraction", "swarm")):
        if event in events:
            add(key, "activity", f"The contact log records {event.lower()} on {events[event]}.")

    sites, systems, profiles = surroundings
    for signature in _profiles(source):
        known = profiles.get(signature, set())
        if len(known) == 1 and (kind := next(iter(known))) in _NAMES:
            add(kind, "comparison", f"An observed class matches the {labels[kind]} record for class group, "
                f"signature and speed ({' · '.join(signature)}).")
    visited = _seen(source) | set(source.get("sightedIn", ()))
    visited = sorted(i for i in visited if str(i) in systems)
    names = [systems[str(i)]["name"] for i in visited]
    com = next((r["value"] for r in _rows(source, "Identity and contact") if r["label"] == "Communication"), "")
    stance = next((r["value"] for r in _rows(source, "Diplomacy") if r["label"] == "Our stance"), "")
    colonies = [r for r in _rows(source, "Observed colonies") if r["status"] == "Observed"]
    populations = [r for r in colonies if r["value"].startswith("Population (millions): ")]
    inhabited = any(not re.match(r"Population \(millions\): 0(?: ·|$)", r["value"]) for r in populations)
    empty = [r for r in populations if re.match(r"Population \(millions\): 0 · Installations: [1-9]", r["value"])]
    for row in empty:
        sid = row.get("systemId")
        if sid in sites["constructs"]:
            add("ancient", "settlement", f"No population is reported at the installations at {row['label']}. "
                "A surveyed Ancient construct is recorded in the same system.")
    if ground and populations and not inhabited and not visited and not empty:
        add("rakhas", "settlement", "The contact has ground units and no reported civilians at its observed settlements.")
    if "Raid" in events:
        add("raider", "raid", f"The contact log records a raid on {events['Raid']}.")
    if not leads:
        if com == "Established" or inhabited:
            limits.append("Diplomacy or occupied settlements cannot distinguish an NPR from another player.")
        if com == "Impossible":
            limits.append("Communication is impossible, a condition shared by several types of contact.")
        if stance in ("Hostile", "Combat"):
            limits.append("Our stance does not establish their identity or who initiated an encounter.")
        if len(visited) > 1:
            limits.append(f"Ship sightings span {len(visited)} systems but give no distinctive identity.")
        limits.append("No distinctive identification evidence is available yet.")
        return _result("Unidentified", limits=limits)

    # General evidence may corroborate a specific observation. Naming alone
    # cannot reach the highest provisional grade, however many ships are seen.
    contextual = defaultdict(dict)
    for key in leads:
        if com == "Impossible":
            contextual[key]["contact"] = "Aurora records communication as impossible. Several special races share this trait."
        if "Attack" in events and key != "ancient":
            contextual[key]["behaviour"] = f"The contact log records an attack on our side on {events['Attack']}."
        if len(visited) > 1 and key in ("swarm", "invader", "raider"):
            places = ", ".join(names[:3]) + (" and others" if len(names) > 3 else "")
            contextual[key]["movement"] = f"Ships were seen in {len(visited)} systems including {places}."
        site = {"ancient": "constructs", "precursor": "ruins"}.get(key)
        if site and "settlement" not in leads[key]:
            overlap = sorted(set(visited) & sites[site])
            if overlap:
                place = systems[str(overlap[0])]["name"]
                contextual[key]["site"] = f"A ship was seen in {place}, where {site} have been surveyed. Ownership is unknown."

    def rank(key):
        return len(leads[key]), len(contextual[key])

    choices = sorted(leads, key=lambda k: (-len(leads[k]), -len(contextual[k]), labels[k]))
    key = choices[0]
    if len(choices) > 1 and rank(key) == rank(choices[1]):
        return _result("Unidentified", reasons=[next(iter(leads[k].values())) for k in choices],
                       limits=limits + ["The leading explanations are equally supported. No identification has been selected."],
                       alternatives=[labels[k] for k in choices])

    reasons = list(leads[key].values()) + list(contextual[key].values())
    count = len(reasons)
    well_supported = (len(leads[key]) >= 2 or
                      (("design" in leads[key] or "comparison" in leads[key])
                       and {"contact", "behaviour", "movement"} <= contextual[key].keys() and len(visited) >= 3))
    status = ("Highly probable" if count >= 3 and well_supported else
              "Probable" if count >= 2 else "Suspected")
    if "comparison" in leads[key]:
        limits.append("Other races may share these readings or operate captured vessels.")
    if "names" in leads[key]:
        limits.append("Ship and class designations may be assigned by the observer. Related names count only once.")
    if len(choices) > 1:
        status = "Suspected"
        limits.extend(next(iter(leads[k].values())) for k in choices[1:])
    if com == "Established" or stance in ("Allied", "Friendly") or inhabited:
        status = "Suspected"
        limits.append("Established contact, friendly relations or a populated colony also fit a conventional civilisation.")
    if key == "ancient" and "Attack" in events:
        status = "Suspected"
        limits.append("An attack on our side conflicts with the expected behaviour of the Ancients.")
    if key == "rakhas" and visited:
        status = "Suspected"
        limits.append("Recorded ship activity is unusual for a ground-based Rakhas population.")
    limits.append("The evidence does not establish a confirmed identity.")
    return _result(status, key, labels[key], reasons, limits, [labels[k] for k in choices[1:]])
