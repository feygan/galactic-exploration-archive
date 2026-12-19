"""Compare released observations with identified contacts in this campaign.

The library is rebuilt for each assessment context. An estimate, report,
player note or naming convention can never become a reference design.
"""
from collections import defaultdict
from dataclasses import dataclass
import re

from xeno_encounters import DAY
from xeno_signals import designation


TYPES = ("precursor", "swarm", "invader", "rakhas", "raider", "ancient", "conventional")
NORMAL = {"major", "minor", "industrial", "preindustrial", "npr", "player"}
_GROUPS = ("Military", "Light naval", "Commercial")


def _readings(entry):
    state = entry.get("_observed", {})
    observed = entry.get("observations", {})
    classes = list(state.get("classes", {}).values()) or observed.get("classes", [])
    values = {(c["group"], c["tons"], c["speed"]) for c in classes
              if c.get("tons") and c.get("speed") and c.get("group") in _GROUPS}
    tech = frozenset(t.casefold() for t in (state.get("technologies") or observed.get("technologies", [])))
    return values, tech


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


def _formations(entry):
    # Use one simultaneous observation per system. A catalogue of designs
    # doesn't establish how many vessels were deployed together.
    for live in entry.get("_observed", {}).get("live", {}).values():
        mix = live.get("mix", {})
        total = sum(mix.values())
        if len(mix) >= 2 and set(mix).issubset(_GROUPS) and total >= 4:
            yield tuple(mix.get(g, 0) / total for g in _GROUPS)


def _near(a, b):
    return abs(a - b) <= 0.1 * max(a, b)


def _comparable(a, b):
    # Two disjoint pairs exist iff the matching edges span at least two
    # distinct endpoints on each side. Repeated copies count only once.
    if min(len(a), len(b)) < 2:
        return False
    left, right = set(), set()
    for x in a:
        for y in b:
            if x[0] == y[0] and _near(x[1], y[1]) and _near(x[2], y[2]):
                left.add(x)
                right.add(y)
                if len(left) > 1 and len(right) > 1:
                    return True
    return False


_COMBAT = {"Shield strength": "shields", "Shield recharge": "shields",
           "Active sensor jammer": "jamming", "Fire control jammer": "jamming", "Missile jammer": "jamming"}
_DEVICES = {"Weapon observations": ("weapons", "Observed interval (s)"),
            "Sensor observations": ("sensors", "Resolution")}
_ROLES = ("infantry", "mech", "armour", "artillery", "construction", "resupply", "warband", "battlewagon")


def _positive(value, unit=""):
    # Read only the numeric fields formatted by xeno_source, including older
    # snapshots. Unknown capabilities and observed zeroes cannot match.
    if isinstance(value, str) and value.endswith(unit):
        value = value.removesuffix(unit)
        if re.fullmatch(r"(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?", value):
            number = float(value.replace(",", ""))
            if 0 < number < float("inf"):
                return number


def _equipment(card):
    readings, features = {}, set()
    for section in card["sections"]:
        title = section["title"]
        for row in section["rows"]:
            if row.get("status") not in ("Observed", "Confirmed"):
                continue
            label, value = row["label"], row["value"]
            if title == "Class profile" and label in ("Group", "Observed signature", "Fastest observed",
                                                      "Thermal signature", "Jump distance"):
                readings[label] = value
            elif title == "Combat observations" and label in _COMBAT:
                if n := _positive(value):
                    features.add((_COMBAT[label], label, n))
            elif title in _DEVICES:
                # Each range and interval or resolution must occur together.
                # Sensor designations and intelligence points are irrelevant.
                family, field = _DEVICES[title]
                fields = dict(part.split(": ", 1) for part in value.split(" · ") if ": " in part)
                distance = _positive(fields.get("Range (km)"))
                metric = _positive(fields.get(field))
                if distance and metric:
                    features.add((family, distance, metric))
    if thermal := _positive(readings.get("Thermal signature")):
        features.add(("thermal signature", thermal))
    if jump := _positive(readings.get("Jump distance")):
        features.add(("jump distance", jump))
    tons = _positive(readings.get("Observed signature"), " t")
    speed = _positive(readings.get("Fastest observed"), " km/s")
    group = readings.get("Group")
    if group in _GROUPS and tons and len(features) >= 2:
        return group, tons, speed, features


