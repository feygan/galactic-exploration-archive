"""Model availability and opt-in choices. Only the desktop remembers checks between workers."""

from contextlib import contextmanager
from contextvars import ContextVar
from datetime import date, datetime, timezone
import re

from api_credit_rates import PRICE_DATE, SNAPSHOT, standard_rates


# /models lists many unrelated APIs and does not describe endpoint capabilities.
# Only offer established text and image series. A higher number in another
# series or a later creation timestamp is not evidence of a successor.
_TEXT = re.compile(r"gpt-(?:(?:[5-9]|[1-9]\d)(?:\.\d{1,2})?-(astra|sol|terra|luna)|"
                   r"(?:4o|4\.1|5(?:\.\d{1,2})?)(?:-(mini|nano|pro))?)")
_IMAGE = re.compile(r"gpt-image-(?:[1-9]\d?)(?:\.\d{1,2})?(?:-(sunburst|flare|mini))?")
_OFFLINE = (
    "gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra", "gpt-6-luna",
    "gpt-6.2-astra", "gpt-6.1-sol", "gpt-6-astra", "gpt-6-sol",
    "gpt-5.4", "gpt-5.4-mini", "gpt-5.4-nano", "gpt-4.1-mini",
    "gpt-image-2.6-sunburst", "gpt-image-2.6-flare", "gpt-image-2.5-sunburst",
    "gpt-image-2.5-flare", "gpt-image-2",
)
# Fallback when the listing omits shutdown_date. An explicit null takes precedence.
# https://developers.openai.com/api/docs/deprecations
_SHUTDOWN = {
    **dict.fromkeys(("gpt-4.1-nano", "gpt-4o-2024-05-13", "gpt-image-1"), "2026-10-23"),
    **dict.fromkeys(("gpt-image-1.5", "gpt-image-1-mini", "chatgpt-image-latest"), "2026-12-01"),
    **dict.fromkeys(("gpt-5", "gpt-5-pro", "gpt-5-mini", "gpt-5-nano"), "2026-12-11"),
    **dict.fromkeys(("gpt-4o", "gpt-4o-mini", "gpt-4.1", "gpt-4.1-mini"), "2027-01-14"),
    "gpt-image-2": "2027-02-10", "gpt-5.4-nano": "2027-04-01", "gpt-5.1": "2027-04-01",
}
_ACTIVE_CHECKS = ContextVar("openai_model_checks", default=None)


def _shutdown(model):
    return _SHUTDOWN.get(model) or _SHUTDOWN.get(SNAPSHOT.sub("", model))


def _series(model):
    alias = SNAPSHOT.sub("", model)
    for kind, pattern in (("text", _TEXT), ("image", _IMAGE)):
        if match := pattern.fullmatch(alias):
            family = next((v for v in match.groups() if v), "standard")
            version = tuple(map(int, re.findall(r"\d+", alias)))
            return kind, family, version
    return None, None, ()


def parse_listing(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("data"), list):
        raise ValueError("Invalid model list")
    listing = {}
    for row in payload["data"]:
        model = row.get("id") if isinstance(row, dict) else None
        if not isinstance(model, str) or not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.:-]{0,79}", model):
            continue
        shutdown = row.get("shutdown_date", _shutdown(model))
        if shutdown is not None:
            try:
                shutdown = date.fromisoformat(shutdown).isoformat()
            except (TypeError, ValueError):
                shutdown = _shutdown(model)
        listing[model] = shutdown
    if payload["data"] and not listing:
        raise ValueError("Invalid model entries")
    return listing


def _rank(model):
    # Prefer the rolling alias over a date pin at the same generation.
    return _series(model)[2], not SNAPSHOT.search(model), model


def catalogue(listing=None):
    """Return only approved model IDs and public rates, never the raw project list."""
    menu = {"account": listing is not None, "pricingDate": PRICE_DATE, "text": [], "image": []}
    today = datetime.now(timezone.utc).date().isoformat()
    seen = set()
    for model in sorted(_OFFLINE if listing is None else listing, key=_rank, reverse=True):
        kind, family, _ = _series(model)
        if not kind:
            continue
        shutdown = listing[model] if listing is not None else _shutdown(model)
        if shutdown and shutdown <= today:
            continue
        newest = not shutdown and (kind, family) not in seen
        if newest:
            seen.add((kind, family))
        menu[kind].append({"id": model, "rates": standard_rates(model), "shutdown": shutdown,
                           "latest": newest, "family": family})
    return menu


def _upgrade(kind, selected, menu, shutdown):
    _, family, version = _series(selected)
    rows = [row for row in menu[kind] if row["latest"]]
    for row in rows:
        model = row["id"]
        if family != row["family"]:
            continue
        if _series(model)[2] > version or (
            SNAPSHOT.search(selected) and SNAPSHOT.search(model) and _rank(model) > _rank(selected)
        ):
            return model
    # Publicly recommended replacements for retired lines with a new name.
    if shutdown and _shutdown(selected):
        alias = SNAPSHOT.sub("", selected)
        if kind == "image":
            alternatives = ("sunburst", "flare")
        elif alias in ("gpt-5", "gpt-5.1", "gpt-5-pro"):
            alternatives = ("sol",)
        elif alias == "gpt-5-mini":
            alternatives = ("terra",)
        else:
            alternatives = ("luna",)
        return next((row["id"] for row in rows if row["family"] in alternatives), None)
    return None


def notice(kind, selected, listing, menu):
    name = "Narrative" if kind == "text" else "Image"
    if listing is None:
        return (f"{name} model check unavailable",
                f"Could not check {selected}. Generation still uses your selection. "
                "You can refresh the model list in Settings.", "warning")
    shutdown = listing.get(selected, _shutdown(selected))
    candidate = _upgrade(kind, selected, menu, shutdown)
    details = []
    if shutdown:
        details.append(f"OpenAI shutdown date for {selected} is {shutdown}.")
    elif selected not in listing:
        details.append(f"OpenAI did not list {selected} for this project.")
    if candidate:
        details.append(f"{candidate} is available. Standard USD per million tokens "
                       f"for {selected} ({standard_rates(selected)}) and {candidate} ({standard_rates(candidate)}).")
    if details:
        details.append("Your selection stays in place until you save a change.")
        return (f"Review your {name.lower()} model", " ".join(details),
                "warning" if shutdown or selected not in listing else "info")
    return None


class ModelChecks:
    """One worker may make many requests. Only a real generation consumes a check."""

    def __init__(self, pending):
        self.pending = set(pending)
        self.checked = []
        self.notices = []
        self.menu = None

    @contextmanager
    def active(self):
        token = _ACTIVE_CHECKS.set(self)
        try:
            yield
        finally:
            _ACTIVE_CHECKS.reset(token)


def before_generation(endpoint, model, fetch):
    checks = _ACTIVE_CHECKS.get()
    kind = "text" if endpoint == "responses" else "image"
    if checks is None or kind not in checks.pending:
        return
    checks.pending.remove(kind)
    checks.checked.append(kind)
    try:
        listing = fetch()
        menu = catalogue(listing)
        alert = notice(kind, model, listing, menu)
        checks.menu = menu
    except Exception:
        # A malformed provider response or failed lookup must never cancel a
        # generation, echo credentials or count as a second generation attempt.
        alert = notice(kind, model, None, None)
    if alert:
        checks.notices.append(alert)
