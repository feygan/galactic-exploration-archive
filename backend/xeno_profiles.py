"""Compare player-visible contact profiles, using support points, never odds.

Values here are Archive judgements, not Aurora constants. Every score carries
its contributing evidence. A context signal cannot nominate a race by itself.
"""
from collections import defaultdict

from xeno_encounters import DAY


TYPES = ("precursor", "swarm", "invader", "rakhas", "raider", "ancient", "conventional")
NORMAL = {"major", "minor", "industrial", "preindustrial", "npr", "player"}
WEIGHT = {"names": 10, "design": 20, "comparison": 16, "ground": 18, "settlement": 14,
          "activity": 24, "raid": 12, "contact": 5, "behaviour": 6, "movement": 5, "site": 5}
QUESTIONS = {
    "precursor": "Check whether repeat sightings coincide with a surveyed ruin or a recorded tomb emergence.",
    "swarm": "Look for independent evidence of biological vessels or extraction at the observed site.",
    "invader": "Seek a direct record of this contact arriving through an Aether Rift.",
    "rakhas": "Establish whether the observed ground population includes civilians.",
    "raider": "Look for an attributed gate transit and establish whether a raid was recorded.",
    "ancient": "Check the population at the installation and compare later sightings at the same relic.",
    "conventional": "Check for direct communications, civilian settlement and changes in local industry.",
}


def _readings(entry):
    state = entry.get("_observed", {})
    observed = entry.get("observations", {})
    classes = list(state.get("classes", {}).values()) or observed.get("classes", [])
    values = {(c["group"], c["tons"], c["speed"]) for c in classes
              if c.get("tons") and c.get("speed") and c.get("group") not in (None, "Unclassified")}
    tech = frozenset(t.casefold() for t in (state.get("technologies") or observed.get("technologies", [])))
    return values, tech


def references(campaign, profiles, retired, signatures):
    """Index only identified contacts from this observer, including explicit corrections."""
    matches = defaultdict(list)
    records = []
    for key, entry in {**retired, **campaign.get("xenology", {})}.items():
        if entry["kind"] != "race":
            continue
        profile = profiles.get(key, {})
        code = profile.get("classification", entry["classification"])
        if code in NORMAL:
            code = "conventional"
        if code not in TYPES:
            continue
        values, tech = _readings(entry)
        record = (key, code, profile.get("name") or entry["name"], "classification" in profile,
                  values, tech, _pattern(entry))
        for signature in signatures(entry):
            matches[signature].append(record)
        records.append(record)
    return matches, records


def _pattern(entry):
    state = entry.get("_observed", {})
    episodes = state.get("episodes", [])
    return {tag for tag, present in (
        ("multi-system movement", state.get("changedSystem")),
        ("mixed ship groups", state.get("mixed")),
        ("contrasting ship sizes", any(e.get("sizeContrast") for e in episodes)),
        ("repeat visits", len(episodes) > len({e["system"] for e in episodes})),
        ("settlement growth", state.get("growth")),
        ("increasing visible ship counts", any(e.get("more") for e in episodes)),
        ("sustained presence", any(e["end"] - e["start"] >= 30 * DAY for e in episodes)),
    ) if present}


def _comparable(a, b):
    # Approximate resemblance requires two distinct class readings on each
    # side. One reference hull size cannot account for a whole distribution.
    def similar(x, y):
        return x[0] == y[0] and all(abs(v - w) <= 0.1 * max(v, w) for v, w in zip(x[1:], y[1:]))
    if min(len(a), len(b)) < 2:
        return False
    # Two disjoint pairs exist iff the matching edges span at least two
    # distinct endpoints on each side.
    left, right = set(), set()
    for x in a:
        for y in b:
            if similar(x, y):
                left.add(x)
                right.add(y)
                if len(left) > 1 and len(right) > 1:
                    return True
    return False