def _cards(entry):
    designs, roles = [], set()
    for card in entry.get("classCards", []):
        if card.get("stale") or card.get("parentId") != entry.get("id"):
            continue
        if card["kind"] == "ship-class":
            if design := _equipment(card):
                designs.append(design)
        elif card["kind"] == "ground-class":
            name = card["name"].casefold()
            if not designation(name):
                continue
            # Names hint at roles, not actual equipment. No casualty counters,
            # armour guesses, hidden IDs or weapons-known flags identify a unit.
            for role in _ROLES:
                if re.search(rf"\b{role}s?\b", name):
                    roles.add(role)
                    break
    return designs, roles


def _match_equipment(a, b):
    # Never pool different classes. Several jammers are still one family.
    # Unknown speed can be tolerated, incompatible observed speeds cannot.
    best = (0, ())
    for group, tons, speed, features in a:
        for other, size, velocity, measurements in b:
            if group != other or not _near(tons, size) or (speed and velocity and not _near(speed, velocity)):
                continue
            families = {f[0] for f in features & measurements}
            if len(families) >= 2 and (families & {"weapons", "sensors"} or
                                      {"thermal signature", "shields", "jamming"} <= families):
                # An exact physical match plus its equipment can strengthen
                # the same vote, never provide a second independent vote.
                points = 20 if speed and velocity == speed and tons == size else 12
                best = max(best, (points, tuple(sorted(families))))
    return best


@dataclass
class _Reference:
    key: str
    kind: str
    name: str
    manual: bool
    classes: set
    tech: frozenset
    designs: list
    roles: set
    patterns: set
    formations: tuple


def references(campaign, profiles, retired, signatures):
    """Accept only a revealed identity or an explicit player assignment."""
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
        record = _Reference(key, code, profile.get("name") or entry["name"], "classification" in profile,
                            *_readings(entry), *_cards(entry), _pattern(entry), tuple(_formations(entry)))
        for signature in signatures(entry):
            matches[signature].append(record)
        records.append(record)
    return matches, records


def compare(source, signatures, library, add):
    """Award one strongest comparison per identity, excluding the source."""
    matches, records = library
    key = source.get("id")
    others = [r for r in records if r.key != key]
    if not others:
        return []
    summary, evidence = [], defaultdict(list)

    def unique(hits, method):
        if len({r.kind for r, _, _ in hits}) > 1:
            summary.append(f"Several identities share {method}. That match earns no points.")
            return
        for r, weight, reason in hits:
            evidence[r.key].append((weight, reason))

    for signature in signatures(source):
        unique([(r, 16, "matching class group, signature and observed speed")
                for r in matches.get(signature, ()) if r.key != key], "a class reading")
    classes, tech = _readings(source)
    designs, roles = _cards(source)
    unique([(r, 16, "similar sizes and speed ranges in multiple class groups or designs")
            for r in others if _comparable(classes, r.classes)], "similar class readings")
    unique([(r, 5, "at least two matching technologies") for r in others if len(tech & r.tech) >= 2],
           "observed technologies")
    hardware = []
    for r in others:
        weight, families = _match_equipment(designs, r.designs)
        if weight:
            phrase = "same signature and speed" if weight == 20 else "similar ship size"
            hardware.append((r, weight, phrase + " with matching " + ", ".join(families) + " on one class"))
    unique(hardware, "ship equipment readings")

    # Shared behaviour and apparent ground roles can explain a resemblance,
    # but are too general to supply their own identification or extra points.
    patterns, fleets = _pattern(source), tuple(_formations(source))
    best = {}
    for r in sorted(others, key=lambda row: (row.manual, row.name, row.key)):
        if r.key not in evidence:
            continue
        weight = max(w for w, _ in evidence[r.key])
        features = sorted({reason for _, reason in evidence[r.key]})
        shared = sorted(patterns & r.patterns)
        if len(roles & r.roles) >= 3:
            shared.append("similar apparent ground roles (" + ", ".join(sorted(roles & r.roles)) + ")")
        if any(all(abs(x - y) <= 0.1 for x, y in zip(a, b)) for a in fleets for b in r.formations):
            shared.append("similar proportions of ship groups")
        provenance = "Player confirmed" if r.manual else "Aurora confirmed"
        reason = f"{r.name} ({provenance}) · " + ", ".join(features) + "."
        if shared:
            reason += " Also observed in both (no extra points) · " + ", ".join(shared) + "."
        points = (weight + 1) // 2 if r.manual else weight
        if r.kind not in best or points > best[r.kind][0]:
            best[r.kind] = (points, reason, weight > 5)
    for kind, (points, reason, specific) in best.items():
        add(kind, "comparison", reason, points, specific)
    return [r[1] for r in best.values()] + list(dict.fromkeys(summary))
