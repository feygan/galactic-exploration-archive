"""Compare player-visible contact profiles, using support points, never odds.

Values here are Archive judgements, not Aurora constants. Every score carries
its contributing evidence. A context signal cannot nominate a race by itself.
"""
from xeno_comparison import TYPES, _comparable, compare, references
from xeno_encounters import DAY
import xeno_signals


WEIGHT = {"names": 10, "design": 20, "activity": 24, "raid": 12}
QUESTIONS = {
    "precursor": "Check whether repeat sightings coincide with a surveyed ruin or a recorded tomb emergence.",
    "swarm": "Look for independent evidence of biological vessels or extraction at the observed site.",
    "invader": "Seek a direct record of this contact arriving through an Aether Rift.",
    "rakhas": "Establish whether the observed ground population includes civilians.",
    "raider": "Look for an attributed gate transit and establish whether a raid was recorded.",
    "ancient": "Check the population at the installation and compare later sightings at the same relic.",
    "conventional": "Check for direct communications, civilian settlement and changes in local industry.",
}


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
        add("ancient", "movement", "A vessel changed systems. Uncrewed relics are unlikely to travel independently.", -12)
    if any(e.get("more") for e in episodes):
        add("swarm", "numbers", "More ships appeared alongside previously seen hulls. Construction is unverified.", 4)
    if state.get("growth"):
        add("conventional", "growth", "Successive readings show growth at the same settlement.", 10, True)
    if any(e.get("sizeContrast") for e in episodes):
        add("swarm", "sizes", "One ship signature was at least five times the next largest in a group of three or more.", 3)
    mineral_sites = set()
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
                mineral_sites.add(int(ident))
                add("swarm", "mineral", f"{prefix} sightings at {name}, a body with surveyed minerals. Extraction is unverified.", 4)
    for e in episodes:
        if not (e.get("more") and e.get("sizeContrast")):
            continue
        if mineral_sites.intersection(e.get("groupBodies", [])):
            # Treat the combined circumstances as one tentative explanation,
            # without also counting its ingredients as independent signals.
            add("swarm", "grouping", "A growing group of contrasting ship sizes was seen at a repeatedly observed "
                "mineral-bearing body. A convoy could also explain this.", 11, True)
            break
    for kind, action in (("swarm", "Bio-energy extraction"), ("invader", "Rift transit"),
                         ("raider", "Raid"), ("precursor", "Tomb emergence")):
        moments = {e["time"] for e in events if e["type"] == action and e.get("direction") != "departure"}
        if len(moments) >= 2:
            add(kind, "recurrence", f"{action} recorded at {len(moments)} distinct times.", 8)
    # A second wave through the same rift is stronger evidence than generic
    # fleet growth. A raid without a location cannot establish a gate link.
    arrivals_by_system = {}
    for event in events:
        sid = event.get("systemId")
        if (event["type"] == "Rift transit" and event.get("direction") == "arrival"
                and str(sid) in systems):
            arrivals_by_system.setdefault(sid, set()).add(event["time"])
    if any(len(times) >= 2 for times in arrivals_by_system.values()):
        add("invader", "recurrence", "Separate rift arrivals attributed to this contact in the same system.", 12)
    # Count only visits bracketed by explicit gate arrivals and departures.
    arrivals, short, linked = {}, 0, False
    for event in sorted(events, key=lambda e: e["time"]):
        sid = event.get("systemId")
        if (event["type"] == "Raid" and sid in arrivals and str(sid) in systems
                and 0 <= event["time"] - arrivals[sid] <= 30 * DAY):
            linked = True
        if event["type"] != "Gate transit" or sid is None:
            continue
        if event.get("direction") == "arrival":
            arrivals.setdefault(sid, event["time"])
        elif event.get("direction") == "departure" and sid in arrivals:
            if 0 < event["time"] - arrivals.pop(sid) <= 30 * DAY:
                short += 1
    if linked:
        add("raider", "raid", "This contact raided a settlement within 30 days of a gate arrival "
            "in the same system.", 16, True)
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
        if any(c.get("spaceport") is True for c in inhabited):
            add("conventional", "shipping", "Commercial ships and a spaceport at a populated settlement.", 9)
    for colony in colonies:
        body = bodies.get(str(colony.get("bodyId")))
        if not body or not body.get("surveyed") or colony.get("population") != 0:
            continue
        if body.get("ruins") and any(xeno_signals.rows(source, "Ground observations")):
            add("precursor", "site", f"Zero civilian population reported at the ruins on {body['name']}. "
                "Ground units are known, but their location is unverified.", 7)
        if body.get("constructs") and (colony.get("installations") or 0) > 0:
            add("ancient", "site", f"Unpopulated installations coincide with a surveyed construct on {body['name']}.", 19, True)


def evaluate(source, labels, environment, signatures, leads, traits, confirmed, limits):
    """Score independent lines once, keeping conflicting observations visible."""
    sites, systems, library, bodies, biology = environment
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
    xeno_signals.additional(source, visited, events, biology, add)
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
        site = {"ancient": "constructs", "precursor": "ruins"}.get(kind)
        if site and ("site", True) not in evidence[kind]:
            overlap = sorted(set(visited) & sites[site])
            if overlap:
                name = systems[str(overlap[0])]["name"]
                add(kind, "site", f"A ship was seen in {name}, where {site} have been surveyed. Ownership is unknown.", 5)

    if ("grouping", True) in evidence["swarm"]:
        for channel in ("sizes", "numbers", "mineral"):
            evidence["swarm"].pop((channel, True), None)
    # A unit name used as part of a formation cannot also corroborate it.
    for kind in ("rakhas", "precursor"):
        if ("ground", True) in evidence[kind] and ("names", True) in evidence[kind]:
            tag = ("names", True) if kind == "rakhas" else ("ground", True)
            evidence[kind].pop(tag)
    rows, viable = [], []
    for kind, signals in evidence.items():
        total = sum(v[0] for v in signals.values())
        support = [f"+{score} · {text}" for score, text, _ in signals.values() if score > 0]
        against = [f"{score} · {text}" for score, text, _ in signals.values() if score < 0]
        specific = sum(1 for _, _, distinctive in signals.values() if distinctive)
        row = dict(code=kind, label=labels[kind], score=total, support=support, against=against,
                   categories=xeno_signals.breakdown(signals),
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
    if ("ground", True) in evidence[kind]:
        limits.append("Unit names can be reused. Ground combat totals do not establish where those units fought.")
    if ("site", True) in evidence[kind]:
        limits.append("A site's builders and the forces seen there may be different civilisations.")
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
