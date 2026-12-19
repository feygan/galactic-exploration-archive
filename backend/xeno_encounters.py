"""Campaign-local sighting history. Only player observations enter this module.

A sighting episode is one stretch of samples of ships in a system. A gap in
coverage doesn't prove a departure, nor does a new hull prove construction.
The internal keys below never go to a renderer, report or generation request.
"""
from collections import Counter, defaultdict
from copy import deepcopy

from source import game_day


DAY = 86400


def _duration(seconds):
    if seconds >= DAY:
        return f"{seconds / DAY:,.1f} days"
    if seconds >= 3600:
        return f"{seconds / 3600:,.1f} hours"
    return f"{seconds:,.0f} seconds"


def _sample(rows):
    """Resolve one active sample per hull. Drop conflicting positions."""
    by_id = defaultdict(list)
    for row in rows:
        if row.get("systemId") and row.get("id"):
            by_id[str(row["id"])].append(row)
    for key, values in sorted(by_id.items()):
        if len({v["systemId"] for v in values}) != 1:
            continue
        body = {v["bodyId"] for v in values if v.get("bodyId")}
        yield key, {k: v for row in values for k, v in row.items() if v is not None} | {
            "bodyId": next(iter(body)) if len(body) == 1 else None}


def _comm(source):
    return next((r["value"] for s in source.get("sections", []) if s["title"] == "Identity and contact"
                 for r in s["rows"] if r["label"] == "Communication"), None)


def record(source, old, campaign):
    """Fold changed readings into the new snapshot, leaving the earlier one intact."""
    obs = source.get("observations")
    if not obs:
        return
    now = campaign.get("gameTime")
    year = campaign["startYear"]
    today = game_day(year, now)
    if not today:
        return
    systems = campaign["systems"]
    bodies = campaign.get("bodies", {})
    state = deepcopy((old or {}).get("_observed", {}))
    history = state.setdefault("history", [])
    episodes = state.setdefault("episodes", [])
    previous = state.get("live", {})
    last_sample = state.get("sampled")
    advanced = last_sample is not None and now > last_sample

    def note(text, when=now):
        event = {"date": game_day(year, when), "text": text}
        if event["date"] and event not in history[-20:]:
            history.append(event)

    def mark(when):
        if when is not None and 0 <= when <= now:
            state["first"] = min(when, state.get("first", when))
            state["last"] = max(when, state.get("last", when))

    classes = state.setdefault("classes", {})
    for row in obs.get("classes", []):
        classes[str(row["id"])] = row
    samples = [s for s in obs.get("ships", []) if s.get("current") and not s.get("destroyed")]
    samples.extend(obs.get("tracks", []))
    active = defaultdict(dict)
    paths = state.setdefault("paths", {})
    for key, row in _sample(samples):
        sid = row["systemId"]
        if str(sid) not in systems:
            continue
        mark(now)
        system = systems[str(sid)]["name"]
        name = row.get("name") or "Unidentified vessel"
        if name == "Unidentified vessel" and key in paths:
            name = paths[key].get("name") or name
        prior = paths.get(key)
        speed = row.get("speed")
        body = bodies.get(str(row.get("bodyId")))
        if not body or not body.get("surveyed") or body["systemId"] != sid:
            body = None
        location = system + (f" · {body['name']}" if body else "")
        position = {"system": sid, "body": body["bodyId"] if body else None}
        if not prior or prior["position"] != position:
            old_system = systems.get(str(prior["position"]["system"])) if prior else None
            if old_system and prior["position"]["system"] != sid:
                note(f"{name} sighted in {location}. Previous sighting in {old_system['name']}.")
                state["changedSystem"] = True
                state["movement"] = [prior["position"]["system"], sid]
            else:
                note(f"{name} sighted in {location}." + (f" Speed {speed:,} km/s." if speed is not None else ""))
        if speed is not None:
            state["slow"] = min(state.get("slow", speed), speed)
            state["fast"] = max(state.get("fast", speed), speed)
            if prior and prior.get("speed") is not None and prior["speed"] != speed:
                note(f"{name} in {location} · observed speed changed from {prior['speed']:,} to {speed:,} km/s.")
        paths[key] = {"position": position, "speed": speed, "last": now, "name": name}
        active[str(sid)][key] = row
        if body:
            sites = state.setdefault("sites", {})
            site = sites.setdefault(str(body["bodyId"]), {"visits": 0})
            if site.get("last") != now:
                if site.get("last") != last_sample or not site["visits"]:
                    site["visits"] += 1
                site["first"] = site.get("first", now)
                site["last"] = now
    # Preserve last-known dates, but don't turn stale hull coordinates into visits.
    for row in obs.get("ships", []):
        mark(row.get("first"))
        mark(row.get("last"))
    live = {}
    for sid, ships in sorted(active.items()):
        system = systems[sid]["name"]
        prior = previous.get(sid)
        # A new track start alone is unreliable across systems. Require
        # re-acquisition of all previously sampled hulls for a same-system split.
        reacquired = (prior and advanced and set(ships) == set(prior["ids"])
                      and all(last_sample < (v.get("since") or 0) <= now for v in ships.values()))
        if not prior or reacquired:
            episodes.append({"system": int(sid), "start": now, "end": now, "peak": len(ships)})
            index = len(episodes) - 1
            if any(e["system"] == int(sid) for e in episodes[:-1]):
                note(f"Renewed ship contact in {system}.")
        else:
            index = prior["index"]
            episode = episodes[index]
            episode["end"] = now
            episode["peak"] = max(episode["peak"], len(ships))
            count = len(prior["ids"])
            if count != len(ships):
                note(f"{system} · visible ship count changed from {count} to {len(ships)}.")
                if advanced and len(ships) > count and set(prior["ids"]) <= ships.keys():
                    episode["more"] = True
        measured = [classes.get(str(s.get("classId")), {}) for s in ships.values()]
        mix = Counter(c.get("group") or "Unclassified" for c in measured)
        if len(mix) > 1 or "Unclassified" not in mix:
            composition = ", ".join(f"{n} {group.lower()}" for group, n in sorted(mix.items()))
            if not prior or prior.get("mix") != dict(mix) or reacquired:
                note(f"Visible ship groups in {system} · {composition}.")
            if len(mix) > 1:
                state["mixed"] = True
        # Establish growth and the size contrast in the same observed group
        # at the same body. Ships elsewhere in the system cannot complete it.
        at_body = defaultdict(list)
        for key, ship in ships.items():
            if ship.get("bodyId"):
                at_body[str(ship["bodyId"])].append(key)
        if prior and not reacquired and advanced:
            for body, keys in at_body.items():
                previous_keys = prior.get("at", {}).get(body)
                if not previous_keys or not set(previous_keys) < set(keys):
                    continue
                sizes = sorted(c["tons"] for key in keys
                               if (c := classes.get(str(ships[key].get("classId")), {})).get("tons"))
                if len(sizes) >= 3 and sizes[-1] >= 5 * sizes[-2]:
                    group = episodes[index].setdefault("groupBodies", [])
                    if int(body) not in group:
                        group.append(int(body))
        sizes = sorted(c["tons"] for c in measured if c.get("tons"))
        if len(sizes) >= 3 and sizes[-1] >= sizes[-2] * 5:
            # A size pattern is contextual only. It cannot establish a hive.
            episodes[index]["sizeContrast"] = True
        live[sid] = {"index": index, "ids": sorted(ships), "mix": dict(mix)}
        if at_body:
            live[sid]["at"] = dict(at_body)
    if obs.get("tracksAvailable", True):
        for sid in previous.keys() - live.keys():
            if sid in systems:
                note(f"Ship contact lost in {systems[sid]['name']}. Departure unverified.")
    elif not active:
        live = previous
    state["live"] = live

    comm = _comm(source)
    if comm and state.get("comm") and comm != state["comm"]:
        note(f"Communication changed from {state['comm']} to {comm}.")
    if comm:
        state["comm"] = comm
    known = state.setdefault("colonies", {})
    for row in obs.get("colonies", []):
        ident = str(row["id"])
        label = row.get("name") or "Observed settlement"
        if ident not in known:
            note(f"Settlement first recorded · {label}.")
        colony = known.setdefault(ident, {})
        for field in ("population", "installations", "mines", "factories", "research", "spaceport"):
            value = row.get(field)
            if value is None:
                continue
            if field in colony and value != colony[field]:
                unit = " million" if field == "population" else ""
                note(f"{label} · {field} changed from {colony[field]} to {value}{unit}.")
                if advanced and value > colony[field] and field != "spaceport":
                    state["growth"] = True
            colony[field] = value
    events = state.setdefault("events", [])
    known_events = {tuple(sorted(e.items())) for e in events}
    for event in obs.get("events", []):
        when = event.get("time")
        if when is None or when > now or when < 0:
            continue
        token = {k: event[k] for k in ("type", "time", "systemId", "direction") if event.get(k) is not None}
        token["day"] = game_day(year, when)
        signature = tuple(sorted(token.items()))
        if signature in known_events:
            continue
        known_events.add(signature)
        events.append(token)
        mark(when)
        location = systems.get(str(token.get("systemId")), {}).get("name")
        note("Recorded " + token["type"].lower() + (" · " + token["direction"] if token.get("direction") else "")
             + (f" in {location}" if location else "") + ".", when)
    state["technologies"] = sorted(set(state.get("technologies", [])) | set(obs.get("technologies", [])))
    state["sampled"] = now
    source["_observed"] = state


