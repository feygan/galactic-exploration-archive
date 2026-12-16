"""Public OpenAI token rates for the Archive's two generation endpoints."""

from decimal import Decimal
import re


PRICE_DATE = "2026-12-16"
PICO_USD = 10 ** 12
LONG_CONTEXT = 272_000
SNAPSHOT = re.compile(r"-\d{4}-\d{2}-\d{2}$")
_STANDARD = (None, "auto", "default", "standard")

# Dollars per million tokens. Standard global rates, checked against the
# OpenAI Pricing, Prompt caching, and individual model pages on PRICE_DATE.
# Text columns: input, cached input, output, long-context tier. GPT-6 cache
# writes replace the standard input rate, at 1.25x/2.5x for 30m/12h.
_TEXT = {
    "gpt-4o": ("2.50", "1.25", "10", False),
    "gpt-4o-mini": ("0.15", "0.075", "0.60", False),
    "gpt-4.1": ("2", "0.50", "8", False),
    "gpt-4.1-mini": ("0.40", "0.10", "1.60", False),
    "gpt-5.1": ("1.25", "0.125", "10", False),
    "gpt-5.2": ("1.75", "0.175", "14", False),
    "gpt-5.2-pro": ("21", None, "168", False),
    "gpt-5.4": ("2.50", "0.25", "15", True),
    "gpt-5.4-pro": ("30", None, "180", True),
    "gpt-5.4-mini": ("0.75", "0.075", "4.50", False),
    "gpt-5.4-nano": ("0.20", "0.02", "1.25", False),
    "gpt-5.5": ("5", "0.50", "30", True),
    "gpt-5.5-pro": ("30", None, "180", True),
    "gpt-5.6": ("5", "0.50", "30", True),
    "gpt-5.6-sol": ("5", "0.50", "30", True),
    "gpt-5.6-terra": ("2", "0.20", "12", True),
    "gpt-5.6-luna": ("0.20", "0.02", "1.20", True),
    "gpt-6-astra": ("10", "1", "50", True),
    "gpt-6-sol": ("2", "0.20", "10", True),
    "gpt-6-luna": ("0.10", "0.01", "0.50", True),
    "gpt-6.1-sol": ("2", "0.10", "10", True),
    "gpt-6.1-terra": ("1", "0.05", "5", True),
    "gpt-6.2-astra": ("8", "0.40", "40", True),
    "gpt-6.2-sol": ("2", "0.10", "10", True),
    "gpt-6.3-astra": ("8", "0.40", "40", True),
}
# Image columns: text input, cached text, image input, cached image, image output.
_IMAGE = {
    "gpt-image-1-mini": ("2", "0.20", "2.50", "0.25", "8"),
    "gpt-image-1.5": ("5", "1.25", "8", "2", "32"),
    "gpt-image-2": ("5", "1.25", "8", "2", "30"),
    "gpt-image-2.5-flare": ("5", "1.25", "8", "2", "30"),
    "gpt-image-2.5-sunburst": ("5", "1.25", "8", "2", "30"),
    "gpt-image-2.6-flare": ("5", "1.25", "8", "2", "30"),
    "gpt-image-2.6-sunburst": ("5", "1.25", "8", "2", "30"),
}
_FLEX = {"gpt-5.4", "gpt-5.4-pro", "gpt-6-astra", "gpt-6-sol", "gpt-6-luna", "gpt-6.1-sol", "gpt-6.1-terra"}


def standard_rates(model):
    """USD per million uncached tokens. Same source as the credit estimate."""
    alias = SNAPSHOT.sub("", model)
    if alias in _TEXT:
        rates = _TEXT[alias]
        return f"${rates[0]} in / ${rates[2]} out"
    if alias in _IMAGE:
        rates = _IMAGE[alias]
        return f"${rates[0]} text in / ${rates[2]} image in / ${rates[4]} out"
    return "Rates unavailable"


def _record(value):
    return value if isinstance(value, dict) else {}