def compare(source, signatures, library, add):
    matches, records = library
    key = source.get("id")
    summary = []
    labels = defaultdict(set)
    for signature in signatures(source):
        hits = [r for r in matches.get(signature, ()) if r[0] != key]
        if len({r[1] for r in hits}) == 1:
            for r in hits:
                labels[r[0]].add("matching class group, signature and observed speed")
        elif hits:
            summary.append("Several identities share a class reading. That match earns no points.")
    classes, tech = _readings(source)
    patterns = _pattern(source)
    similar, technologies = [], []
    for r in records:
        if r[0] == key:
            continue
        if _comparable(classes, r[4]):
            similar.append(r)
        if len(tech & r[5]) >= 2:
            technologies.append(r)
    for hits, phrase in ((similar, "similar sizes and speed ranges in multiple class groups or designs"),
                         (technologies, "at least two matching technologies")):
        if len({r[1] for r in hits}) == 1:
            for r in hits:
                labels[r[0]].add(phrase)
    for rid, kind, name, manual, _, _, pattern in sorted(records, key=lambda r: (r[3], r[2], r[0])):
        if rid not in labels:
            continue
        provenance = "Player confirmed" if manual else "Aurora confirmed"
        features = sorted(labels[rid])
        shared = sorted(patterns & pattern)
        reason = f"{name} ({provenance}) · " + ", ".join(features + shared) + "."
        summary.append(reason)
        # One reference channel per identity. Generic behaviour and overlapping
        # technology support a match but cannot identify a contact on their own.
        physical = any("speed" in item for item in features)
        weight = (8 if manual else 16) if physical else (3 if manual else 5)
        add(kind, "comparison", reason, weight, physical)
    return list(dict.fromkeys(summary))[:8]


def _behaviour(source, bodies, systems, add):
    state = source.get("_observed", {})
    obs = source.get("observations", {})
    episodes = state.get("episodes", [])
    events = [] if obs.get("ambiguous") else state.get("events", obs.get("events", []))
    repeated = len(episodes) > len({e["system"] for e in episodes})
    if repeated:
        add("raider", "pattern", "Ship contact resumed in a previously visited system. Coverage may have lapsed.", 3)
    if state.get("changedSystem"):
        places = [systems[str(i)]["name"] for i in state.get("movement", []) if str(i) in systems]
        detail = " · " + ", ".join(places) if places else ""
        for kind in ("invader", "swarm", "raider"):
            add(kind, "movement", f"The same ship has been observed in different systems{detail}.", 6)
        add("rakhas", "movement", "The same vessel was tracked between systems.", -12)
    if any(e.get("more") for e in episodes):
        add("swarm", "numbers", "More ships appeared alongside previously seen hulls. Construction is unverified.", 4)
    if state.get("growth"):
        add("conventional", "growth", "Successive readings show growth at the same settlement.", 10, True)
    if any(e.get("sizeContrast") for e in episodes):
        add("swarm", "sizes", "One ship signature was at least five times the next largest in a group of three or more.", 3)
    mineral_sites = []
    for ident, site in state.get("sites", {}).items():
        body = bodies.get(ident)
        if not body or not body.get("surveyed"):
            continue
        name = body["name"]
        duration = site["last"] - site["first"]
        returned = site["visits"] > 1
        if returned or duration >= 30 * DAY:
            prefix = "Renewed" if returned else "Repeated"
            if body.get("ruins"):
                add("precursor", "site", f"{prefix} ship sightings at the surveyed ruins on {name}.", 14, True)
            if body.get("constructs"):
                add("ancient", "site", f"{prefix} ship sightings at the construct on {name}.", 12, True)
            if any((m.get("amount") or 0) > 0 for m in body.get("minerals") or []):
                mineral_sites.append(int(ident))
                add("swarm", "mineral", f"{prefix} sightings at {name}, a body with surveyed minerals. Extraction is unverified.", 4)
    for e in episodes:
        if not (e.get("more") and e.get("sizeContrast")):
            continue
        if any(bodies[str(i)]["systemId"] == e["system"] for i in mineral_sites):
            # Treat the combined circumstances as one tentative explanation,
            # without also counting its ingredients as independent signals.
            add("swarm", "grouping", "Contrasting ship sizes and rising observed numbers coincide in a system "
                "with repeat visits to a mineral-bearing body. A convoy could also explain this.", 11, True)
            break
    for kind, action in (("swarm", "Bio-energy extraction"), ("invader", "Rift transit"),
                         ("raider", "Raid"), ("precursor", "Tomb emergence")):
        moments = {e["time"] for e in events if e["type"] == action and e.get("direction") != "departure"}
        if len(moments) >= 2:
            add(kind, "recurrence", f"{action} recorded at {len(moments)} distinct times.", 8)
    # Count only visits bracketed by explicit gate arrivals and departures.
    arrivals, short = {}, 0
    for event in sorted(events, key=lambda e: e["time"]):
        sid = event.get("systemId")
        if event["type"] != "Gate transit" or sid is None:
            continue
        if event.get("direction") == "arrival":
            arrivals.setdefault(sid, event["time"])
        elif event.get("direction") == "departure" and sid in arrivals:
            if 0 < event["time"] - arrivals.pop(sid) <= 30 * DAY:
                short += 1
    if short:
        visits = "gate visit" if short == 1 else "gate visits"
        add("raider", "pattern", f"{short} {visits} with recorded arrival and departure within 30 days.", 9)
    colonies = obs.get("colonies", [])
    inhabited = [c for c in colonies if (c.get("population") or 0) > 0]
    if inhabited:
        add("conventional", "settlement", "Civilian population recorded at a settlement.", 14, True)
    if len({c.get("systemId") for c in inhabited if c.get("systemId")}) > 1:
        add("conventional", "expansion", "Populated settlements recorded in different systems.", 8)
    if any((c.get("factories") or 0) > 0 or (c.get("research") or 0) > 0 for c in colonies):
        add("conventional", "industry", "Production or research facilities have been reported.", 6)
    if any(c.get("diplomatic") for c in obs.get("classes", [])):
        add("conventional", "diplomacy", "A diplomatic vessel class has been identified.", 14, True)
    if any(c.get("group") == "Commercial" for c in obs.get("classes", [])):
        add("conventional", "shipping", "Commercial ship classes have been observed.", 5)
    for colony in colonies:
        body = bodies.get(str(colony.get("bodyId")))
        if not body or not body.get("surveyed") or colony.get("population") != 0:
            continue
        if body.get("ruins") and any(s["title"] == "Ground observations" for s in source["sections"]):
            add("precursor", "settlement", f"A zero-population site on {body['name']} coincides with ruins. Ground units are known.", 14, True)
        if body.get("constructs") and (colony.get("installations") or 0) > 0:
            add("ancient", "settlement", f"Unpopulated installations coincide with a surveyed construct on {body['name']}.", 19, True)