def visible(entry, campaign):
    """Only plain player-visible summaries are exported."""
    state = entry.get("_observed", {})
    systems = campaign["systems"]
    episodes = [e for e in state.get("episodes", []) if str(e["system"]) in systems]
    places = sorted({systems[str(e["system"])]["name"] for e in episodes})
    year = campaign["startYear"]
    summary, history = [], list(reversed(state.get("history", [])))
    for e in reversed(episodes):
        place = systems[str(e["system"])]["name"]
        first, last = game_day(year, e["start"]), game_day(year, e["end"])
        span = f"Observed span {_duration(e['end'] - e['start'])}" if e["end"] > e["start"] else "One observation time"
        history.append({"date": last, "text": f"{place} · {span}. First seen {first}. Peak visible ships {e['peak']}."})
    if episodes:
        summary.append(f"Peak ships seen together in one system · {max(e['peak'] for e in episodes)}.")
        if "fast" in state:
            summary.append(f"Observed speeds · {state['slow']:,} to {state['fast']:,} km/s.")
        summary.append("Each episode covers ship observations in one system. Gaps can reflect lost contact.")
    classes = list(state.get("classes", {}).values())
    sizes = [c["tons"] for c in classes if c.get("tons")]
    if sizes:
        summary.append(f"Class signatures · {len(sizes)} measured, {min(sizes):,} to {max(sizes):,} t equivalent.")
    if state.get("growth"):
        summary.append("Comparable readings show population or industrial growth at a known settlement.")
    if not episodes:
        summary.append("No live ship observations recorded since tracking began.")
    return {"first": game_day(year, state.get("first")) or "", "last": game_day(year, state.get("last")) or "",
            "count": len(episodes), "systems": places, "summary": summary,
            "history": sorted(history, key=lambda e: e["date"], reverse=True)}