def _count(value):
    if type(value) is not int or not 0 <= value <= 10_000_000:
        raise ValueError("Usage count absent or invalid")
    return value


def _cost(components, multiplier=1):
    total = Decimal(0)
    for count, rate in components:
        if not count:
            continue
        if rate is None:
            return None
        total += count * Decimal(rate)
    return int(total * multiplier * (PICO_USD // 1_000_000))


def _text_cost(model, reply, usage, input_tokens, output_tokens):
    if model not in _TEXT:
        return None
    normal_input, cached_input, output, has_long_tier = _TEXT[model]
    tier = reply.get("service_tier")
    multiplier = Decimal(1)
    if tier == "flex" and model in _FLEX:
        multiplier = Decimal("0.5")
    elif tier in ("priority", "fast") and model.startswith("gpt-6"):
        multiplier = Decimal(2)
    elif tier not in _STANDARD:
        return None
    details = _record(usage.get("input_tokens_details"))
    cached = _count(details.get("cached_tokens", 0))
    writes = _record(details.get("cache_write_tokens_details"))
    written_30m = _count(writes.get("ttl_30m_tokens", 0))
    written_12h = _count(writes.get("ttl_12h_tokens", 0))
    write_total = _count(details.get("cache_write_tokens", written_30m + written_12h))
    if write_total and (not model.startswith("gpt-6") or (writes and write_total != written_30m + written_12h)):
        return None
    if not writes:
        written_30m = write_total  # the archive requests only the default retention
    fresh = input_tokens - cached - written_30m - written_12h
    if fresh < 0:
        return None
    base = Decimal(normal_input)
    cache = Decimal(cached_input) if cached_input is not None else None
    output = Decimal(output)
    if has_long_tier and input_tokens > LONG_CONTEXT:
        base *= 2
        cache = cache * 2 if cache is not None else None
        output *= Decimal("1.5")
    return _cost(((fresh, base), (cached, cache), (written_30m, base * Decimal("1.25")),
                  (written_12h, base * Decimal("2.5")), (output_tokens, output)), multiplier)


def _image_cost(model, reply, usage, input_tokens, output_tokens):
    if model not in _IMAGE or reply.get("service_tier") not in _STANDARD:
        return None
    text_rate, cached_text_rate, image_rate, cached_image_rate, output_rate = _IMAGE[model]
    details = _record(usage.get("input_tokens_details"))
    images = _count(details.get("image_tokens", 0))
    text = _count(details.get("text_tokens", input_tokens - images))
    cached = _record(details.get("cached_tokens_details", usage.get("cached_tokens_details")))
    cached_images = _count(cached.get("cached_image_tokens", 0))
    cached_text = _count(cached.get("cached_text_tokens", 0))
    cached_total = _count(details.get("cached_tokens", usage.get("cached_tokens", cached_images + cached_text)))
    if text + images != input_tokens or cached_total != cached_images + cached_text:
        return None
    if cached_images > images or cached_text > text:
        return None
    return _cost(((text - cached_text, text_rate), (cached_text, cached_text_rate),
                  (images - cached_images, image_rate), (cached_images, cached_image_rate),
                  (output_tokens, output_rate)))


def estimate_charge(endpoint, model, reply):
    """Return billed usage at public rates in pico-USD, or None if unpriceable."""
    reply = _record(reply)
    usage = _record(reply.get("usage"))
    returned_model = reply.get("model")
    if isinstance(returned_model, str) and returned_model:
        model = returned_model
    model = SNAPSHOT.sub("", model)
    try:
        input_tokens = _count(usage.get("input_tokens"))
        output_tokens = _count(usage.get("output_tokens"))
        if endpoint == "responses":
            return _text_cost(model, reply, usage, input_tokens, output_tokens)
        if endpoint in ("images/generations", "images/edits"):
            return _image_cost(model, reply, usage, input_tokens, output_tokens)
    except ValueError:
        return None
    return None