def evaluate(source, labels, environment, signatures, leads, traits, confirmed, limits):
    """Score independent lines once, keeping conflicting observations visible."""
    sites, systems, library, bodies = environment
    evidence = {kind: {} for kind in TYPES}
    com, stance, inhabited, visited, events = traits

    def add(kind, channel, reason, score, specific=False):
        key = channel, score > 0
        prior = evidence[kind].get(key)
        if prior is None or abs(score) > abs(prior[0]):
            evidence[kind][key] = (score, reason, specific)

    for kind, observations in leads.items():
        for channel, reason in observations.items():
            add(kind, channel, reason, WEIGHT[channel], True)
    refs = compare(source, signatures, library, add)
    _behaviour(source, bodies, systems, add)
    if com == "Established":
        add("conventional", "diplomacy", "Communications are established.", 14, True)
    if stance in ("Friendly", "Allied"):
        add("conventional", "stance", "Our recorded diplomatic stance is friendly or allied.", 3)
    for kind in TYPES[:-1]:
        if com == "Impossible":
            add(kind, "contact", "Communication is marked impossible. Several special races share this trait.", 5)
        if "Attack" in events:
            add(kind, "behaviour", f"An attack on our side was recorded on {events['Attack']}.",
                -16 if kind == "ancient" else 6)
        if stance in ("Friendly", "Allied") or com == "Established":
            add(kind, "diplomacy", "Established communication or friendly relations favour a conventional civilisation.", -6)
        if inhabited:
            add(kind, "population", "Civilian settlement also fits a conventional civilisation.", -10)
        if len(visited) > 1 and kind in ("swarm", "invader", "raider"):
            names = [systems[str(i)]["name"] for i in visited[:3]]
            add(kind, "movement", f"Ship sightings span {len(visited)} systems including {', '.join(names)}.", 5)
        if visited and kind == "rakhas":
            add(kind, "movement", "Ship sightings are unusual for a surface tribe.", -10)
        site = {"ancient": "constructs", "precursor": "ruins"}.get(kind)
        if site and ("settlement", True) not in evidence[kind]:
            overlap = sorted(set(visited) & sites[site])
            if overlap:
                name = systems[str(overlap[0])]["name"]
                add(kind, "site", f"A ship was seen in {name}, where {site} have been surveyed. Ownership is unknown.", 5)

    if ("grouping", True) in evidence["swarm"]:
        for channel in ("sizes", "numbers", "mineral"):
            evidence["swarm"].pop((channel, True), None)
    rows, viable = [], []
    for kind, signals in evidence.items():
        total = sum(v[0] for v in signals.values())
        support = [f"+{score} · {text}" for score, text, _ in signals.values() if score > 0]
        against = [f"{score} · {text}" for score, text, _ in signals.values() if score < 0]
        specific = sum(1 for _, _, distinctive in signals.values() if distinctive)
        row = dict(code=kind, label=labels[kind], score=total, support=support, against=against,
                   verdict="Contradicted" if total < 0 else "Insufficient evidence")
        # Even an accumulation of general clues cannot start a hypothesis.
        if specific and total > 0:
            strong = specific >= 2 or (
                any((k, True) in signals for k in ("design", "comparison"))
                and all((k, True) in signals for k in ("contact", "behaviour", "movement")) and len(visited) >= 3)
            row["verdict"] = ("Highly probable" if total >= 35 and strong and len(support) >= 3 else
                              "Probable" if total >= 15 and len(support) >= 2 else "Suspected")
            if against or (("grouping", True) in signals and specific == 1):
                row["verdict"] = "Suspected"
            viable.append(row)
        rows.append(row)
    rows.sort(key=lambda row: (-row["score"], row["label"]))
    viable.sort(key=lambda row: (-row["score"], row["label"]))
    result = dict(profiles=rows, references=refs, requirements=[])
    if confirmed:
        result.update(confirmed)
        if confirmed["status"] == "Player confirmed":
            result["requirements"] = ["Check for independent confirmation in the next contact record."]
        return result

    if not viable:
        if com == "Impossible":
            limits.append("Communication is impossible, a condition shared by several types of contact.")
        if stance in ("Hostile", "Combat"):
            limits.append("Our stance does not establish their identity or who initiated an encounter.")
        limits.append("No distinctive identification has enough support yet.")
        result.update(status="Unidentified", candidate="", label="", reasons=[], limits=limits, alternatives=[],
                      requirements=["Record a vessel signature and observed speed or establish communications.",
                                    "Check for an event that can be attributed to this contact."])
        return result
    best = viable[0]
    kind = best["code"]
    close = [v for v in viable if best["score"] - v["score"] <= 3]
    if len(close) > 1:
        for row in close:
            row["verdict"] = "Inconclusive"
        return result | dict(status="Unidentified", candidate="", label="", reasons=[v["support"][0] for v in close],
                             limits=limits + ["The leading explanations are too close to distinguish."],
                             alternatives=[v["label"] for v in close], requirements=[QUESTIONS[v["code"]] for v in close[:3]])
    if ("comparison", True) in evidence[kind]:
        limits.append("Similar readings can result from shared or captured designs.")
    if ("names", True) in evidence[kind]:
        limits.append("Observer designations can be misleading. Related names count only once.")
    if kind == "conventional":
        limits.append("These observations do not establish player control or an NPR starting level.")
    if len(viable) > 1:
        for contender in viable:
            contender["verdict"] = "Suspected"
        limits.append("Another profile has independent supporting evidence.")
    limits.extend(best["against"])
    limits.append("The evidence does not establish a confirmed identity.")
    return result | dict(status=best["verdict"], candidate=kind, label=best["label"],
                         reasons=best["support"], limits=limits, alternatives=[v["label"] for v in viable[1:]],
                         requirements=[QUESTIONS[v["code"]] for v in viable[:2]])
